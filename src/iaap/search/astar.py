"""Generic A* over a ``SearchSpace`` (§8), with the tie-break of §5 and a node budget.

A goal is expanded like any other node, and it also enters the open list as a *terminal* entry
with f = g + Φ. A plan is returned as optimal only when a terminal entry is popped. With an
admissible heuristic this is exact; when the heuristic is inconsistent, a node that is reached
more cheaply later is simply expanded again.

**Lazy Φ.** If the space has ``terminal_bound(node)`` (a lower bound on Φ), a goal's terminal
entry is first pushed with f = g + bound, and Φ itself is computed only when that entry reaches
the front; it is then pushed again with the exact Φ. A popped exact entry still has the least f in
the open list, so this is exact A*; Φ is evaluated only for goals that reach the front.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections.abc import Hashable
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from .space import SearchSpace

N = TypeVar("N")
A = TypeVar("A")

NEG_TOL = 1e-9
"""Step costs and Φ may be this far below zero (float noise); anything lower is an error."""


@dataclass
class _Rec(Generic[N, A]):
    node: N
    g: float  # search cost, includes ε·rt
    g_true: float  # cost without the tie-break
    parent: int
    action: A | None
    alive: bool = True


@dataclass
class SearchResult(Generic[N, A]):
    plan: list[A] | None
    cost: float
    """g + Φ of the returned plan, without the tie-break term; inf if none was found."""
    expanded: int
    generated: int
    exhausted: bool
    """The budget ran out: the plan (if any) is the best goal seen, not a proven optimum (§8)."""
    final: N | None = None
    nodes_by_key: dict[Hashable, list[tuple[N, float]]] = field(default_factory=dict)
    pruned: int = 0
    evaluated: int = 0
    """How many times Φ was computed."""


def astar(
    space: SearchSpace[N, A],
    root: N,
    budget: int | None = None,
    epsilon: float = 0.0,
    keep_nodes: bool = False,
    lifo: bool = False,
) -> SearchResult[N, A]:
    """``lifo``: among entries with equal f (and kind), take the newest first. Any tie order
    gives an optimal plan; newest-first dives through a plateau of equal f instead of sweeping it
    breadth-first."""
    if epsilon < 0:
        # A negative weight turns zero-cost cycles that use robot time into negative cycles.
        raise ValueError("epsilon must be >= 0; reverse the tie-break in tiebreak() instead")
    dominates = getattr(space, "dominates", None)

    def dom(a: _Rec[N, A], b_node: N, b_g: float) -> bool:
        if dominates is None:
            return a.g <= b_g
        return bool(dominates((a.node, a.g), (b_node, b_g)))

    recs: list[_Rec[N, A]] = []
    groups: dict[Hashable, list[int]] = {}
    heap: list[tuple[float, int, int, int, float]] = []
    terminal_bound = getattr(space, "terminal_bound", None)
    pending_goals: list[tuple[float, int]] = []  # (g + bound, rec) not yet priced, for budget-outs
    evaluated = 0
    counter = itertools.count(0, -1) if lifo else itertools.count()
    best: tuple[float, int, float] | None = None  # (true cost, rec, Φ)
    expanded = generated = pruned = 0

    def add(node: N, g: float, g_true: float, parent: int, action: A | None) -> None:
        nonlocal best, generated, pruned
        k = space.key(node)
        group = groups.setdefault(k, [])
        for i in group:
            if recs[i].alive and dom(recs[i], node, g):
                pruned += 1
                return
        idx = len(recs)
        rec = _Rec(node, g, g_true, parent, action)
        for i in group:
            if recs[i].alive and dominates is not None and dominates((node, g), (recs[i].node, recs[i].g)):
                recs[i].alive = False
            elif recs[i].alive and dominates is None and g < recs[i].g:
                recs[i].alive = False
        group[:] = [i for i in group if recs[i].alive]
        group.append(idx)
        recs.append(rec)
        generated += 1
        h = space.heuristic(node)
        heapq.heappush(heap, (g + h, 1, next(counter), idx, 0.0))
        if space.is_goal(node):
            lb = None if terminal_bound is None else terminal_bound(node)
            if lb is not None:
                heapq.heappush(heap, (g + float(lb), 0, next(counter), idx, math.nan))
                pending_goals.append((g + float(lb), idx))
            else:
                price(idx)

    def price(idx: int) -> None:
        """Compute Φ for a goal record and push its exact terminal entry."""
        nonlocal best, evaluated
        rec = recs[idx]
        phi = space.terminal_cost(rec.node)
        evaluated += 1
        if phi < -NEG_TOL:
            raise ValueError(f"terminal cost Φ = {phi} < 0")
        heapq.heappush(heap, (rec.g + phi, 0, next(counter), idx, phi))
        if best is None or rec.g_true + phi < best[0]:
            best = (rec.g_true + phi, idx, phi)

    def result(idx: int | None, cost: float, exhausted: bool) -> SearchResult[N, A]:
        plan: list[A] | None = None
        final: N | None = None
        if idx is not None:
            final = recs[idx].node
            plan = []
            while recs[idx].parent >= 0:
                action = recs[idx].action
                assert action is not None
                plan.append(action)
                idx = recs[idx].parent
            plan.reverse()
        nodes: dict[Hashable, list[tuple[Any, float]]] = {}
        if keep_nodes:
            nodes = {k: [(recs[i].node, recs[i].g) for i in v] for k, v in groups.items()}
        return SearchResult(plan, cost, expanded, generated, exhausted, final, nodes, pruned,
                            evaluated)

    add(root, 0.0, 0.0, -1, None)
    while heap:
        _f, kind, _c, idx, phi = heapq.heappop(heap)
        rec = recs[idx]
        if kind == 0:
            if math.isnan(phi):  # a lazy entry: price it now and push it back exactly
                price(idx)
                continue
            return result(idx, rec.g_true + phi, False)
        if not rec.alive:
            continue
        if budget is not None and expanded >= budget:
            if best is None and pending_goals:  # no goal priced yet: price the most promising
                price(min(pending_goals)[1])
            if best is None:
                return result(None, math.inf, True)
            return result(best[1], best[0], True)
        expanded += 1
        for action, child, cost in space.successors(rec.node):
            if cost < -NEG_TOL or math.isnan(cost):
                raise ValueError(f"step cost {cost} < 0")
            cost = max(cost, 0.0)
            tb = epsilon * space.tiebreak(action) if epsilon else 0.0
            add(child, rec.g + cost + tb, rec.g_true + cost, idx, action)
    if best is not None:  # unreachable with Φ pushed on the heap, kept for safety
        return result(best[1], best[0], False)
    return result(None, math.inf, False)
