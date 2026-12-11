"""Tracking workbook for the CSC (``reports/seguimiento_p2p.xlsx``). Text in Spanish.

Built from the versioned tables in ``reports/tables`` and the YAML configuration, so it does not
need the raw log. The workbook is live: the selector uses real SUMIFS and XLOOKUP formulas over the
``Datos`` sheet, the traffic lights are formulas with conditional formatting, and the opportunity
impact recomputes when the hourly cost changes in ``Supuestos``.

openpyxl writes formulas without computing them; Excel computes them on open. XLOOKUP is written
with its ``_xlfn.`` prefix, which is how Excel stores functions newer than Excel 2007.
"""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import yaml
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from p2p import config
from p2p.config import ROOT
from p2p.mining import FLOW_LABELS

TABLES_DIR = ROOT / "reports" / "tables"
OUTPUT = ROOT / "reports" / "seguimiento_p2p.xlsx"
PLAN_PATH = ROOT / "config" / "action_plan.yaml"

ALL = "Todos"
NO_TARGET = "sin meta"
DIRECTION = {"higher_better": "mayor es mejor", "lower_better": "menor es mejor"}
STATUS_STYLE = {  # fill, font: status colours, always next to the status word
    "verde": ("C6EFCE", "006100"),
    "amarillo": ("FFEB9C", "7F6000"),
    "rojo": ("FFC7CE", "9C0006"),
}
HEADER_FILL = PatternFill("solid", fgColor="257DE0")
HEADER_FONT = Font(bold=True, color="FFFFFF")
INPUT_FILL = PatternFill("solid", fgColor="FFF8E1")
TITLE_FONT = Font(bold=True, size=14, color="191919")
NOTE_FONT = Font(italic=True, size=9, color="666666")
THIN = Side(style="thin", color="E6E6E6")
WRAP = Alignment(wrap_text=True, vertical="top")

S_CAT, S_DATA, S_LISTS, S_ASSUME = "Catálogo", "Datos", "Listas", "Supuestos"


def xlookup(key: str, sheet: str, find_col: str, ret_col: str, n: int, default: str = '""') -> str:
    """Excel XLOOKUP over rows 2..n+1 of ``sheet`` (exact match, ``default`` if not found)."""
    rng = f"'{sheet}'!${find_col}$2:${find_col}${n + 1}"
    ret = f"'{sheet}'!${ret_col}$2:${ret_col}${n + 1}"
    return f"_xlfn.XLOOKUP({key},{rng},{ret},{default})"


def _ref(sheet: str, col: str, n: int) -> str:
    return f"'{sheet}'!${col}$2:${col}${n + 1}"


def _header(ws: Worksheet, row: int, labels: list[str], widths: list[float] | None = None) -> None:
    for j, label in enumerate(labels, start=1):
        c = ws.cell(row=row, column=j, value=label)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 32
    for j, w in enumerate(widths or [], start=1):
        ws.column_dimensions[get_column_letter(j)].width = w


def _title(ws: Worksheet, title: str, note: str | None = None) -> None:
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    if note:
        ws["A2"] = note
        ws["A2"].font = NOTE_FONT


def _fit_rows(ws: Worksheet, first: int, last: int) -> None:
    """Row heights for wrapped text (Excel does not auto-fit rows written by openpyxl)."""
    for r in range(first, last + 1):
        lines = 1
        for c in ws[r]:
            c.alignment = Alignment(
                wrap_text=c.alignment.wrap_text, vertical="top", horizontal=c.alignment.horizontal
            )
            if isinstance(c.value, str) and c.alignment.wrap_text and not c.value.startswith("="):
                width = ws.column_dimensions[c.column_letter].width or 10
                lines = max(lines, math.ceil(len(c.value) / max(width * 1.05, 1)))
        ws.row_dimensions[r].height = 15 * lines + 2


def _status_formatting(ws: Worksheet, cell_range: str) -> None:
    for status, (fill, font) in STATUS_STYLE.items():
        ws.conditional_formatting.add(
            cell_range,
            CellIsRule(
                operator="equal",
                formula=[f'"{status}"'],
                fill=PatternFill("solid", fgColor=fill, bgColor=fill),
                font=Font(color=font, bold=True),
            ),
        )


