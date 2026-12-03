"""Model-derived admissible heuristics (§8), from operators and goals only.

**Relaxed earliest times.** A temporal relaxation (h_max with durations): every fluent of F holds
at t; a pending effect's fluents at its time; an action can start once all its positive
preconditions hold, and adds each effect's fluents d_a(e) later. Deletes, negative preconditions
and the robot's serialization are ignored. By induction over any real schedule, no fluent becomes
true earlier than its relaxed time, so a task's completion C_j is at least the latest relaxed time
of its goal fluents (Def 2.2, 2.6).

**Lateness bound.** Σ_j max(0, EC_j − max(t, d_j)) <= the lateness still to accrue (Def 4.4).

**Arrival bound.** Every Δ_k (in-plan or after the plan) is at least β_k, the least time any
achiever needs to add the request's goal (its own wait; the other tasks cost no less with it, §5).
So the arrival pricing still to come is at least Σ_k Λ̂_k(t, E) max(0, β_k − f_k) for IA-AP, and
End-AP's and Keep-Free's Φ at least Σ_k Λ̂_k(t_i, E) max(0, β_k − f_k).

The heuristic is 0 at goals.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from railroad.core import Action, Fluent

from ..model import world as W
from ..model.problem import Problem
from ..model.rates import PiecewiseRate
from ..model.state import SysState
from ..model.task import hypothetical_name


@dataclass
class _Compiled:
    actions: tuple[Action, ...]
    pre: list[tuple[Fluent, ...]]
    effects: list[list[tuple[float, tuple[Fluent, ...]]]]
    by_pre: dict[Fluent, list[int]]


def _compile(actions: Sequence[Action]) -> _Compiled:
    pre: list[tuple[Fluent, ...]] = []
    effs: list[list[tuple[float, tuple[Fluent, ...]]]] = []
    by_pre: dict[Fluent, list[int]] = {}
    for i, a in enumerate(actions):
        pos, _neg = W.preconditions(a)
        pre.append(tuple(pos))
        effs.append([(float(e.time), tuple(f for f in e.resulting_fluents if not f.negated))
                     for e in a.effects])
        for f in pos:
            by_pre.setdefault(f, []).append(i)
    return _Compiled(tuple(actions), pre, effs, by_pre)


@dataclass
class RelaxedTimes:
    """Earliest relaxed times of fluents, compiled once per action set."""

    _compiled: dict[int, _Compiled] = field(default_factory=dict, repr=False)

    def compiled(self, actions: tuple[Action, ...]) -> _Compiled:
        c = self._compiled.get(id(actions))
        if c is None or c.actions is not actions:
            c = self._compiled[id(actions)] = _compile(actions)
        return c

    def earliest(self, sys: SysState, targets: frozenset[Fluent] | None = None) -> dict[Fluent, float]:
        """Relaxed earliest time of every reachable fluent (or until all ``targets`` are settled)."""
        c = self.compiled(sys.actions)
        est: dict[Fluent, float] = {}
        heap: list[tuple[float, int, Fluent]] = []
        n = 0
        for f in sys.fl:
            est[f] = sys.t
            heap.append((sys.t, n, f))
            n += 1
        for te, e in sys.world.upcoming_effects:
            for f in e.resulting_fluents:
                if not f.negated and te < est.get(f, math.inf):
                    est[f] = te
                    heap.append((te, n, f))
                    n += 1
        heapq.heapify(heap)
        missing = [len(p) for p in c.pre]
        done: set[Fluent] = set()
        remaining = set(targets) if targets is not None else None
        for i, p in enumerate(c.pre):
            if not p:
                for d, adds in c.effects[i]:
                    for f in adds:
                        if sys.t + d < est.get(f, math.inf):
                            est[f] = sys.t + d
                            heapq.heappush(heap, (sys.t + d, n, f))
                            n += 1
        while heap:
            tf, _n, f = heapq.heappop(heap)
            if f in done or tf > est[f]:
                continue
            done.add(f)
            if remaining is not None:
                remaining.discard(f)
                if not remaining:
                    break
            for i in c.by_pre.get(f, ()):
                missing[i] -= 1
                if missing[i] == 0:  # every precondition settled; f was the last, at tf
                    for d, adds in c.effects[i]:
                        for g in adds:
                            if tf + d < est.get(g, math.inf):
                                est[g] = tf + d
                                heapq.heappush(heap, (tf + d, n, g))
                                n += 1
        return est


@dataclass
class ModelHeuristic:
    """The admissible bounds of §8 for one problem, with the believed rates and floors."""

    problem: Problem
    rates: Mapping[str, PiecewiseRate] = field(default_factory=dict)
    floors: Mapping[str, float] = field(default_factory=dict)
    relaxed: RelaxedTimes = field(default_factory=RelaxedTimes)
    _beta: dict[str, float] = field(default_factory=dict, repr=False)

    def lateness_bound(self, sys: SysState) -> float:
        """Σ_j max(0, EC_j − max(t, d_j)), EC_j from relaxed earliest times."""
        if not sys.open_tasks:
            return 0.0
        targets = frozenset().union(*(j.goal for j in sys.open_tasks))
        est = self.relaxed.earliest(sys, targets)
        total = 0.0
        for j in sys.open_tasks:
            ec = max((est.get(f, math.inf) for f in j.goal), default=sys.t)
            if math.isinf(ec):
                return math.inf  # some goal fluent is unreachable: no plan completes j
            total += max(0.0, ec - max(sys.t, j.due))
        return total

    def beta(self, kind: str) -> float:
        """β_k: the least wait of a request of ``kind``, from any state (see the module doc)."""
        if kind not in self._beta:
            spec = self.problem.request_kind(kind)
            name = hypothetical_name(kind)
            arrival = spec.arrival_fluents(name)
            actions = (*self.problem.ground(), *self.problem.ground_for(name, spec.object_type))
            best = 0.0
            for f in spec.goal_fluents(name):
                if f in arrival:
                    continue
                times = [e.time for a in actions for e in a.effects if f in e.resulting_fluents]
                best = max(best, min(times, default=math.inf))
            self._beta[kind] = best
        return self._beta[kind]

    def arrival_bound(self, a: float, b: float) -> float:
        """Σ_k Λ̂_k(a, b) max(0, β_k − f_k)."""
        total = 0.0
        for kind in sorted(self.rates):
            gap = self.beta(kind) - self.floors.get(kind, 0.0)
            if gap > 0:
                total += self.rates[kind].integral(a, b) * gap
        return total

    # ------------------------------------------------------------------ per objective

    def for_values(self, sys: SysState) -> float:
        """For V*_∅ (Def 5.1): the lateness bound."""
        return self.lateness_bound(sys)

    def for_objective(self, pricing: str, end: str, c: float = 0.0):
        """h(n, t_i) for the planner with this step-cost pricing and end term (§7)."""

        def h(n: SysState, t_i: float) -> float:
            if not n.open_tasks:
                return 0.0
            total = self.lateness_bound(n)
            if pricing == "delta":
                total += self.arrival_bound(n.t, n.problem.E)
            elif end == "vap":
                total += self.arrival_bound(t_i, n.problem.E)
            if pricing == "keep_free" and not n.free:
                total += c * sum(r.integral(n.t, W.free_time(n.world)) for r in self.rates.values())
            return total

        return h
