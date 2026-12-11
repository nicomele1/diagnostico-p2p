"""Figures of the process-mining phase (``reports/figures``). Text in Spanish."""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import FancyArrowPatch
from matplotlib.path import Path as MplPath

from p2p.charts import BLUE, INK, MUTED, ORANGE, num, pct, save, setup, titles
from p2p.mining import MAIN_FLOW, MiningResults, activity_label, flow_label

SHORT = {
    "Create Purchase Requisition Item": "Solicitud",
    "Create Purchase Order Item": "Crear OC",
    "Receive Order Confirmation": "Confirmación",
    "Record Goods Receipt": "Recepción",
    "Record Service Entry Sheet": "Hoja servicio",
    "Record Invoice Receipt": "Factura",
    "Remove Payment Block": "Desbloqueo",
    "Clear Invoice": "Pago",
    "Change Quantity": "Cambio cantidad",
    "Change Price": "Cambio precio",
    "Delete Purchase Order Item": "Borrar OC",
    "Cancel Invoice Receipt": "Cancelar factura",
}


def _variant_label(variant: str) -> str:
    return " → ".join(SHORT.get(a, activity_label(a)) for a in variant.split(" > "))


def _hbar_axes(ax: plt.Axes) -> None:
    ax.xaxis.grid(True)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)


def variants_figure(res: MiningResults, top: int = 10) -> Path:
    v = res.variants[(res.variants["flow"] == MAIN_FLOW) & (res.variants["rank"] <= top)]
    s = res.variant_summary.set_index("flow").loc[MAIN_FLOW]
    fig, ax = plt.subplots(figsize=(11, 6.2))
    y = np.arange(len(v))[::-1]
    h = 0.38
    ax.barh(y + h / 2, v["share_cases"], height=h - 0.04, color=BLUE, label="% de los ítems")
    ax.barh(y - h / 2, v["share_time"], height=h - 0.04, color=ORANGE, label="% del tiempo total")
    for yi, (c, t) in enumerate(zip(v["share_cases"], v["share_time"], strict=True)):
        ax.text(c + 0.003, y[yi] + h / 2, pct(c, 1), va="center", fontsize=8, color=INK)
        ax.text(t + 0.003, y[yi] - h / 2, pct(t, 1), va="center", fontsize=8, color=MUTED)
    ax.set_yticks(y, [_variant_label(x) for x in v["variant"]], fontsize=8.5)
    ax.xaxis.set_major_formatter(lambda x, _: pct(x))
    _hbar_axes(ax)
    ax.legend(loc="lower right")
    titles(
        ax,
        f"{num(s['variants'])} variantes, pero 10 cubren el {pct(s['top10_share_cases'])} de los "
        "ítems del flujo principal",
        "3-way, factura antes de la recepción: participación de cada variante en los ítems y en el "
        "tiempo total (suma de duraciones)",
    )
    return save(fig, "01_variantes_flujo_principal.png")


# Node positions of the main-flow DFG (data coordinates, equal aspect).
_DFG_POS = {
    "Create Purchase Requisition Item": (0.0, 1.7),
    "Create Purchase Order Item": (0.0, 0.0),
    "Delete Purchase Order Item": (0.0, -1.7),
    "Receive Order Confirmation": (2.6, 1.7),
    "Change Quantity": (2.6, -1.7),
    "Change Price": (5.8, -1.7),
    "Record Goods Receipt": (4.6, 0.0),
    "Record Invoice Receipt": (8.2, 0.0),
    "Remove Payment Block": (10.2, 1.7),
    "Clear Invoice": (12.4, 0.0),
}
# Curvature (matplotlib arc3 rad) and label position along the edge (0 = source, 1 = target).
_DFG_CURVE = {
    ("Create Purchase Order Item", "Record Invoice Receipt"): -0.25,
    ("Record Invoice Receipt", "Record Goods Receipt"): 0.35,
    ("Record Goods Receipt", "Remove Payment Block"): -0.12,
}
_DFG_LABEL_AT = {
    ("Receive Order Confirmation", "Record Goods Receipt"): 0.65,
    ("Create Purchase Order Item", "Receive Order Confirmation"): 0.6,
    ("Create Purchase Order Item", "Change Price"): 0.55,
    ("Change Quantity", "Record Goods Receipt"): 0.7,
    ("Create Purchase Order Item", "Record Goods Receipt"): 0.45,
}


