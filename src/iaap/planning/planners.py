"""The planners of §7 as named constructors that only choose a step cost and an end term, and the
hindsight oracle.

| planner | ĉ pricing | Φ |
|---|---|---|
| myopic | none | 0 |
| End-AP | none | V_AP over [t_i, E) |
| Keep-Free@c | c while committed | V_AP |
| IA-AP | Δ_k(ŝ_u) (integrand D) | after-plan Δ^idle over [T_p, E) |
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from railroad.core import Action

from ..model import world as W
from ..model.problem import Problem
from ..model.rates import PiecewiseRate
from ..model.state import Arrival, SysState, sys_step
from ..model.task import ChoreSpec
from ..search.astar import astar
from .heuristic import ModelHeuristic
from .delta import DeltaEstimator, ExactDelta, floors as compute_floors, reachable_idle_states
from .objective import EndTerm, Objective, StepCost
from .values import DEFAULT_BUDGET, DeterministicSpace

DEFAULT_EPSILON = 1e-6
"""Weight of the robot-time tie-break (§5)."""


@dataclass
class PlanResult:
    plan: list[W.Step]
    J: float
    exhausted: bool
    stats: dict[str, Any] = field(default_factory=dict)


@dataclass
class Planner:
    """Minimizes J(p | ŝ) over plans that complete every open task (§5, §7, §8)."""

    name: str
    objective: Objective
    budget: int | None = DEFAULT_BUDGET
    epsilon: float = DEFAULT_EPSILON
    heuristic: Callable[[SysState, float], float] | None = None
    """h(n, t_i), admissible for this objective (§8; M12). None means h = 0."""
    dominance: bool = False
    """Idle-slack dominance (§8; M12)."""
    dominance_rule: str = "safe"

    def space(self, sys: SysState) -> DeterministicSpace:
        t_i = sys.t
        h = self.heuristic
        return DeterministicSpace(
            sys,
            step_cost=self.objective.step_cost,
            end_term=lambda n: self.objective.end_term(n, t_i),
            h=None if h is None else (lambda n: h(n, t_i)),
            wait_cost=self.objective.wait_cost if self.dominance else None,
            invariant_after_goal=self.objective.step_cost.pricing == "none",
            dominance_rule=self.dominance_rule,
        )

    def plan(self, sys: SysState) -> PlanResult:
        space = self.space(sys)
        res = astar(space, sys, budget=self.budget, epsilon=self.epsilon)
        stats = {"expanded": res.expanded, "generated": res.generated, "pruned": res.pruned,
                 "dominated": space.stats["dominated"]}
        return PlanResult(list(res.plan or []), res.cost, res.exhausted, stats)


@dataclass
class PlannerConfig:
    """What the named constructors share: the believed rates λ̂, the Δ estimator and floors."""

    problem: Problem
    rates: Mapping[str, PiecewiseRate] | None = None
    estimator: DeltaEstimator | None = None
    use_floors: bool = False
    floor_values: Mapping[str, float] | None = None
    gl_points: int = 3
    midaction: str = "exact"
    budget: int | None = DEFAULT_BUDGET
    epsilon: float = DEFAULT_EPSILON
    use_heuristic: bool = False
    """The model-derived admissible heuristic of §8, in the plan search and in nested V*_∅."""
    dominance: bool = False
    """Idle-slack dominance (§8)."""
    dominance_rule: str = "safe"

    def __post_init__(self) -> None:
        if self.rates is None:
            self.rates = self.problem.rates()
        if self.estimator is None:
            h = ModelHeuristic(self.problem).for_values if self.use_heuristic else None
            self.estimator = ExactDelta(h=h)

    @property
    def floors(self) -> dict[str, float]:
        if not self.use_floors:
            return {}
        if self.floor_values is None:
            assert self.estimator is not None
            self.floor_values = compute_floors(
                self.estimator, reachable_idle_states(self.problem), [k.kind for k in self.problem.request_kinds])
        return dict(self.floor_values)

    def make(self, name: str, pricing: str, end: str, c: float = 0.0) -> Planner:
        assert self.rates is not None
        f = self.floors
        step = StepCost(pricing, self.rates, self.estimator, f, c, self.gl_points, self.midaction)
        term = EndTerm(end, self.rates, self.estimator, f)
        h = None
        if self.use_heuristic:
            h = ModelHeuristic(self.problem, self.rates, f).for_objective(pricing, end, c)
        return Planner(name, Objective(step, term), self.budget, self.epsilon, h, self.dominance,
                       self.dominance_rule)


def myopic(cfg: PlannerConfig) -> Planner:
    return cfg.make("myopic", "none", "none")


def end_ap(cfg: PlannerConfig) -> Planner:
    return cfg.make("end-ap", "none", "vap")


def keep_free(cfg: PlannerConfig, c: float) -> Planner:
    return cfg.make(f"keep-free@{c:g}", "keep_free", "vap", c)


def ia_ap(cfg: PlannerConfig) -> Planner:
    return cfg.make("ia-ap", "delta", "after_plan_idle")


# -------------------------------------------------------------------------------- the oracle


@dataclass(frozen=True, eq=False)
class OracleNode:
    sys: SysState
    next_arrival: int
    next_release: int


@dataclass
class OracleSpace:
    """The deterministic problem with every task known in advance (§7, hindsight oracle):
    arrivals and chore releases are events, and they join O at their times (Def 4.1)."""

    root: OracleNode
    arrivals: Sequence[Arrival]
    releases: Sequence[ChoreSpec]
    actual: Callable[[Action], Action]

    def key(self, n: OracleNode) -> Hashable:
        return (W.dup_key(n.sys.world, n.sys.fl), n.sys.task_ids(), n.next_arrival, n.next_release, n.sys.t)

    def successors(self, n: OracleNode) -> Iterable[tuple[W.Step, OracleNode, float]]:
        sys = n.sys
        future = [x.time for x in self.arrivals[n.next_arrival:]] + [c.release for c in self.releases[n.next_release:]]
        steps: list[W.Step]
        if not sys.free:
            steps = [W.Finish()]
        else:
            steps = list(W.applicable(sys.world, sys.actions, sys.fl))
            nxt = W.next_event_time(sys.world, [sys.problem.E, *future])
            if nxt is not None:
                steps.append(W.IdleWait(nxt))
        for step in steps:
            if isinstance(step, Action):
                real: W.Step = self.actual(step)
                t1 = sys.t + W.busy_time(real)  # type: ignore[arg-type]
            elif isinstance(step, W.IdleWait):
                real, t1 = step, step.until
            else:
                real, t1 = step, W.free_time(sys.world)
            ia, ir = n.next_arrival, n.next_release
            while ia < len(self.arrivals) and self.arrivals[ia].time <= t1:
                ia += 1
            while ir < len(self.releases) and self.releases[ir].release <= t1:
                ir += 1
            r = sys_step(sys, real, self.arrivals[n.next_arrival:ia], self.releases[n.next_release:ir])
            yield step, OracleNode(r.sys, ia, ir), r.cost

    def is_goal(self, n: OracleNode) -> bool:
        return not n.sys.open_tasks and n.next_arrival == len(self.arrivals) and n.next_release == len(self.releases)

    def terminal_cost(self, n: OracleNode) -> float:
        return 0.0

    def heuristic(self, n: OracleNode) -> float:
        return 0.0

    def tiebreak(self, a: W.Step) -> float:
        return W.busy_time(a) if isinstance(a, Action) else 0.0


@dataclass
class HindsightOracle:
    """Plans with every task known in advance (§7): a lower bound on J(π*) (§9). ``actual`` maps
    an action to the one the world really executes (duration noise, §9)."""

    arrivals: Sequence[Arrival]
    releases: Sequence[ChoreSpec] = ()
    actual: Callable[[Action], Action] = lambda a: a
    budget: int | None = DEFAULT_BUDGET
    epsilon: float = DEFAULT_EPSILON
    name: str = "oracle"

    def plan(self, sys: SysState) -> PlanResult:
        arrivals = sorted((x for x in self.arrivals if x.time > sys.t), key=lambda x: (x.time, x.name))
        releases = sorted((c for c in self.releases if c.release > sys.t), key=lambda c: (c.release, c.id))
        root = OracleNode(sys, 0, 0)
        res = astar(OracleSpace(root, arrivals, releases, self.actual), root, budget=self.budget,
                    epsilon=self.epsilon)
        return PlanResult(list(res.plan or []), res.cost, res.exhausted,
                          {"expanded": res.expanded, "generated": res.generated})
