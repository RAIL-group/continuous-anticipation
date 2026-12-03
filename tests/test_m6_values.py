"""M6: V^p_∅ and V*_∅ (Def 5.1), against exhaustive plan enumeration."""

from __future__ import annotations

import math

import pytest

from iaap.model import world as W
from iaap.model.state import SysState, sys_step
from iaap.planning.values import DeterministicSpace, PlanError, optimal_value, plan_value
from tests.conftest import load


def enumerate_plans(sys: SysState, depth: int):
    """Every plan of at most ``depth`` steps from ``sys`` that completes its open tasks, using
    the same successors as the search (actions, ω to the next event, κ)."""
    space = DeterministicSpace(sys)
    out: list[list[W.Step]] = []

    def go(n: SysState, plan: list[W.Step]) -> None:
        if not n.open_tasks:
            out.append(plan)
            return
        if len(plan) == depth:
            return
        for step, child, _c in space.successors(n):
            go(child, [*plan, step])

    go(sys, [])
    return out


CASES = [
    ("toy_cups", lambda p: SysState.initial(p).arrive("drink", "drink-0"), 6),
    ("toy_oven", lambda p: SysState.initial(p), 6),
    ("toy_oven", lambda p: SysState.initial(p).arrive("call", "call-0"), 7),
]


@pytest.mark.parametrize(("domain", "make", "depth"), CASES, ids=["cups+drink", "oven", "oven+call"])
def test_optimal_is_best_enumerated_plan(domain: str, make, depth: int) -> None:
    sys = make(load(domain, "tiny"))
    value, plan, exhausted = optimal_value(sys)
    assert not exhausted and math.isfinite(value)
    assert plan_value(sys, plan) == pytest.approx(value)
    plans = enumerate_plans(sys, depth)
    assert plans
    values = [plan_value(sys, p) for p in plans]
    assert min(values) >= value - 1e-9
    if len(plan) <= depth:
        assert min(values) == pytest.approx(value)


def test_hand_value_cups() -> None:
    sys = SysState.initial(load("toy_cups", "tiny")).arrive("drink", "drink-0")
    value, plan, _ = optimal_value(sys)
    assert value == pytest.approx(50.0)  # drive 20 + pour 20 + hand 10; the chore is on time


@pytest.mark.parametrize("domain,kind", [("toy_cups", "drink"), ("toy_oven", "call")])
def test_monotone_in_requests(domain: str, kind: str) -> None:
    """§5: V*_∅(ŝ + k@t) >= V*_∅(ŝ)."""
    p = load(domain, "tiny")
    sys = SysState.initial(p)
    for step in [None, *W.applicable(sys.world, sys.actions, sys.fl)]:
        s = sys if step is None else sys_step(sys, step).sys
        assert optimal_value(s.with_request(kind))[0] >= optimal_value(s)[0] - 1e-9


def test_value_is_cost_to_go_for_a_late_task() -> None:
    """Lateness accrued before t is not counted (Def 5.1)."""
    p = load("toy_cups", "tiny")
    sys = SysState.initial(p)
    late = sys_step(sys, W.IdleWait(500.0)).sys  # the chore was due at 200
    assert late.open_tasks
    value, _plan, _ = optimal_value(late)
    assert value == pytest.approx(30.0)  # washing takes 30 s from now; the 300 s before are sunk


def test_committed_state_starts_with_kappa() -> None:
    p = load("toy_oven", "tiny")
    sys = SysState.initial(p)
    drive = next(a for a in sys.actions if a.name == "drive r1 counter stove")
    mid = sys.with_world(W.adv(W.start(sys.world, drive), 5.0))
    value, plan, _ = optimal_value(mid)
    assert isinstance(plan[0], W.Finish)
    assert value == pytest.approx(optimal_value(sys_step(sys, drive).sys)[0])


def test_plan_must_finish_tasks() -> None:
    sys = SysState.initial(load("toy_cups", "tiny"))
    with pytest.raises(PlanError):
        plan_value(sys, [])
    assert optimal_value(sys.without_tasks()) == (0.0, [], False)