def _bezier(p0: tuple, p2: tuple, rad: float, t: float) -> tuple[float, float]:
    """Point at ``t`` on matplotlib's arc3 curve from ``p0`` to ``p2``."""
    (x0, y0), (x2, y2) = p0, p2
    cx, cy = (x0 + x2) / 2 + rad * (y2 - y0), (y0 + y2) / 2 - rad * (x2 - x0)
    u = 1 - t
    return (u * u * x0 + 2 * u * t * cx + t * t * x2, u * u * y0 + 2 * u * t * cy + t * t * y2)


def _edge_path(p0: tuple, p2: tuple, rad: float, box0, box2) -> MplPath:
    """Curve from ``p0`` to ``p2`` cut where it leaves the source box and enters the target box."""
    t = np.linspace(0, 1, 201)
    pts = np.array([_bezier(p0, p2, rad, ti) for ti in t])

    def inside(box, xy: np.ndarray) -> np.ndarray:
        x, y = xy[:, 0], xy[:, 1]
        return (x >= box.x0) & (x <= box.x1) & (y >= box.y0) & (y <= box.y1)

    out0 = np.flatnonzero(~inside(box0, pts))
    out2 = np.flatnonzero(~inside(box2, pts))
    return MplPath(pts[out0[0] : out2[-1] + 1])


def dfg_figure(res: MiningResults, min_transitions: int = 4500) -> Path:
    edges = res.dfg[
        res.dfg["src"].isin(_DFG_POS)
        & res.dfg["dst"].isin(_DFG_POS)
        & (res.dfg["src"] != res.dfg["dst"])
        & (res.dfg["transitions"] >= min_transitions)
    ]
    top_wait = set(map(tuple, res.bottlenecks.head(2)[["src", "dst"]].to_numpy()))
    inflow = res.dfg.groupby("dst")["transitions"].sum()

    fig, ax = plt.subplots(figsize=(14, 6.4))
    ax.set_xlim(-1.0, 13.4)
    ax.set_ylim(-2.25, 2.25)
    ax.set_aspect("equal")
    ax.axis("off")
    nodes = {}
    for act, (x, y) in _DFG_POS.items():
        label = f"{activity_label(act)}\n{num(inflow.get(act, 0) / 1000, 1)} mil eventos"
        nodes[act] = ax.text(
            x,
            y,
            label,
            ha="center",
            va="center",
            fontsize=8.5,
            color=INK,
            zorder=3,
            bbox={"boxstyle": "round,pad=0.45", "fc": "white", "ec": MUTED, "lw": 1},
        )
    fig.canvas.draw()
    to_data = ax.transData.inverted()
    boxes = {
        a: t.get_bbox_patch().get_window_extent().transformed(to_data).expanded(1.04, 1.12)
        for a, t in nodes.items()
    }
    wmax = edges["transitions"].max()
    for e in edges.itertuples():
        key = (e.src, e.dst)
        hot = key in top_wait
        rad = _DFG_CURVE.get(key, 0.0)
        arrow = FancyArrowPatch(
            path=_edge_path(_DFG_POS[e.src], _DFG_POS[e.dst], rad, boxes[e.src], boxes[e.dst]),
            arrowstyle="-|>,head_length=0.55,head_width=0.28",
            mutation_scale=11,
            lw=0.8 + 4.5 * np.sqrt(e.transitions / wmax),
            color=ORANGE if hot else "#8fb8e8",
            zorder=2,
        )
        ax.add_patch(arrow)
        mx, my = _bezier(_DFG_POS[e.src], _DFG_POS[e.dst], rad, _DFG_LABEL_AT.get(key, 0.5))
        ax.text(
            mx,
            my,
            f"{num(e.transitions / 1000, 1)} mil · {num(e.median_days, 1)} d",
            ha="center",
            va="center",
            fontsize=7.5,
            color=INK if hot else MUTED,
            zorder=4,
            bbox={"boxstyle": "round,pad=0.15", "fc": "white", "ec": "none", "alpha": 0.9},
        )
    titles(
        ax,
        "Registrar y pagar la factura concentra la mayor espera del flujo principal",
        f"Grafo de seguimiento directo, 3-way con factura antes de la recepción (log completo). "
        f"Arcos con ≥ {num(min_transitions)} transiciones: transiciones · mediana de espera.\n"
        "En naranja, los 2 arcos con más días-ítem de espera acumulada. "
        "No se dibujan las repeticiones de una misma actividad.",
    )
    return save(fig, "02_dfg_flujo_principal.png")