def _status_formula(value: str, target: str, direction: str, band: str) -> str:
    """Traffic light as a formula; same rule as sql/11_kpi_status.sql."""
    return (
        f'=IF(NOT(ISNUMBER({target})),"informativo",IF(NOT(ISNUMBER({value})),"sin datos",'
        f'IF({direction}="mayor es mejor",'
        f'IF({value}>={target},"verde",IF({value}>={target}*(1-{band}),"amarillo","rojo")),'
        f'IF({value}<={target},"verde",IF({value}<={target}*(1+{band}),"amarillo","rojo")))))'
    )


# --- Data preparation ------------------------------------------------------------------------


def catalog_frame() -> pd.DataFrame:
    band = float(config.value("sla.yellow_band"))
    rows = [
        {
            "ID": k["id"],
            "KPI": k["name"],
            "Dimensión": k["dimension"],
            "Unidad": k["unit"],
            "Dirección": DIRECTION[k["direction"]],
            # Text, not an empty cell: a lookup of an empty cell returns 0, a valid target.
            "Meta": NO_TARGET if config.target(k["id"]) is None else config.target(k["id"]),
            "Banda amarilla": band,
            "Responsable": k["owner"],
            "Frecuencia": k["frequency"],
            "Definición": " ".join(str(k["definition"]).split()),
            "Fórmula": " ".join(str(k["formula"]).split()),
        }
        for k in config.kpis()
    ]
    return pd.DataFrame(rows)


def data_frame(tables_dir: Path = TABLES_DIR) -> pd.DataFrame:
    """Numerator and denominator per ratio KPI, month and flow: the base of every SUMIFS."""
    m = pd.read_csv(tables_dir / "kpi_mensual.csv")
    m = m[m["cut"] == "month_flow"].copy()
    out = pd.DataFrame(
        {
            "KPI": m["kpi_id"],
            "Mes": m["month"].str[:7],
            "Flujo": m["flow"].map(FLOW_LABELS).fillna(m["flow"]),
            "Numerador": m["numerator"].round().astype(int),
            "Denominador": m["denominator"].round().astype(int),
        }
    )
    return out.sort_values(["KPI", "Mes", "Flujo"], ignore_index=True)


def totals_frame(tables_dir: Path = TABLES_DIR) -> pd.DataFrame:
    r = pd.read_csv(tables_dir / "kpi_resumen.csv")
    return r[r["cut"] == "total"].set_index("kpi_id")


def assumptions_frame() -> pd.DataFrame:
    rows = []

    def kind(section: str, source: str) -> str:
        s = source.lower()
        if s.startswith("ilustrativo"):
            return "ilustrativo"
        if s.startswith("propuesto"):
            return "propuesto"
        if section == "log":
            return "decisión de medición"
        return "con fuente"

    for section, entries in config.assumptions().items():
        for key, spec in entries.items():
            values = spec["value"] if isinstance(spec["value"], dict) else {None: spec["value"]}
            for sub, v in values.items():
                rows.append(
                    {
                        "Clave": f"{section}.{key}" + (f" [{sub}]" if sub else ""),
                        "Valor": v,
                        "Unidad": spec["unit"],
                        "Tipo": kind(section, str(spec["source"])),
                        "Fuente": " ".join(str(spec["source"]).split()),
                    }
                )
    return pd.DataFrame(rows)


# --- Sheets ----------------------------------------------------------------------------------


def _write_table(ws: Worksheet, df: pd.DataFrame, start_row: int, widths: list[float]) -> None:
    _header(ws, start_row, list(df.columns), widths)
    for i, row in enumerate(df.itertuples(index=False), start=start_row + 1):
        for j, v in enumerate(row, start=1):
            c = ws.cell(row=i, column=j, value=None if pd.isna(v) else v)
            c.border = Border(bottom=THIN)
            if isinstance(v, str) and len(v) > 40:
                c.alignment = WRAP


