"""Compute the KPIs and service-level compliance with the SQL in ``sql/`` on DuckDB.

``build(con)`` expects ``events`` and ``cases`` relations (views over parquet) and creates every
table of the KPI model (see ``sql/``). ``make kpis`` runs it on the full log and writes the small
summary tables to ``reports/tables`` and the full tables to ``data/processed/kpi``.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from p2p import config
from p2p.config import ROOT, write_csv
from p2p.sqlrender import Renderer, kpi_sql_files
from p2p.validate import connect

KPI_DIR = ROOT / "data" / "processed" / "kpi"
TABLES_DIR = ROOT / "reports" / "tables"
MODEL_TABLES = (
    "events_clean",
    "case_facts",
    "invoice_facts",
    "kpi_observations",
    "kpi_values",
    "late_invoice_pareto",
    "user_workload",
    "workload_concentration",
    "cycle_stats",
    "kpi_status",
)


def kpi_targets_frame() -> pd.DataFrame:
    """One row per KPI with its name, dimension, direction and numeric target (or null)."""
    band = float(config.value("sla.yellow_band"))
    rows = [
        {
            "kpi_id": k["id"],
            "kpi_name": k["name"],
            "dimension": k["dimension"],
            "direction": k["direction"],
            "target": config.target(k["id"]),
            "yellow_band": band,
            "unit": k["unit"],
            "owner": k["owner"],
            "frequency": k["frequency"],
        }
        for k in config.kpis()
    ]
    return pd.DataFrame(rows).astype({"target": "float64"})


def build(con: duckdb.DuckDBPyConnection) -> None:
    """Create the KPI model tables in ``con`` (which must expose ``events`` and ``cases``)."""
    con.execute("SET TimeZone = 'UTC'")
    targets = kpi_targets_frame()  # noqa: F841  (registered by name below)
    con.execute("CREATE OR REPLACE TABLE kpi_targets AS SELECT * FROM targets")
    renderer = Renderer("duckdb")
    for path in kpi_sql_files():
        con.execute(renderer.render_file(path))


def summary(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Total value and traffic light of every KPI, in id order."""
    return con.execute(
        """
        SELECT kpi_id, kpi_name, dimension, value, target, direction, status, denominator
        FROM kpi_status WHERE cut = 'total' ORDER BY kpi_id
        """
    ).df()


def export(
    con: duckdb.DuckDBPyConnection, kpi_dir: Path = KPI_DIR, tables_dir: Path = TABLES_DIR
) -> None:
    """Full model tables to parquet (not versioned); small aggregates to CSV (versioned)."""
    kpi_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)
    for table in (*MODEL_TABLES, "kpi_targets"):
        con.execute(f"COPY {table} TO '{kpi_dir / f'{table}.parquet'}' (FORMAT parquet)")
    small = {
        "kpi_resumen": "SELECT * FROM kpi_status WHERE cut IN ('total', 'flow') "
        "ORDER BY kpi_id, cut, cut_value",
        "kpi_mensual": "SELECT * FROM kpi_status WHERE cut IN ('month', 'month_flow') "
        "ORDER BY kpi_id, month, flow",
        "pareto_incumplimiento": "SELECT * FROM late_invoice_pareto "
        "ORDER BY flow_cut, rank_in_flow",
        "ciclo_por_flujo": "SELECT * FROM cycle_stats ORDER BY flow",
        "carga_concentracion": "SELECT * FROM workload_concentration ORDER BY period",
    }
    for name, sql in small.items():
        write_csv(con.execute(sql).df(), tables_dir / f"{name}.csv")


def main() -> None:
    con = connect()
    build(con)
    export(con)
    pd.set_option("display.width", 200)
    print(summary(con).to_string(index=False))


if __name__ == "__main__":
    main()
