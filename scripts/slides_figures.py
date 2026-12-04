"""Figures for the Dec 2026 group-meeting slides (results/slides/figures/*.png).

Inputs, all produced by earlier runs:
  results/slides/household_plans.json   Δ_k along two household plans at 7:00 (price_plans run)
  results/slides/toy_*/episodes.csv     python -m iaap.eval.experiment ... --seeds 20
  results/m12_speedup.md                (numbers copied below)
Household root search times are from the 7:00 decision runs reported in the session notes.

Usage: uv run python scripts/slides_figures.py
"""

from __future__ import annotations

import csv
import json
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "results/slides/figures"
OUT.mkdir(parents=True, exist_ok=True)

INK, MUTED, GRID = "222222", "6B6B6B", "E4E1E6"
COL = {  # one color per planner, used on every chart
    "myopic": "9A9A9A",
    "keep-free": "D4A72C",
    "end-ap": "2E7D4F",
    "ia-ap": "A3326B",
    "oracle": "3E3550",
}
LABEL = {"myopic": "Myopic", "keep-free": "Keep-Free", "end-ap": "End-AP", "ia-ap": "IA-AP",
         "oracle": "Oracle"}
ORDER = ["myopic", "keep-free", "end-ap", "ia-ap", "oracle"]


def c(h: str) -> str:
    return "#" + h


plt.rcParams.update({
    "font.family": "Arial", "font.size": 13, "axes.edgecolor": c(MUTED), "axes.labelcolor": c(INK),
    "xtick.color": c(MUTED), "ytick.color": c(MUTED), "axes.spines.top": False,
    "axes.spines.right": False, "savefig.dpi": 220, "savefig.bbox": "tight",
})


def clock(sec: float) -> str:
    m = int(round(sec / 60))
    return f"7:{m:02d}" if m < 60 else f"8:{m - 60:02d}"


# ---------------------------------------------------------------- 1. the morning, as a timeline
def morning_timeline() -> None:
    from iaap.model.problem import Problem
    from iaap.sim.worlds import World

    p = Problem.load(ROOT / "domains/household/problems/morning.yaml")
    arrivals = World.draw(p, 6).arrivals
    plan = [("mix", 0, 120, True), ("griddle", 120, 600, True), ("plate", 600, 630, True),
            ("move", 630, 638, True), ("serve", 638, 648, True), ("move", 648, 656, True),
            ("wash dishes", 656, 1136, True)]
    fig, ax = plt.subplots(figsize=(11, 3.6))
    rows = {"robot (griddle plan)": 0, "water requests": 1, "chores": 2}
    # chores: release → due
    for name, r, d, y in [("pancakes", 0, 900, 2.12), ("dishes", 0, 3600, 1.88)]:
        ax.plot([r / 60, d / 60], [y, y], color=c(MUTED), lw=2)
        ax.plot(d / 60, y, marker="|", ms=16, mew=3, color=c(INK))
        ax.text(d / 60 + 0.6, y, f"{name} due {clock(d)}", va="center", fontsize=12, color=c(INK))
    for a in arrivals:
        col = COL["ia-ap"] if a.kind == "water-seat" else COL["end-ap"]
        ax.plot(a.time / 60, 1, marker="v", ms=13, color=c(col))
    first = arrivals[0]
    ax.text(first.time / 60, 1.25, "arrives mid-griddle:\nwaits until 7:10", ha="center", fontsize=11,
            color=c(COL["ia-ap"] if first.kind == "water-seat" else COL["end-ap"]))
    for name, t0, t1, busy in plan:
        ax.add_patch(Rectangle((t0 / 60, -0.18), (t1 - t0) / 60, 0.36, color=c(INK if busy else GRID),
                               alpha=0.85 if name in ("griddle", "wash dishes") else 0.45, lw=0))
        if t1 - t0 >= 120:
            ax.text((t0 + t1) / 120, 0, name, ha="center", va="center", color="white", fontsize=11)
    ax.set_yticks(list(rows.values()), list(rows.keys()))
    ax.set_ylim(-0.5, 2.5)
    ax.set_xlim(0, 62)
    ax.set_xticks(range(0, 61, 10), [clock(m * 60) for m in range(0, 61, 10)])
    ax.tick_params(axis="y", length=0, labelsize=13, labelcolor=c(INK))
    ax.spines["left"].set_visible(False)
    ax.grid(axis="x", color=c(GRID))
    ax.plot([], [], "v", color=c(COL["ia-ap"]), label="at the seat")
    ax.plot([], [], "v", color=c(COL["end-ap"]), label="at the table")
    ax.legend(loc="lower right", frameon=False, fontsize=11, title="Poisson, ~3.5/h",
              title_fontsize=11)
    fig.savefig(OUT / "fig1_morning_timeline.png")
    plt.close(fig)


