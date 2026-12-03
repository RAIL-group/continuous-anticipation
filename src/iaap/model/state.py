"""The system state ŝ = (s, O) and the system transition (Def 4.1, Def 5.1)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property

from railroad.core import Action, Fluent, State

from . import world as W
from .cost import task_lateness
from .problem import Problem
from .task import ChoreSpec, Task, hypothetical_name, make_request


@dataclass(frozen=True, eq=False)
class SysState:
    """ŝ = (s, O). ``actions`` is the grounded set for the objects present: the problem's, plus
    those of every request object in ``extra_objects`` (shared, copied when a request adds some)."""

    world: State
    open_tasks: frozenset[Task]
    actions: tuple[Action, ...]
    problem: Problem = field(repr=False)
    extra_objects: frozenset[tuple[str, str]] = frozenset()
    """(name, type) of the request objects present."""

    @staticmethod
    def initial(problem: Problem) -> SysState:
        """ŝ_0: the initial world, with the chores released at 0 open."""
        sys = SysState(problem.init, frozenset(), problem.ground(), problem)
        return sys.release([c for c in problem.chores if c.release <= 0.0])

    @property
    def t(self) -> float:
        return self.world.time

    @cached_property
    def fl(self) -> frozenset[Fluent]:
        """F, read out of railroad once for this node (CLAUDE.md rule 8)."""
        return W.fluents(self.world)

    @cached_property
    def free(self) -> bool:
        return W.is_free(self.fl)

    def sorted_tasks(self) -> list[Task]:
        return sorted(self.open_tasks, key=lambda j: j.id)

    def task_ids(self) -> frozenset[str]:
        return frozenset(j.id for j in self.open_tasks)

    def with_world(self, world: State) -> SysState:
        return replace(self, world=world)

    # ------------------------------------------------------------------ adding tasks

    def release(self, chores: Sequence[ChoreSpec]) -> SysState:
        """Open released chores whose goal does not already hold (Def 3.2)."""
        new = [c.task() for c in chores]
        return replace(self, open_tasks=self.open_tasks | {j for j in new if not j.done_in(self.fl)})

    def arrive(self, kind: str, name: str) -> SysState:
        """A real request of ``kind`` arriving now (Def 3.1)."""
        task, added, acts = make_request(self.problem, kind, self.t, name)
        world = W.make_state(self.t, self.fl | added, self.world.upcoming_effects)
        open_tasks = self.open_tasks if task.done_in(self.fl | added) else self.open_tasks | {task}
        otype = self.problem.request_kind(kind).object_type
        return SysState(world, open_tasks, (*self.actions, *acts), self.problem,
                        self.extra_objects | {(name, otype)})

    def with_request(self, kind: str, t: float | None = None, name: str | None = None) -> SysState:
        """ŝ + k@t (Def 5.1): one more open task, a request of ``kind`` arriving at the state's own
        clock. Its ``on_arrival`` fluents join F; robot, appliances and Q are unchanged
        (docs/departures.md). The object is the reserved hypothetical one unless named."""
        if t is not None and abs(t - self.t) > 1e-9:
            raise ValueError(f"ŝ + k@t needs t = the state's clock {self.t}, got {t}")
        return self.arrive(kind, hypothetical_name(kind) if name is None else name)

    def without_tasks(self) -> SysState:
        """(s, ∅): the same world with nothing open (§6.3)."""
        return replace(self, open_tasks=frozenset())


@dataclass(frozen=True)
class Arrival:
    """A point (u, k) of N with the object name the runner gives it."""

    time: float
    kind: str
    name: str


@dataclass(frozen=True)
class StepResult:
    sys: SysState
    cost: float
    """c(ŝ, a; N) = ∫_t^{t'} ℓ(O_u, u) du, exact (Def 4.4)."""
    completions: dict[str, float]
    """C_j of every task completed during the step."""
    happenings: list[W.Happening]


def sys_step(
    sys: SysState,
    step: W.Step,
    arrivals: Sequence[Arrival] = (),
    releases: Sequence[ChoreSpec] = (),
) -> StepResult:
    """Def 4.1: take ``step`` from ``sys``; arrivals and releases in (t, t'] join O at their
    times. Each task's C_j is the first happening after which g_j ⊆ F."""
    t0 = sys.t
    if isinstance(step, W.IdleWait):
        world, happenings = W.adv_trace(sys.world, step.until)
    elif isinstance(step, W.Finish):
        world, happenings = W.finish_trace(sys.world)
    else:
        world, happenings = W.step_trace(sys.world, step)
    t1 = world.time
    for x in arrivals:
        if not t0 < x.time <= t1:
            raise ValueError(f"arrival at {x.time} outside ({t0}, {t1}]")
    for c in releases:
        if not t0 < c.release <= t1:
            raise ValueError(f"release at {c.release} outside ({t0}, {t1}]")

    # Events in time order: happenings first at equal times, then joins.
    joins: list[tuple[float, Task, frozenset[Fluent], Sequence[Action], tuple[str, str] | None]] = []
    for x in arrivals:
        task, added, acts = make_request(sys.problem, x.kind, x.time, x.name)
        joins.append((x.time, task, added, acts, (x.name, sys.problem.request_kind(x.kind).object_type)))
    for c in releases:
        joins.append((c.release, c.task(), frozenset(), (), None))
    joins.sort(key=lambda j: (j[0], j[1].id))

    fl = sys.fl
    open_now: dict[str, tuple[Task, float]] = {j.id: (j, t0) for j in sys.open_tasks}
    completions: dict[str, float] = {}
    cost = 0.0
    added_all: set[Fluent] = set()
    new_actions: list[Action] = []
    new_objects: set[tuple[str, str]] = set()

    def close_done(now: float) -> None:
        nonlocal cost
        for tid in sorted(open_now):
            task, joined = open_now[tid]
            if task.done_in(fl):
                completions[tid] = now
                cost += task_lateness(joined, now, task.due)
                del open_now[tid]

    hi = ji = 0
    while hi < len(happenings) or ji < len(joins):
        if ji >= len(joins) or (hi < len(happenings) and happenings[hi][0] <= joins[ji][0]):
            now, added, deleted = happenings[hi]
            fl = (fl - deleted) | added
            hi += 1
        else:
            now, task, added, acts, obj = joins[ji]
            fl = fl | added
            added_all |= added
            new_actions.extend(acts)
            if obj is not None:
                new_objects.add(obj)
            open_now[task.id] = (task, now)
            ji += 1
        close_done(now)

    for task, joined in open_now.values():
        cost += task_lateness(joined, t1, task.due)
    if added_all:
        world = W.make_state(t1, W.fluents(world) | added_all, world.upcoming_effects)
    nxt = SysState(world, frozenset(j for j, _ in open_now.values()),
                   (*sys.actions, *new_actions) if new_actions else sys.actions, sys.problem,
                   sys.extra_objects | new_objects)
    return StepResult(nxt, cost, completions, happenings)


def is_terminal(sys: SysState, pending_releases: Sequence[ChoreSpec] = ()) -> bool:
    """D3: t >= E, nothing open, and no chore left to release."""
    return sys.t >= sys.problem.E and not sys.open_tasks and not pending_releases
