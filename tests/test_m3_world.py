"""M3: the world layer against railroad and the spec (Def 2.3–2.5, 5.1, §2.4 H1)."""

from __future__ import annotations

import itertools

import numpy as np
import pytest
from railroad.core import Action, Fluent as F, GroundedEffect as GE, State

from iaap.model import world as W
from iaap.model.problem import Problem
from tests.conftest import TOY_PROBLEMS
from tests.helpers import random_walk_states, same_state

PROBLEMS = [Problem.load(p) for p in TOY_PROBLEMS]
IDS = [f"{p.parents[1].name}/{p.stem}" for p in TOY_PROBLEMS]


@pytest.mark.parametrize("problem", PROBLEMS, ids=IDS)
def test_step_equals_step_trace(problem: Problem) -> None:
    """Def 2.4: our firing equals railroad's transition on every action from reachable states."""
    checked = 0
    for s in random_walk_states(problem, 20, 12, seed=1):
        for a in W.applicable(s, problem.ground()):
            traced, happenings = W.step_trace(s, a)
            assert same_state(W.step(s, a), traced)
            assert [h[0] for h in happenings] == sorted(h[0] for h in happenings)
            checked += 1
    assert checked > 100


@pytest.mark.parametrize("problem", PROBLEMS, ids=IDS)
def test_h1_shift(problem: Problem) -> None:
    """§2.4: step(shift(s, dt), a) == shift(step(s, a), dt)."""
    rng = np.random.default_rng(2)
    for s in random_walk_states(problem, 10, 10, seed=3):
        dt = float(rng.uniform(1, 5000))
        for a in W.applicable(s, problem.ground()):
            assert same_state(W.step(W.shift(s, dt), a), W.shift(W.step(s, a), dt))
        assert W.untimed_key(W.shift(s, dt)) == W.untimed_key(s)
        assert W.dup_key(W.shift(s, dt)) != W.dup_key(s) or not s.upcoming_effects


@pytest.mark.parametrize("problem", PROBLEMS, ids=IDS)
def test_finish_commitment_inside_action(problem: Problem) -> None:
    """Def 2.3 / 5.1: κ from any point inside an action lands on step(s, a)."""
    rng = np.random.default_rng(4)
    for s in random_walk_states(problem, 10, 8, seed=5):
        for a in W.applicable(s, problem.ground()):
            b = W.busy_time(a)
            for u in [s.time, s.time + b, *rng.uniform(s.time, s.time + b, 3)]:
                mid = W.adv(W.start(s, a), float(u))
                assert mid.time == pytest.approx(u)
                assert W.is_free(mid) == (u >= s.time + b)
                assert same_state(W.finish_commitment(mid), W.step(s, a))


@pytest.mark.parametrize("problem", PROBLEMS, ids=IDS)
def test_adv_matches_own_firing_and_idle_wait(problem: Problem) -> None:
    rng = np.random.default_rng(6)
    for s in random_walk_states(problem, 10, 8, seed=7):
        for u in s.time + rng.uniform(0, 400, 3):
            u = float(u)
            ours, _ = W.adv_trace(s, u)
            assert same_state(W.adv(s, u), ours)
            assert same_state(W.idle_wait(s, u), W.adv(s, u))
        for a in W.applicable(s, problem.ground())[:2]:
            started = W.start(s, a)
            for u in s.time + rng.uniform(0, 300, 3):
                ours, _ = W.adv_trace(started, float(u))
                assert same_state(W.adv(started, float(u)), ours)


def test_same_time_order_does_not_matter() -> None:
    q = [(10.0, GE(10.0, {F("a"), F("not b")})), (10.0, GE(10.0, {F("c")})), (10.0, GE(10.0, {F("d"), F("not e")}))]
    results = set()
    for perm in itertools.permutations(q):
        s = State(0.0, {F("free r1"), F("b"), F("e")}, list(perm))
        results.add(W.dup_key(W.adv(s, 20.0)))
        traced, _ = W.adv_trace(s, 20.0)
        results.add(W.dup_key(traced))
    assert len(results) == 1


def test_conflicting_same_time_effects_raise() -> None:
    a = Action({F("free r1")}, [GE(0.0, {F("not free r1")}), GE(5.0, {F("free r1"), F("p")}),
                                GE(5.0, {F("not p")})], name="clash")
    with pytest.raises(W.WorldError, match="conflicting"):
        W.step_trace(State(0.0, {F("free r1")}), a)


def test_within_effect_delete_then_add_is_not_a_conflict() -> None:
    a = Action({F("free r1")}, [GE(0.0, {F("not free r1")}), GE(5.0, {F("free r1"), F("p"), F("not p")})], name="ok")
    s, _ = W.step_trace(State(0.0, {F("free r1")}), a)
    assert F("p") in s.fluents
    assert same_state(s, W.step(State(0.0, {F("free r1")}), a))


def test_keys() -> None:
    e = GE(5.0, {F("p")})
    s1 = State(10.0, {F("free r1")}, [(30.0, e)])
    s2 = State(20.0, {F("free r1")}, [(30.0, e)])
    assert hash(s1) != hash(s2)
    assert W.dup_key(s1) == W.dup_key(s2)  # clock left out (§8)
    assert W.untimed_key(s1) != W.untimed_key(s2)  # Q − t differs
    assert W.untimed_key(s1) == W.untimed_key(W.shift(s1, 7.0))


def test_next_event_and_free_time() -> None:
    s = State(10.0, {F("p")}, [(30.0, GE(20.0, {F("free r1")})), (50.0, GE(40.0, {F("q")}))])
    assert W.free_time(s) == 30.0
    assert W.next_event_time(s) == 30.0
    assert W.next_event_time(s, [15.0, 5.0]) == 15.0
    assert W.next_event_time(State(0.0, {F("free r1")})) is None
    with pytest.raises(W.WorldError):
        W.idle_wait(s, 40.0)


@pytest.mark.parametrize("problem", PROBLEMS, ids=IDS)
def test_trace_with_matches_the_traces_and_railroad(problem: Problem) -> None:
    """trace_with (F passed in) gives the same state, happenings and F as the plain traces."""
    from iaap.model.state import SysState, sys_step

    s = SysState.initial(problem)
    for _ in range(12):
        steps: list[W.Step] = list(W.applicable(s.world, s.actions, s.fl)) if s.free else [W.Finish()]
        nxt = W.next_event_time(s.world, [problem.E])
        if s.free and nxt is not None:
            steps.append(W.IdleWait(nxt))
        for step in steps:
            world, hap, fl = W.trace_with(s.world, s.fl, step)
            if isinstance(step, W.IdleWait):
                ref, ref_hap = W.adv_trace(s.world, step.until)
            elif isinstance(step, W.Finish):
                ref, ref_hap = W.finish_trace(s.world)
            else:
                ref, ref_hap = W.step_trace(s.world, step)
            assert W.dup_key(world) == W.dup_key(ref) and world.time == ref.time
            assert hap == ref_hap and fl == W.fluents(ref)
            child = sys_step(s, step).sys
            assert child.fl == W.fluents(child.world)
        s = sys_step(s, steps[0]).sys
