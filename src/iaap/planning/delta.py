"""The marginal request cost Δ, its idle form Δ^idle, floors, and the interruption rate D
(Def 6.1, Def 6.2, §6.3, §6.4).

Everything here is behind ``DeltaEstimator``, so a learned estimator can replace ``ExactDelta``.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Protocol

from ..model import world as W
from ..model.problem import Problem
from ..model.rates import PiecewiseRate
from ..model.state import SysState, sys_step
from .values import DEFAULT_BUDGET, HeuristicFn, optimal_value


class DeltaEstimator(Protocol):
    def marginal_cost(self, sys: SysState, kind: str) -> float:
        """Δ_k(ŝ), state-only form (Def 6.1)."""
        ...

    def idle_cost(self, sys: SysState, kind: str) -> float:
        """Δ^idle_k(s̄) = V*_∅((s, {k@t})) (§6.3); the open tasks of ``sys`` are ignored."""
        ...


@dataclass
class DeltaStats:
    searches: int = 0
    hits: int = 0
    exhausted: int = 0
    """Nested searches that ran out of budget: approximation failures (§8)."""

    @property
    def hit_rate(self) -> float:
        total = self.searches + self.hits
        return self.hits / total if total else 0.0


def value_key(sys: SysState) -> Hashable:
    """What V*_∅(ŝ) depends on under H1 (§2.4): the untimed world s̄, the open tasks with due
    times relative to t (clamped at 0: a task already past due costs the same to go whatever its
    due time, Def 5.1), and the objects present (they decide the action set)."""
    tasks = tuple(sorted((j.goal_strs(), max(0.0, round(j.due - sys.t, W.TIME_DIGITS)))
                         for j in sys.open_tasks))
    return (W.untimed_key(sys.world, sys.fl), tasks, sys.extra_objects)


@dataclass
class ExactDelta:
    """Δ by two searches, V*_∅(ŝ + k@t) − V*_∅(ŝ) (Def 6.1), with V*_∅ cached by ``value_key``."""

    budget: int | None = DEFAULT_BUDGET
    cache: bool = True
    h: HeuristicFn | None = None
    stats: DeltaStats = field(default_factory=DeltaStats)
    _values: dict[Hashable, float] = field(default_factory=dict, repr=False)

    def value(self, sys: SysState) -> float:
        """V*_∅(ŝ)."""
        if not sys.open_tasks:
            return 0.0
        key = value_key(sys) if self.cache else None
        if key is not None and key in self._values:
            self.stats.hits += 1
            return self._values[key]
        v, _plan, exhausted = optimal_value(sys, self.budget, h=self.h)
        self.stats.searches += 1
        self.stats.exhausted += int(exhausted)
        if key is not None:
            self._values[key] = v
        return v

    def marginal_cost(self, sys: SysState, kind: str) -> float:
        """Δ_k(ŝ) = V*_∅(ŝ + k@t) − V*_∅(ŝ) (Def 6.1, state-only form)."""
        return self.value(sys.with_request(kind)) - self.value(sys)

    def idle_cost(self, sys: SysState, kind: str) -> float:
        """Δ^idle_k(s̄) = V*_∅((s, {k@t})) (§6.3)."""
        return self.value(sys.without_tasks().with_request(kind))


def interruption_rate(
    sys: SysState,
    rates: Mapping[str, PiecewiseRate],
    estimator: DeltaEstimator,
    floors: Mapping[str, float] | None = None,
) -> float:
    """D(ŝ) = Σ_k λ̂_k(t) Δ_k(ŝ) (Def 6.2); with floors, Σ_k λ̂_k(t)(Δ_k(ŝ) − f_k) (§6.4)."""
    total = 0.0
    for kind in sorted(rates):
        lam = rates[kind].rate(sys.t)
        if lam > 0.0:
            total += lam * (estimator.marginal_cost(sys, kind) - (floors or {}).get(kind, 0.0))
    return total


def reachable_idle_states(problem: Problem, limit: int = 5000) -> list[SysState]:
    """The prepared states the floors are taken over (§6.4): every state the robot can reach from
    the initial world with nothing open and no arrivals, by actions and idle waits to the next
    pending effect, up to ``limit`` distinct untimed states, in breadth-first order. Only states
    where the robot is free are produced, since a request is priced from an epoch."""
    root = SysState(problem.init, frozenset(), problem.ground(), problem)
    seen = {W.untimed_key(root.world, root.fl)}
    queue = deque([root])
    out: list[SysState] = []
    while queue and len(out) < limit:
        n = queue.popleft()
        out.append(n)
        steps: list[W.Step] = list(W.applicable(n.world, n.actions, n.fl))
        nxt = W.next_event_time(n.world)
        if nxt is not None:
            steps.append(W.IdleWait(nxt))
        for step in steps:
            child = sys_step(n, step).sys
            k = W.untimed_key(child.world, child.fl)
            if k not in seen:
                seen.add(k)
                queue.append(child)
    return out


def floors(
    estimator: DeltaEstimator, states: Iterable[SysState], kinds: Iterable[str]
) -> dict[str, float]:
    """f_k = min over ``states`` of Δ^idle_k (§6.4): the best-case cost of serving one request of
    kind k. Use ``reachable_idle_states`` for the set unless there is a reason not to."""
    states = list(states)
    return {k: min(estimator.idle_cost(s, k) for s in states) for k in sorted(kinds)}
