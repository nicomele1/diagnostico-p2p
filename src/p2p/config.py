"""Load ``config/assumptions.yaml`` and ``config/kpis.yaml``."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
# CSV float format: six decimals hide the last-digit noise of parallel sums between runs.
FLOAT_FORMAT = "%.6f"


def write_csv(df, path: Path) -> None:
    """Versioned CSV output: no index, stable float format."""
    df.to_csv(path, index=False, float_format=FLOAT_FORMAT)


CONFIG_DIR = ROOT / "config"
KPI_FIELDS = frozenset(
    {
        "id",
        "name",
        "dimension",
        "level",
        "definition",
        "formula",
        "unit",
        "direction",
        "target_ref",
        "frequency",
        "owner",
    }
)
DIMENSIONS = frozenset({"oportunidad", "calidad", "eficiencia", "cumplimiento"})


@cache
def _load(name: str) -> dict[str, Any]:
    with (CONFIG_DIR / name).open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def assumptions() -> dict[str, Any]:
    return _load("assumptions.yaml")


def kpi_config() -> dict[str, Any]:
    return _load("kpis.yaml")


def value(dotted: str, tree: dict[str, Any] | None = None) -> Any:
    """``value`` of an assumption by dotted name, e.g. ``"sla.invoice_payment_days"``."""
    node: Any = tree if tree is not None else assumptions()
    for part in dotted.split("."):
        node = node[part]
    if not (isinstance(node, dict) and "value" in node):
        raise KeyError(f"'{dotted}' is not an assumption leaf")
    return node["value"]


def activity_set(name: str) -> tuple[str, ...]:
    return tuple(kpi_config()["activity_sets"][name])


def kpis() -> list[dict[str, Any]]:
    return kpi_config()["kpis"]


def kpi(kpi_id: str) -> dict[str, Any]:
    for k in kpis():
        if k["id"] == kpi_id:
            return k
    raise KeyError(kpi_id)


def target(kpi_id: str) -> float | None:
    ref = kpi(kpi_id)["target_ref"]
    return None if ref is None else float(value(ref))
