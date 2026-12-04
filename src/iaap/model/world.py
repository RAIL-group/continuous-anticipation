"""The world layer: pure functions over ``railroad.core.State`` (Def 2.1–2.5, Def 5.1, §2.4, §8).

Every firing goes through railroad's ``transition``, except in ``step_trace``, which fires effects
itself so it can report each happening, and is tested equal to railroad.

A state's fluents are read out of railroad once (``fluents``) and passed around as a frozenset
(CLAUDE.md rule 8).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from railroad.core import Action, Fluent, GroundedEffect, State, transition

from .reserved import FREE

TIME_DIGITS = 9
"""Times in keys are rounded to this many decimals, so float noise cannot split a key."""


class WorldError(RuntimeError):
    """The world model was asked to do something the spec forbids."""


# ------------------------------------------------------------------------------------ steps


@dataclass(frozen=True)
class IdleWait:
    """ω (Def 2.5): keep the robot free until ``until`` (the next event)."""

    until: float

    @property
    def name(self) -> str:
        return f"(wait until {self.until:g})"


@dataclass(frozen=True)
class Finish:
    """κ (Def 5.1): the rest of the robot's current commitment."""

    @property
    def name(self) -> str:
        return "(finish commitment)"


Step = Action | IdleWait | Finish
"""One element of a plan."""

Happening = tuple[float, frozenset[Fluent], frozenset[Fluent]]
"""(time, added, deleted): one firing of same-time effects."""


# ------------------------------------------------------------------------------------ reading


def fluents(state: State) -> frozenset[Fluent]:
    """F, read out of railroad once."""
    return frozenset(state.fluents)


_EFFECT_KEYS: dict[GroundedEffect, tuple[str, ...]] = {}


def effect_key(effect: GroundedEffect) -> tuple[str, ...]:
    """A pending effect's identity: its fluents, as sorted strings (its offset is not part of
    it, so the same effect queued from different start times compares equal)."""
    key = _EFFECT_KEYS.get(effect)
    if key is None:
        key = _EFFECT_KEYS[effect] = tuple(sorted(str(f) for f in effect.resulting_fluents))
    return key


def pending(state: State) -> list[tuple[float, GroundedEffect]]:
    """Q at absolute times, sorted by (time, effect) (railroad stores a heap)."""
    return sorted(state.upcoming_effects, key=lambda q: (q[0], effect_key(q[1])))


def make_state(time: float, fl: Iterable[Fluent], q: Iterable[tuple[float, GroundedEffect]]) -> State:
    return State(float(time), set(fl), sorted(q, key=lambda x: (x[0], effect_key(x[1]))))


def is_free(state_or_fluents: State | frozenset[Fluent]) -> bool:
    """The robot is free exactly when a ``free`` fluent holds (Def 2.1)."""
    fl = state_or_fluents if isinstance(state_or_fluents, frozenset) else fluents(state_or_fluents)
    return any(f.name == FREE for f in fl)


def _adds_free(effect: GroundedEffect) -> bool:
    return any(f.name == FREE and not f.negated for f in effect.resulting_fluents)


def free_time(state: State) -> float:
    """t_free(s) (Def 5.1): now if the robot is free, else when its commitment ends."""
    if is_free(state):
        return state.time
    times = [t for t, e in state.upcoming_effects if _adds_free(e)]
    if not times:
        raise WorldError("the robot is committed but no pending effect frees it")
    return min(times)


def free_fluent(state: State) -> Fluent:
    """The robot's ``free`` fluent, whether it holds now or is pending."""
    for f in state.fluents:
        if f.name == FREE:
            return f
    for _t, e in pending(state):
        for f in e.resulting_fluents:
            if f.name == FREE and not f.negated:
                return f
    raise WorldError("no robot-freedom fluent in the state")


def busy_time(action: Action) -> float:
    """b_a (Def 2.2): the time of the effect that restores ``free``."""
    times = [e.time for e in action.effects if _adds_free(e)]
    if len(times) != 1:
        raise WorldError(f"action {action.name!r} restores the robot {len(times)} times")
    return float(times[0])


_PRE: dict[Action, tuple[frozenset[Fluent], frozenset[Fluent]]] = {}


def preconditions(action: Action) -> tuple[frozenset[Fluent], frozenset[Fluent]]:
    """(positive, negative) preconditions; a negative one is stored un-negated."""
    pre = _PRE.get(action)
    if pre is None:
        pos = frozenset(f for f in action.preconditions if not f.negated)
        neg = frozenset(~f for f in action.preconditions if f.negated)
        pre = _PRE[action] = (pos, neg)
    return pre


