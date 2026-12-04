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
from dataclasses import dataclass, field, replace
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


@dataclass(frozen=True)
class GoalCap:
    """The §11 approximation of D4: plan for every open request but at most ``max_chores``
    chores, those due within ``window`` seconds, nearest due first (the nearest one alone if none
    is due that soon, so that the robot is never idle while a chore is open). If that search runs
    out of budget, it is retried with the nearest chore alone. Chores left out are still open at
    the plan's end, which the after-plan term ignores (D4, §6.3). Off unless configured."""

    max_chores: int = 3
    window: float = 2700.0

    def chores(self, sys: SysState) -> list:
        open_chores = sorted((j for j in sys.open_tasks if j.kind is None), key=lambda j: (j.due, j.id))
        near = [j for j in open_chores if j.due <= sys.t + self.window][: self.max_chores]
        return near or open_chores[:1]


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
    end_bound: Callable[[SysState, float], float] | None = None
    """A lower bound on Φ(goal, t_i): goals are then priced lazily (§8; exact)."""
    goal_cap: GoalCap | None = None
    """Plan for a subset of the open tasks (§11, D4). None: every open task, as the spec says."""
    prepare: Callable[[SysState], None] | None = None
    """Called with the decision state before searching (builds per-root heuristic data)."""
    lifo: bool = False
    """Ties in f go to the newest node. J is unchanged; among equal-J plans another may be
    chosen, so this is off by default for the plan search (nested V*_∅ searches always use it)."""

    def space(self, sys: SysState) -> DeterministicSpace:
        t_i = sys.t
        h = self.heuristic
        eb = self.end_bound
        return DeterministicSpace(
            sys,
            step_cost=self.objective.step_cost,
            end_term=lambda n: self.objective.end_term(n, t_i),
            h=None if h is None else (lambda n: h(n, t_i)),
            wait_cost=self.objective.wait_cost if self.dominance else None,
            invariant_after_goal=self.objective.step_cost.pricing == "none",
            dominance_rule=self.dominance_rule,
            end_bound=None if eb is None else (lambda n: eb(n, t_i)),
        )

    def plan(self, sys: SysState) -> PlanResult:
        if self.prepare is not None:
            self.prepare(sys)
        if self.goal_cap is None:
            return self._search(sys)
        requests = [j for j in sys.open_tasks if j.kind is not None]
        chores = self.goal_cap.chores(sys)
        n_chores = sum(1 for j in sys.open_tasks if j.kind is None)
        result = self._search(replace(sys, open_tasks=frozenset(requests + chores)))
        result.stats.update(capped_out=n_chores - len(chores), retried=False)
        if result.exhausted and len(chores) > 1:
            retry = self._search(replace(sys, open_tasks=frozenset(requests + chores[:1])))
            retry.stats.update(capped_out=n_chores - 1, retried=True,
                               first_expanded=result.stats["expanded"])
            result = retry
        return result

    def _search(self, sys: SysState) -> PlanResult:
        space = self.space(sys)
        res = astar(space, sys, budget=self.budget, epsilon=self.epsilon, lifo=self.lifo)
        stats = {"expanded": res.expanded, "generated": res.generated, "pruned": res.pruned,
                 "dominated": space.stats["dominated"], "phi_evaluated": res.evaluated}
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
    goal_cap: GoalCap | None = None
    """§11's approximation of D4 (see ``GoalCap``); None plans for every open task."""
    lifo: bool = False
    """Newest-first tie order in the plan search (``Planner.lifo``)."""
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
        h = eb = prep = None
        if self.use_heuristic:
            mh = ModelHeuristic(self.problem, self.rates, f)
            h = mh.for_objective(pricing, end, c, self.epsilon)
            eb = mh.end_bound(end)
            if pricing == "delta" or end != "none":
                prep = mh.prepare
        return Planner(name, Objective(step, term), self.budget, self.epsilon, h, self.dominance,
                       self.dominance_rule, eb, self.goal_cap, prep, self.lifo)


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
