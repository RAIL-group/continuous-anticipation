"""M7: Δ, Δ^idle, floors and D (Def 6.1, 6.2, §6.3, §6.4)."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from railroad.core import Action

from iaap.model import world as W
from iaap.model.problem import Problem
from iaap.model.state import SysState, sys_step
from iaap.planning.delta import ExactDelta, floors, interruption_rate, reachable_idle_states
from iaap.planning.values import optimal_value
from tests.conftest import load


def kinds(p: Problem) -> list[str]:
    return [k.kind for k in p.request_kinds]


def trajectory_states(sys: SysState, plan: list[W.Step], rng: np.random.Generator) -> list[SysState]:
    """Every epoch along the plan, and two random points inside each action (Def 2.3)."""
    out = [sys]
    for step in plan:
        if isinstance(step, Action):
            for u in sys.t + rng.uniform(0, W.busy_time(step), 2):
                world = W.adv(W.start(sys.world, step), float(u))
                done = frozenset(j for j in sys.open_tasks if not j.done_in(W.fluents(world)))
                out.append(replace(sys, world=world, open_tasks=done))
        sys = sys_step(sys, step).sys
        out.append(sys)
    return out


@pytest.mark.parametrize("domain", ["toy_oven", "toy_cups"])
def test_delta_nonnegative_along_optimal_plans(domain: str) -> None:
    """Def 5.1 row of §10: Δ_k >= 0 when p is optimal."""
    p = load(domain, "tiny")
    est = ExactDelta()
    rng = np.random.default_rng(0)
    for root in (SysState.initial(p), SysState.initial(p).arrive(kinds(p)[0], f"{kinds(p)[0]}-0")):
        _v, plan, _ = optimal_value(root)
        for s in trajectory_states(root, plan, rng):
            for k in kinds(p):
                assert est.marginal_cost(s, k) >= -1e-9


def shifted(sys: SysState, dt: float) -> SysState:
    tasks = frozenset(replace(j, release=j.release + dt, due=j.due + dt) for j in sys.open_tasks)
    return replace(sys, world=W.shift(sys.world, dt), open_tasks=tasks)


def sample_states(p: Problem, seed: int, n: int = 12) -> list[SysState]:
    rng = np.random.default_rng(seed)
    out = []
    sys = SysState.initial(p).arrive(kinds(p)[0], f"{kinds(p)[0]}-0")
    for _ in range(n):
        out.append(sys)
        options: list[W.Step] = list(W.applicable(sys.world, sys.actions, sys.fl))
        nxt = W.next_event_time(sys.world, [sys.t + float(rng.uniform(10, 300))])
        if nxt is not None:
            options.append(W.IdleWait(nxt))
        sys = sys_step(sys, options[int(rng.integers(len(options)))]).sys
    return out


@pytest.mark.parametrize("domain", ["toy_oven", "toy_cups"])
def test_shift_invariance(domain: str) -> None:
    """§2.4: Δ is unchanged by shift(s, dt) when due times shift with it."""
    p = load(domain, "tiny")
    rng = np.random.default_rng(1)
    for s in sample_states(p, 2, 8):
        dt = float(rng.uniform(1, 2000))
        for k in kinds(p):
            a = ExactDelta(cache=False).marginal_cost(s, k)
            b = ExactDelta(cache=False).marginal_cost(shifted(s, dt), k)
            assert a == pytest.approx(b)


@pytest.mark.parametrize("domain", ["toy_oven", "toy_cups"])
def test_cache_matches_uncached(domain: str) -> None:
    p = load(domain, "tiny")
    cached = ExactDelta()
    states = sample_states(p, 3, 10)
    rng = np.random.default_rng(4)
    states += [shifted(s, float(rng.uniform(1, 900))) for s in states]  # forces cache hits
    for s in states:
        for k in kinds(p):
            assert cached.marginal_cost(s, k) == pytest.approx(ExactDelta(cache=False).marginal_cost(s, k))
            assert cached.idle_cost(s, k) == pytest.approx(ExactDelta(cache=False).idle_cost(s, k))
    assert cached.stats.hits > 0 and cached.stats.exhausted == 0


def test_idle_cost_and_floor_cups() -> None:
    """A filled glass at the bar is the best-prepared state: serving takes 10 s (§6.4)."""
    p = load("toy_cups", "tiny")
    est = ExactDelta()
    assert est.idle_cost(SysState.initial(p), "drink") == pytest.approx(20 + 20 + 10)
    f = floors(est, reachable_idle_states(p), ["drink"])
    assert f == {"drink": pytest.approx(10.0)}


def test_interruption_rate() -> None:
    p = load("toy_cups", "tiny")
    est = ExactDelta()
    sys = SysState.initial(p)
    lam = p.request_kind("drink").rate.rate(0.0)
    d = est.marginal_cost(sys, "drink")
    assert interruption_rate(sys, p.rates(), est) == pytest.approx(lam * d)
    assert interruption_rate(sys, p.rates(), est, {"drink": 10.0}) == pytest.approx(lam * (d - 10.0))
    late = sys_step(sys.without_tasks(), W.IdleWait(p.E)).sys
    assert interruption_rate(late, p.rates(), est) == 0.0  # no arrivals from E on
