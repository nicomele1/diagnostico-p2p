"""Process mining of the P2P log: variants, DFG, bottlenecks, conformance and rework.

What runs where (see docs/decisions.md):

- Variants, the directly-follows graph (DFG), bottlenecks and rework are exact counts over the full
  log, computed in DuckDB on top of the KPI model (``kpis.build``).
- pm4py runs only on stratified samples: token-based replay of each flow against its expected
  model, on up to ``SAMPLE_SIZE`` mature items per flow, and a DFG of a sample of the main flow to
  cross-check the DuckDB DFG.

Mining events exclude anomalous timestamps, the vendor's document dates (``Vendor creates
invoice`` / ``Vendor creates debit memo``: the supplier's date, not a step of the process) and the
SRM front-end events (a separate purchasing catalogue, outside the CSC's scope).
"""

from __future__ import annotations

import contextlib
import io
import math
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd

from p2p import config, kpis
from p2p.config import ROOT
from p2p.validate import VENDOR_ACTIVITIES, connect

TABLES_DIR = ROOT / "reports" / "tables"
MAIN_FLOW = "3-way match, invoice before GR"
SAMPLE_SIZE = 2500
DFG_SAMPLE_SIZE = 20000

FLOW_LABELS = {
    "3-way match, invoice before GR": "3-way, factura antes de la recepción",
    "3-way match, invoice after GR": "3-way, factura después de la recepción",
    "2-way match": "2-way",
    "Consignment": "Consignación",
}

ACTIVITY_LABELS = {
    "Create Purchase Requisition Item": "Crear solicitud",
    "Create Purchase Order Item": "Crear ítem de OC",
    "Receive Order Confirmation": "Confirmación del pedido",
    "Record Goods Receipt": "Recepción de mercancía",
    "Record Service Entry Sheet": "Hoja de entrada de servicio",
    "Record Invoice Receipt": "Registrar factura",
    "Remove Payment Block": "Quitar bloqueo de pago",
    "Set Payment Block": "Bloquear pago",
    "Clear Invoice": "Pagar factura",
    "Change Quantity": "Cambiar cantidad",
    "Change Price": "Cambiar precio",
    "Change Approval for Purchase Order": "Cambiar aprobación de OC",
    "Delete Purchase Order Item": "Borrar ítem de OC",
    "Cancel Invoice Receipt": "Cancelar factura",
    "Cancel Goods Receipt": "Cancelar recepción",
    "Change Delivery Indicator": "Cambiar indicador de entrega",
    "Release Purchase Order": "Liberar OC",
    "Release Purchase Requisition": "Liberar solicitud",
    "Reactivate Purchase Order Item": "Reactivar ítem de OC",
    "Block Purchase Order Item": "Bloquear ítem de OC",
    "Change Storage Location": "Cambiar almacén",
    "Update Order Confirmation": "Actualizar confirmación",
    "Record Subsequent Invoice": "Registrar factura posterior",
    "Cancel Subsequent Invoice": "Cancelar factura posterior",
    "Change Currency": "Cambiar moneda",
    "Change payment term": "Cambiar plazo de pago",
}

# Expected ("to-be") flow per reconciliation type, as pm4py process trees. Optional requisition and
# order confirmation before the GR; partial deliveries repeat the receipt-invoice-payment block.
# For services the entry sheet may precede the GR (accepting the sheet posts the receipt).
_PREFIX = "X( tau, 'Create Purchase Requisition Item' ), 'Create Purchase Order Item', " + (
    "X( tau, 'Receive Order Confirmation' )"
)
EXPECTED_MODELS = {
    "3-way match, invoice before GR": (
        f"->( {_PREFIX}, *( ->( +( *( 'Record Goods Receipt', tau ), "
        "*( 'Record Invoice Receipt', tau ) ), X( tau, 'Remove Payment Block' ), "
        "*( 'Clear Invoice', tau ) ), tau ) )"
    ),
    "3-way match, invoice after GR": (
        f"->( {_PREFIX}, *( ->( +( *( 'Record Goods Receipt', tau ), "
        "X( tau, *( 'Record Service Entry Sheet', tau ) ) ), *( 'Record Invoice Receipt', tau ), "
        "X( tau, 'Remove Payment Block' ), *( 'Clear Invoice', tau ) ), tau ) )"
    ),
    "2-way match": (
        "->( 'Create Purchase Order Item', *( 'Change Approval for Purchase Order', tau ), "
        "*( ->( 'Record Invoice Receipt', 'Clear Invoice' ), tau ) )"
    ),
    "Consignment": f"->( {_PREFIX}, *( 'Record Goods Receipt', tau ) )",
}


