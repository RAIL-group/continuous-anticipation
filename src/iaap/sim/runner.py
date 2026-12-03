"""The episode loop: epochs, replanning, the cap H (§4, §5, Def 4.2, D3, §9).

The planner sees only the system state (and its own λ̂), never the future arrivals; the hindsight
oracle is the one exception, by design.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any, Protocol

from railroad.core import Action

from ..model import world as W
from ..model.cost import lateness
from ..model.problem import Problem
from ..model.state import SysState, is_terminal, sys_step
from ..model.task import Task, make_request
from ..planning.values import cost_to_finish
from .worlds import World

MODES = ("every_epoch", "on_events")


class PlannerLike(Protocol):
    name: str

    def plan(self, sys: SysState) -> Any: ...


@dataclass
class Decision:
    t: float
    step: str
    replanned: bool


@dataclass
class TaskLog:
    id: str
    kind: str | None
    release: float
    due: float
    completion: float | None
    lateness: float


@dataclass
class EpisodeLog:
    planner: str
    seed: int
    mode: str
    tasks: list[TaskLog] = field(default_factory=list)
    total_cost: float = 0.0
    """Seconds (Def 4.2); reports convert to minutes."""
    decisions: list[Decision] = field(default_factory=list)
    searches: list[dict[str, Any]] = field(default_factory=list)
    exhaustions: int = 0
    capped: bool = False
    R: float = 0.0
    """Cost to finish charged at the cap (§9)."""
    R_exhausted: bool = False
    end_time: float = 0.0
    busy_time: float = 0.0
    """Robot time spent on actions (for utilization ρ, §9)."""

    @property
    def R_share(self) -> float:
        return self.R / self.total_cost if self.total_cost > 0 else 0.0

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


def run_episode(problem: Problem, world: World, planner: PlannerLike, mode: str = "every_epoch",
                budget_R: int | None = None) -> EpisodeLog:
    """Run one episode until D3's end, or the cap H = E + overtime."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    log = EpisodeLog(planner.name, world.seed, mode)
    tasks: dict[str, Task] = {}
    done: dict[str, float] = {}

    sys = SysState(problem.init, frozenset(), problem.ground(), problem)
    releases = sorted(problem.chores, key=lambda c: (c.release, c.id))
    arrivals = list(world.arrivals)
    now_rel = [c for c in releases if c.release <= 0.0]
    releases = [c for c in releases if c.release > 0.0]
    for c in now_rel:
        tasks[c.id] = c.task()
    sys = sys.release(now_rel)
    for c in now_rel:
        if c.id not in sys.task_ids():
            done[c.id] = 0.0
    while arrivals and arrivals[0].time <= 0.0:
        x = arrivals.pop(0)
        sys = sys.arrive(x.kind, x.name)
        task = next((j for j in sys.open_tasks if j.id == x.name), None)
        if task is not None:
            tasks[x.name] = task
        else:
            done[x.name] = 0.0

    plan: list[W.Step] = []
    event = True
    while True:
        if is_terminal(sys, releases) and not arrivals:
            break
        if sys.t >= problem.H:
            r_val, r_plan, r_exh = cost_to_finish(sys, budget_R)
            log.capped, log.R, log.R_exhausted = True, r_val, r_exh
            log.total_cost += r_val if math.isfinite(r_val) else 0.0
            t = sys.t
            for step in r_plan:  # each open task takes its completion in that plan (§9)
                res = sys_step(sys, step)
                for tid, c in res.completions.items():
                    done.setdefault(tid, c)
                sys = res.sys
                t = sys.t
            log.end_time = t
            break

        replanned = False
        if mode == "every_epoch" or event or not plan:
            result = planner.plan(sys)
            plan = list(result.plan)
            replanned = True
            stats = dict(getattr(result, "stats", {}) or {})
            stats["t"] = sys.t
            stats["J"] = result.J
            stats["exhausted"] = bool(result.exhausted)
            log.searches.append(stats)
            log.exhaustions += int(result.exhausted)
        step = plan.pop(0) if plan else None
        if isinstance(step, Action) and not W.is_applicable(step, sys.fl):
            raise RuntimeError(f"planner {planner.name} chose an inapplicable action {step.name}")

        future = [x.time for x in arrivals[:1]] + [c.release for c in releases[:1]] + [problem.E]
        if step is None or isinstance(step, W.IdleWait):
            nxt = W.next_event_time(sys.world, future)
            until = min(nxt, problem.H) if nxt is not None else problem.H
            if step is not None and step.until > sys.t:  # a planner may wait less than that
                until = min(until, step.until)
            real: W.Step = W.IdleWait(until)
            t1 = real.until  # type: ignore[union-attr]
            event = True  # the end of an idle wait is an event
        elif isinstance(step, W.Finish):
            raise RuntimeError("a decision epoch has a free robot; κ is never chosen there")
        else:
            real = world.actual(step)
            t1 = sys.t + W.busy_time(real)
            log.busy_time += t1 - sys.t
        new_arrivals = [x for x in arrivals if x.time <= t1]
        new_releases = [c for c in releases if c.release <= t1]
        arrivals = arrivals[len(new_arrivals):]
        releases = releases[len(new_releases):]
        if new_arrivals or new_releases:
            event = True
        elif not isinstance(real, W.IdleWait):
            event = False
        log.decisions.append(Decision(sys.t, step.name if step is not None else "(nothing)", replanned))
        res = sys_step(sys, real, new_arrivals, new_releases)
        for c in new_releases:
            tasks[c.id] = c.task()
        for x in new_arrivals:
            tasks[x.name] = make_request(problem, x.kind, x.time, x.name)[0]
        for tid, c in res.completions.items():
            done.setdefault(tid, c)
        log.total_cost += res.cost
        sys = res.sys
        log.end_time = sys.t

    for tid in sorted(tasks):
        j = tasks[tid]
        c = done.get(tid)
        log.tasks.append(TaskLog(tid, j.kind, j.release, j.due, c, lateness(j, c) if c is not None else math.inf))
    return log
