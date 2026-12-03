"""Lateness: ℓ and the exact cost of an interval (Def 3.3, Def 4.4).

ℓ(O, u) counts the open tasks past due. Between two moments where O changes, ℓ is constant except
where a due time is crossed, so the integral of ℓ is a sum, per task, of the time it spends both
open and past due. That sum is exact; nothing is sampled on a grid.
"""

from __future__ import annotations

from collections.abc import Iterable

from .task import Task


def late_count(open_tasks: Iterable[Task], u: float) -> int:
    """ℓ(O, u) = |{j ∈ O : u > d_j}| (Def 3.3)."""
    return sum(1 for j in open_tasks if u > j.due)


def task_lateness(joined: float, left: float, due: float) -> float:
    """∫ 1[u > d] du over [joined, left]: the lateness a task accrues while open there."""
    return max(0.0, left - max(joined, due))


def interval_cost(spans: Iterable[tuple[float, float, float]]) -> float:
    """∫ ℓ(O_u, u) du as a sum over tasks of (joined, left, due) (Def 4.4)."""
    return sum(task_lateness(a, b, d) for a, b, d in spans)


def lateness(task: Task, completion: float) -> float:
    """L_j = max(0, C_j − d_j) (Def 3.3)."""
    return max(0.0, completion - task.due)
