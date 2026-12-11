"""Shared figure style: palette, Spanish number format and saving to ``reports/figures``."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from p2p.config import ROOT

FIG_DIR = ROOT / "reports" / "figures"

# Categorical order is fixed (validated for colour-vision deficiency on a white surface).
BLUE = "#257de0"
ORANGE = "#f47230"
AQUA = "#00b894"
INK = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
LIGHT = "#c9dcf3"


def setup() -> None:
    """Recessive axes and grid, text in ink colours."""
    plt.rcParams.update(
        {
            "font.size": 10,
            "font.family": "DejaVu Sans",
            "axes.edgecolor": GRID,
            "axes.labelcolor": MUTED,
            "axes.titlecolor": INK,
            "axes.titlesize": 12,
            "axes.titleweight": "bold",
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": False,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "xtick.color": MUTED,
            "ytick.color": INK,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "legend.frameon": False,
            "legend.fontsize": 9,
            "figure.dpi": 100,
            "savefig.dpi": 150,
            "savefig.bbox": "tight",
            "savefig.facecolor": "white",
        }
    )


def num(x: float, decimals: int = 0) -> str:
    """Spanish format: 12.345,6."""
    s = f"{x:,.{decimals}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def pct(x: float, decimals: int = 0) -> str:
    """Share (0-1) as a Spanish percentage: 12,5 %."""
    return f"{num(100 * x, decimals)} %"


def titles(ax: plt.Axes, title: str, subtitle: str) -> None:
    """Title states the finding; the muted subtitle says what is measured."""
    ax.set_title(title, pad=26 + 12 * subtitle.count("\n"), x=0, ha="left")
    ax.text(0, 1.03, subtitle, transform=ax.transAxes, color=MUTED, fontsize=9, va="bottom")


def save(fig: plt.Figure, name: str, directory: Path = FIG_DIR) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    fig.savefig(path)
    plt.close(fig)
    return path
