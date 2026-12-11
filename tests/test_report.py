"""README blocks generated from the tables, and links between documents."""

from __future__ import annotations

from pathlib import Path

from p2p import report

ROOT = Path(__file__).resolve().parents[1]


def test_fill_replaces_only_marked_blocks() -> None:
    text = (
        "intro\n<!-- t:start -->\nold\n<!-- t:end -->\nend\n<!-- u:start -->\nkeep\n<!-- u:end -->"
    )
    out = report.fill(text, {"t": "new"})
    assert "<!-- t:start -->\nnew\n<!-- t:end -->" in out
    assert "keep" in out
    assert out.startswith("intro") and "end\n" in out


def test_tables_have_one_row_per_item() -> None:
    kpi = report.kpi_table().splitlines()
    assert len(kpi) == 2 + 12
    assert "🔴 no cumple" in report.kpi_table()
    opps = report.opportunities_table().splitlines()
    assert len(opps) == 2 + 5 + 1


def test_readme_blocks_are_current() -> None:
    """``make report`` was run after the last change of the tables."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    blocks = {name: make() for name, make in report.BLOCKS.items()}
    assert report.fill(text, blocks) == text


def test_documents_have_no_broken_links() -> None:
    for path in report.DOCS:
        assert report.missing_links(path) == [], path.name
