"""The household domain: parameters, the deterministic optimum, and the dishwasher's cup handling."""

from __future__ import annotations

import pytest

from iaap.model import world as W
from iaap.model.domain import Domain, DomainError
from iaap.model.problem import Problem
from iaap.model.state import SysState, sys_step
from iaap.planning.heuristic import ModelHeuristic
from iaap.planning.values import optimal_value
from tests.conftest import ROOT, load

HH = ROOT / "domains" / "household"


def problem() -> Problem:
    return load("household", "morning")


def act(sys: SysState, name: str) -> SysState:
    """Take the ground action called ``name`` (it must be applicable)."""
    by_name = {a.name: a for a in W.applicable(sys.world, sys.actions, sys.fl)}
    assert name in by_name, f"{name} not applicable; applicable: {sorted(by_name)}"
    return sys_step(sys, by_name[name]).sys


def wait_next(sys: SysState) -> SysState:
    nxt = W.next_event_time(sys.world)
    assert nxt is not None
    return sys_step(sys, W.IdleWait(nxt)).sys


def names(sys: SysState) -> set[str]:
    return {str(f).strip("()") for f in sys.fl}


def applicable_names(sys: SysState) -> set[str]:
    return {a.name for a in W.applicable(sys.world, sys.actions, sys.fl)}


# ------------------------------------------------------------------------------ parameters


def test_durations_are_problem_parameters() -> None:
    default = Domain.load(HH / "domain.py")
    faster = Domain.load(HH / "domain.py", {"griddle": 300.0})
    g0 = next(op for op in default.operators if op.name == "griddle")
    g1 = next(op for op in faster.operators if op.name == "griddle")
    assert max(e.time({}) for e in g0.effects) == 480.0
    assert max(e.time({}) for e in g1.effects) == 300.0
    with pytest.raises(ValueError, match="unknown domain_params"):
        Domain.load(HH / "domain.py", {"gridle": 300.0})


def test_params_on_a_domain_without_build_are_refused() -> None:
    with pytest.raises(DomainError, match="takes no domain_params"):
        Domain.load(ROOT / "domains" / "toy_oven" / "domain.py", {"x": 1})


def test_cup_count_is_a_parameter() -> None:
    six = Domain.load(HH / "domain.py", {"cups": 6})
    assert any(op.name == "fill-glass-6" for op in six.operators)
    assert not any(op.name == "fill-glass-5" for op in Domain.load(HH / "domain.py").operators)


# ------------------------------------------------------------------------------ the morning


def test_deterministic_optimum_griddles_and_hand_washes() -> None:
    """With no water requests, both chores can be on time: griddle (done by 648 s < 900 s),
    then wash by hand. The oven (≥ 1630 s) and the dishwasher (5400 s) would both be late."""
    p = problem()
    v, plan, exhausted = optimal_value(SysState.initial(p), h=ModelHeuristic(p).for_values)
    steps = [s.name for s in plan]
    assert not exhausted and v == 0.0
    assert "griddle r1" in steps and "wash-dishes r1" in steps


def test_a_glass_needs_a_clean_cup_and_returns_dirty() -> None:
    p = problem()
    s = SysState.initial(p).arrive("water-table", "w0")
    s = act(s, "fill-glass-2 r1")
    assert {"clean-cups-1", "holding-glass r1"} <= names(s)
    s = act(s, "move r1 counter table")
    s = act(s, "hand-water-2 r1 w0 table")
    assert {"dirty-cups-3", "water-served w0", "hands-empty r1"} <= names(s)
    assert not s.open_tasks or all(j.id != "w0" for j in s.open_tasks)


# ------------------------------------------------------------------------------ dishwasher

DW_FLUENTS = {f"{n}-cups-{k}" for n in ("clean", "dirty", "dw") for k in range(5)} | {
    "dw-open", "dw-loaded", "dw-running", "dw-done"}


def test_two_cups_through_a_cycle_come_out_clean_and_nothing_else_changes() -> None:
    p = problem()
    s0 = SysState(p.init, frozenset(), p.ground(), p)
    s = act(s0, "load-cup-2-0 r1")
    s = act(s, "load-cup-1-1 r1")
    assert {"dirty-cups-0", "dw-cups-2", "dw-loaded"} <= names(s)
    s = act(s, "start-dw r1")
    assert "dw-running" in names(s)
    assert not any(a.startswith(("load-cup", "unload")) for a in applicable_names(s))
    while "dw-done" not in names(s):
        s = wait_next(s)
    assert s.t == pytest.approx(10 + 10 + 5400)
    s = act(s, "unload-cups-2-2-last r1")
    assert {"clean-cups-4", "dirty-cups-0", "dw-cups-0", "dw-open"} <= names(s)
    assert names(s) - DW_FLUENTS == names(s0) - DW_FLUENTS


