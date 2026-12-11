"""Keep the numbers of the README in sync with the versioned tables (``make report``).

The README is written by hand, except the blocks between ``<!-- name:start -->`` and
``<!-- name:end -->`` markers, which this module regenerates from ``reports/tables``. It also
checks that every figure the documents link to exists.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from p2p.charts import num, pct
from p2p.config import ROOT

TABLES_DIR = ROOT / "reports" / "tables"
DOCS = (ROOT / "README.md", ROOT / "docs" / "memo.md", ROOT / "docs" / "action_plan.md")
STATUS = {"verde": "🟢 cumple", "amarillo": "🟡 cerca", "rojo": "🔴 no cumple"}
NON_RATIO = {"K03": "días", "K12": "eventos"}


def _fmt(kpi: str, x: float) -> str:
    if pd.isna(x):
        return "—"
    if kpi in NON_RATIO:
        return f"{num(x, 1)} {NON_RATIO[kpi]}"
    return pct(x, 1)


def kpi_table(tables_dir: Path = TABLES_DIR) -> str:
    r = pd.read_csv(tables_dir / "kpi_resumen.csv")
    r = r[r["cut"] == "total"].sort_values("kpi_id")
    lines = ["| KPI | Indicador | Valor | Meta | Estado |", "|---|---|---|---|---|"]
    for x in r.itertuples():
        target = "informativo" if pd.isna(x.target) else _fmt(x.kpi_id, x.target)
        if not pd.isna(x.target):
            target = ("≥ " if x.direction == "higher_better" else "≤ ") + target
        status = STATUS.get(x.status, "—") if isinstance(x.status, str) else "—"
        lines.append(
            f"| {x.kpi_id} | {x.kpi_name} | {_fmt(x.kpi_id, x.value)} | {target} | {status} |"
        )
    return "\n".join(lines)


def opportunities_table(tables_dir: Path = TABLES_DIR) -> str:
    o = pd.read_csv(tables_dir / "oportunidades.csv").sort_values("priority")
    lines = [
        "| Prioridad | Oportunidad | Tipo | Horas/año | Días ahorrados/año | Impacto anual | "
        "Esfuerzo (1-5) |",
        "|---|---|---|---|---|---|---|",
    ]
    for x in o.itertuples():
        hours = "—" if x.hours == 0 else f"{num(x.hours)} ({num(x.fte, 1)} FTE)"
        days = "—" if x.days == 0 else f"{num(x.days)} {x.days_unit}"
        lines.append(
            f"| {x.priority} | {x.id} · {x.name} | {x.kind} | {hours} | {days} | "
            f"{num(x.impact_eur / 1000)} mil EUR | {x.effort} |"
        )
    hours, impact = num(o["hours"].sum()), num(o["impact_eur"].sum() / 1000)
    lines.append(f"| | **Total** | | {hours} | | **{impact} mil EUR** | |")
    return "\n".join(lines)


BLOCKS = {"kpi-table": kpi_table, "opportunities-table": opportunities_table}


def fill(text: str, blocks: dict[str, str]) -> str:
    """Replace the content between each pair of markers."""
    for name, content in blocks.items():
        pattern = re.compile(
            rf"(<!-- {name}:start -->\n).*?(\n<!-- {name}:end -->)", flags=re.DOTALL
        )
        if not pattern.search(text):
            continue
        text = pattern.sub(lambda m, c=content: m.group(1) + c + m.group(2), text)
    return text


def missing_links(path: Path) -> list[str]:
    """Relative links (images and documents) that do not exist."""
    text = path.read_text(encoding="utf-8")
    links = re.findall(r"\]\(([^)#\s]+)\)", text)
    return [
        link
        for link in links
        if not link.startswith(("http://", "https://", "mailto:"))
        and not (path.parent / link).exists()
    ]


def main() -> None:
    blocks = {name: make() for name, make in BLOCKS.items()}
    for path in DOCS:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        new = fill(text, blocks)
        if new != text:
            path.write_text(new, encoding="utf-8")
            print("updated:", path.relative_to(ROOT))
        broken = missing_links(path)
        if broken:
            raise SystemExit(f"{path.relative_to(ROOT)}: broken links {broken}")
    print("ok")


if __name__ == "__main__":
    main()