# ---------------------------------------------------------------- 2. Δ along two plans
def delta_along_plans() -> None:
    d = json.loads((ROOT / "results/slides/household_plans.json").read_text())
    fig, ax = plt.subplots(figsize=(11, 4.2))
    styles = {"griddle": (COL["myopic"], "griddle first (myopic's plan)"),
              "glasses+griddle": (COL["ia-ap"], "set a glass at the seat, then griddle")}
    kind = "water-seat"
    for name, (col, lab) in styles.items():
        xs, ys = [], []
        for s in d["plans"][name]["segments"]:
            t0, t1 = s["t0"], s["t1"]
            if s["idle"]:
                xs += [t0, t1]
                ys += [s["d_start"][kind]] * 2
            else:  # committed: Δ(u) = (t1 − u) + Δ(end)  (Def 6.1 with κ first)
                xs += [t0, t1]
                ys += [(t1 - t0) + s["d_end"][kind], s["d_end"][kind]]
        ax.plot([x / 60 for x in xs], [y / 60 for y in ys], color=c(col), lw=2.4, label=lab)
        ax.fill_between([x / 60 for x in xs], [y / 60 for y in ys], color=c(col), alpha=0.10)
    ax.annotate("griddle: robot held 8 min,\nΔ = rest of the hold + service", xy=(4.5, 6.4),
                xytext=(5.2, 9.0), fontsize=11, color=c(MUTED), arrowprops={"arrowstyle": "-", "color": c(MUTED)})
    ax.annotate("wash dishes: held 8 min", xy=(15.5, 4.2), xytext=(13.6, 9.0), fontsize=11,
                color=c(MUTED), arrowprops={"arrowstyle": "-", "color": c(MUTED)})
    ax.set_xlabel("time since 7:00 (min)")
    ax.set_ylabel("Δ: extra lateness of one\nseat request (min)")
    ax.set_xlim(0, 21)
    ax.set_ylim(0, 10)
    ax.grid(axis="y", color=c(GRID))
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.30), ncol=2, fontsize=12)
    fig.savefig(OUT / "fig2_delta_along_plan.png")
    plt.close(fig)


# ---------------------------------------------------------------- 3. toy results
def toy_rows() -> dict[str, dict[str, tuple[float, float, float]]]:
    """toy → planner → (mean cost min, s.e., planning s per decision)."""
    out: dict[str, dict[str, tuple[float, float, float]]] = {}
    for toy in ("toy_oven", "toy_cups"):
        g: dict[str, list[dict]] = defaultdict(list)
        for r in csv.DictReader(open(ROOT / f"results/slides/{toy}/episodes.csv")):
            g[r["planner"]].append(r)
        out[toy] = {}
        for pl, rs in g.items():
            xs = [float(r["cost_min"]) for r in rs]
            wall = sum(float(r["wall_s"]) for r in rs) / sum(int(r["n_decisions"]) for r in rs)
            out[toy][pl] = (st.mean(xs), st.stdev(xs) / len(xs) ** 0.5, wall)
    return out


def toy_results(rows) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
    for ax, toy, title in zip(axes, ("toy_oven", "toy_cups"),
                              ("toy_oven: oven bakes while the robot is free",
                               "toy_cups: one clean glass, one dirty")):
        names = [n for n in ORDER if n in rows[toy]]
        m = [rows[toy][n][0] for n in names]
        se = [rows[toy][n][1] for n in names]
        ax.bar(range(len(names)), m, yerr=se, color=[c(COL[n]) for n in names], capsize=4,
               error_kw={"ecolor": c(MUTED)})
        for i, (v, e) in enumerate(zip(m, se)):
            ax.text(i, v + e + 0.12, f"{v:.2f}", ha="center", fontsize=11, color=c(INK))
        ax.set_xticks(range(len(names)), [LABEL[n] for n in names], fontsize=11)
        ax.set_title(title, fontsize=12, color=c(INK), loc="left")
        ax.grid(axis="y", color=c(GRID))
        ax.set_ylim(0, 7.8)
    axes[0].set_ylabel("lateness per episode (min)")
    fig.savefig(OUT / "fig3_toy_results.png")
    plt.close(fig)


# ---------------------------------------------------------------- 4. search time
HOUSEHOLD_ROOT = [  # 7:00 decision, goal cap on; (label, seconds, expansions, finished)
    ("Myopic", 0.2, 313, True),
    ("End-AP (before)", 27.6, 20000, False),
    ("End-AP (new Φ bound)", 0.1, 42, True),
    ("IA-AP", 844.0, 3000, False),
]