def test_a_cup_left_in_the_sink_stays_dirty() -> None:
    p = problem()
    s = SysState(p.init, frozenset(), p.ground(), p)
    s = act(s, "load-cup-2-0 r1")  # one of the two dirty cups goes in, the other stays in the sink
    s = act(s, "start-dw r1")
    while "dw-done" not in names(s):
        s = wait_next(s)
    assert not any(a.startswith("load-cup") for a in applicable_names(s))  # done, not yet emptied
    s = act(s, "unload-cups-2-1-last r1")
    assert {"clean-cups-3", "dirty-cups-1", "dw-cups-0", "dw-open"} <= names(s)


def test_empty_machine_cannot_start_and_dishes_unload_last() -> None:
    p = problem()
    s = SysState(p.init, frozenset(), p.ground(), p)
    assert "start-dw r1" not in applicable_names(s)
    s = act(s, "load-dishes r1")
    s = act(s, "load-cup-2-0 r1")
    s = act(s, "start-dw r1")
    while "dw-done" not in names(s):
        s = wait_next(s)
    s = act(s, "unload-cups-2-1 r1")  # the dishes are still inside: stays done
    assert "dw-open" not in names(s)
    s = act(s, "unload-dishes-last r1")
    assert {"dishes-clean", "dw-open", "clean-cups-3"} <= names(s)


# ------------------------------------------------------------------------------ set-out glass
# Option A with the robot attending at the spot: serving from a set-out glass takes the robot,
# free and at that spot, attend_glass seconds. It saves the fill and the trip from the counter.


def glass_at_seat_then_griddle() -> SysState:
    """Fill a glass, set it at the seat, come back and start griddling (robot busy 480 s)."""
    p = problem()
    s = SysState.initial(p)
    for name in ("fill-glass-2 r1", "move r1 counter seat", "set-glass r1 seat",
                 "move r1 seat counter", "mix r1"):
        s = act(s, name)
    assert "set-at seat" in names(s)
    return s


def test_request_during_a_hold_is_served_from_the_glass_after_the_hold() -> None:
    """(a) A request from the seat arrives mid-griddle. It waits for the griddle, then the walk
    (21 s) and attend_glass (3 s): no fill, but the hold is not skipped (the option-A bias)."""
    from iaap.model.state import Arrival

    s = glass_at_seat_then_griddle()
    griddle = next(a for a in W.applicable(s.world, s.actions, s.fl) if a.name == "griddle r1")
    u = s.t + 200.0
    r = sys_step(s, griddle, arrivals=[Arrival(u, "water-seat", "w0")])
    s = r.sys
    end = s.t
    assert any(j.id == "w0" for j in s.open_tasks)
    s = act(s, "move r1 counter seat")
    assert "attend-glass-2 r1 w0 seat" in applicable_names(s)
    assert not any(a.startswith("fill-glass") for a in applicable_names(s))  # not at the counter
    r = sys_step(s, next(a for a in s.actions if a.name == "attend-glass-2 r1 w0 seat"))
    assert r.completions["w0"] == pytest.approx(end + 21.0 + 3.0)
    assert r.completions["w0"] - u == pytest.approx(280.0 + 24.0)
    assert {"water-served w0", "dirty-cups-3"} <= names(r.sys) and "set-at seat" not in names(r.sys)


def test_one_glass_serves_one_request() -> None:
    """(b) Two requests at the seat, one glass: the second needs a fresh glass from the counter."""
    s = glass_at_seat_then_griddle().arrive("water-seat", "w0").arrive("water-seat", "w1")
    s = act(s, "move r1 counter seat")
    s = act(s, "attend-glass-2 r1 w0 seat")
    assert not any(a.startswith("attend-glass") for a in applicable_names(s))
    s = act(s, "move r1 seat counter")
    s = act(s, "fill-glass-1 r1")
    s = act(s, "move r1 counter seat")
    s = act(s, "hand-water-3 r1 w1 seat")
    assert {"water-served w0", "water-served w1", "dirty-cups-4", "clean-cups-0"} <= names(s)


def test_no_glass_no_attend() -> None:
    """(c) Without a set-out glass, attend-glass never applies, even at the right spot."""
    s = SysState.initial(problem()).arrive("water-seat", "w0").arrive("water-table", "w1")
    for spot in ("seat", "table"):
        here = act(s, f"move r1 counter {spot}")
        assert not any(a.startswith("attend-glass") for a in applicable_names(here))


def test_glass_only_at_serving_spots_and_one_per_spot() -> None:
    s = act(SysState.initial(problem()), "fill-glass-2 r1")
    assert not any(a.startswith("set-glass") for a in applicable_names(s))  # not at the counter
    s = act(s, "move r1 counter table")
    s = act(s, "set-glass r1 table")
    s = act(s, "move r1 table counter")
    s = act(s, "fill-glass-1 r1")
    s = act(s, "move r1 counter table")
    assert "set-glass r1 table" not in applicable_names(s)