def bottlenecks_figure(res: MiningResults, top: int = 8) -> Path:
    b = res.bottlenecks.head(top)
    pairs = zip(b["src"], b["dst"], strict=True)
    labels = [f"{SHORT.get(s, s)} → {SHORT.get(d, d)}" for s, d in pairs]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    y = np.arange(len(b))[::-1]
    colors = [ORANGE if i < 2 else BLUE for i in range(len(b))]
    ax.barh(y, b["total_days"] / 1e6, height=0.62, color=colors)
    for yi, r in zip(y, b.itertuples(), strict=True):
        ax.text(
            r.total_days / 1e6 + 0.05,
            yi,
            f"{pct(r.share_total_days)} · mediana {num(r.median_days, 1)} d · "
            f"{num(r.transitions / 1000, 0)} mil",
            va="center",
            fontsize=8.5,
            color=INK,
        )
    ax.set_yticks(y, labels)
    ax.set_xlabel("Millones de días-ítem de espera acumulada")
    ax.xaxis.set_major_formatter(lambda x, _: num(x, 0))
    ax.set_xlim(0, b["total_days"].max() / 1e6 * 1.45)
    _hbar_axes(ax)
    share2 = b["share_total_days"].head(2).sum()
    titles(
        ax,
        f"Dos transiciones explican el {pct(share2)} de la espera del flujo principal",
        "Espera acumulada por transición (log completo): % del total · mediana por transición · "
        "transiciones",
    )
    return save(fig, "03_cuellos_de_botella.png")


def conformance_figure(res: MiningResults) -> Path:
    c = res.conformance.sort_values("conforming_share")
    fig, ax = plt.subplots(figsize=(9, 3.6))
    y = np.arange(len(c))
    ax.barh(y, c["conforming_share"], height=0.6, color=BLUE)
    ax.errorbar(
        c["conforming_share"],
        y,
        xerr=[c["conforming_share"] - c["ci95_low"], c["ci95_high"] - c["conforming_share"]],
        fmt="none",
        ecolor=INK,
        elinewidth=1,
        capsize=3,
    )
    for yi, r in zip(y, c.itertuples(), strict=True):
        ax.text(
            r.ci95_high + 0.015,
            yi,
            f"{pct(r.conforming_share)}  "
            f"(n = {num(r.sample_items)} de {num(r.population_mature_items)})",
            va="center",
            fontsize=8.5,
            color=INK,
        )
    ax.set_yticks(y, [flow_label(f) for f in c["flow"]])
    ax.set_xlim(0, 1.25)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
    ax.xaxis.set_major_formatter(lambda x, _: pct(x))
    _hbar_axes(ax)
    titles(
        ax,
        "El 2-way casi nunca sigue el flujo esperado; el flujo principal, 3 de cada 4 veces",
        "% de ítems maduros que siguen el modelo esperado de su flujo (muestra estratificada por "
        "flujo, IC 95 % de Wilson)",
    )
    return save(fig, "04_conformidad_por_flujo.png")


