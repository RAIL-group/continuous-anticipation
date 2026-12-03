"""Tasks, chores and request kinds (Def 3.1, 3.2), and request instantiation."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from railroad.core import Action, Fluent

from .rates import PiecewiseRate
from .reserved import HYPOTHETICAL_PREFIX

if TYPE_CHECKING:
    from .problem import Problem

REQ_FIELD = "req"
"""Template field for a request's object name in ``on_arrival`` and ``goal`` (``{req}``)."""


@dataclass(frozen=True, order=True)
class Task:
    """j = (g_j, r_j, d_j) (§1). ``kind`` is the request kind, or None for a chore."""

    id: str
    goal: frozenset[Fluent]
    release: float
    due: float
    kind: str | None = None

    def done_in(self, fluents: frozenset[Fluent]) -> bool:
        """g_j ⊆ F."""
        return self.goal <= fluents

    def goal_strs(self) -> tuple[str, ...]:
        return tuple(sorted(str(f) for f in self.goal))


@dataclass(frozen=True)
class ChoreSpec:
    """A chore (Def 3.2): a goal, a release time r_j and a deadline d_j."""

    id: str
    goal: tuple[str, ...]
    release: float
    due: float

    def task(self) -> Task:
        return Task(self.id, frozenset(Fluent(g) for g in self.goal), self.release, self.due)


@dataclass(frozen=True)
class RequestKind:
    """A request kind k (Def 3.1): goal template g_k, arrival rate λ_k, and the fluents an
    arrival adds. Each arrival is a fresh object of ``object_type``."""

    kind: str
    object_type: str
    on_arrival: tuple[str, ...]
    goal: tuple[str, ...]
    rate: PiecewiseRate

    def arrival_fluents(self, name: str) -> frozenset[Fluent]:
        return frozenset(Fluent(s.format(**{REQ_FIELD: name})) for s in self.on_arrival)

    def goal_fluents(self, name: str) -> frozenset[Fluent]:
        return frozenset(Fluent(s.format(**{REQ_FIELD: name})) for s in self.goal)


def request_name(kind: str, n: int) -> str:
    """The object name of the n-th request of a kind (0-based)."""
    return f"{kind}-{n}"


def hypothetical_name(kind: str) -> str:
    """The reserved object name of the hypothetical request of Def 6.1."""
    return f"{HYPOTHETICAL_PREFIX}{kind}"


def make_request(
    problem: Problem, kind: str, t: float, name: str
) -> tuple[Task, frozenset[Fluent], Sequence[Action]]:
    """k@t (Def 3.1, Def 5.1): a task with r = d = t, the fluents its arrival adds, and the actions
    that mention its new object."""
    spec = problem.request_kind(kind)
    task = Task(name, spec.goal_fluents(name), t, t, kind)
    return task, spec.arrival_fluents(name), problem.ground_for(name, spec.object_type)