def search_time(rows) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.9), gridspec_kw={"width_ratios": [1, 1.25], "wspace": 0.55})
    ax = axes[0]
    names = ["myopic", "keep-free", "end-ap", "ia-ap"]
    vals = [rows["toy_oven"][n][2] * 1000 for n in names]
    ax.bar(range(4), vals, color=[c(COL[n]) for n in names])
    for i, v in enumerate(vals):
        ax.text(i, v * 1.15, f"{v:.0f} ms" if v >= 10 else f"{v:.0f} ms", ha="center", fontsize=11)
    ax.set_yscale("log")
    ax.set_ylim(0.5, 300)
    ax.set_xticks(range(4), [LABEL[n] for n in names], fontsize=11)
    ax.set_ylabel("planning time per decision")
    ax.set_title("toy_oven, 20 episodes", fontsize=12, loc="left", color=c(INK))
    ax = axes[1]
    cols = [COL["myopic"], COL["end-ap"], COL["end-ap"], COL["ia-ap"]]
    for i, (lab, sec, exp, ok) in enumerate(HOUSEHOLD_ROOT):
        ax.barh(i, sec, color=c(cols[i]), alpha=1.0 if ok else 0.45, hatch=None if ok else "//",
                edgecolor="white")
        ax.text(sec * 1.2, i, f"{sec:g} s · {exp:,} exp." + ("" if ok else " · no proof"),
                va="center", fontsize=11)
    ax.set_xscale("log")
    ax.set_xlim(0.05, 3e4)
    ax.set_yticks(range(4), [h[0] for h in HOUSEHOLD_ROOT], fontsize=11)
    ax.invert_yaxis()
    ax.set_xlabel("wall time for the 7:00 decision (s)")
    ax.set_title("household morning, one decision", fontsize=12, loc="left", color=c(INK))
    fig.savefig(OUT / "fig4_search_time.png")
    plt.close(fig)


# ---------------------------------------------------------------- 5. heuristic speed-up
M12 = [("toy_cups", "myopic", 1931, 1266), ("toy_cups", "end-ap", 2089, 1374),
       ("toy_cups", "ia-ap", 2185, 1512), ("toy_oven", "myopic", 9978, 114),
       ("toy_oven", "end-ap", 11995, 163), ("toy_oven", "ia-ap", 11515, 461)]


def heuristic_speedup() -> None:
    fig, ax = plt.subplots(figsize=(11, 3.6))
    xs = range(len(M12))
    ax.bar([x - 0.2 for x in xs], [r[2] for r in M12], width=0.4, color=c(GRID), label="h = 0")
    ax.bar([x + 0.2 for x in xs], [r[3] for r in M12], width=0.4, color=c(COL["ia-ap"]),
           label="model heuristic + dominance")
    for x, r in zip(xs, M12):
        ax.text(x + 0.2, r[3] * 1.15, f"{r[2] / r[3]:.0f}×", ha="center", fontsize=11)
    ax.set_yscale("log")
    ax.set_xticks(list(xs), [f"{LABEL[r[1]]}\n{r[0]}" for r in M12], fontsize=11)
    ax.set_ylabel("nodes expanded (6 roots)")
    ax.legend(frameon=False)
    fig.savefig(OUT / "fig5_heuristic_speedup.png")
    plt.close(fig)


# ---------------------------------------------------------------- 6. objective breakdown
def objective_breakdown() -> None:
    d = json.loads((ROOT / "results/slides/household_plans.json").read_text())
    plans = [("griddle", "griddle first"), ("glasses+griddle", "glass at seat,\nthen griddle")]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    labels, bottoms = [], []
    y = 0
    for key, lab in plans:
        comp = d["plans"][key]["components"]
        for pl, parts in (("end-ap", [("lateness", comp["lateness"]), ("Φ", comp["phi_end"])]),
                          ("ia-ap", [("lateness", comp["lateness"]), ("∫λΔ in plan", comp["in_plan"]),
                                     ("Φ", comp["phi_ia"])])):
            left = 0.0
            for part, v in parts:
                colr = {"lateness": INK, "Φ": COL["end-ap"], "∫λΔ in plan": COL["ia-ap"]}[part]
                ax.barh(y, v / 60, left=left, color=c(colr), alpha=0.9)
                left += v / 60
            ax.text(left + 0.08, y, f"{left:.2f}", va="center", fontsize=11)
            labels.append(f"{LABEL[pl]}: {lab}")
            bottoms.append(y)
            y += 1
        y += 0.5
    ax.set_yticks(bottoms, labels, fontsize=11)
    ax.invert_yaxis()
    ax.set_xlabel("J(p | ŝ) at 7:00 (min)")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=c(COL["ia-ap"]), label="∫λΔ during the plan"),
                       Patch(color=c(COL["end-ap"]), label="Φ after the plan")],
              frameon=False, loc="upper right", fontsize=11)
    ax.set_xlim(0, 7.5)
    fig.savefig(OUT / "fig6_objective_breakdown.png")
    plt.close(fig)


if __name__ == "__main__":
    rows = toy_rows()
    morning_timeline()
    delta_along_plans()
    toy_results(rows)
    search_time(rows)
    heuristic_speedup()
    objective_breakdown()
    json.dump(rows, open(OUT / "toy_rows.json", "w"), indent=1)
    print("\n".join(str(p) for p in sorted(OUT.glob("*.png"))))
