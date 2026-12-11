"""Build the small versioned extract in ``data/sample`` from the full parquet files.

Stratified by item category (the four reconciliation flows): up to ``per_category`` cases per
category, drawn at random with a fixed seed and kept whole (all their events). Cases with an
anomalous timestamp are always included so the tests exercise that path.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from p2p.extract import ROOT
from p2p.validate import MIN_PLAUSIBLE_TS, connect

SAMPLE_DIR = ROOT / "data" / "sample"
SEED = 0.42  # DuckDB setseed takes a value in [-1, 1]


def build_sample(
    con: duckdb.DuckDBPyConnection, out_dir: Path = SAMPLE_DIR, per_category: int = 400
) -> tuple[int, int]:
    """Write ``cases.parquet`` and ``events.parquet`` to ``out_dir``. Returns (cases, events)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    con.execute(f"SELECT setseed({SEED})")
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE sample_ids AS
        WITH ranked AS (
            SELECT case_id,
                   ROW_NUMBER() OVER (PARTITION BY item_category ORDER BY hash(case_id)) AS rn
            FROM cases
        ),
        anomalous AS (
            SELECT DISTINCT case_id FROM events
            WHERE timestamp < TIMESTAMPTZ '{MIN_PLAUSIBLE_TS}'
            LIMIT 5
        )
        SELECT case_id FROM ranked WHERE rn <= {per_category}
        UNION
        SELECT case_id FROM anomalous
        """
    )
    for table in ("cases", "events"):
        order = "case_id" if table == "cases" else "case_id, event_index"
        con.execute(
            f"""
            COPY (
                SELECT t.* FROM {table} t SEMI JOIN sample_ids s USING (case_id) ORDER BY {order}
            ) TO '{out_dir / f"{table}.parquet"}' (FORMAT parquet, COMPRESSION zstd)
            """
        )
    n_cases = con.execute("SELECT COUNT(*) FROM sample_ids").fetchone()[0]
    n_events = con.execute(
        f"SELECT COUNT(*) FROM read_parquet('{out_dir / 'events.parquet'}')"
    ).fetchone()[0]
    return n_cases, n_events


def main() -> None:
    n_cases, n_events = build_sample(connect())
    print(f"[sample] {n_cases} cases, {n_events} events -> {SAMPLE_DIR.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
