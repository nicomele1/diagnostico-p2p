"""Improvement opportunities: evidence from the log, savings from ``config/assumptions.yaml``.

Volumes are measured on ``BASE_YEAR`` (the only full year in the log), so every figure reads as
"per year". Savings = measured volume x capture rate (assumption) x unit effect. The unit effect is
measured in the log when possible (difference of medians) and an assumption otherwise. Effort and
type are the analyst's judgement; their rationale is stored next to each opportunity.

Impact in EUR = analyst hours saved x hourly cost + statutory late-payment interest avoided. The
fixed EUR 40 compensation per late invoice is reported as a maximum exposure only.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from p2p import config, kpis
from p2p.charts import BLUE, GRID, INK, MUTED, num, save, setup, titles
from p2p.config import ROOT, write_csv
from p2p.validate import connect

BASE_YEAR = 2018
# Impact threshold of the matrix quadrants (EUR per year); a presentation choice, not a target.
IMPACT_THRESHOLD_EUR = 150_000
TABLES_DIR = ROOT / "reports" / "tables"


@dataclass(frozen=True)
class Opportunity:
    id: str
    name: str
    kind: str
    kpis: str
    effort: int  # 1 (days, configuration) .. 5 (multi-quarter project with a vendor)
    effort_rationale: str


CATALOG = (
    Opportunity(
        "O1",
        "Liberación automática del bloqueo de pago",
        "Automatización",
        "K07, K02, K05",
        2,
        "Reglas de liberación en el ERP (recepción contabilizada y diferencia dentro de "
        "tolerancia); el proceso batch ya existe y libera parte de los bloqueos.",
    ),
    Opportunity(
        "O2",
        "Calendario de pagos y plazos alineados con el ADS",
        "Política",
        "K02, K03",
        3,
        "Pasar de una corrida semanal a pagar al vencimiento y revisar plazos de más de 60 días "
        "con Tesorería y Compras; requiere acuerdos, no tecnología.",
    ),
    Opportunity(
        "O3",
        "Orden de compra correcta a la primera",
        "Proceso y datos maestros",
        "K06, K09, K01",
        3,
        "Precios de contrato y catálogo en el ERP, validación de cantidades al crear la orden y "
        "tolerancias de conciliación; trabajo conjunto con Compras.",
    ),
    Opportunity(
        "O4",
        "Registro de facturas sin intervención",
        "Automatización",
        "K04, K01",
        5,
        "Factura electrónica o captura con OCR y contabilización automática de las que concilian; "
        "proyecto con proveedor de software y adopción por parte de los proveedores.",
    ),
    Opportunity(
        "O5",
        "Sin orden no hay pago",
        "Política y control",
        "K10",
        2,
        "Política comunicada a proveedores y bloqueo de facturas sin orden previa; el sistema ya "
        "impide registrar antes de la orden (R2 = 0).",
    ),
)


def _a(name: str) -> float:
    return float(config.value(name))


def evidence(con: duckdb.DuckDBPyConnection, year: int = BASE_YEAR) -> dict[str, float]:
    """Every measured number the opportunities use, for one year."""
    rate = _a("costs.late_interest_rate_annual")
    sla = _a("sla.invoice_payment_days")
    ev = con.execute(
        f"""
        SELECT
            SUM(CASE WHEN activity IN {_set("unblock")} AND is_human = 1 THEN 1 ELSE 0 END),
            SUM(CASE WHEN activity IN {_set("price_quantity_change")} AND is_human = 1
                     THEN 1 ELSE 0 END),
            SUM(CASE WHEN activity IN {_set("invoice_registration")} AND is_human = 1
                     THEN 1 ELSE 0 END),
            SUM(CASE WHEN activity = 'Change Approval for Purchase Order' AND is_human = 1
                     THEN 1 ELSE 0 END)
        FROM events_clean WHERE is_anomaly = 0 AND YEAR(ts) = ?
        """,
        [year],
    ).fetchone()
    out = dict(
        zip(
            ("manual_unblock_events", "change_events", "manual_registrations", "approval_events"),
            map(float, ev),
            strict=True,
        )
    )
    late = con.execute(
        f"""
        WITH iv AS (
            SELECT f.late_cause, f.days_to_pay, e.net_worth_eur AS amount
            FROM invoice_facts AS f
            JOIN events_clean AS e
              ON e.case_id = f.case_id AND e.event_index = f.invoice_event_index
            WHERE YEAR(f.registered_ts) = ? AND f.late_cause IS NOT NULL
        )
        SELECT late_cause, COUNT(*) AS invoices,
               SUM(GREATEST(days_to_pay - {sla}, 0)) AS days_over,
               SUM(COALESCE(amount, 0) * GREATEST(days_to_pay - {sla}, 0) * {rate} / 365)
                   AS interest_eur
        FROM iv GROUP BY late_cause
        """,
        [year],
    ).df()
    late = late.set_index("late_cause")
    for key, cause in (
        ("passive", "Espera sin actividad (plazo o corrida de pago)"),
        ("unblock", "Desbloqueo manual del pago"),
        ("change", "Cambio de precio o cantidad"),
    ):
        row = late.loc[cause] if cause in late.index else pd.Series(0.0, index=late.columns)
        out[f"late_{key}_invoices"] = float(row["invoices"])
        out[f"late_{key}_days_over"] = float(row["days_over"] or 0)
        out[f"late_{key}_interest_eur"] = float(row["interest_eur"] or 0)
    out["late_invoices"] = float(late["invoices"].sum())

    pay = con.execute(
        """
        SELECT
            MEDIAN(CASE WHEN w_manual_unblock = 1 THEN days_to_pay END),
            MEDIAN(CASE WHEN w_manual_unblock = 0 AND w_batch_unblock = 1 THEN days_to_pay END),
            SUM(w_manual_unblock)
        FROM invoice_facts WHERE is_paid = 1 AND YEAR(registered_ts) = ?
        """,
        [year],
    ).fetchone()
    out["pay_days_manual_unblock"], out["pay_days_auto_unblock"] = float(pay[0]), float(pay[1])
    out["paid_invoices_manual_unblock"] = float(pay[2])

    cyc = con.execute(
        """
        SELECT
            MEDIAN(CASE WHEN price_qty_change = 1 THEN cycle_days END),
            MEDIAN(CASE WHEN price_qty_change = 0 THEN cycle_days END),
            SUM(price_qty_change),
            MEDIAN(CASE WHEN first_vendor_invoice_ts <= first_invoice_ts
                        THEN (EPOCH(first_invoice_ts) - EPOCH(first_vendor_invoice_ts)) / 86400 END)
        FROM case_facts
        WHERE first_payment_ts IS NOT NULL AND YEAR(created_ts) = ? AND STARTS_WITH(flow, '3-way')
        """,
        [year],
    ).fetchone()
    out["cycle_days_with_change"], out["cycle_days_without_change"] = float(cyc[0]), float(cyc[1])
    out["paid_items_with_change"] = float(cyc[2])
    out["registration_lag_days"] = float(cyc[3])

    out["payments_thursday_share"] = con.execute(
        f"""
        SELECT AVG(CASE WHEN DAYOFWEEK(ts) = 4 THEN 1.0 ELSE 0.0 END) FROM events_clean
        WHERE activity IN {_set("payment")} AND is_anomaly = 0 AND YEAR(ts) = ?
        """,
        [year],
    ).fetchone()[0]

    items = con.execute(
        """
        SELECT COUNT(*), SUM(manual_unblock), SUM(price_qty_change), SUM(r1_invoice_before_po)
        FROM case_facts WHERE YEAR(created_ts) = ?
        """,
        [year],
    ).fetchone()
    out.update(
        dict(
            zip(
                ("items", "items_manual_unblock", "items_change", "items_r1"),
                map(float, items),
                strict=True,
            )
        )
    )
    return out


def _set(name: str) -> str:
    return "(" + ", ".join(f"'{a}'" for a in config.activity_set(name)) + ")"


def estimate(ev: dict[str, float]) -> pd.DataFrame:
    """One row per opportunity: evidence, volume, hours, days and EUR saved per year."""
    hour = _a("costs.analyst_hour_eur")
    fixed = _a("costs.late_fixed_compensation_eur")

    c1 = _a("opportunities.capture_auto_unblock")
    d1 = max(ev["pay_days_manual_unblock"] - ev["pay_days_auto_unblock"], 0)
    c2 = _a("opportunities.capture_payment_calendar")
    c3 = _a("opportunities.capture_po_quality")
    d3 = max(ev["cycle_days_with_change"] - ev["cycle_days_without_change"], 0)
    c4 = _a("opportunities.capture_touchless_registration")
    d4 = max(ev["registration_lag_days"] - _a("opportunities.target_registration_lag_days"), 0)
    c5 = _a("opportunities.capture_no_po_no_pay")

    passive_share = ev["late_passive_invoices"] / ev["late_invoices"]
    manual_days = num(ev["pay_days_manual_unblock"], 0)
    auto_days = num(ev["pay_days_auto_unblock"], 0)
    rows = {
        "O1": {
            "evidence": (
                f"{num(ev['items_manual_unblock'])} ítems con desbloqueo manual (K07). "
                f"Las facturas con desbloqueo manual tardan {manual_days} días en pagarse "
                f"(mediana) frente a {auto_days} con liberación automática. "
                f"{num(ev['late_unblock_invoices'])} facturas fuera del ADS por esta causa."
            ),
            "volume": ev["manual_unblock_events"],
            "volume_unit": "desbloqueos manuales",
            "hours": ev["manual_unblock_events"] * _a("costs.minutes_manual_unblock") / 60 * c1,
            "days": d1 * ev["paid_invoices_manual_unblock"] * c1,
            "days_unit": "días-factura de pago",
            "interest_eur": ev["late_unblock_interest_eur"] * c1,
            "exposure_eur": ev["late_unblock_invoices"] * fixed,
        },
        "O2": {
            "evidence": (
                f"{num(ev['late_passive_invoices'])} facturas fuera del ADS sin ninguna actividad "
                f"entre registro y pago ({num(passive_share * 100, 0)} "
                f"% de los incumplimientos). El {num(ev['payments_thursday_share'] * 100, 0)} % de "
                "los pagos sale un jueves: hay una corrida de pagos semanal."
            ),
            "volume": ev["late_passive_invoices"],
            "volume_unit": "facturas tardías sin actividad",
            "hours": 0.0,
            "days": ev["late_passive_days_over"] * c2,
            "days_unit": "días-factura de atraso",
            "interest_eur": ev["late_passive_interest_eur"] * c2,
            "exposure_eur": ev["late_passive_invoices"] * fixed,
        },
        "O3": {
            "evidence": (
                f"{num(ev['items_change'])} ítems con cambio de precio o cantidad "
                f"({num(ev['items_change'] / ev['items'] * 100, 1)} %, K06). Su ciclo es de "
                f"{num(ev['cycle_days_with_change'], 0)} días (mediana) frente a "
                f"{num(ev['cycle_days_without_change'], 0)} sin cambios."
            ),
            "volume": ev["change_events"],
            "volume_unit": "cambios de precio o cantidad",
            "hours": ev["change_events"] * _a("costs.minutes_price_quantity_change") / 60 * c3,
            "days": d3 * ev["paid_items_with_change"] * c3,
            "days_unit": "días-ítem de ciclo",
            "interest_eur": ev["late_change_interest_eur"] * c3,
            "exposure_eur": ev["late_change_invoices"] * fixed,
        },
        "O4": {
            "evidence": (
                f"{num(ev['manual_registrations'])} facturas registradas a mano; touchless de 3 % "
                f"(K04). Entre la fecha de la factura del proveedor y su registro pasan "
                f"{num(ev['registration_lag_days'], 1)} días (mediana)."
            ),
            "volume": ev["manual_registrations"],
            "volume_unit": "registros manuales",
            "hours": ev["manual_registrations"]
            * _a("costs.minutes_manual_invoice_registration")
            / 60
            * c4,
            "days": d4 * ev["manual_registrations"] * c4,
            "days_unit": "días-factura de registro",
            "interest_eur": 0.0,
            "exposure_eur": 0.0,
        },
        "O5": {
            "evidence": (
                f"{num(ev['items_r1'])} ítems con la factura del proveedor fechada antes de la "
                "orden (regla R1 de K10). En 2-way son el 88 % de los ítems con factura (58 % del "
                "total) y solo el 7 % sigue el flujo esperado."
            ),
            "volume": ev["items_r1"],
            "volume_unit": "órdenes a posteriori",
            "hours": ev["approval_events"] * _a("costs.minutes_approval_change") / 60 * c5,
            "days": 0.0,
            "days_unit": "",
            "interest_eur": 0.0,
            "exposure_eur": 0.0,
        },
    }
    out = []
    for opp in CATALOG:
        r = rows[opp.id]
        labor = r["hours"] * hour
        out.append(
            {
                "id": opp.id,
                "name": opp.name,
                "kind": opp.kind,
                "kpis": opp.kpis,
                **r,
                "labor_eur": labor,
                "impact_eur": labor + r["interest_eur"],
                "fte": r["hours"] / 1600,
                "effort": opp.effort,
                "effort_rationale": opp.effort_rationale,
            }
        )
    df = pd.DataFrame(out)
    df["priority_score"] = df["impact_eur"] / df["effort"]
    df["priority"] = df["priority_score"].rank(ascending=False, method="first").astype(int)
    return df.sort_values("priority", ignore_index=True)


def matrix_figure(opps: pd.DataFrame) -> Path:
    setup()
    fig, ax = plt.subplots(figsize=(10, 6))
    x = opps["effort"].to_numpy(dtype=float)
    y = opps["impact_eur"].to_numpy() / 1000
    ymax = y.max() * 1.25
    mid_y = IMPACT_THRESHOLD_EUR / 1000
    ax.axvline(3.5, color=GRID, lw=1, zorder=0)
    ax.axhline(mid_y, color=GRID, lw=1, zorder=0)
    for tx, ty, label in (
        (0.6, ymax * 0.97, "Ganancias rápidas"),
        (5.4, ymax * 0.97, "Proyectos estratégicos"),
        (0.6, ymax * 0.03, "Mejoras menores"),
        (5.4, ymax * 0.03, "Revisar si conviene"),
    ):
        ax.text(
            tx,
            ty,
            label,
            color=MUTED,
            fontsize=9,
            style="italic",
            ha="left" if tx < 3.5 else "right",
            va="top" if ty > mid_y else "bottom",
        )
    days = opps["days"].to_numpy()
    sizes = 120 + 1400 * np.sqrt(days / days.max()) if days.max() > 0 else 200
    ax.scatter(x, y, s=sizes, color=BLUE, alpha=0.85, edgecolor="white", linewidth=2, zorder=3)
    offsets = {"O1": (0, 34), "O2": (18, 16), "O3": (18, -16), "O4": (-16, 14), "O5": (12, 6)}
    for r, xi, yi in zip(opps.itertuples(), x, y, strict=True):
        dx, dy = offsets.get(r.id, (12, 6))
        ax.annotate(
            f"{r.id} · {r.name}\n{num(yi, 0)} mil EUR/año",
            (xi, yi),
            xytext=(dx, dy),
            textcoords="offset points",
            fontsize=8.5,
            color=INK,
            ha="right" if dx < 0 else "left",
            va="center",
        )
    ax.set_xlim(0.5, 5.5)
    ax.set_ylim(0, ymax)
    ax.set_xticks([1, 2, 3, 4, 5], ["1\nmuy bajo", "2", "3\nmedio", "4", "5\nmuy alto"])
    ax.set_xlabel("Esfuerzo (criterio del analista)")
    ax.set_ylabel("Impacto anual estimado, miles de EUR")
    ax.yaxis.set_major_formatter(lambda v, _: num(v, 0))
    titles(
        ax,
        "La liberación automática del bloqueo es la ganancia rápida; el registro sin "
        "intervención, la mayor apuesta",
        "Impacto = horas de analista ahorradas × costo por hora + interés de demora evitado (base "
        "2018, supuestos en config/assumptions.yaml).\nTamaño del círculo: días de ciclo o de pago "
        f"ahorrados. Cuadrantes: esfuerzo ≤ 3 e impacto ≥ {num(IMPACT_THRESHOLD_EUR / 1000)} mil "
        "EUR/año.",
    )
    return save(fig, "07_matriz_impacto_esfuerzo.png")


def main() -> None:
    con = connect()
    kpis.build(con)
    ev = evidence(con)
    opps = estimate(ev)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(opps, TABLES_DIR / "oportunidades.csv")
    evidence_table = pd.Series(ev, name="value").rename_axis("metric").reset_index()
    write_csv(evidence_table, TABLES_DIR / "oportunidades_evidencia.csv")
    print("figure:", matrix_figure(opps).relative_to(ROOT))
    pd.set_option("display.width", 220)
    cols = [
        "priority",
        "id",
        "name",
        "volume",
        "hours",
        "fte",
        "days",
        "interest_eur",
        "impact_eur",
        "effort",
        "exposure_eur",
    ]
    print(opps[cols].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