def build(tables_dir: Path = TABLES_DIR, output: Path = OUTPUT) -> Path:
    cat = catalog_frame()
    data = data_frame(tables_dir)
    totals = totals_frame(tables_dir)
    assume = assumptions_frame()
    opps = pd.read_csv(tables_dir / "oportunidades.csv")
    plan = yaml.safe_load(PLAN_PATH.read_text(encoding="utf-8"))
    n_cat, n_data = len(cat), len(data)

    wb = Workbook()
    ws_readme = wb.active
    ws_readme.title = "Léeme"
    ws_sum = wb.create_sheet("Resumen")
    ws_sel = wb.create_sheet("Selector")
    ws_opp = wb.create_sheet("Oportunidades")
    ws_plan = wb.create_sheet("Plan de acción")
    ws_as = wb.create_sheet(S_ASSUME)
    ws_cat = wb.create_sheet(S_CAT)
    ws_data = wb.create_sheet(S_DATA)
    ws_lists = wb.create_sheet(S_LISTS)

    # Catalogue, data, assumptions, lists (the sources of the formulas).
    # Formulas look the catalogue up in rows 2..n+1, so the table starts at row 1 (no title).
    _write_table(ws_cat, cat, 1, [6, 40, 14, 18, 16, 8, 10, 30, 11, 60, 60])
    for r in range(2, n_cat + 2):
        ws_cat.cell(row=r, column=6).number_format = "0.00"

    _write_table(ws_data, data, 1, [8, 10, 40, 13, 13])
    ws_data.freeze_panes = "A2"
    ws_data.auto_filter.ref = f"A1:E{n_data + 1}"

    _title(
        ws_as,
        "Supuestos del diagnóstico",
        "Tipo: con fuente, propuesto (meta a validar) o ilustrativo (solo para dimensionar). "
        "Cambiar un valor aquí no recalcula el log; sí recalcula el impacto de las oportunidades.",
    )
    _write_table(ws_as, assume, 4, [52, 12, 50, 18, 90])
    hour_row = 5 + assume.index[assume["Clave"] == "costs.analyst_hour_eur"][0]
    ws_as.cell(row=hour_row, column=2).fill = INPUT_FILL
    wb.defined_names["costo_hora"] = DefinedName(
        "costo_hora", attr_text=f"'{S_ASSUME}'!$B${hour_row}"
    )

    months = sorted(data["Mes"].unique())
    flows = [FLOW_LABELS[f] for f in FLOW_LABELS]
    ratio_kpis = sorted(data["KPI"].unique())
    for j, values in enumerate(([ALL, *months], [ALL, *flows], ratio_kpis), start=1):
        for i, v in enumerate(values, start=1):
            ws_lists.cell(row=i, column=j, value=v)
    ws_lists.sheet_state = "hidden"

    def dropdown(ws: Worksheet, cell: str, col: str, n: int) -> None:
        dv = DataValidation(type="list", formula1=f"='{S_LISTS}'!${col}$1:${col}${n}")
        dv.error, dv.errorTitle = "Elija un valor de la lista", "Valor no válido"
        ws.add_data_validation(dv)
        dv.add(cell)
        ws[cell].fill = INPUT_FILL
        ws[cell].font = Font(bold=True)

    band = xlookup("{k}", S_CAT, "A", "G", n_cat)

    # Resumen: total values (static) with live targets and traffic lights.
    _title(
        ws_sum,
        "Resumen de KPIs y cumplimiento de los ADS",
        "Valor del periodo completo del log. Meta, dirección y semáforo se calculan con fórmulas "
        "desde el Catálogo.",
    )
    _header(
        ws_sum,
        4,
        ["ID", "KPI", "Dimensión", "Valor", "Meta", "Dirección", "Estado", "Responsable"],
        [6, 44, 14, 10, 9, 16, 13, 36],
    )
    for i, k in enumerate(cat["ID"], start=5):
        key = f"$A{i}"
        ws_sum.cell(row=i, column=1, value=k)
        ws_sum.cell(row=i, column=2, value="=" + xlookup(key, S_CAT, "A", "B", n_cat))
        ws_sum.cell(row=i, column=3, value="=" + xlookup(key, S_CAT, "A", "C", n_cat))
        v = ws_sum.cell(row=i, column=4, value=float(totals.loc[k, "value"]))
        t = ws_sum.cell(row=i, column=5, value="=" + xlookup(key, S_CAT, "A", "F", n_cat))
        ws_sum.cell(row=i, column=6, value="=" + xlookup(key, S_CAT, "A", "E", n_cat))
        ws_sum.cell(
            row=i,
            column=7,
            value=_status_formula(f"D{i}", f"E{i}", f"F{i}", band.format(k=key)),
        )
        ws_sum.cell(row=i, column=8, value="=" + xlookup(key, S_CAT, "A", "H", n_cat))
        pct = cat.loc[cat["ID"] == k, "Unidad"].iloc[0] == "%"
        v.number_format = t.number_format = "0.0%" if pct else "0.0"
    last = 4 + n_cat
    _status_formatting(ws_sum, f"G5:G{last}")
    ws_sum.freeze_panes = "A5"
    ws_sum.cell(
        row=last + 2,
        column=1,
        value="Verde: cumple la meta. Amarillo: a menos del 10 % relativo de la meta. Rojo: el "
        "resto. K03 y K12 son informativos.",
    ).font = NOTE_FONT

    # Selector: month and flow, SUMIFS over Datos.
    _title(
        ws_sel,
        "Selector por mes y flujo",
        "Elija mes y flujo en las celdas amarillas. Los valores se calculan con SUMIFS sobre la "
        "hoja Datos; meta y dirección con XLOOKUP.",
    )
    ws_sel["A3"], ws_sel["B3"] = "Mes", ALL
    ws_sel["A4"], ws_sel["B4"] = "Flujo", ALL
    dropdown(ws_sel, "B3", "A", len(months) + 1)
    dropdown(ws_sel, "B4", "B", len(flows) + 1)
    _header(
        ws_sel,
        6,
        ["ID", "KPI", "Numerador", "Denominador", "Valor", "Meta", "Dirección", "Estado"],
        [10, 44, 12, 13, 10, 9, 16, 13],
    )
    month_crit = f'IF($B$3="{ALL}","*",$B$3)'
    flow_crit = f'IF($B$4="{ALL}","*",$B$4)'

    def sumifs(col: str, kpi: str, month: str, flow: str) -> str:
        return (
            f"SUMIFS({_ref(S_DATA, col, n_data)},{_ref(S_DATA, 'A', n_data)},{kpi},"
            f"{_ref(S_DATA, 'B', n_data)},{month},{_ref(S_DATA, 'C', n_data)},{flow})"
        )

    for i, k in enumerate(ratio_kpis, start=7):
        key = f"$A{i}"
        ws_sel.cell(row=i, column=1, value=k)
        ws_sel.cell(row=i, column=2, value="=" + xlookup(key, S_CAT, "A", "B", n_cat))
        ws_sel.cell(row=i, column=3, value="=" + sumifs("D", key, month_crit, flow_crit))
        ws_sel.cell(row=i, column=4, value="=" + sumifs("E", key, month_crit, flow_crit))
        ws_sel.cell(row=i, column=5, value=f'=IF(D{i}=0,"",C{i}/D{i})').number_format = "0.0%"
        t = ws_sel.cell(row=i, column=6, value="=" + xlookup(key, S_CAT, "A", "F", n_cat))
        t.number_format = "0.0%"
        ws_sel.cell(row=i, column=7, value="=" + xlookup(key, S_CAT, "A", "E", n_cat))
        ws_sel.cell(
            row=i,
            column=8,
            value=_status_formula(f"E{i}", f"F{i}", f"G{i}", band.format(k=key)),
        )
        for col in (3, 4):
            ws_sel.cell(row=i, column=col).number_format = "#,##0"
    sel_last = 6 + len(ratio_kpis)
    _status_formatting(ws_sel, f"H7:H{sel_last}")

    trend_top = sel_last + 3
    ws_sel.cell(row=trend_top, column=1, value="Evolución mensual").font = Font(bold=True, size=12)
    ws_sel.cell(row=trend_top + 1, column=1, value="KPI")
    ws_sel.cell(row=trend_top + 1, column=2, value="K02")
    dropdown(ws_sel, f"B{trend_top + 1}", "C", len(ratio_kpis))
    ws_sel.cell(
        row=trend_top + 1, column=3, value="Usa el flujo elegido arriba; el mes no aplica."
    ).font = NOTE_FONT
    head = trend_top + 3
    for j, label in enumerate(["Mes", "Numerador", "Denominador", "Valor", "Meta"], start=1):
        c = ws_sel.cell(row=head, column=j, value=label)
        c.fill, c.font = HEADER_FILL, HEADER_FONT
    kpi_cell = f"$B${trend_top + 1}"
    for i, mth in enumerate(months, start=head + 1):
        ws_sel.cell(row=i, column=1, value=mth)
        ws_sel.cell(row=i, column=2, value="=" + sumifs("D", kpi_cell, f"$A{i}", flow_crit))
        ws_sel.cell(row=i, column=3, value="=" + sumifs("E", kpi_cell, f"$A{i}", flow_crit))
        ws_sel.cell(row=i, column=4, value=f"=IF(C{i}=0,NA(),B{i}/C{i})").number_format = "0.0%"
        ws_sel.cell(
            row=i, column=5, value="=" + xlookup(kpi_cell, S_CAT, "A", "F", n_cat)
        ).number_format = "0.0%"
    trend_last = head + len(months)
    chart = LineChart()
    chart.title = "Valor mensual frente a la meta"
    chart.height, chart.width = 7.5, 18
    chart.y_axis.number_format = "0%"
    chart.y_axis.majorGridlines = None
    data_ref = Reference(ws_sel, min_col=4, max_col=5, min_row=head, max_row=trend_last)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(Reference(ws_sel, min_col=1, min_row=head + 1, max_row=trend_last))
    chart.series[0].graphicalProperties.line.solidFill = "257DE0"
    chart.series[0].graphicalProperties.line.width = 25000
    chart.series[1].graphicalProperties.line.solidFill = "666666"
    chart.series[1].graphicalProperties.line.dashStyle = "dash"
    for series in chart.series:
        series.smooth = False
    ws_sel.add_chart(chart, f"G{trend_top}")
    ws_sel.freeze_panes = "A7"

    # Oportunidades: impact recomputes from the hourly cost in Supuestos.
    _title(
        ws_opp,
        "Oportunidades priorizadas",
        "Volúmenes de 2018. Mano de obra = horas × costo_hora (hoja Supuestos); impacto = mano "
        "de obra + interés de demora evitado. Detalle en docs/oportunidades.md.",
    )
    cols = [
        ("Prioridad", "priority", 10),
        ("ID", "id", 5),
        ("Oportunidad", "name", 34),
        ("Tipo", "kind", 16),
        ("KPIs", "kpis", 12),
        ("Evidencia", "evidence", 60),
        ("Volumen anual", "volume", 12),
        ("Unidad del volumen", "volume_unit", 30),
        ("Horas ahorradas", "hours", 11),
        ("Días ahorrados", "days", 12),
        ("Unidad de los días", "days_unit", 24),
        ("Interés evitado (EUR)", "interest_eur", 15),
        ("Mano de obra (EUR)", None, 15),
        ("Impacto anual (EUR)", None, 15),
        ("Esfuerzo (1-5)", "effort", 10),
        ("Justificación del esfuerzo", "effort_rationale", 50),
        ("Exposición máxima (EUR)", "exposure_eur", 15),
    ]
    _header(ws_opp, 4, [c[0] for c in cols], [c[2] for c in cols])
    for i, r in enumerate(opps.sort_values("priority").itertuples(index=False), start=5):
        rec = r._asdict()
        for j, (_, field, _w) in enumerate(cols, start=1):
            cell = ws_opp.cell(row=i, column=j)
            if field is None:
                continue
            v = rec[field]
            cell.value = None if pd.isna(v) else v
            if isinstance(cell.value, str) and len(cell.value) > 30:
                cell.alignment = WRAP
        ws_opp.cell(row=i, column=13, value=f"=I{i}*costo_hora")
        ws_opp.cell(row=i, column=14, value=f"=M{i}+L{i}")
        for col in (7, 9, 10, 12, 13, 14, 17):
            ws_opp.cell(row=i, column=col).number_format = "#,##0"
    opp_last = 4 + len(opps)
    total_row = opp_last + 1
    ws_opp.cell(row=total_row, column=3, value="Total").font = Font(bold=True)
    for col in ("I", "L", "M", "N"):
        c = ws_opp[f"{col}{total_row}"]
        c.value = f"=SUM({col}5:{col}{opp_last})"
        c.number_format, c.font = "#,##0", Font(bold=True)
    _fit_rows(ws_opp, 5, opp_last)
    ws_opp.freeze_panes = "D5"

    # Plan de acción: milestones with status, progress and a 12-month Gantt.
    _title(
        ws_plan,
        "Plan de acción (12 meses)",
        "Estado y avance son celdas de entrada. Los meses son relativos al inicio del plan.",
    )
    head_cols = [
        "Iniciativa",
        "Nombre",
        "Oportunidades",
        "Responsable",
        "KPI objetivo",
        "Hito",
        "Mes inicio",
        "Mes fin",
        "Estado",
        "Avance",
    ]
    months_plan = [f"M{m}" for m in range(1, 13)]
    _header(ws_plan, 4, head_cols + months_plan, [9, 30, 12, 26, 30, 52, 8, 8, 13, 8] + [4] * 12)
    status_dv = DataValidation(
        type="list", formula1='"No iniciado,En curso,Completado,Bloqueado"', allow_blank=True
    )
    ws_plan.add_data_validation(status_dv)
    row = 5
    items = []
    for ini in plan["initiatives"]:
        kpi_text = "; ".join(f"{k['kpi']}: {k['from']} → {k['to']}" for k in ini["kpis"])
        for m in ini["milestones"]:
            items.append(
                (ini["id"], ini["name"], ", ".join(ini["opportunities"]), ini["owner"], kpi_text, m)
            )
    for p in plan.get("parallel", []):
        items.append(("Paralelo", p["name"], "O4", p["owner"], "", p))
    for ini_id, name, opp_ids, owner, kpi_text, m in items:
        values = [
            ini_id,
            name,
            opp_ids,
            owner,
            kpi_text,
            m["name"],
            m["start_month"],
            m["end_month"],
            "No iniciado",
            0,
        ]
        for j, v in enumerate(values, start=1):
            c = ws_plan.cell(row=row, column=j, value=v)
            c.alignment = WRAP
            c.border = Border(bottom=THIN)
        ws_plan.cell(row=row, column=10).number_format = "0%"
        for col in (9, 10):
            ws_plan.cell(row=row, column=col).fill = INPUT_FILL
        status_dv.add(f"I{row}")
        row += 1
    plan_last = row - 1
    for j in range(12):
        col = get_column_letter(11 + j)
        ws_plan[f"{col}4"].alignment = Alignment(horizontal="center")
    gantt = f"K5:{get_column_letter(22)}{plan_last}"
    month_of_col = "COLUMN(K5)-COLUMN($K5)+1"
    ws_plan.conditional_formatting.add(
        gantt,
        FormulaRule(
            formula=[f"AND({month_of_col}>=$G5,{month_of_col}<=$H5)"],
            fill=PatternFill("solid", fgColor="257DE0", bgColor="257DE0"),
        ),
    )
    _status_formatting_plan(ws_plan, f"I5:I{plan_last}")
    _fit_rows(ws_plan, 5, plan_last)
    ws_plan.freeze_panes = "G5"

    # Léeme
    _title(ws_readme, "Seguimiento del proceso purchase-to-pay del CSC")
    lines = [
        "Fuente: BPI Challenge 2019 (van Dongen, 2019, 4TU.ResearchData, CC BY 4.0), "
        "https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1",
        "",
        "Hojas:",
        "• Resumen: los 12 KPIs del periodo completo, con meta y semáforo.",
        "• Selector: KPIs por mes y flujo (celdas amarillas) y su evolución mensual.",
        "• Oportunidades: las 5 oportunidades priorizadas; el impacto se recalcula con costo_hora.",
        "• Plan de acción: hitos de las 3 iniciativas, con estado, avance y cronograma.",
        "• Supuestos: todos los supuestos y metas, con su fuente o marcados como ilustrativos.",
        "• Catálogo y Datos: fuentes de las fórmulas. No editar.",
        "",
        "Semáforo: verde si cumple la meta; amarillo si está a menos del 10 % relativo; rojo en "
        "otro caso. Siempre se escribe el estado, no solo el color.",
        "Las fórmulas usan XLOOKUP (Excel 2021 / Microsoft 365). En versiones anteriores, las "
        "columnas de nombre, meta y estado muestran #¿NOMBRE?.",
        "Se genera con `make excel` desde reports/tables y config/. No editar a mano: regenerar.",
    ]
    for i, text in enumerate(lines, start=3):
        ws_readme.cell(row=i, column=1, value=text)
    ws_readme.column_dimensions["A"].width = 110

    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = ws.title in (S_DATA, S_LISTS)
    output.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output)
    return output


def _status_formatting_plan(ws: Worksheet, cell_range: str) -> None:
    for status, (fill, font) in {
        "Completado": STATUS_STYLE["verde"],
        "En curso": STATUS_STYLE["amarillo"],
        "Bloqueado": STATUS_STYLE["rojo"],
    }.items():
        ws.conditional_formatting.add(
            cell_range,
            CellIsRule(
                operator="equal",
                formula=[f'"{status}"'],
                fill=PatternFill("solid", fgColor=fill, bgColor=fill),
                font=Font(color=font),
            ),
        )


def main() -> None:
    path = build()
    print("workbook:", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
