"""Reports (§9): paired differences against End-AP, savings by load band, regret, failures.

Costs are seconds in the rows and minutes in every report (Def 3.3).
"""

from __future__ import annotations

import csv
import math
from collections import defaultdict
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np

from .experiment import Row

BASELINE = "end-ap"
ORACLE = "oracle"
EXACT = "pi-star"


def minutes(seconds: float) -> float:
    """Def 3.3: results are reported in minutes."""
    return seconds / 60.0


def _by(rows: list[Row]) -> dict[str, dict[int, Row]]:
    out: dict[str, dict[int, Row]] = defaultdict(dict)
    for r in rows:
        out[r.planner][r.seed] = r
    return out


def mean_se(x: np.ndarray) -> tuple[float, float]:
    if len(x) == 0:
        return math.nan, math.nan
    return float(x.mean()), float(x.std(ddof=1) / math.sqrt(len(x))) if len(x) > 1 else 0.0


def summary(rows: list[Row]) -> dict[str, dict]:
    """Per planner: cost, paired δ vs End-AP, regret vs oracle, gap to π*, by-load savings,
    and the failure counts that go next to every number."""
    by = _by(rows)
    base = by.get(BASELINE, {})
    rho = {s: r.busy_time / r.end_time if r.end_time > 0 else 0.0 for s, r in base.items()}
    bands = np.quantile(list(rho.values()), [1 / 3, 2 / 3]) if len(rho) >= 3 else None
    out: dict[str, dict] = {}
    for name in sorted(by):
        runs = by[name]
        seeds = sorted(runs)
        cost = np.array([minutes(runs[s].cost_s) for s in seeds])
        row: dict = {"n": len(seeds), "cost": mean_se(cost),
                     "exhaustions": sum(runs[s].exhaustions for s in seeds),
                     "cap_hits": sum(runs[s].capped for s in seeds),
                     "R_share": float(np.mean([runs[s].R_share for s in seeds])),
                     "wall_s": float(np.mean([runs[s].wall_s for s in seeds]))}
        common = [s for s in seeds if s in base]
        if common:
            d = np.array([minutes(base[s].cost_s - runs[s].cost_s) for s in common])
            row["delta_vs_end_ap"] = mean_se(d)
            row["delta_quantiles"] = [float(q) for q in np.quantile(d, [0.05, 0.25, 0.5, 0.75, 0.95])]
            if bands is not None:
                band_of = {s: int(np.searchsorted(bands, rho[s], side="right")) for s in common}
                row["delta_by_load"] = {
                    b: mean_se(np.array([minutes(base[s].cost_s - runs[s].cost_s) for s in common if band_of[s] == b]))
                    for b in (0, 1, 2)}
        for ref, label in ((ORACLE, "regret_vs_oracle"), (EXACT, "gap_to_pi_star")):
            if ref in by and ref != name:
                both = [s for s in seeds if s in by[ref]]
                row[label] = mean_se(np.array([minutes(runs[s].cost_s - by[ref][s].cost_s) for s in both]))
        out[name] = row
    if bands is not None:
        out["_load_bands"] = {"rho_cuts": [float(b) for b in bands]}
    return out


def _fmt(ms: tuple[float, float]) -> str:
    return f"{ms[0]:.2f} ± {ms[1]:.2f}"


def markdown(rows: list[Row]) -> str:
    s = summary(rows)
    lines = ["# Results", "", "Costs in minutes (Def 3.3); ± is one standard error over worlds. "
             "δ = cost(End-AP) − cost(planner), paired on the same worlds (positive: the planner saves).",
             "", "| planner | n | cost | δ vs End-AP | regret vs oracle | gap to π* | exhausted | capped | R share |",
             "|---|---|---|---|---|---|---|---|---|"]
    for name, r in s.items():
        if name.startswith("_"):
            continue
        lines.append("| " + " | ".join([
            name, str(r["n"]), _fmt(r["cost"]), _fmt(r["delta_vs_end_ap"]) if "delta_vs_end_ap" in r else "",
            _fmt(r["regret_vs_oracle"]) if "regret_vs_oracle" in r else "",
            _fmt(r["gap_to_pi_star"]) if "gap_to_pi_star" in r else "",
            str(r["exhaustions"]), str(r["cap_hits"]), f"{r['R_share']:.3f}"]) + " |")
    if "_load_bands" in s:
        cuts = s["_load_bands"]["rho_cuts"]
        lines += ["", f"## δ vs End-AP by load band (ρ under End-AP; cuts {cuts[0]:.3f}, {cuts[1]:.3f})", "",
                  "| planner | low | mid | high |", "|---|---|---|---|"]
        for name, r in s.items():
            if "delta_by_load" in r:
                lines.append(f"| {name} | " + " | ".join(_fmt(r["delta_by_load"][b]) for b in (0, 1, 2)) + " |")
    return "\n".join(lines) + "\n"


def write_report(rows: list[Row], out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    csv_path, md_path = out / "episodes.csv", out / "summary.md"
    with csv_path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[x.name for x in fields(Row)] + ["cost_min"])
        w.writeheader()
        for r in rows:
            w.writerow({**asdict(r), "cost_min": minutes(r.cost_s)})
    md_path.write_text(markdown(rows))
    return csv_path, md_path
