"""BigQuery export and dialect.

There is no BigQuery in CI, so the BigQuery SQL is checked by parsing it with sqlglot and running
its DuckDB transpilation on the sample: the results must match the native DuckDB model.
"""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import sqlglot

from p2p import bq_export, kpis
from p2p.sqlrender import Renderer, kpi_sql_files
from p2p.validate import connect

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"


@pytest.mark.parametrize("path", kpi_sql_files(), ids=lambda p: p.name)
def test_bigquery_sql_parses(path: Path) -> None:
    sql = Renderer("bigquery", dataset="p2p").render_file(path)
    statements = [s for s in sqlglot.parse(sql, read="bigquery") if s is not None]
    assert len(statements) == 1
    assert statements[0].key == "create"


@pytest.fixture(scope="module")
def transpiled() -> duckdb.DuckDBPyConnection:
    """The BigQuery model, transpiled to DuckDB and built on the sample in schema ``p2p``."""
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    con.execute("CREATE SCHEMA p2p")
    con.execute(f"CREATE TABLE p2p.events AS SELECT * FROM '{SAMPLE / 'events.parquet'}'")
    con.execute(f"CREATE TABLE p2p.cases AS SELECT * FROM '{SAMPLE / 'cases.parquet'}'")
    targets = kpis.kpi_targets_frame()  # noqa: F841  (registered by name)
    con.execute("CREATE TABLE p2p.kpi_targets AS SELECT * FROM targets")
    renderer = Renderer("bigquery", dataset="p2p")
    for path in kpi_sql_files():
        for stmt in sqlglot.parse(renderer.render_file(path), read="bigquery"):
            if stmt is not None:
                con.execute(stmt.sql(dialect="duckdb"))
    return con


def test_bigquery_model_matches_duckdb(transpiled: duckdb.DuckDBPyConnection) -> None:
    native = connect(SAMPLE / "events.parquet", SAMPLE / "cases.parquet")
    kpis.build(native)
    query = "SELECT kpi_id, cut, cut_value, value, status FROM {} WHERE kpi_id <> 'K03'"
    bq = transpiled.execute(query.format("p2p.kpi_status")).df()
    dd = native.execute(query.format("kpi_status")).df()
    # Transpilation artefact: DuckDB's date_trunc on a DATE returns a TIMESTAMP, BigQuery's a DATE.
    bq["cut_value"] = bq["cut_value"].str.replace(" 00:00:00", "", regex=False)
    m = bq.merge(dd, on=["kpi_id", "cut", "cut_value"], how="outer", suffixes=("_bq", "_dd"))
    assert len(m) == len(dd) == len(bq)
    assert m["value_bq"].to_numpy() == pytest.approx(m["value_dd"].to_numpy(), nan_ok=True)
    assert (m["status_bq"].fillna("-") == m["status_dd"].fillna("-")).all()


def test_bigquery_median_is_approximate_but_close(transpiled: duckdb.DuckDBPyConnection) -> None:
    native = connect(SAMPLE / "events.parquet", SAMPLE / "cases.parquet")
    kpis.build(native)
    q = "SELECT value FROM {} WHERE kpi_id = 'K03' AND cut = 'total'"
    bq = transpiled.execute(q.format("p2p.kpi_status")).fetchone()[0]
    dd = native.execute(q.format("kpi_status")).fetchone()[0]
    assert bq == pytest.approx(dd, rel=0.02)


def test_schema_types() -> None:
    schema = pa.schema(
        [
            ("a", pa.string()),
            ("b", pa.int32()),
            ("c", pa.float64()),
            ("d", pa.bool_()),
            ("e", pa.timestamp("ms", tz="UTC")),
        ]
    )
    types = [f["type"] for f in bq_export.bq_schema(schema)]
    assert types == ["STRING", "INT64", "FLOAT64", "BOOL", "TIMESTAMP"]


def test_export_on_sample(tmp_path: Path) -> None:
    written = bq_export.export(
        events=SAMPLE / "events.parquet",
        cases=SAMPLE / "cases.parquet",
        out_dir=tmp_path / "export",
        schema_dir=tmp_path / "schemas",
    )
    assert {"events", "cases", "kpi_targets", "opportunities"} <= set(written)
    for paths in written.values():
        assert all(p.stat().st_size < 100 * 1024 * 1024 for p in paths)
    schema = json.loads((tmp_path / "schemas" / "events.json").read_text())
    assert {"name": "timestamp", "type": "TIMESTAMP", "mode": "NULLABLE"} in schema


def test_large_tables_are_split(tmp_path: Path) -> None:
    table = pa.table({"x": pa.array(range(200_000), pa.int64())})
    paths = bq_export.write_parts(table, "big", tmp_path, max_bytes=300_000)
    assert len(paths) > 1
    assert all(p.stat().st_size <= 300_000 for p in paths)
    assert sum(pq.read_metadata(p).num_rows for p in paths) == 200_000


def test_rendered_views_script(tmp_path: Path) -> None:
    script = bq_export.render_views(tmp_path)
    text = script.read_text()
    assert text.count("CREATE OR REPLACE VIEW `p2p.") == len(kpi_sql_files())
    assert "{{" not in text
