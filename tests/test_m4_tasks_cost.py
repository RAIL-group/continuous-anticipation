"""M4: tasks, the system transition and exact lateness (Def 3.1–3.3, 4.1, 4.4, 5.1)."""

from __future__ import annotations

import numpy as np
import pytest
from railroad.core import Action, Fluent as F

from iaap.model import world as W
from iaap.model.cost import late_count, lateness
from iaap.model.problem import Problem
from iaap.model.state import Arrival, SysState, is_terminal, sys_step
from iaap.model.task import make_request, request_name
from tests.conftest import load


def act(sys: SysState, name: str):
    matches = [a for a in sys.actions if a.name == name]
    assert matches, f"no action {name!r}"
    assert W.is_applicable(matches[0], sys.fl), f"{name!r} not applicable at t={sys.t}"
    return matches[0]


def run(sys: SysState, script: list, arrivals: dict[int, list[Arrival]] | None = None):
    """Run a script of action names / ('wait', until); arrivals keyed by script index."""
    total, completions = 0.0, {}
    for i, item in enumerate(script):
        step = W.IdleWait(item[1]) if isinstance(item, tuple) else act(sys, item)
        r = sys_step(sys, step, (arrivals or {}).get(i, []))
        total += r.cost
        completions |= r.completions
        sys = r.sys
    return sys, total, completions


# ---------------------------------------------------------------- toy_oven, hand-computed


def test_oven_chore_completed_by_appliance_after_robot_free() -> None:
    p = load("toy_oven", "tiny")
    sys = SysState.initial(p)
    assert [j.id for j in sys.open_tasks] == ["bake-tray"]
    sys, cost, done = run(sys, ["drive r1 counter stove", "preheat r1 oven1 stove", ("wait", 220.0),
                               "bake r1 oven1 stove tray"])
    assert sys.t == 240.0 and W.is_free(sys.world) and sys.open_tasks  # robot free, dish not baked
    assert cost == 0.0
    r = sys_step(sys, W.IdleWait(340.0))
    assert r.completions == {"bake-tray": 340.0}  # by the appliance effect
    assert r.cost == pytest.approx(40.0)  # due 300


def test_oven_request_arriving_mid_action_waits() -> None:
    """Non-preemption (§2.2): a request at 25, during preheat (20–30), waits until 30."""
    p = load("toy_oven", "tiny")
    sys = SysState.initial(p)
    arrive = {1: [Arrival(25.0, "call", "call-0")]}
    sys, cost, done = run(sys, ["drive r1 counter stove", "preheat r1 oven1 stove",
                               "drive r1 stove table", "serve r1 call-0",
                               "drive r1 table stove", ("wait", 220.0), "bake r1 oven1 stove tray",
                               ("wait", 340.0)], arrive)
    assert done == {"call-0": 70.0, "bake-tray": 340.0}
    assert cost == pytest.approx(45.0 + 40.0)
    assert not sys.open_tasks


def test_oven_chore_released_mid_action() -> None:
    from iaap.model.task import ChoreSpec

    p = load("toy_oven", "tiny")
    sys = SysState(p.init, frozenset(), p.ground(), p)
    chore = ChoreSpec("late-one", ("at r1 table",), 10.0, 12.0)
    r = sys_step(sys, act(sys, "drive r1 counter table"), releases=[chore])
    assert r.completions == {"late-one": 20.0}
    assert r.cost == pytest.approx(8.0)  # open 10–20, due 12


# ---------------------------------------------------------------- toy_cups, hand-computed


def test_cups_chore_on_time() -> None:
    sys, cost, done = run(SysState.initial(load("toy_cups", "tiny")), ["wash r1 g1"])
    assert done == {"wash-g1": 30.0} and cost == 0.0


def test_cups_request_at_start() -> None:
    sys = SysState.initial(load("toy_cups", "tiny")).arrive("drink", "drink-0")
    sys, cost, done = run(sys, ["drive r1 sink bar", "pour r1 g2", "hand r1 drink-0 g2",
                               "drive r1 bar sink", "wash r1 g1"])
    assert done == {"drink-0": 50.0, "wash-g1": 100.0}
    assert cost == pytest.approx(50.0)
    assert F("dirty g2") in sys.fl