def activity_label(activity: str) -> str:
    return ACTIVITY_LABELS.get(activity, activity)


def flow_label(flow: str) -> str:
    return FLOW_LABELS.get(flow, flow)


# --- Mining event view -----------------------------------------------------------------------


def prepare(con: duckdb.DuckDBPyConnection) -> None:
    """KPI model plus ``mining_events`` (one row per event used for mining, with its rank)."""
    kpis.build(con)
    vendor = ", ".join(f"'{a}'" for a in VENDOR_ACTIVITIES)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE mining_events AS
        SELECT
            case_id, flow, activity, ts, is_human, event_index,
            ROW_NUMBER() OVER (PARTITION BY case_id ORDER BY event_index) AS step
        FROM events_clean
        WHERE is_anomaly = 0 AND activity NOT IN ({vendor}) AND NOT STARTS_WITH(activity, 'SRM:')
        """
    )


# --- Variants --------------------------------------------------------------------------------


def variants(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Every variant per flow with its cases, share, cumulative share and weight in time.

    Time weight: sum of the variant's case durations (first to last mining event, in days) over
    the flow's total. A variant can be frequent and fast, or rare and heavy.
    """
    return con.execute(
        """
        WITH cv AS (
            SELECT
                case_id, MAX(flow) AS flow,
                STRING_AGG(activity, ' > ' ORDER BY step) AS variant,
                (EPOCH(MAX(ts)) - EPOCH(MIN(ts))) / 86400.0 AS duration_days
            FROM mining_events GROUP BY case_id
        ),
        v AS (
            SELECT flow, variant, COUNT(*) AS cases, MEDIAN(duration_days) AS median_days,
                   SUM(duration_days) AS case_days,
                   LENGTH(variant) - LENGTH(REPLACE(variant, ' > ', '')) AS arrows
            FROM cv GROUP BY flow, variant
        )
        SELECT
            flow,
            ROW_NUMBER() OVER (PARTITION BY flow ORDER BY cases DESC, variant) AS rank,
            variant,
            arrows // 3 + 1 AS steps,
            cases,
            cases / SUM(cases) OVER (PARTITION BY flow) AS share_cases,
            SUM(cases) OVER (PARTITION BY flow ORDER BY cases DESC, variant
                             ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
                / SUM(cases) OVER (PARTITION BY flow) AS cumulative_share,
            median_days,
            case_days,
            case_days / SUM(case_days) OVER (PARTITION BY flow) AS share_time
        FROM v
        ORDER BY flow, rank
        """
    ).df()


def variant_summary(var: pd.DataFrame) -> pd.DataFrame:
    """Per flow: cases, variants, top-10 coverage and how many variants cover 80 % of cases."""
    rows = []
    for flow, g in var.groupby("flow"):
        rows.append(
            {
                "flow": flow,
                "cases": int(g["cases"].sum()),
                "variants": len(g),
                "top10_share_cases": g.nsmallest(10, "rank")["share_cases"].sum(),
                "variants_for_80pct": int((g["cumulative_share"] < 0.8).sum() + 1),
                "singleton_variants": int((g["cases"] == 1).sum()),
            }
        )
    return pd.DataFrame(rows).sort_values("cases", ascending=False, ignore_index=True)


# --- Directly-follows graph and bottlenecks ----------------------------------------------------


