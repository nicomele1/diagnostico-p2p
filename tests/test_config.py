"""Consistency of the KPI definitions and the assumptions."""

from __future__ import annotations

import duckdb
import pytest

from p2p import config
from p2p.config import DIMENSIONS, KPI_FIELDS

# The 42 activities of the BPI Challenge 2019 log.
OFFICIAL_ACTIVITIES = {
    "Record Goods Receipt",
    "Create Purchase Order Item",
    "Record Invoice Receipt",
    "Vendor creates invoice",
    "Clear Invoice",
    "Record Service Entry Sheet",
    "Remove Payment Block",
    "Create Purchase Requisition Item",
    "Receive Order Confirmation",
    "Change Quantity",
    "Change Price",
    "Delete Purchase Order Item",
    "Change Approval for Purchase Order",
    "Cancel Invoice Receipt",
    "Vendor creates debit memo",
    "Change Delivery Indicator",
    "Cancel Goods Receipt",
    "SRM: In Transfer to Execution Syst.",
    "SRM: Document Completed",
    "SRM: Complete",
    "SRM: Awaiting Approval",
    "SRM: Ordered",
    "SRM: Created",
    "Release Purchase Order",
    "SRM: Change was Transmitted",
    "Reactivate Purchase Order Item",
    "Block Purchase Order Item",
    "Cancel Subsequent Invoice",
    "Release Purchase Requisition",
    "Change Storage Location",
    "Update Order Confirmation",
    "SRM: Deleted",
    "Record Subsequent Invoice",
    "Set Payment Block",
    "SRM: Transfer Failed (E.Sys.)",
    "Change Currency",
    "Change Final Invoice Indicator",
    "SRM: Transaction Completed",
    "Change payment term",
    "SRM: Incomplete",
    "SRM: Held",
    "Change Rejection Indicator",
}


def test_official_activity_list_has_42() -> None:
    assert len(OFFICIAL_ACTIVITIES) == 42


def test_sample_activities_are_official() -> None:
    acts = duckdb.sql("SELECT DISTINCT activity FROM 'data/sample/events.parquet'").fetchall()
    assert {a[0] for a in acts} <= OFFICIAL_ACTIVITIES


def test_activity_sets_use_real_activities() -> None:
    for name, acts in config.kpi_config()["activity_sets"].items():
        assert set(acts) <= OFFICIAL_ACTIVITIES, name


def test_every_kpi_is_complete() -> None:
    ids = [k["id"] for k in config.kpis()]
    assert len(ids) == len(set(ids)) >= 12
    for k in config.kpis():
        assert k.keys() >= KPI_FIELDS, k["id"]
        assert k["dimension"] in DIMENSIONS, k["id"]
        assert k["direction"] in {"higher_better", "lower_better"}, k["id"]
        if k["target_ref"] is None:
            assert k.get("informative"), k["id"]


def test_every_dimension_has_a_kpi() -> None:
    assert {k["dimension"] for k in config.kpis()} == DIMENSIONS


@pytest.mark.parametrize("kpi_id", [k["id"] for k in config.kpis() if k["target_ref"]])
def test_targets_resolve(kpi_id: str) -> None:
    t = config.target(kpi_id)
    assert 0 < t <= 1


def test_every_assumption_has_unit_and_source() -> None:
    for group in config.assumptions().values():
        for name, leaf in group.items():
            assert {"value", "unit", "source"} <= leaf.keys(), name
            assert str(leaf["source"]).strip(), name


def test_value_lookup() -> None:
    assert config.value("sla.invoice_payment_days") == 60
    with pytest.raises(KeyError):
        config.value("sla")
