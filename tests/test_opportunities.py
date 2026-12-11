"""Opportunity estimates: arithmetic against the assumptions and a run on the sample log."""

from __future__ import annotations

from pathlib import Path

import pytest

from p2p import charts, config, kpis, opportunities
from p2p.validate import connect

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"

EVIDENCE = {
    "manual_unblock_events": 1200.0,
    "change_events": 600.0,
    "manual_registrations": 10000.0,
    "approval_events": 300.0,
    "late_passive_invoices": 400.0,
    "late_passive_days_over": 8000.0,
    "late_passive_interest_eur": 1000.0,
    "late_unblock_invoices": 100.0,
    "late_unblock_days_over": 2000.0,
    "late_unblock_interest_eur": 500.0,
    "late_change_invoices": 10.0,
    "late_change_days_over": 100.0,
    "late_change_interest_eur": 50.0,
    "late_invoices": 800.0,
    "pay_days_manual_unblock": 55.0,
    "pay_days_auto_unblock": 43.0,
    "paid_invoices_manual_unblock": 1000.0,
    "cycle_days_with_change": 90.0,
    "cycle_days_without_change": 70.0,
    "paid_items_with_change": 500.0,
    "registration_lag_days": 9.0,
    "payments_thursday_share": 0.75,
    "items": 20000.0,
    "items_manual_unblock": 1100.0,
    "items_change": 550.0,
    "items_r1": 90.0,
}


def a(name: str) -> float:
    return float(config.value(name))


@pytest.fixture(scope="module")
def est():
    return opportunities.estimate(EVIDENCE).set_index("id")


def test_one_row_per_catalog_entry(est) -> None:
    assert sorted(est.index) == [o.id for o in opportunities.CATALOG]
    assert sorted(est["priority"]) == list(range(1, len(opportunities.CATALOG) + 1))


def test_auto_unblock_arithmetic(est) -> None:
    c = a("opportunities.capture_auto_unblock")
    hours = 1200 * a("costs.minutes_manual_unblock") / 60 * c
    o1 = est.loc["O1"]
    assert o1["hours"] == pytest.approx(hours)
    assert o1["days"] == pytest.approx((55 - 43) * 1000 * c)
    assert o1["interest_eur"] == pytest.approx(500 * c)
    assert o1["impact_eur"] == pytest.approx(hours * a("costs.analyst_hour_eur") + 500 * c)
    assert o1["exposure_eur"] == pytest.approx(100 * a("costs.late_fixed_compensation_eur"))


def test_payment_calendar_saves_days_not_hours(est) -> None:
    c = a("opportunities.capture_payment_calendar")
    o2 = est.loc["O2"]
    assert o2["hours"] == 0
    assert o2["days"] == pytest.approx(8000 * c)
    assert o2["impact_eur"] == pytest.approx(1000 * c)


def test_registration_lag_uses_target(est) -> None:
    c = a("opportunities.capture_touchless_registration")
    lag = 9 - a("opportunities.target_registration_lag_days")
    assert est.loc["O4"]["days"] == pytest.approx(lag * 10000 * c)


def test_priority_is_impact_over_effort(est) -> None:
    score = est["impact_eur"] / est["effort"]
    assert list(est.sort_values("priority").index) == list(score.sort_values(ascending=False).index)


def test_run_on_sample(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    con = connect(SAMPLE / "events.parquet", SAMPLE / "cases.parquet")
    kpis.build(con)
    ev = opportunities.evidence(con)
    assert set(EVIDENCE) == set(ev)
    assert ev["items"] > 0
    assert 0 <= ev["payments_thursday_share"] <= 1
    est = opportunities.estimate(ev)
    assert (est["impact_eur"] >= 0).all()
    monkeypatch.setattr(
        opportunities, "save", lambda fig, name: charts.save(fig, name, directory=tmp_path)
    )
    path = opportunities.matrix_figure(est)
    assert path.exists()
