"""Household runs, with water requests split by whether they arrived during a hold.

The set-out glass is option A with the robot attending at the spot (domains/household/domain.py):
a request that arrives while the robot is committed (griddling, hand-washing, any action) waits
for the commitment to end even if a glass is waiting for it. That is where the model understates
a set-out glass, so the report shows the waits of those requests separately.

Usage:
    uv run python scripts/household_report.py [--problem PATH] [--planners myopic,end-ap]
        [--seeds 20] [--epsilon 1e-6] [--budget 3000] [--goal-cap] [--lifo] [--out results/household.md]

Costs are reported in minutes (Def 3.3).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from iaap.model.problem import Problem  # noqa: E402
from iaap.planning.planners import (  # noqa: E402
    DEFAULT_EPSILON,
    GoalCap,
    HindsightOracle,
    PlannerConfig,
    end_ap,
    ia_ap,
    keep_free,
    myopic,
)
from iaap.sim.runner import EpisodeLog, run_episode  # noqa: E402
from iaap.sim.worlds import World  # noqa: E402

IDLE = ("(wait", "(nothing")


@dataclass
class RequestRow:
    planner: str
    seed: int
    name: str
    arrival: float
    wait: float
    during_hold: bool
    from_glass: bool


def holds(log: EpisodeLog) -> list[tuple[float, float, str]]:
    """(start, end, step) of every action the robot committed to. Actions are not preempted, so
    the robot is free again at the next decision epoch."""
    out = []
    ds = log.decisions
    for i, d in enumerate(ds):
        if d.step.startswith(IDLE):
            continue
        end = ds[i + 1].t if i + 1 < len(ds) else log.end_time
        out.append((d.t, end, d.step))
    return out


def request_rows(log: EpisodeLog, planner: str, seed: int) -> list[RequestRow]:
    spans = holds(log)
    rows = []
    for task in log.tasks:
        if task.kind is None:
            continue
        busy = any(a < task.release < b for a, b, _ in spans)
        glass = any(step.startswith("attend-glass") and f" {task.id} " in f" {step} "
                    for _a, _b, step in spans)
        rows.append(RequestRow(planner, seed, task.id, task.release, task.lateness, busy, glass))
    return rows


def make(name: str, cfg: PlannerConfig, world: World, p: Problem):
    if name == "oracle":
        return HindsightOracle(world.arrivals, [c for c in p.chores if c.release > 0], world.actual,
                               budget=cfg.budget, epsilon=cfg.epsilon)
    if name.startswith("keep-free"):
        c = float(name.split("@")[1]) if "@" in name else 1.0
        return keep_free(cfg, c)
    return {"myopic": myopic, "end-ap": end_ap, "ia-ap": ia_ap}[name](cfg)


def fmt(xs: list[float]) -> str:
    if not xs:
        return "—"
    a = np.array(xs) / 60.0
    se = a.std(ddof=1) / np.sqrt(len(a)) if len(a) > 1 else 0.0
    return f"{a.mean():.2f} ± {se:.2f} (n={len(a)})"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--problem", default=str(ROOT / "domains/household/problems/morning.yaml"))
    ap.add_argument("--planners", default="myopic")
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--epsilon", type=float, default=DEFAULT_EPSILON)
    ap.add_argument("--lifo", action="store_true",
                    help="newest-first ties in the plan search (same J; much faster with --epsilon 0)")
    ap.add_argument("--goal-cap", action="store_true",
                    help="plan for requests plus at most 3 chores due within 45 min (§11, D4)")
    ap.add_argument("--budget", type=int, default=3000)
    ap.add_argument("--mode", default="every_epoch")
    ap.add_argument("--out", default=str(ROOT / "results/household.md"))
    a = ap.parse_args()

    p = Problem.load(a.problem)
    names = a.planners.split(",")
    totals: dict[str, list[float]] = {n: [] for n in names}
    chores: dict[str, dict[str, list[float]]] = {n: {} for n in names}
    exhaustions: dict[str, int] = {n: 0 for n in names}
    reqs: list[RequestRow] = []
    for seed in range(a.seeds):
        world = World.draw(p, seed)
        for name in names:
            cfg = PlannerConfig(p, use_heuristic=True, dominance=True, epsilon=a.epsilon,
                                budget=a.budget, goal_cap=GoalCap() if a.goal_cap else None,
                                lifo=a.lifo)
            log = run_episode(p, world, make(name, cfg, world, p), a.mode)
            totals[name].append(log.total_cost)
            exhaustions[name] += log.exhaustions
            for t in log.tasks:
                if t.kind is None:
                    chores[name].setdefault(t.id, []).append(t.lateness)
            reqs.extend(request_rows(log, name, seed))
            print(f"seed {seed:3d} {name:12s} cost {log.total_cost / 60:7.2f} min "
                  f"exhaustions {log.exhaustions}", flush=True)

    lines = [f"# Household: {Path(a.problem).name}", "",
             f"{a.seeds} worlds, every planner on the same worlds. Minutes, mean ± one standard error. "
             f"Search budget {a.budget}, tie-break ε = {a.epsilon:g}, mode {a.mode}, "
             f"goal cap {'on (§11, D4)' if a.goal_cap else 'off'}.", "",
             "A request is *during a hold* if it arrived while the robot was committed to an action. "
             "Those requests wait for the action to end even if a glass is set out for them "
             "(option A, robot attends at the spot), so their waits are where the model "
             "understates a set-out glass.", "",
             "| planner | total cost | " + " | ".join(f"{c} lateness" for c in
                                                     sorted({c for d in chores.values() for c in d}))
             + " | water wait, all | during a hold | not during a hold | from a set-out glass "
               "| budget exhaustions |",
             "|---|---|" + "---|" * (len({c for d in chores.values() for c in d}) + 5)]
    for name in names:
        mine = [r for r in reqs if r.planner == name]
        lines.append(
            f"| {name} | {fmt(totals[name])} | "
            + " | ".join(fmt(chores[name].get(c, [])) for c in
                         sorted({c for d in chores.values() for c in d}))
            + f" | {fmt([r.wait for r in mine])} | {fmt([r.wait for r in mine if r.during_hold])}"
            f" | {fmt([r.wait for r in mine if not r.during_hold])}"
            f" | {sum(r.from_glass for r in mine)} of {len(mine)} | {exhaustions[name]} |")
    lines += ["", "Total cost without the requests that arrived during a hold (the part of the cost "
              "option A can represent faithfully):", ""]
    for name in names:
        held = {(r.seed, r.name): r.wait for r in reqs if r.planner == name and r.during_hold}
        per_seed = [totals[name][s] - sum(w for (sd, _n), w in held.items() if sd == s)
                    for s in range(a.seeds)]
        lines.append(f"- {name}: {fmt(per_seed)}")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