def deviations_figure(res: MiningResults, top: int = 6) -> Path:
    flows = [MAIN_FLOW, "3-way match, invoice after GR"]
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.0), sharex=True)
    xmax = res.deviations[res.deviations["flow"].isin(flows)]["share_sample"].max()
    for ax, flow in zip(axes, flows, strict=True):
        d = res.deviations[res.deviations["flow"] == flow].head(top)
        y = np.arange(len(d))[::-1]
        ax.barh(y, d["share_sample"], height=0.6, color=BLUE)
        for yi, s in zip(y, d["share_sample"], strict=True):
            ax.text(s + 0.004, yi, pct(s, 1), va="center", fontsize=8.5, color=INK)
        short = d["deviation"].str.replace("Actividad fuera del modelo", "Fuera del modelo")
        wrapped = [textwrap.fill(x, 34) for x in short]
        ax.set_yticks(y, wrapped, fontsize=8.5)
        ax.set_xlim(0, xmax * 1.25)
        ax.xaxis.set_major_formatter(lambda x, _: pct(x))
        _hbar_axes(ax)
        ax.set_title(flow_label(flow), fontsize=10, loc="left", color=INK)
    fig.suptitle(
        "Las desviaciones más comunes: ítems que no terminan y cambios de precio o cantidad",
        x=0.01,
        ha="left",
        fontsize=12,
        fontweight="bold",
        color=INK,
    )
    fig.text(
        0.01,
        0.885,
        "% de los ítems de la muestra con cada desviación (un ítem puede tener varias). "
        "Fuera del modelo: actividad que el flujo esperado no contempla.",
        color=MUTED,
        fontsize=9,
    )
    fig.subplots_adjust(top=0.76, bottom=0.08, left=0.15, right=0.98, wspace=0.55)
    return save(fig, "05_desviaciones_principales.png")


def rework_figure(res: MiningResults) -> Path:
    r = res.rework_cycle[res.rework_cycle["flow"] != "2-way match"]
    pivot = r.pivot(index="flow", columns="rework", values="cycle_median_days")
    n = r.pivot(index="flow", columns="rework", values="paid_items")
    order = [MAIN_FLOW, "3-way match, invoice after GR"]
    fig, ax = plt.subplots(figsize=(9.5, 3.6))
    y = np.arange(len(order))[::-1]
    h = 0.36
    series = ((0, BLUE, "Sin retrabajo"), (1, ORANGE, "Con retrabajo"))
    for k, (col, color, name) in enumerate(series):
        vals = pivot.loc[order, col].to_numpy()
        pos = y + (h / 2 if k == 0 else -h / 2)
        ax.barh(pos, vals, height=h - 0.04, color=color, label=name)
        for p, v, cnt in zip(pos, vals, n.loc[order, col], strict=True):
            ax.text(v + 1, p, f"{num(v, 0)} d  (n = {num(cnt)})", va="center", fontsize=8.5)
    ax.set_yticks(y, [flow_label(f) for f in order])
    ax.set_xlabel("Mediana del ciclo, días (creación del ítem → primer pago)")
    ax.set_xlim(0, pivot.to_numpy().max() * 1.6)
    _hbar_axes(ax)
    ax.legend(loc="lower right")
    main = pivot.loc[MAIN_FLOW]
    titles(
        ax,
        f"Con retrabajo, el ciclo del flujo principal se alarga {num(main[1] - main[0], 0)} días "
        "(mediana)",
        "Ítems pagados. Retrabajo: cambios de precio, cantidad o moneda, cancelaciones, bloqueos, "
        "reactivaciones.\nSin 2-way: solo 14 ítems pagados con retrabajo.",
    )
    return save(fig, "06_retrabajo_ciclo.png")


def make_all(res: MiningResults) -> list[Path]:
    setup()
    return [
        variants_figure(res),
        dfg_figure(res),
        bottlenecks_figure(res),
        conformance_figure(res),
        deviations_figure(res),
        rework_figure(res),
    ]