def is_applicable(action: Action, fl: frozenset[Fluent]) -> bool:
    pos, neg = preconditions(action)
    return pos <= fl and not (neg & fl)


def applicable(
    state: State, actions: Sequence[Action], fl: frozenset[Fluent] | None = None
) -> list[Action]:
    """The actions with pre_a ⊆ F, when the robot is free (Def 2.2). Order follows ``actions``."""
    fl = fluents(state) if fl is None else fl
    if not is_free(fl):
        return []
    return [a for a in actions if is_applicable(a, fl)]


# ------------------------------------------------------------------------------------ transitions


def _only(outcomes: list[tuple[State, float]]) -> State:
    if len(outcomes) != 1 or outcomes[0][1] != 1.0:
        raise WorldError(f"railroad returned {len(outcomes)} outcomes; the world is deterministic (A1)")
    return outcomes[0][0]


def step(state: State, action: Action) -> State:
    """step(s, a) (Def 2.4), by railroad's ``transition``."""
    return _only(transition(state, action))


def start(state: State, action: Action) -> State:
    """(t, F, Q⁺): the action's effects queued, nothing fired (Def 2.3, 2.4). Not in S when the
    action has effects at offset 0; ``adv`` accepts it."""
    q = [*state.upcoming_effects, *((state.time + e.time, e) for e in action.effects)]
    return make_state(state.time, state.fluents, q)


def _fire_group(fl: frozenset[Fluent], group: Sequence[GroundedEffect]) -> tuple[frozenset[Fluent], frozenset[Fluent], frozenset[Fluent]]:
    """Fire same-time effects. Within one effect deletes go before adds; across effects a fluent
    added by one and deleted by another is a conflict (Def 2.3)."""
    adds = [frozenset(f for f in e.resulting_fluents if not f.negated) for e in group]
    dels = [frozenset(~f for f in e.resulting_fluents if f.negated) for e in group]
    for i in range(len(group)):
        for j in range(len(group)):
            if i != j and adds[i] & dels[j]:
                clash = sorted(str(f) for f in adds[i] & dels[j])
                raise WorldError(f"conflicting effects at the same time on {clash} (Def 2.3)")
    added = frozenset().union(*adds)
    deleted = frozenset().union(*dels) - added
    return (fl - deleted) | added, added, deleted


def _fire_until(state: State, u: float) -> tuple[State, list[Happening]]:
    """Fire every pending effect with t_e <= u, in time order; the clock ends at u."""
    out, happenings, _fl = _fire(state.time, fluents(state), pending(state), u)
    return out, happenings


def _fire(t0: float, fl: frozenset[Fluent], q: list[tuple[float, GroundedEffect]], u: float
          ) -> tuple[State, list[Happening], frozenset[Fluent]]:
    """``_fire_until`` on (t0, fl, q) given as Python values (q sorted as ``pending`` sorts it):
    (state at u, happenings, F at u). Lets callers that already hold F skip reading railroad."""
    happenings: list[Happening] = []
    i = 0
    while i < len(q) and q[i][0] <= u:
        t = q[i][0]
        j = i
        while j < len(q) and q[j][0] == t:
            j += 1
        fl, added, deleted = _fire_group(fl, [e for _, e in q[i:j]])
        happenings.append((t, added, deleted))
        i = j
    return make_state(max(u, t0), fl, q[i:]), happenings, fl


def trace_with(state: State, fl: frozenset[Fluent], step: Action | IdleWait | Finish
               ) -> tuple[State, list[Happening], frozenset[Fluent]]:
    """``step_trace``, ``adv_trace`` or ``finish_trace`` for a state whose F the caller already
    holds (CLAUDE.md rule 8): the same firing, plus F after the step."""
    if isinstance(step, IdleWait):
        if step.until < state.time:
            raise WorldError(f"cannot advance back to {step.until} from {state.time}")
        return _fire(state.time, fl, pending(state), step.until)
    if isinstance(step, Finish):
        return _fire(state.time, fl, pending(state), free_time(state))
    if not is_free(fl):
        raise WorldError("step_trace needs a free robot")
    q = sorted([*state.upcoming_effects, *((state.time + e.time, e) for e in step.effects)],
               key=lambda x: (x[0], effect_key(x[1])))
    return _fire(state.time, fl, q, state.time + busy_time(step))


