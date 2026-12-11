"""KPI model on a hand-built log whose every KPI value can be checked by hand.

The log ends on 2019-01-18 (``log.end_of_log``). Cycle targets: 100 days for 3-way flows and 30
for 2-way; the invoice service level is 60 days. Six items:

- A (3-way before GR): GR, invoice registered by a person, paid 30 days later by a payment run that
  a person launched (still automatic). Cycle 44 d.
- B (3-way before GR): no GR (R3), payment block set and removed by a person, paid 81 days after
  registration. Cycle 90 d.
- C (3-way after GR): nothing happens between registration and payment, 104 days later.
  Cycle 109 d.
- D (2-way): vendor invoice dated before the PO (R1), price change, never paid.
- E (consignment): no invoice; item deleted; one event with a 1948 timestamp (anomaly).
- F (3-way before GR): created and invoiced in December 2018, too late for either cohort.
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from p2p import kpis
from p2p.extract import CASE_SCHEMA, EVENT_SCHEMA
from p2p.sqlrender import Renderer, kpi_sql_files
from p2p.validate import connect

BEFORE = "3-way match, invoice before GR"
AFTER = "3-way match, invoice after GR"
TWO_WAY = "2-way match"
CONSIGNMENT = "Consignment"

CASES = {"A": BEFORE, "B": BEFORE, "C": AFTER, "D": TWO_WAY, "E": CONSIGNMENT, "F": BEFORE}

EVENTS = [
    ("A", "Create Purchase Order Item", "2018-01-01", "user_a"),
    ("A", "Vendor creates invoice", "2018-01-05", "NONE"),
    ("A", "Record Goods Receipt", "2018-01-10", "user_a"),
    ("A", "Record Invoice Receipt", "2018-01-15", "user_b"),
    # Payment run launched by a person: automatic, not a human touch (scheduled_program).
    ("A", "Clear Invoice", "2018-02-14", "user_pay"),
    ("B", "Create Purchase Order Item", "2018-01-01", "user_a"),
    ("B", "Record Invoice Receipt", "2018-01-10", "batch_1"),
    ("B", "Set Payment Block", "2018-01-11", "user_b"),
    ("B", "Remove Payment Block", "2018-03-20", "user_b"),
    ("B", "Clear Invoice", "2018-04-01", "batch_1"),
    ("C", "Create Purchase Order Item", "2018-01-01", "user_a"),
    ("C", "Record Goods Receipt", "2018-01-05", "user_c"),
    ("C", "Record Invoice Receipt", "2018-01-06", "batch_1"),
    ("C", "Clear Invoice", "2018-04-20", "batch_1"),
    ("D", "Vendor creates invoice", "2018-05-20", "NONE"),
    ("D", "Create Purchase Order Item", "2018-06-01", "user_a"),
    ("D", "Record Invoice Receipt", "2018-06-02", "batch_1"),
    ("D", "Change Price", "2018-06-03", "user_b"),
    ("E", "Vendor creates invoice", "1948-01-26", "NONE"),
    ("E", "Create Purchase Order Item", "2018-12-15", "user_a"),
    ("E", "Record Goods Receipt", "2018-12-20", "user_c"),
    ("E", "Delete Purchase Order Item", "2018-12-21", "user_a"),
    ("F", "Create Purchase Order Item", "2018-12-01", "user_a"),
    ("F", "Record Invoice Receipt", "2018-12-10", "batch_1"),
]


def _write_log(directory: Path) -> tuple[Path, Path]:
    events = pd.DataFrame(EVENTS, columns=["case_id", "activity", "timestamp", "user"])
    events["event_index"] = events.groupby("case_id").cumcount()
    events["timestamp"] = pd.to_datetime(events["timestamp"], utc=True)
    events["resource"] = events["user"]
    events["net_worth_eur"] = 100.0
    cases = pd.DataFrame(
        [
            {col: None for col in CASE_SCHEMA.names}
            | {
                "case_id": cid,
                "purchasing_document": f"doc_{cid}",
                "item": "00001",
                "item_type": "Standard",
                "item_category": flow,
                "company": "companyID_0000",
                "vendor": "vendorID_0001",
            }
            for cid, flow in CASES.items()
        ]
    )
    events_path, cases_path = directory / "events.parquet", directory / "cases.parquet"
    pq.write_table(
        pa.Table.from_pandas(events[EVENT_SCHEMA.names], EVENT_SCHEMA, preserve_index=False),
        events_path,
    )
    pq.write_table(pa.Table.from_pandas(cases, CASE_SCHEMA, preserve_index=False), cases_path)
    return events_path, cases_path


@pytest.fixture(scope="module")
def con(tmp_path_factory: pytest.TempPathFactory) -> duckdb.DuckDBPyConnection:
    connection = connect(*_write_log(tmp_path_factory.mktemp("minilog")))
    kpis.build(connection)
    return connection


@pytest.fixture(scope="module")
def total(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return kpis.summary(con).set_index("kpi_id")


EXPECTED_TOTAL = {
    # id: (value, denominator, status)
    "K01": (2 / 4, 4, "rojo"),  # A, B within cycle; C 109 d; D unpaid. E, F out of cohort.
    "K02": (1 / 4, 4, "rojo"),  # only A within 60 days; F registered too late for the cohort.
    "K04": (2 / 5, 5, "verde"),  # invoiced items C and F have no human AP event.
    "K05": (3 / 5, 5, "rojo"),  # A's only human AP event is the registration; target 80 %.
    "K06": (1 / 6, 6, "rojo"),  # D
    "K07": (1 / 6, 6, "rojo"),  # B
    "K08": (1 / 6, 6, "rojo"),  # E
    "K09": (3 / 6, 6, "rojo"),  # B (block), D (price change), E (delete) are rework
    "K10": (2 / 6, 6, "rojo"),  # B (R3), D (R1)
    "K11": (8 / 14, 14, "rojo"),  # user_a has 8 of 14 human events; top decile = 1 of 3 users
}


@pytest.mark.parametrize("kpi_id", sorted(EXPECTED_TOTAL))
def test_total_values_and_status(total: pd.DataFrame, kpi_id: str) -> None:
    value, denominator, status = EXPECTED_TOTAL[kpi_id]
    row = total.loc[kpi_id]
    assert row["value"] == pytest.approx(value)
    assert row["denominator"] == denominator
    assert row["status"] == status


def test_informative_kpis(total: pd.DataFrame) -> None:
    # K03: median days to pay of A (30), B (81) and C (104).
    assert total.loc["K03", "value"] == pytest.approx(81)
    assert pd.isna(total.loc["K03", "status"])
    # K12: user-month counts 4, 1, 3 (user_a), 2, 1, 1 (user_b), 1, 1 (user_c) -> median 1.
    assert total.loc["K12", "value"] == pytest.approx(1)
    assert total.loc["K12", "denominator"] == 3


def test_case_flags(con: duckdb.DuckDBPyConnection) -> None:
    facts = con.execute(
        "SELECT case_id, cycle_days, r1_invoice_before_po, r3_paid_without_gr, out_of_policy "
        "FROM case_facts ORDER BY case_id"
    ).df()
    facts = facts.set_index("case_id")
    assert facts.loc["A", "cycle_days"] == pytest.approx(44)
    assert facts.loc["C", "cycle_days"] == pytest.approx(109)
    assert facts["r1_invoice_before_po"].to_dict() == dict.fromkeys("ABCEF", 0) | {"D": 1}
    assert facts["r3_paid_without_gr"].sum() == 1
    assert facts.loc["B", "r3_paid_without_gr"] == 1
    # The 1948 vendor invoice of E is an anomaly: E must not be flagged by R1.
    assert facts.loc["E", "out_of_policy"] == 0


def test_late_invoice_causes(con: duckdb.DuckDBPyConnection) -> None:
    causes = dict(
        con.execute("SELECT case_id, late_cause FROM invoice_facts ORDER BY case_id").fetchall()
    )
    assert causes == {
        "A": None,
        "B": "Desbloqueo manual del pago",
        "C": "Espera sin actividad (plazo o corrida de pago)",
        "D": "Pendiente de pago",
        "F": None,
    }
    pareto = con.execute(
        "SELECT invoices, cumulative_share FROM late_invoice_pareto "
        "WHERE flow_cut = 'Total' ORDER BY rank_in_flow"
    ).fetchall()
    assert [n for n, _ in pareto] == [1, 1, 1]
    assert pareto[-1][1] == pytest.approx(1.0)


def test_cuts_add_up(con: duckdb.DuckDBPyConnection) -> None:
    flows = con.execute(
        "SELECT cut_value, numerator, denominator FROM kpi_values "
        "WHERE kpi_id = 'K01' AND cut = 'flow' ORDER BY cut_value"
    ).fetchall()
    assert flows == [(TWO_WAY, 0, 1), (AFTER, 0, 1), (BEFORE, 2, 2)]
    months = con.execute(
        "SELECT SUM(denominator) FROM kpi_values WHERE kpi_id = 'K09' AND cut = 'month'"
    ).fetchone()
    assert months == (6,)


@pytest.mark.parametrize("path", kpi_sql_files(), ids=lambda p: p.name)
def test_bigquery_render_has_no_leftover_macros(path: Path) -> None:
    sql = Renderer("bigquery", dataset="p2p").render_file(path)
    code = re.sub(r"--[^\n]*", "", sql)
    assert "{{" not in sql
    assert "}}" not in sql
    duckdb_only = r"\b(quantile_cont|median|epoch|VARCHAR|DOUBLE|BIGINT)\b|date_trunc\('"
    assert not re.search(duckdb_only, code, re.IGNORECASE)
