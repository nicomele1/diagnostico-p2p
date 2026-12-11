"""Tracking workbook: structure, formulas, and (when LibreOffice is installed) computed values."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pandas as pd
import pytest
from openpyxl import load_workbook

from p2p import excel

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return excel.build(output=tmp_path_factory.mktemp("xlsx") / "seguimiento.xlsx")


def test_sheets_and_formulas(built: Path) -> None:
    wb = load_workbook(built)
    assert wb.sheetnames == [
        "Léeme", "Resumen", "Selector", "Oportunidades", "Plan de acción", "Supuestos",
        "Catálogo", "Datos", "Listas",
    ]  # fmt: skip
    sel = wb["Selector"]
    assert sel["C7"].value.startswith("=SUMIFS(")
    assert "_xlfn.XLOOKUP(" in sel["B7"].value
    assert "_xlfn.XLOOKUP(" in wb["Resumen"]["E5"].value
    assert wb["Oportunidades"]["M5"].value == "=I5*costo_hora"
    assert "costo_hora" in wb.defined_names
    # Every status range has the three traffic-light rules.
    rules = [r.formula[0] for cf in wb["Resumen"].conditional_formatting for r in cf.rules]
    assert {'"verde"', '"amarillo"', '"rojo"'} <= set(rules)


def test_data_sheet_adds_up_to_the_totals(built: Path) -> None:
    data = pd.read_excel(built, sheet_name="Datos")
    totals = excel.totals_frame()
    sums = data.groupby("KPI")[["Numerador", "Denominador"]].sum()
    for kpi, row in sums.iterrows():
        assert row["Denominador"] == totals.loc[kpi, "denominator"], kpi
        assert row["Numerador"] == pytest.approx(totals.loc[kpi, "numerator"]), kpi


def test_assumptions_are_classified(built: Path) -> None:
    a = pd.read_excel(built, sheet_name="Supuestos", header=3)
    assert set(a["Tipo"]) <= {"con fuente", "propuesto", "ilustrativo", "decisión de medición"}
    assert (a.loc[a["Clave"] == "costs.analyst_hour_eur", "Tipo"] == "con fuente").all()


# --- Recalculation in LibreOffice ------------------------------------------------------------

XLOOKUP = re.compile(r"_xlfn\.XLOOKUP\(([^()]*)\)")


def to_index_match(formula: str) -> str:
    """LibreOffice before 24.8 has no XLOOKUP; the exact-match equivalent is INDEX/MATCH."""

    def repl(m: re.Match) -> str:
        key, find, ret, default = m.group(1).split(",")
        return f"IFERROR(INDEX({ret},MATCH({key},{find},0)),{default})"

    return XLOOKUP.sub(repl, formula)


@pytest.mark.skipif(shutil.which("soffice") is None, reason="LibreOffice not installed")
def test_values_after_recalculation(built: Path, tmp_path: Path) -> None:
    month, flow = "2018-05", "3-way, factura antes de la recepción"
    wb = load_workbook(built)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and "_xlfn.XLOOKUP" in c.value:
                    c.value = to_index_match(c.value)
    wb["Selector"]["B3"], wb["Selector"]["B4"] = month, flow
    src = tmp_path / "in.xlsx"
    wb.save(src)
    out_dir = tmp_path / "out"
    subprocess.run(
        ["soffice", "--headless", "--calc", "--convert-to", "xlsx", "--outdir", str(out_dir),
         str(src)],
        check=True, capture_output=True, timeout=180,
    )  # fmt: skip
    calc = load_workbook(out_dir / "in.xlsx", data_only=True)

    totals = excel.totals_frame()
    res = calc["Resumen"]
    for r in range(5, 17):
        kpi = res.cell(row=r, column=1).value
        expected = totals.loc[kpi, "status"]
        got = res.cell(row=r, column=7).value
        assert got == (expected if isinstance(expected, str) else "informativo"), kpi
        assert res.cell(row=r, column=2).value == totals.loc[kpi, "kpi_name"]

    monthly = pd.read_csv(ROOT / "reports" / "tables" / "kpi_mensual.csv")
    mf = monthly[
        (monthly["cut"] == "month_flow")
        & (monthly["month"] == f"{month}-01")
        & (monthly["flow"] == "3-way match, invoice before GR")
    ].set_index("kpi_id")
    sel = calc["Selector"]
    for r in range(7, 16):
        kpi = sel.cell(row=r, column=1).value
        assert sel.cell(row=r, column=4).value == mf.loc[kpi, "denominator"], kpi
        # The CSV keeps six decimals; the workbook divides the exact counts.
        assert sel.cell(row=r, column=5).value == pytest.approx(mf.loc[kpi, "value"], abs=1e-6), kpi
        assert sel.cell(row=r, column=8).value == mf.loc[kpi, "status"], kpi

    opps = pd.read_csv(ROOT / "reports" / "tables" / "oportunidades.csv").set_index("id")
    ws = calc["Oportunidades"]
    for r in range(5, 5 + len(opps)):
        oid = ws.cell(row=r, column=2).value
        assert ws.cell(row=r, column=14).value == pytest.approx(
            opps.loc[oid, "impact_eur"], rel=1e-6
        )
