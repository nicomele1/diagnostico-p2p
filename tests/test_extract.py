"""Tests for the incremental XES -> parquet conversion and the log validation."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from p2p.extract import CASE_SCHEMA, EVENT_SCHEMA, convert
from p2p.validate import anomalous_timestamps, connect, run_checks

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"

MINI_XES = """<?xml version="1.0" encoding="UTF-8"?>
<log xes.version="1849.2016">
  <trace>
    <string key="concept:name" value="D1_00001"/>
    <string key="Purchasing Document" value="D1"/>
    <string key="Item" value="00001"/>
    <string key="Item Type" value="Standard"/>
    <boolean key="GR-Based Inv. Verif." value="true"/>
    <boolean key="Goods Receipt" value="true"/>
    <string key="Item Category" value="3-way match, invoice after GR"/>
    <string key="Company" value="companyID_0000"/>
    <string key="Vendor" value="vendorID_0001"/>
    <event>
      <string key="concept:name" value="Create Purchase Order Item"/>
      <date key="time:timestamp" value="2018-01-02T10:00:00.000Z"/>
      <string key="org:resource" value="user_001"/>
      <string key="User" value="user_001"/>
      <float key="Cumulative net worth (EUR)" value="100.5"/>
    </event>
    <event>
      <string key="concept:name" value="Vendor creates invoice"/>
      <date key="time:timestamp" value="1948-01-26T22:59:00.000Z"/>
      <string key="org:resource" value="NONE"/>
      <string key="User" value="NONE"/>
      <float key="Cumulative net worth (EUR)" value="100.5"/>
    </event>
  </trace>
  <trace>
    <string key="concept:name" value="D2_00001"/>
    <string key="Purchasing Document" value="D2"/>
    <boolean key="GR-Based Inv. Verif." value="false"/>
    <boolean key="Goods Receipt" value="false"/>
    <string key="Item Category" value="2-way match"/>
    <event>
      <string key="concept:name" value="Create Purchase Order Item"/>
      <date key="time:timestamp" value="2018-03-01T08:30:00.000Z"/>
      <string key="org:resource" value="batch_02"/>
      <string key="User" value="batch_02"/>
      <float key="Cumulative net worth (EUR)" value="0.0"/>
    </event>
  </trace>
</log>
"""


@pytest.fixture()
def converted(tmp_path: Path) -> tuple[pd.DataFrame, pd.DataFrame, tuple[int, int]]:
    xes = tmp_path / "mini.xes"
    xes.write_text(MINI_XES, encoding="utf-8")
    counts = convert(xes, tmp_path / "events.parquet", tmp_path / "cases.parquet", batch_cases=1)
    events = pd.read_parquet(tmp_path / "events.parquet")
    cases = pd.read_parquet(tmp_path / "cases.parquet")
    return events, cases, counts


def test_counts_and_schemas(converted) -> None:
    events, cases, counts = converted
    assert counts == (2, 3)
    assert list(events.columns) == EVENT_SCHEMA.names
    assert list(cases.columns) == CASE_SCHEMA.names


def test_case_attributes(converted) -> None:
    _, cases, _ = converted
    first = cases.set_index("case_id").loc["D1_00001"]
    assert first["purchasing_document"] == "D1"
    assert bool(first["gr_based_iv"]) is True
    assert first["item_category"] == "3-way match, invoice after GR"
    # Attributes absent from a trace become nulls, not errors.
    assert pd.isna(cases.set_index("case_id").loc["D2_00001", "vendor"])


def test_event_values(converted) -> None:
    events, _, _ = converted
    e = events[events["case_id"] == "D1_00001"].sort_values("event_index")
    assert e["event_index"].tolist() == [0, 1]
    assert e["net_worth_eur"].iloc[0] == pytest.approx(100.5)
    assert str(e["timestamp"].dt.tz) == "UTC"
    assert e["timestamp"].iloc[0] == pd.Timestamp("2018-01-02T10:00:00Z")
    assert e["timestamp"].iloc[1].year == 1948  # kept as recorded; flagged downstream


def test_mini_log_checks(converted, tmp_path: Path) -> None:
    con = connect(tmp_path / "events.parquet", tmp_path / "cases.parquet")
    checks = {c.name: c for c in run_checks(con, official=False)}
    assert checks["every case has events"].ok
    assert checks["no null timestamps"].ok
    # The 1948 vendor date sits after a 2018 event: out of order, and anomalous.
    assert not checks["events ordered within each case"].ok
    assert anomalous_timestamps(con) == 1


# --- Versioned sample -------------------------------------------------------------------


@pytest.fixture(scope="module")
def sample_con():
    con = connect(SAMPLE / "events.parquet", SAMPLE / "cases.parquet")
    yield con
    con.close()


def test_sample_structural_checks(sample_con) -> None:
    for check in run_checks(sample_con, official=False):
        assert check.ok, check


def test_sample_covers_all_flows(sample_con) -> None:
    flows = sample_con.execute("SELECT DISTINCT item_category FROM cases").fetchall()
    assert {f[0] for f in flows} == {
        "3-way match, invoice before GR",
        "3-way match, invoice after GR",
        "2-way match",
        "Consignment",
    }


def test_sample_includes_anomalous_dates(sample_con) -> None:
    assert anomalous_timestamps(sample_con) >= 1


def test_sample_is_small() -> None:
    size = sum(p.stat().st_size for p in SAMPLE.glob("*.parquet"))
    assert size < 2_000_000
