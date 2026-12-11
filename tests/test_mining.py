"""Process-mining helpers: conformance classification, Wilson interval, DFG and a sample run."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from p2p import charts, mining, mining_figures
from p2p.validate import connect

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"

PO, GR, IR, CLEAR = (
    "Create Purchase Order Item",
    "Record Goods Receipt",
    "Record Invoice Receipt",
    "Clear Invoice",
)


def _events(traces: dict[str, list[str]]) -> pd.DataFrame:
    rows = [
        {"case_id": cid, "activity": act, "step": i + 1, "population": 99}
        for cid, acts in traces.items()
        for i, act in enumerate(acts)
    ]
    return pd.DataFrame(rows)


def test_conformance_classifies_each_deviation_type() -> None:
    traces = {
        "ok": [PO, GR, IR, CLEAR],
        "ok_invoice_first": [PO, IR, GR, "Remove Payment Block", CLEAR],
        "outside": [PO, "Change Price", GR, IR, CLEAR],
        "incomplete": [PO, GR],
        "order": [PO, CLEAR, GR, IR],
    }
    res = mining.conformance(_events(traces), mining.MAIN_FLOW)
    assert res.summary["sample_items"] == 5
    assert res.summary["conforming_items"] == 2
    assert res.summary["population_mature_items"] == 99
    devs = set(res.deviations["deviation"])
    assert "Actividad fuera del modelo: Cambiar precio" in devs
    assert "Incompleto: no llega al final esperado" in devs
    assert "Fuera de orden: Pagar factura" in devs


def test_after_gr_model_accepts_service_sheet_before_receipt() -> None:
    sheet = "Record Service Entry Sheet"
    traces = {"svc": [PO, sheet, sheet, GR, IR, CLEAR], "bad": [PO, IR, GR, CLEAR]}
    res = mining.conformance(_events(traces), "3-way match, invoice after GR")
    assert res.summary["conforming_items"] == 1
    assert list(res.deviations["deviation"]) == ["Fuera de orden: Registrar factura"]


def test_wilson_interval() -> None:
    low, high = mining.wilson(50, 100)
    assert low == pytest.approx(0.4038, abs=1e-4)
    assert high == pytest.approx(0.5962, abs=1e-4)
    assert mining.wilson(0, 10)[0] == pytest.approx(0.0, abs=1e-12)


def test_bottlenecks_rank_by_accumulated_wait() -> None:
    edges = pd.DataFrame(
        {
            "src": ["▶", "a", "b", "c"],
            "dst": ["a", "b", "c", "■"],
            "transitions": [10, 10, 2, 10],
            "total_days": [None, 20.0, 60.0, None],
        }
    )
    b = mining.bottlenecks(edges)
    assert list(b["src"]) == ["b", "a"]
    assert b["share_total_days"].sum() == pytest.approx(1.0)


@pytest.fixture(scope="module")
def sample_results() -> mining.MiningResults:
    con = connect(SAMPLE / "events.parquet", SAMPLE / "cases.parquet")
    return mining.run(con, sample_size=200, crosscheck=False)


def test_run_on_sample(sample_results: mining.MiningResults) -> None:
    res = sample_results
    assert set(res.conformance["flow"]) == set(mining.EXPECTED_MODELS)
    assert (res.conformance["sample_items"] <= 200).all()
    assert res.conformance["conforming_share"].between(0, 1).all()
    s = res.variant_summary.set_index("flow")
    assert s["cases"].sum() == 1605  # every sampled item has at least one mining event
    # Variant shares add up to one per flow.
    assert res.variants.groupby("flow")["share_cases"].sum().to_numpy() == pytest.approx(1.0)
    # The DFG has the artificial start and end nodes, and no vendor or SRM activity.
    acts = set(res.dfg["src"]) | set(res.dfg["dst"])
    assert {"▶", "■"} <= acts
    assert not any(a.startswith(("SRM:", "Vendor creates")) for a in acts)


def test_figures_render(
    sample_results: mining.MiningResults, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        mining_figures, "save", lambda fig, name: charts.save(fig, name, directory=tmp_path)
    )
    paths = mining_figures.make_all(sample_results)
    assert len(paths) == 6
    assert all(p.exists() and p.stat().st_size > 10_000 for p in paths)


def test_spanish_number_format() -> None:
    assert charts.num(1234567.891, 1) == "1.234.567,9"
    assert charts.pct(0.125, 1) == "12,5 %"
