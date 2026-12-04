"""Pins the railroad behaviors that docs/formal_model.md relies on (IMPLEMENTATION_PLAN M0).

Each test uses tiny actions built here, not a domain. If one of these fails after a railroad
upgrade, do not work around it in iaap: report what railroad now does.

The fluent name ``free`` below is railroad's reserved robot-freedom predicate. Tests are outside
``src/iaap`` and may name it literally.
"""

from railroad.core import Action, Fluent as F, GroundedEffect, State, transition

ROBOT_FREE = F("free r1")
ROBOT_BUSY = F("not free r1")


def names(fluents) -> list[str]:
    return sorted(str(f) for f in fluents)


def queued(state: State) -> list[tuple[float, list[str]]]:
    return [(t, names(e.resulting_fluents)) for t, e in state.upcoming_effects]


def test_1_upcoming_effects_store_absolute_times() -> None:
    """Def 2.1: Q holds effects at absolute times, not offsets."""
    s = State(100.0, {ROBOT_FREE})
    s.queue_effect(GroundedEffect(600.0, {F("p")}))
    assert queued(s) == [(700.0, ["(p)"])]
    assert s.time == 100.0


def test_2_deterministic_transition_has_one_outcome() -> None:
    """A1: deterministic effects give exactly one (State, 1.0)."""
    a = Action(
        {ROBOT_FREE},
        [GroundedEffect(0.0, {ROBOT_BUSY}), GroundedEffect(30.0, {ROBOT_FREE, F("done")})],
        name="a",
    )
    outcomes = transition(State(0.0, {ROBOT_FREE}), a)
    assert len(outcomes) == 1
    assert outcomes[0][1] == 1.0


def test_3_transition_advances_to_robot_free_and_fires_everything_due() -> None:
    """Def 2.4: step(s, a) runs to the first moment `free` holds and fires every effect due by
    then, including the offset-0 effect and an effect at exactly the free time."""
    a = Action(
        {ROBOT_FREE},
        [
            GroundedEffect(0.0, {ROBOT_BUSY, F("started")}),
            GroundedEffect(12.0, {F("midway")}),
            GroundedEffect(30.0, {F("same-time")}),
            GroundedEffect(30.0, {ROBOT_FREE}),
        ],
        name="a",
    )
    s, _ = transition(State(10.0, {ROBOT_FREE}), a)[0]
    assert s.time == 40.0
    assert names(s.fluents) == ["(free r1)", "(midway)", "(same-time)", "(started)"]
    assert s.upcoming_effects == []


def test_3b_robot_free_from_an_earlier_effect_is_the_stopping_point() -> None:
    """With the robot freed at 30, an effect at 31 is not fired by step."""
    a = Action(
        {ROBOT_FREE},
        [
            GroundedEffect(0.0, {ROBOT_BUSY}),
            GroundedEffect(30.0, {ROBOT_FREE}),
            GroundedEffect(31.0, {F("late")}),
        ],
        name="a",
    )
    s, _ = transition(State(0.0, {ROBOT_FREE}), a)[0]
    assert s.time == 30.0
    assert F("late") not in s.fluents
    assert queued(s) == [(31.0, ["(late)"])]


def test_4_effects_after_robot_is_free_stay_queued() -> None:
    """Def 2.2: appliance events fire later and stay in Q, at absolute times."""
    a = Action(
        {ROBOT_FREE},
        [
            GroundedEffect(0.0, {ROBOT_BUSY}),
            GroundedEffect(30.0, {ROBOT_FREE}),
            GroundedEffect(100.0, {F("appliance-done")}),
        ],
        name="a",
    )
    s, _ = transition(State(10.0, {ROBOT_FREE}), a)[0]
    assert s.time == 40.0
    assert F("appliance-done") not in s.fluents
    assert queued(s) == [(110.0, ["(appliance-done)"])]


def test_5_state_hash_includes_time() -> None:
    """§2.4, §8: two states that differ only in the clock hash differently, so caches and
    duplicate detection need their own clock-free key (M3)."""
    early = State(0.0, {ROBOT_FREE})
    late = State(5.0, {ROBOT_FREE})
    assert hash(early) != hash(late)
    assert early != late


def test_6_deletes_apply_before_adds_within_one_effect() -> None:
    """An effect that both deletes and adds p leaves p true, whatever the start state."""
    a = Action(
        {ROBOT_FREE},
        [GroundedEffect(0.0, {ROBOT_BUSY}), GroundedEffect(5.0, {ROBOT_FREE, F("p"), F("not p")})],
        name="a",
    )
    for start in ({ROBOT_FREE}, {ROBOT_FREE, F("p")}):
        s, _ = transition(State(0.0, start), a)[0]
        assert F("p") in s.fluents


def test_second_free_agent_stalls_the_clock() -> None:
    """Checked for the household's 'person as a second agent' proposal: railroad advances time
    only until *some* agent is free. With a person p1 who is free and has nothing to do, a
    transition after the robot starts a 480 s action stays at t = 0 instead of reaching the
    robot's next event, and so does transition(s, None). The framework reads any ``free`` fluent
    as the robot's (Def 2.1), so a second agent is outside the model as specified."""
    griddle = Action(
        {ROBOT_FREE},
        [GroundedEffect(0.0, {ROBOT_BUSY}), GroundedEffect(480.0, {ROBOT_FREE, F("cooked")})],
        name="griddle",
    )
    s0 = State(0.0, {ROBOT_FREE, F("free p1")})
    (s1, _p), = transition(s0, griddle)
    assert s1.time == 0.0
    (s2, _p), = transition(s1, None)
    assert s2.time == 0.0 and names(s2.fluents) == ["(free p1)"]