def test_cups_arrival_at_end_of_action_joins() -> None:
    arrive = {0: [Arrival(30.0, "drink", "drink-0")]}
    sys, cost, done = run(SysState.initial(load("toy_cups", "tiny")),
                          ["wash r1 g1", "drive r1 sink bar", "pour r1 g2", "hand r1 drink-0 g2"], arrive)
    assert done == {"wash-g1": 30.0, "drink-0": 80.0}
    assert cost == pytest.approx(50.0)


# ---------------------------------------------------------------- properties


@pytest.mark.parametrize("split", [10.0, 55.5, 99.0])
def test_additivity_of_idle_waits(split: float) -> None:
    p = load("toy_cups", "tiny")
    sys = SysState.initial(p).arrive("drink", "drink-0")
    whole = sys_step(sys, W.IdleWait(100.0)).cost
    first = sys_step(sys, W.IdleWait(split))
    second = sys_step(first.sys, W.IdleWait(100.0), [])
    assert first.cost + second.cost == pytest.approx(whole) == pytest.approx(2 * 100.0 - 100.0)


def random_episode(p: Problem, seed: int, steps: int = 25):
    rng = np.random.default_rng(seed)
    sys = SysState.initial(p)
    kinds = [k.kind for k in p.request_kinds]
    counts = {k: 0 for k in kinds}
    total, completions = 0.0, {}
    tasks = {j.id: j for j in sys.open_tasks}
    for _ in range(steps):
        options: list[Action | W.IdleWait] = list(W.applicable(sys.world, sys.actions, sys.fl))
        nxt = W.next_event_time(sys.world, [sys.t + float(rng.uniform(5, 60))])
        assert nxt is not None
        options.append(W.IdleWait(nxt))
        step = options[int(rng.integers(len(options)))]
        t1 = step.until if isinstance(step, W.IdleWait) else sys.t + W.busy_time(step)
        arrivals = []
        for u in np.sort(rng.uniform(sys.t, t1, int(rng.poisson(0.5)))):
            if sys.t < u <= t1:
                k = kinds[int(rng.integers(len(kinds)))]
                arrivals.append(Arrival(float(u), k, request_name(k, counts[k])))
                tasks[arrivals[-1].name] = make_request(p, k, float(u), arrivals[-1].name)[0]
                counts[k] += 1
        r = sys_step(sys, step, arrivals)
        total += r.cost
        completions |= r.completions
        sys = r.sys
    return sys, total, completions, tasks


@pytest.mark.parametrize("seed", range(8))
def test_integral_form_equals_sum_of_lateness(tiny: Problem, seed: int) -> None:
    """Def 3.3: ∫ ℓ = Σ_j L_j, with tasks still open charged up to the last clock."""
    sys, total, completions, tasks = random_episode(tiny, seed)
    expected = 0.0
    for tid, j in tasks.items():
        expected += lateness(j, completions.get(tid, sys.t))
    assert total == pytest.approx(expected)


def test_with_request_keeps_robot_and_queue() -> None:
    p = load("toy_oven", "tiny")
    sys = SysState.initial(p)
    s1 = sys_step(sys, act(sys, "drive r1 counter stove")).sys
    s2 = sys_step(s1, act(s1, "preheat r1 oven1 stove")).sys
    plus = s2.with_request("call")
    hyp = "__hyp_call"
    assert plus.t == s2.t
    assert W.pending(plus.world) == W.pending(s2.world) or [
        (t, W.effect_key(e)) for t, e in W.pending(plus.world)] == [(t, W.effect_key(e)) for t, e in W.pending(s2.world)]
    assert plus.fl == s2.fl | {F(f"asking {hyp}")}
    (new,) = plus.open_tasks - s2.open_tasks
    assert new.release == new.due == s2.t and new.kind == "call"
    assert {a.name for a in plus.actions} - {a.name for a in s2.actions} == {f"serve r1 {hyp}"}


def test_late_count_and_terminal() -> None:
    p = load("toy_cups", "tiny")
    sys = SysState.initial(p).arrive("drink", "drink-0")
    assert late_count(sys.open_tasks, 0.0) == 0
    assert late_count(sys.open_tasks, 1.0) == 1
    assert late_count(sys.open_tasks, 201.0) == 2
    assert not is_terminal(sys)
    empty = SysState(W.idle_wait(p.init, p.E), frozenset(), p.ground(), p)
    assert is_terminal(empty)
    assert not is_terminal(empty, p.chores)
