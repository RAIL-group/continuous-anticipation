"""M10: the exact (discretized) solver and the §10 rows it supports."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cache

import numpy as np
import pytest

from iaap.exact.expansion import expand
from iaap.exact.vi import PiStar, TooLarge, solve
from iaap.model.state import SysState
from iaap.planning.heuristic import ModelHeuristic
from iaap.planning.planners import HindsightOracle, PlannerConfig, PlanResult, ia_ap
from iaap.planning.values import HeuristicFn, optimal_value
from iaap.sim.runner import run_episode
from iaap.sim.worlds import World
from tests.conftest import load

DT_TOLERANCE = 0.05
"""|V(dt) − V(dt/2)| / V(dt/2) on the toys at dt = 10 s (measured: 3.9 % cups, 0.7 % oven)."""


@cache
def solution(domain: str, dt: float = 10.0, max_requests: int = 2, full: bool = False):
    p = load(domain, "tiny")
    return solve(p, dt, horizon=None if full else p.E + 300, max_requests=max_requests)


@pytest.mark.slow
@pytest.mark.parametrize("domain", ["toy_cups", "toy_oven"])
def test_vi_matches_rollouts(domain: str) -> None:
    """§4 Bellman equation: VI's value equals the mean of π* rollouts in the same model."""
    sol = solution(domain)
    rng = np.random.default_rng(0)
    runs = np.array([sol.rollout(rng) for _ in range(4000)])
    se = runs.std(ddof=1) / np.sqrt(len(runs))
    assert abs(runs.mean() - sol.value) < 3 * se + 1e-9, (runs.mean(), sol.value, se)
    assert sol.R_exhausted == 0


def test_halving_dt() -> None:
    a = solution("toy_cups", 10.0, 1).value
    b = solution("toy_cups", 5.0, 1).value
    assert abs(a - b) <= DT_TOLERANCE * b


def test_refuses_large_or_off_grid() -> None:
    p = load("toy_cups", "tiny")
    with pytest.raises(TooLarge):
        solve(p, 10.0, max_states=500)
    with pytest.raises(ValueError, match="multiple of dt"):
        solve(p, 20.0)


def test_policy_value_is_consistent() -> None:
    sol = solution("toy_cups", 10.0, 1)
    assert sol.value >= 0
    assert 0.0 <= sol.dropped_mass <= 1.0
    # with arrivals switched off, VI is the deterministic optimum V*_∅
    p = load("toy_cups", "tiny")
    zero = solve(p, 10.0, horizon=p.E + 300, rates={k.kind: k.rate.scaled(0.0) for k in p.request_kinds})
    assert zero.value == pytest.approx(optimal_value(SysState.initial(p))[0])


def test_first_order_expansion_is_second_order_accurate() -> None:
    """§6.2: E[cost_p] − (V^p_∅ + ∫λΔ) shrinks like λ²."""
    p = load("toy_cups", "tiny")
    h = ModelHeuristic(p).for_values
    root = SysState.initial(p)
    _v, plan, _ = optimal_value(root, h=h)
    scales = [1.0, 0.5, 0.25, 0.125]
    errs = []
    for s in scales:
        e = expand(root, plan, {k: r.scaled(s) for k, r in p.rates().items()}, grid=24, h=h)
        errs.append(abs(e.exact - e.first_order))
    slope = np.polyfit(np.log(scales), np.log(errs), 1)[0]
    assert 1.7 <= slope <= 2.5, slope


@dataclass
class FollowThenReplan:
    """'Follow p, replan exactly at each arrival' (§6.2): V*_∅-optimal replanning."""

    plan_steps: list
    h: HeuristicFn
    name: str = "follow-p"
    seen: frozenset = field(default_factory=frozenset)

    def plan(self, sys: SysState) -> PlanResult:
        ids = sys.task_ids()
        if ids - self.seen:
            self.plan_steps = optimal_value(sys, None, h=self.h)[1]
        self.seen = self.seen | ids
        if not self.plan_steps:
            return PlanResult([], 0.0, False)
        return PlanResult([self.plan_steps.pop(0)], 0.0, False)


@pytest.mark.slow
def test_expansion_matches_simulation() -> None:
    """The two-arrival expectation of §6.2 equals the simulated cost of the same policy."""
    p = load("toy_cups", "tiny")
    h = ModelHeuristic(p).for_values
    rates = {k: r.scaled(0.25) for k, r in p.rates().items()}
    root = SysState.initial(p)
    _v, plan, _ = optimal_value(root, h=h)
    e = expand(root, plan, rates, grid=60, h=h)
    costs = []
    for seed in range(3000):
        world = World.draw(p, seed, rates=rates)
        costs.append(run_episode(p, world, FollowThenReplan(list(plan), h, seen=root.task_ids())).total_cost)
    costs_a = np.array(costs)
    se = costs_a.std(ddof=1) / np.sqrt(len(costs_a))
    assert abs(costs_a.mean() - e.exact) < 3 * se + 0.02 * e.exact, (costs_a.mean(), e.exact, se)


@pytest.mark.slow
def test_ordering_oracle_pistar_iaap() -> None:
    """§10 ordering, in aggregate over worlds: oracle <= π* <= IA-AP(exact Δ)."""
    p = load("toy_cups", "tiny")
    sol = solution("toy_cups", 10.0, 3, full=True)  # a cap of 2 drops 8 % of mass and biases π*
    cfg = PlannerConfig(p, use_heuristic=True)
    oracle_c, pi_c, ia_c = [], [], []
    misses = 0
    for seed in range(80):
        world = World.draw(p, seed)
        oracle_c.append(run_episode(p, world, HindsightOracle(world.arrivals, [], world.actual)).total_cost)
        pi = PiStar(sol, ia_ap(cfg))
        pi_c.append(run_episode(p, world, pi).total_cost)
        misses += pi.misses
        ia_c.append(run_episode(p, world, ia_ap(cfg)).total_cost)
    o, s, i = map(np.array, (oracle_c, pi_c, ia_c))
    assert (o <= s + 1e-6).all() and (o <= i + 1e-6).all()
    d = i - s
    assert d.mean() >= -2 * d.std(ddof=1) / np.sqrt(len(d)), (s.mean(), i.mean(), misses)