def adv_trace(state: State, u: float) -> tuple[State, list[Happening]]:
    """adv(s, u) with its happenings (Def 2.3); the firing code of ``step_trace``."""
    if u < state.time:
        raise WorldError(f"cannot advance back to {u} from {state.time}")
    return _fire_until(state, u)


def step_trace(state: State, action: Action) -> tuple[State, list[Happening]]:
    """step(s, a) with every firing reported as (time, added, deleted), in order (Def 2.4)."""
    if not is_free(state):
        raise WorldError("step_trace needs a free robot")
    return _fire_until(start(state, action), state.time + busy_time(action))


def finish_trace(state: State) -> tuple[State, list[Happening]]:
    """κ with its happenings (Def 5.1)."""
    return _fire_until(state, free_time(state))


def idle_wait(state: State, until: float) -> State:
    """ω (Def 2.5): adv(s, until) with the robot still free, through railroad's firing code
    (a transient action that takes the robot at 0 and frees it at ``until − t``)."""
    if not is_free(state):
        raise WorldError("idle_wait needs a free robot")
    if until < state.time:
        raise WorldError(f"cannot wait back to {until} from {state.time}")
    if until == state.time:
        return state.copy()
    robot = free_fluent(state)
    wait = Action(set(), [GroundedEffect(0.0, {~robot}), GroundedEffect(until - state.time, {robot})],
                  name="__idle_wait")
    return step(state, wait)


def finish_commitment(state: State) -> State:
    """κ (Def 5.1): adv(s, t_free(s)), by railroad's transition with no action."""
    if is_free(state):
        return state.copy()
    return _only(transition(state, None))


def adv(state: State, u: float) -> State:
    """adv(s, u) (Def 2.3) for any u >= t, robot committed or free, through railroad's firing.

    Partway through a commitment, a transient effect frees the robot at u so that railroad stops
    there; that ``free`` is then removed again, since the robot is still committed at u."""
    if u < state.time:
        raise WorldError(f"cannot advance back to {u} from {state.time}")
    if any(t <= state.time for t, _ in state.upcoming_effects):
        # The (t, F, Q⁺) tuple of Def 2.3: fire what is due now first. railroad's transition
        # cannot do this alone (a probe at offset 0 would clash with the action's own effects),
        # so it uses step_trace's firing, which is tested equal to railroad.
        state, _ = _fire_until(state, state.time)
    if u == state.time:
        return state.copy()
    tf = free_time(state)
    if u >= tf:
        return idle_wait(finish_commitment(state), u)
    robot = free_fluent(state)
    probe = Action(set(), [GroundedEffect(u - state.time, {robot})], name="__adv")
    out = step(state, probe)
    return make_state(out.time, fluents(out) - {robot}, out.upcoming_effects)


def next_event_time(state: State, extra_times: Iterable[float] = ()) -> float | None:
    """The earliest pending effect after t, or the earliest of ``extra_times`` after t (chore
    releases, E, the next arrival; supplied by the caller). None if there is none."""
    times = [t for t, _ in state.upcoming_effects if t > state.time]
    times += [t for t in extra_times if t > state.time]
    return min(times) if times else None


# ------------------------------------------------------------------------------------ keys


def _q_key(state: State, origin: float) -> tuple[tuple[float, tuple[str, ...]], ...]:
    return tuple(sorted((round(t - origin, TIME_DIGITS), effect_key(e)) for t, e in state.upcoming_effects))


def dup_key(state: State, fl: frozenset[Fluent] | None = None) -> tuple[frozenset[Fluent], tuple]:
    """(F, Q) with Q at absolute times; the clock is left out (§8)."""
    return (fluents(state) if fl is None else fl, _q_key(state, 0.0))


def untimed_key(state: State, fl: frozenset[Fluent] | None = None) -> tuple[frozenset[Fluent], tuple]:
    """s̄ = (F, Q − t) (§2.4). Caches are keyed by this, never by a State (CLAUDE.md rule 5)."""
    return (fluents(state) if fl is None else fl, _q_key(state, state.time))


def shift(state: State, dt: float) -> State:
    """The same state with the clock and every pending effect moved by dt. For tests (H1)."""
    return make_state(state.time + dt, state.fluents, [(t + dt, e) for t, e in state.upcoming_effects])
