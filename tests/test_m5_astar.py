"""M5: generic A* against exhaustive shortest paths on random graphs (§8, §5 tie-break)."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass, field

import numpy as np
import pytest

from iaap.search.astar import astar


@dataclass
class Graph:
    edges: dict[int, list[tuple[str, int, float, float]]]  # node -> (label, child, cost, rt)
    goals: dict[int, float]  # goal -> Φ
    h: dict[int, float] = field(default_factory=dict)

    def key(self, n: int) -> int:
        return n

    def successors(self, n: int):
        for label, child, cost, rt in self.edges.get(n, []):
            yield (label, rt), child, cost

    def is_goal(self, n: int) -> bool:
        return n in self.goals

    def terminal_cost(self, n: int) -> float:
        return self.goals[n]

    def heuristic(self, n: int) -> float:
        return self.h.get(n, 0.0)

    def tiebreak(self, a: tuple[str, float]) -> float:
        return a[1]


@dataclass
class NoDominance(Graph):
    def dominates(self, a, b) -> bool:
        return False


def random_graph(rng: np.random.Generator, n: int = 12, ties: bool = False) -> Graph:
    edges: dict[int, list] = {}
    for u in range(n):
        for v in rng.choice(n, size=int(rng.integers(1, 4)), replace=False):
            c = float(rng.integers(0, 3)) if ties else float(rng.choice([0.0, rng.uniform(0, 5)]))
            edges.setdefault(u, []).append((f"{u}->{v}", int(v), c, float(rng.integers(0, 4))))
    goals = {int(g): float(rng.integers(0, 3)) if ties else float(rng.uniform(0, 3))
             for g in rng.choice(np.arange(1, n), size=2, replace=False)}
    return Graph(edges, goals)


def exact_to_go(g: Graph) -> dict[int, float]:
    """min over goals of (path cost + Φ), by Dijkstra on the reversed graph."""
    rev: dict[int, list[tuple[int, float]]] = {}
    for u, es in g.edges.items():
        for _l, v, c, _rt in es:
            rev.setdefault(v, []).append((u, c))
    dist = {k: phi for k, phi in g.goals.items()}
    heap = [(d, k) for k, d in dist.items()]
    heapq.heapify(heap)
    while heap:
        d, v = heapq.heappop(heap)
        if d > dist.get(v, math.inf):
            continue
        for u, c in rev.get(v, []):
            if d + c < dist.get(u, math.inf):
                dist[u] = d + c
                heapq.heappush(heap, (d + c, u))
    return dist


def path_cost(g: Graph, plan) -> tuple[float, int]:
    node, cost = 0, 0.0
    for label, _rt in plan:
        for lab, v, c, _ in g.edges[node]:
            if lab == label:
                node, cost = v, cost + c
                break
    return cost + g.goals[node], node


@pytest.mark.parametrize("seed", range(60))
@pytest.mark.parametrize("ties", [False, True])
def test_matches_exhaustive(seed: int, ties: bool) -> None:
    rng = np.random.default_rng(seed)
    g = random_graph(rng, ties=ties)
    best = exact_to_go(g)
    for h_mode in ("zero", "admissible", "exact"):
        if h_mode == "admissible":
            g.h = {n: d * float(rng.uniform(0, 1)) for n, d in best.items()}
        elif h_mode == "exact":
            g.h = dict(best)
        else:
            g.h = {}
        res = astar(g, 0)
        if 0 not in best:
            assert res.plan is None and res.cost == math.inf
            continue
        assert res.cost == pytest.approx(best[0])
        assert res.plan is not None
        cost, final = path_cost(g, res.plan)
        assert cost == pytest.approx(res.cost) and final == res.final
        assert not res.exhausted


@dataclass
class Reversed(Graph):
    """The tie-break reversed: prefer more robot time (kept >= 0 so A* stays well posed)."""

    def tiebreak(self, a: tuple[str, float]) -> float:
        return 3.0 - a[1]


def lexicographic_best(g: Graph) -> tuple[float, float]:
    """(min cost, min robot time among min-cost plans), by Dijkstra on (cost, rt) pairs."""
    dist: dict[int, tuple[float, float]] = {0: (0.0, 0.0)}
    heap = [(0.0, 0.0, 0)]
    best = (math.inf, math.inf)
    while heap:
        c, r, u = heapq.heappop(heap)
        if (c, r) > dist[u]:
            continue
        if u in g.goals:
            best = min(best, (c + g.goals[u], r))
        for _l, v, cost, rt in g.edges.get(u, []):
            cand = (c + cost, r + rt)
            if cand < dist.get(v, (math.inf, math.inf)):
                dist[v] = cand
                heapq.heappush(heap, (*cand, v))
    return best


@pytest.mark.parametrize("seed", range(40))
def test_tiebreak_does_not_change_cost(seed: int) -> None:
    """§5: the chosen plan's cost is the same with ε = 0, 1e-6, and the tie-break reversed."""
    g = random_graph(np.random.default_rng(seed), ties=True)
    costs = [astar(g, 0).cost, astar(g, 0, epsilon=1e-6).cost,
             astar(Reversed(g.edges, g.goals), 0, epsilon=1e-6).cost]
    assert costs[1] == pytest.approx(costs[0], abs=1e-4)
    assert costs[2] == pytest.approx(costs[0], abs=1e-4)


@pytest.mark.parametrize("seed", range(40))
def test_tiebreak_prefers_less_robot_time(seed: int) -> None:
    g = random_graph(np.random.default_rng(seed), ties=True)
    res = astar(g, 0, epsilon=1e-6)
    cost, rt = lexicographic_best(g)
    if res.plan is None:
        assert cost == math.inf
        return
    assert res.cost == pytest.approx(cost)
    assert sum(a[1] for a in res.plan) == pytest.approx(rt)


def test_negative_epsilon_is_rejected() -> None:
    with pytest.raises(ValueError, match="epsilon"):
        astar(Graph({}, {0: 0.0}), 0, epsilon=-1e-6)


@pytest.mark.parametrize("seed", range(40))
def test_no_dominance_gives_same_cost(seed: int) -> None:
    """With ``dominates`` always False (tree search), the optimum is the same as plain A*."""
    rng = np.random.default_rng(seed)
    g = random_graph(rng, n=8)
    # Tree search is finite only without cycles: keep the forward edges (a DAG).
    for u, es in g.edges.items():
        es[:] = [e for e in es if e[1] > u]
    plain = astar(g, 0)
    tree = astar(NoDominance(g.edges, g.goals), 0, budget=200_000)
    assert tree.cost == pytest.approx(plain.cost)


def test_budget_returns_best_goal_so_far() -> None:
    g = Graph({0: [("a", 1, 10.0, 0), ("b", 2, 1.0, 0)], 2: [("c", 3, 1.0, 0)], 3: [("d", 1, 0.0, 0)]},
              {1: 0.0})
    res = astar(g, 0, budget=1)
    assert res.exhausted and res.cost == 10.0
    full = astar(g, 0)
    assert not full.exhausted and full.cost == 2.0


def test_negative_terminal_cost_is_rejected() -> None:
    with pytest.raises(ValueError, match="Φ"):
        astar(Graph({}, {0: -1.0}), 0)