def dfg(con: duckdb.DuckDBPyConnection, flow: str = MAIN_FLOW) -> pd.DataFrame:
    """Directly-follows edges of a flow (full log) with frequency and waiting time in days.

    Includes the artificial ``▶`` (start) and ``■`` (end) nodes with zero waiting time.
    """
    return con.execute(
        """
        WITH e AS (SELECT * FROM mining_events WHERE flow = ?),
        pairs AS (
            SELECT case_id, activity AS src,
                   COALESCE(LEAD(activity) OVER w, '■') AS dst,
                   (EPOCH(LEAD(ts) OVER w) - EPOCH(ts)) / 86400.0 AS days
            FROM e WINDOW w AS (PARTITION BY case_id ORDER BY step)
            UNION ALL
            SELECT case_id, '▶', activity, NULL FROM e WHERE step = 1
        )
        SELECT src, dst, COUNT(*) AS transitions, COUNT(DISTINCT case_id) AS cases,
               MEDIAN(days) AS median_days, QUANTILE_CONT(days, 0.9) AS p90_days,
               SUM(days) AS total_days
        FROM pairs GROUP BY src, dst ORDER BY transitions DESC
        """,
        [flow],
    ).df()


def bottlenecks(edges: pd.DataFrame, top: int = 10) -> pd.DataFrame:
    """Transitions ranked by accumulated waiting time (item-days), with their share of the total."""
    real = edges[(edges["src"] != "▶") & (edges["dst"] != "■")].copy()
    real["share_total_days"] = real["total_days"] / real["total_days"].sum()
    return real.nlargest(top, "total_days").reset_index(drop=True)


# --- Rework ----------------------------------------------------------------------------------


