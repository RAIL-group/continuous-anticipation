"""Values with no arrivals: V^p_∅, V*_∅ and R (Def 5.1, Plans, D4, §9).

``DeterministicSpace`` is the search space of §8 over system states with no arrivals. Its step cost
and end term are parameters, so the planners of §7 reuse it; with the defaults (c(·;∅) and Φ = 0)
the optimal plan's cost is V*_∅.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass, field

from railroad.core import Action

from ..model import world as W
from ..model.state import StepResult, SysState, sys_step
from ..search.astar import SearchResult, astar

DEFAULT_BUDGET = 200_000
"""Node expansions per search; running out is recorded, never hidden (§8)."""

StepCostFn = Callable[[SysState, W.Step, StepResult], float]
EndTermFn = Callable[[SysState], float]
HeuristicFn = Callable[[SysState], float]
WaitCostFn = Callable[[SysState, float], float]
"""Cost of idling from a state until a later time: used by idle-slack dominance (§8)."""


class PlanError(RuntimeError):
    """A plan does not do what Def 5.1 requires of it."""


@dataclass
class DeterministicSpace:
    """Plans from ``root`` that complete every task open at the root (D4), with no arrivals.

    Successors: κ when the robot is committed (Def 5.1); otherwise every applicable action, plus
    an idle wait to the next known event (a pending effect, or E) (Def 2.5)."""

    root: SysState
    step_cost: StepCostFn | None = None
    end_term: EndTermFn | None = None
    h: HeuristicFn | None = None
    wait_cost: WaitCostFn | None = None
    """When set, idle-slack dominance (§8) is on; otherwise only exact duplicates (same key and
    same clock) are pruned."""
    dominance_rule: str = "safe"
    """"spec": §8 as written, t <= t' and g + ∫ wait cost <= g'. That assumes the earlier node can
    wait until any t', but ω only waits until the next event (Def 2.5), so it is unsound in
    general (docs/departures.md). "safe": the same test, only when t' is the earlier node's next
    event, so that waiting really turns it into the later node."""
    invariant_after_goal: bool = True
    """True when, once nothing is open, every later step costs 0 and Φ depends on s̄ only (no
    arrival pricing: c(·;∅), myopic, End-AP). Goal nodes are then merged on the untimed key s̄:
    their whole future is a function of s̄ under H1 (§2.4), so this is exact, not a dominance
    argument. Without it, End-AP's free continuation after the goal is an infinite space."""
    end_bound: EndTermFn | None = None
    """A lower bound on ``end_term``. When set, A* prices goals lazily (Φ only for goals that
    reach the front of the open list); the result is unchanged."""
    stats: dict[str, int] = field(default_factory=lambda: {"dominated": 0})

    def key(self, n: SysState) -> Hashable:
        """(F, Q at absolute times, open tasks); the clock is left out (§8). Goal nodes of an
        objective that is invariant after the goal are keyed by s̄ instead."""
        if self._invariant(n):
            return ("done", W.untimed_key(n.world, n.fl))
        return (W.dup_key(n.world, n.fl), n.task_ids())

    def _invariant(self, n: SysState) -> bool:
        """Nothing open, and either no arrival pricing or t >= E (λ̂ = 0 from E on): every later
        step costs 0 and Φ is a function of s̄."""
        return not n.open_tasks and (self.invariant_after_goal or n.t >= n.problem.E)

    def events(self, n: SysState) -> list[float]:
        return [n.problem.E]

    def successors(self, n: SysState) -> Iterable[tuple[W.Step, SysState, float]]:
        steps: list[W.Step]
        if not n.free:
            steps = [W.Finish()]
        else:
            steps = list(W.applicable(n.world, n.actions, n.fl))
            nxt = W.next_event_time(n.world, self.events(n))
            if nxt is not None:
                steps.append(W.IdleWait(nxt))
        for step in steps:
            r = sys_step(n, step)
            cost = r.cost if self.step_cost is None else self.step_cost(n, step, r)
            yield step, r.sys, cost

    def is_goal(self, n: SysState) -> bool:
        return not n.open_tasks

    def terminal_cost(self, n: SysState) -> float:
        return 0.0 if self.end_term is None else self.end_term(n)

    def terminal_bound(self, n: SysState) -> float | None:
        """A lower bound on Φ(n) for lazy pricing, or None to price n now."""
        return None if self.end_bound is None else self.end_bound(n)

    def heuristic(self, n: SysState) -> float:
        return 0.0 if self.h is None else self.h(n)

    def tiebreak(self, a: W.Step) -> float:
        """rt(a) (§5): b_a for an action, 0 for ω and κ (κ is forced, so it never breaks a tie)."""
        return W.busy_time(a) if isinstance(a, Action) else 0.0

    def dominates(self, a: tuple[SysState, float], b: tuple[SysState, float]) -> bool:
        (na, ga), (nb, gb) = a, b
        if abs(na.t - nb.t) <= 1e-9 or self._invariant(na):
            return ga <= gb
        if self.wait_cost is None or na.t > nb.t or not na.free:
            return False
        if ga > gb:
            return False
        if self.dominance_rule == "safe":
            nxt = W.next_event_time(na.world, self.events(na))
            if nxt is None or abs(nxt - nb.t) > 1e-9:
                return False
        if ga + self.wait_cost(na, nb.t) <= gb:
            self.stats["dominated"] += 1
            return True
        return False


def search(space: DeterministicSpace, budget: int | None = DEFAULT_BUDGET, epsilon: float = 0.0,
           lifo: bool = True) -> SearchResult[SysState, W.Step]:
    """A* on ``space``; ties in f go to the newest node (``lifo``), which leaves the value
    unchanged and dives through zero-cost plateaus instead of sweeping them."""
    return astar(space, space.root, budget=budget, epsilon=epsilon, lifo=lifo)


def plan_value(sys: SysState, plan: Sequence[W.Step]) -> float:
    """V^p_∅(ŝ) (Def 5.1, Plans): the cost of the plan's one trajectory with no arrivals. The plan
    must leave every task of ``sys`` done."""
    total = 0.0
    for step in plan:
        r = sys_step(sys, step)
        total += r.cost
        sys = r.sys
    if sys.open_tasks:
        raise PlanError(f"plan leaves {sorted(j.id for j in sys.open_tasks)} open (D4)")
    return total


def optimal_value(
    sys: SysState, budget: int | None = DEFAULT_BUDGET, h: HeuristicFn | None = None,
    wait_cost: WaitCostFn | None = None,
) -> tuple[float, list[W.Step], bool]:
    """V*_∅(ŝ) (Def 5.1) by A* with ĉ = c(·;∅) and Φ = 0: (value, plan, exhausted)."""
    if not sys.open_tasks:
        return 0.0, [], False
    res = search(DeterministicSpace(sys, h=h, wait_cost=wait_cost), budget)
    return res.cost, list(res.plan or []), res.exhausted


def cost_to_finish(sys: SysState, budget: int | None = DEFAULT_BUDGET) -> tuple[float, list[W.Step], bool]:
    """R(ŝ) = V*_∅(ŝ) (§9): what the open tasks would still cost from t under the best plan."""
    return optimal_value(sys, budget)
