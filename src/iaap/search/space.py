"""The search-space protocol A* works on (§8). Knows nothing about tasks, rates or railroad."""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from typing import Protocol, TypeVar

N = TypeVar("N")
A = TypeVar("A")


class SearchSpace(Protocol[N, A]):
    def key(self, n: N) -> Hashable:
        """Duplicate key: nodes with equal keys are compared with ``dominates``."""
        ...

    def successors(self, n: N) -> Iterable[tuple[A, N, float]]:
        """(action, child, step cost >= 0)."""
        ...

    def is_goal(self, n: N) -> bool: ...

    def terminal_cost(self, n: N) -> float:
        """Φ >= 0, charged once where a plan ends at a goal."""
        ...

    def heuristic(self, n: N) -> float:
        """Admissible for g + Φ: at most the cheapest continuation to any goal, plus its Φ."""
        ...

    def tiebreak(self, a: A) -> float:
        """Robot time rt(a) (§5); A* adds ε·rt(a) to the step cost."""
        ...


# A space may also define ``dominates(a, b) -> bool`` with a = (node, g), b = (node, g) of the same
# key: True if a makes b redundant. Without it, A* uses plain duplicate detection, a[1] <= b[1].