def rework_activities(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Per flow and rework activity: items affected, events and events done by people."""
    acts = ", ".join(f"'{a}'" for a in config.activity_set("rework"))
    return con.execute(
        f"""
        WITH n AS (SELECT flow, COUNT(*) AS items FROM case_facts GROUP BY flow)
        SELECT e.flow, e.activity, COUNT(DISTINCT e.case_id) AS items,
               COUNT(DISTINCT e.case_id) / MAX(n.items) AS share_items,
               COUNT(*) AS events, SUM(e.is_human) AS human_events
        FROM events_clean AS e JOIN n ON n.flow = e.flow
        WHERE e.is_anomaly = 0 AND e.activity IN ({acts})
        GROUP BY e.flow, e.activity
        ORDER BY e.flow, items DESC
        """
    ).df()


def rework_cycle(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Median and P90 cycle (creation to first payment) of paid items with and without rework."""
    return con.execute(
        """
        SELECT flow, rework, COUNT(*) AS paid_items,
               MEDIAN(cycle_days) AS cycle_median_days,
               QUANTILE_CONT(cycle_days, 0.9) AS cycle_p90_days,
               AVG(n_human_events) AS mean_human_events
        FROM case_facts
        WHERE first_payment_ts IS NOT NULL AND cycle_days >= 0
        GROUP BY flow, rework ORDER BY flow, rework
        """
    ).df()


# --- Conformance (pm4py on stratified samples) -------------------------------------------------


def _pm4py():
    """Import pm4py quietly (it prints a banner) and without progress bars."""
    with contextlib.redirect_stdout(io.StringIO()):
        import pm4py
        from pm4py.util import constants

    constants.SHOW_PROGRESS_BAR = False
    return pm4py


def sample_cases(
    con: duckdb.DuckDBPyConnection, flow: str, size: int, mature_only: bool = True
) -> pd.DataFrame:
    """The first ``size`` items of a flow by a fixed hash of the id (a reproducible random sample).

    By default only mature items: created at least the longest cycle target before the end of the
    log, so they had time to finish. ``population`` is the number of items sampled from.
    """
    horizon = max(config.value("sla.cycle_days_by_flow").values())
    end = config.value("log.end_of_log")
    return con.execute(
        f"""
        WITH mature AS (
            SELECT case_id FROM case_facts
            WHERE flow = ?
              AND ({not mature_only} OR created_ts <= TIMESTAMP '{end}' - INTERVAL {horizon} DAY)
        ),
        chosen AS (SELECT case_id FROM mature ORDER BY HASH(case_id), case_id LIMIT {size})
        SELECT m.case_id, m.activity, m.step, (SELECT COUNT(*) FROM mature) AS population
        FROM mining_events AS m JOIN chosen USING (case_id)
        ORDER BY m.case_id, m.step
        """,
        [flow],
    ).df()


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95 % Wilson score interval of a proportion."""
    if n == 0:
        return (math.nan, math.nan)
    p = successes / n
    centre = (p + z**2 / (2 * n)) / (1 + z**2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / (1 + z**2 / n)
    return (centre - half, centre + half)


@dataclass
class ConformanceResult:
    summary: dict
    deviations: pd.DataFrame


def _to_log(events: pd.DataFrame) -> pd.DataFrame:
    """pm4py dataframe; synthetic timestamps from the step keep the recorded order exactly."""
    base = pd.Timestamp("2000-01-01", tz="UTC")
    return pd.DataFrame(
        {
            "case:concept:name": events["case_id"].astype(str),
            "concept:name": events["activity"].astype(str),
            "time:timestamp": base + pd.to_timedelta(events["step"], unit="s"),
        }
    )


def conformance(events: pd.DataFrame, flow: str) -> ConformanceResult:
    """Token-based replay against the expected model, plus activities outside the model.

    pm4py's replay skips activities that are not in the model, so they are checked separately:
    an item conforms only if the replay fits and every activity belongs to the model.
    """
    pm4py = _pm4py()
    tree = pm4py.parse_process_tree(EXPECTED_MODELS[flow])
    net, im, fm = pm4py.convert_to_petri_net(tree)
    alphabet = {t.label for t in net.transitions if t.label}
    log = pm4py.convert_to_event_log(_to_log(events))
    diagnostics = pm4py.conformance_diagnostics_token_based_replay(log, net, im, fm)
    fitness = pm4py.fitness_token_based_replay(log, net, im, fm)

    labels: list[dict] = []
    conforming = 0
    for trace, diag in zip(log, diagnostics, strict=True):
        acts = [ev["concept:name"] for ev in trace]
        outside = sorted({a for a in acts if a not in alphabet})
        problems = sorted({t.label for t in diag["transitions_with_problems"] if t.label})
        found = [f"Actividad fuera del modelo: {activity_label(a)}" for a in outside]
        found += [f"Fuera de orden: {activity_label(a)}" for a in problems]
        if not diag["trace_is_fit"] and not problems:
            found.append("Incompleto: no llega al final esperado")
        if not found:
            conforming += 1
        labels += [{"case_id": trace.attributes["concept:name"], "deviation": d} for d in found]

    n = len(log)
    low, high = wilson(conforming, n)
    dev = pd.DataFrame(labels, columns=["case_id", "deviation"])
    deviations = (
        dev.groupby("deviation")["case_id"].nunique().rename("items").reset_index()
        if len(dev)
        else pd.DataFrame(columns=["deviation", "items"])
    )
    deviations["share_sample"] = deviations["items"] / n
    deviations.insert(0, "flow", flow)
    summary = {
        "flow": flow,
        "population_mature_items": int(events["population"].iloc[0]) if n else 0,
        "sample_items": n,
        "conforming_items": conforming,
        "conforming_share": conforming / n if n else math.nan,
        "ci95_low": low,
        "ci95_high": high,
        "replay_fitness": fitness["log_fitness"],
        "replay_fit_share": fitness["perc_fit_traces"] / 100,
        "model": EXPECTED_MODELS[flow],
    }
    return ConformanceResult(
        summary, deviations.sort_values("items", ascending=False, ignore_index=True)
    )


def dfg_crosscheck(
    con: duckdb.DuckDBPyConnection, full: pd.DataFrame, size: int = DFG_SAMPLE_SIZE
) -> pd.DataFrame:
    """pm4py DFG of a sample of the main flow against the exact DuckDB DFG (edge shares)."""
    pm4py = _pm4py()
    events = sample_cases(con, MAIN_FLOW, size, mature_only=False)
    graph, _, _ = pm4py.discover_dfg(_to_log(events))
    sample = pd.Series(graph, name="sample_transitions").rename_axis(["src", "dst"]).reset_index()
    real = full[(full["src"] != "▶") & (full["dst"] != "■")][["src", "dst", "transitions"]]
    out = real.merge(sample, on=["src", "dst"], how="outer").fillna(0)
    out["share_full"] = out["transitions"] / out["transitions"].sum()
    out["share_sample"] = out["sample_transitions"] / out["sample_transitions"].sum()
    out["abs_diff"] = (out["share_full"] - out["share_sample"]).abs()
    return out.sort_values("transitions", ascending=False, ignore_index=True)


# --- Orchestration ---------------------------------------------------------------------------


@dataclass
class MiningResults:
    variants: pd.DataFrame
    variant_summary: pd.DataFrame
    dfg: pd.DataFrame
    bottlenecks: pd.DataFrame
    rework_activities: pd.DataFrame
    rework_cycle: pd.DataFrame
    conformance: pd.DataFrame
    deviations: pd.DataFrame
    dfg_check: pd.DataFrame | None


def run(
    con: duckdb.DuckDBPyConnection, sample_size: int = SAMPLE_SIZE, crosscheck: bool = True
) -> MiningResults:
    prepare(con)
    var = variants(con)
    edges = dfg(con)
    results = [conformance(sample_cases(con, f, sample_size), f) for f in EXPECTED_MODELS]
    return MiningResults(
        variants=var,
        variant_summary=variant_summary(var),
        dfg=edges,
        bottlenecks=bottlenecks(edges),
        rework_activities=rework_activities(con),
        rework_cycle=rework_cycle(con),
        conformance=pd.DataFrame([r.summary for r in results]),
        deviations=pd.concat([r.deviations for r in results], ignore_index=True),
        dfg_check=dfg_crosscheck(con, edges) if crosscheck else None,
    )


def export(res: MiningResults, tables_dir: Path = TABLES_DIR) -> None:
    tables_dir.mkdir(parents=True, exist_ok=True)
    top = res.variants[res.variants["rank"] <= 20]
    top.to_csv(tables_dir / "variantes_top20.csv", index=False)
    res.variant_summary.to_csv(tables_dir / "variantes_resumen.csv", index=False)
    res.dfg.to_csv(tables_dir / "dfg_flujo_principal.csv", index=False)
    res.bottlenecks.to_csv(tables_dir / "cuellos_de_botella.csv", index=False)
    res.rework_activities.to_csv(tables_dir / "retrabajo_actividades.csv", index=False)
    res.rework_cycle.to_csv(tables_dir / "retrabajo_ciclo.csv", index=False)
    res.conformance.to_csv(tables_dir / "conformidad_resumen.csv", index=False)
    res.deviations.to_csv(tables_dir / "conformidad_desviaciones.csv", index=False)
    if res.dfg_check is not None:
        res.dfg_check.to_csv(tables_dir / "dfg_validacion_muestra.csv", index=False)


def main() -> None:
    from p2p import mining_figures

    con = connect()
    res = run(con)
    export(res)
    for path in mining_figures.make_all(res):
        print("figure:", path.relative_to(ROOT))
    pd.set_option("display.width", 200)
    print(res.variant_summary.to_string(index=False))
    print(res.conformance.drop(columns="model").to_string(index=False))
    print(res.bottlenecks.head(6).to_string(index=False))
    if res.dfg_check is not None:
        print("max |share full - share sample|:", round(res.dfg_check["abs_diff"].max(), 4))


if __name__ == "__main__":
    main()
