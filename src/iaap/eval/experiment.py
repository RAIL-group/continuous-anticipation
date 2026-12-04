"""Planners × worlds, in parallel, every planner on the same worlds (common random numbers, §9).

Robustness runs (§9) are the same experiment with ``duration_noise`` (durations ±x in the world,
nominal in the planners) or ``true_rate_scale`` (the world's λ = scale·λ̂).
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path

from ..exact.vi import PiStar, solve
from ..model.problem import Problem
from ..planning.values import DEFAULT_BUDGET
from ..planning.planners import (
    DEFAULT_EPSILON,
    GoalCap,
    HindsightOracle,
    PlannerConfig,
    end_ap,
    ia_ap,
    keep_free,
    myopic,
)
from ..sim.runner import PlannerLike, run_episode
from ..sim.worlds import World

PLANNERS = ("oracle", "myopic", "end-ap", "keep-free", "ia-ap", "pi-star")


@dataclass(frozen=True)
class Job:
    problem: str
    planner: str
    seed: int
    mode: str = "every_epoch"
    duration_noise: float = 0.0
    true_rate_scale: float = 1.0
    keep_free_c: float = 1.0
    pi_star_dt: float = 10.0
    budget: int | None = DEFAULT_BUDGET
    """Node expansions per search; running out is counted in ``Row.exhaustions`` (§8)."""
    goal_cap: bool = False
    """§11's approximation of D4 (``GoalCap`` with its defaults)."""
    lifo: bool = False
    """Newest-first ties in the plan search (J unchanged; may pick another equal-J plan)."""
    epsilon: float = DEFAULT_EPSILON
    """Weight of the §5 robot-time tie-break. 0 turns it off; the plan's cost does not depend on
    it (§5), but on a large zero-cost plateau the tie-break makes A* search the whole plateau."""


@dataclass
class Row:
    problem: str
    planner: str
    seed: int
    mode: str
    duration_noise: float
    true_rate_scale: float
    cost_s: float
    capped: bool
    R_s: float
    R_share: float
    exhaustions: int
    busy_time: float
    end_time: float
    n_tasks: int
    n_decisions: int
    wall_s: float


@cache
def _problem(path: str) -> Problem:
    return Problem.load(path)


@cache
def _pi_star_solution(path: str, dt: float):
    return solve(_problem(path), dt)


def world_for(job: Job) -> World:
    p = _problem(job.problem)
    rates = {k: r.scaled(job.true_rate_scale) for k, r in p.rates().items()}
    return World.draw(p, job.seed, job.duration_noise, rates)


def planner_for(job: Job, world: World) -> PlannerLike:
    p = _problem(job.problem)
    cfg = PlannerConfig(p, use_heuristic=True, dominance=True, epsilon=job.epsilon,
                        budget=job.budget, goal_cap=GoalCap() if job.goal_cap else None,
                        lifo=job.lifo)
    if job.planner == "oracle":
        return HindsightOracle(world.arrivals, [c for c in p.chores if c.release > 0], world.actual,
                               budget=job.budget, epsilon=job.epsilon)
    if job.planner == "myopic":
        return myopic(cfg)
    if job.planner == "end-ap":
        return end_ap(cfg)
    if job.planner == "keep-free":
        return keep_free(cfg, job.keep_free_c)
    if job.planner == "ia-ap":
        return ia_ap(cfg)
    if job.planner == "pi-star":
        return PiStar(_pi_star_solution(job.problem, job.pi_star_dt), ia_ap(cfg))
    raise ValueError(f"unknown planner {job.planner!r}; choose from {PLANNERS}")


def run_job(job: Job) -> Row:
    world = world_for(job)  # drawn from the seed alone, before any planner runs
    start = time.perf_counter()
    log = run_episode(_problem(job.problem), world, planner_for(job, world), job.mode)
    return Row(job.problem, job.planner, job.seed, job.mode, job.duration_noise, job.true_rate_scale,
               log.total_cost, log.capped, log.R, log.R_share, log.exhaustions, log.busy_time,
               log.end_time, len(log.tasks), len(log.decisions), time.perf_counter() - start)


def run(jobs: list[Job], workers: int = 1) -> list[Row]:
    """Run every job; rows come back in job order whatever the parallelism."""
    if workers <= 1:
        return [run_job(j) for j in jobs]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(run_job, jobs, chunksize=1))


def tune_keep_free(problem: str, cs: list[float], seeds: range, workers: int = 1, **kw) -> float:
    """Keep-Free's c with the least mean cost on ``seeds`` (§9: tuned on separate worlds)."""
    best_c, best = cs[0], float("inf")
    for c in cs:
        rows = run([Job(problem, "keep-free", s, keep_free_c=c, **kw) for s in seeds], workers)
        mean = sum(r.cost_s for r in rows) / len(rows)
        if mean < best:
            best_c, best = c, mean
    return best_c


def experiment(problem: str, planners: list[str], seeds: range, tune_seeds: range, cs: list[float],
               workers: int = 1, **kw) -> list[Row]:
    if set(seeds) & set(tune_seeds):
        raise ValueError("Keep-Free's c must be tuned on worlds disjoint from the test worlds")
    c = tune_keep_free(problem, cs, tune_seeds, workers, **kw) if "keep-free" in planners else 1.0
    jobs = [Job(problem, name, s, keep_free_c=c, **kw) for s in seeds for name in planners]
    return run(jobs, workers)


def main(argv: list[str] | None = None) -> None:
    from .report import write_report

    ap = argparse.ArgumentParser(description="Run planners × worlds and write CSV + Markdown (§9).")
    ap.add_argument("problem")
    ap.add_argument("--planners", default="oracle,myopic,end-ap,keep-free,ia-ap")
    ap.add_argument("--seeds", type=int, default=50)
    ap.add_argument("--tune-seeds", type=int, default=20)
    ap.add_argument("--cs", default="0.5,1,2,5,10")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--noise", type=float, default=0.0)
    ap.add_argument("--rate-scale", type=float, default=1.0)
    ap.add_argument("--mode", default="every_epoch")
    ap.add_argument("--epsilon", type=float, default=DEFAULT_EPSILON,
                    help="§5 robot-time tie-break weight; 0 turns it off")
    ap.add_argument("--budget", type=int, default=DEFAULT_BUDGET,
                    help="node expansions per search; budget-outs are reported per planner")
    ap.add_argument("--goal-cap", action="store_true",
                    help="plan for requests plus at most 3 chores due within 45 min (§11, D4)")
    ap.add_argument("--lifo", action="store_true",
                    help="newest-first ties in the plan search (same J; much faster with --epsilon 0)")
    ap.add_argument("--out", default="results")
    a = ap.parse_args(argv)
    rows = experiment(a.problem, a.planners.split(","), range(a.seeds),
                      range(100_000, 100_000 + a.tune_seeds), [float(x) for x in a.cs.split(",")],
                      a.workers, duration_noise=a.noise, true_rate_scale=a.rate_scale, mode=a.mode,
                      epsilon=a.epsilon, budget=a.budget, goal_cap=a.goal_cap,
                      lifo=a.lifo)
    write_report(rows, Path(a.out))


def rows_as_dicts(rows: list[Row]) -> list[dict]:
    return [asdict(r) for r in rows]


if __name__ == "__main__":
    main()
