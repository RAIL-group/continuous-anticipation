"""M12: model-derived heuristic and idle-slack dominance (§8), checked against the h = 0 search."""

from __future__ import annotations

import pytest

from iaap.model.state import SysState
from iaap.planning.delta import ExactDelta
from iaap.planning.heuristic import ModelHeuristic
from iaap.planning.planners import Planner, PlannerConfig, end_ap, ia_ap, keep_free, myopic
from iaap.planning.values import DeterministicSpace, optimal_value, search
from tests.conftest import load
from tests.test_m8_planners import sample_roots

DOMAINS = ["toy_cups", "toy_oven"]


def planners(cfg: PlannerConfig) -> list[Planner]:
    return [myopic(cfg), end_ap(cfg), keep_free(cfg, 2.0), ia_ap(cfg)]


@pytest.mark.parametrize("domain", DOMAINS)
def test_values_heuristic_admissible_and_zero_at_goals(domain: str) -> None:
    p = load(domain, "tiny")
    h = ModelHeuristic(p).for_values
    for root in sample_roots(p, 10, 12):
        v, _plan, _ = optimal_value(root)
        assert h(root) <= v + 1e-9
        assert h(root.without_tasks()) == 0.0
        assert optimal_value(root, h=h)[0] == pytest.approx(v)  # same value with the heuristic


@pytest.mark.parametrize("domain", [pytest.param("toy_cups"), pytest.param("toy_oven", marks=pytest.mark.slow)])
def test_objective_heuristics_admissible(domain: str) -> None:
    """h(n) <= the optimal J from n, found by the h = 0 search, for every planner."""
    p = load(domain, "tiny")
    base = PlannerConfig(p, use_heuristic=False, estimator=ExactDelta(h=ModelHeuristic(p).for_values))
    for root in sample_roots(p, 11, 6):
        for planner in planners(base):
            pricing = planner.objective.step_cost.pricing
            end = planner.objective.end_term.kind
            c = planner.objective.step_cost.c
            h = ModelHeuristic(p, p.rates(), {}).for_objective(pricing, end, c)
            exact = planner.plan(root).J
            assert h(root, root.t) <= exact + 1e-9, planner.name
            assert h(root.without_tasks(), root.t) == 0.0


@pytest.mark.parametrize("domain", [pytest.param("toy_cups"), pytest.param("toy_oven", marks=pytest.mark.slow)])
@pytest.mark.parametrize("floors", [False, True])
def test_same_optimum_with_heuristic_and_dominance(domain: str, floors: bool) -> None:
    """Every planner returns the same J with (h, dominance) as with (h = 0, no dominance)."""
    p = load(domain, "tiny")
    est = ExactDelta(h=ModelHeuristic(p).for_values)
    base = PlannerConfig(p, estimator=est, use_floors=floors)
    fast = PlannerConfig(p, estimator=est, use_floors=floors, floor_values=base.floors,
                         use_heuristic=True, dominance=True)
    for root in sample_roots(p, 12, 6):
        for a, b in zip(planners(base), planners(fast)):
            ra, rb = a.plan(root), b.plan(root)
            assert not ra.exhausted and not rb.exhausted
            assert rb.J == pytest.approx(ra.J, abs=1e-6), (a.name, root.t)
            assert rb.stats["expanded"] <= ra.stats["expanded"]


@pytest.mark.parametrize("domain", DOMAINS)
def test_nested_values_with_dominance(domain: str) -> None:
    p = load(domain, "tiny")
    h = ModelHeuristic(p).for_values
    for root in sample_roots(p, 13, 10):
        plain = optimal_value(root)[0]
        space = DeterministicSpace(root, h=h, wait_cost=lambda n, t: _lateness_wait(n, t))
        assert search(space).cost == pytest.approx(plain)


def _lateness_wait(n: SysState, until: float) -> float:
    from iaap.model import world as W
    from iaap.model.state import sys_step

    return sys_step(n, W.IdleWait(until)).cost


@pytest.mark.slow
def test_full_h0_baseline_on_cups() -> None:
    """The strict baseline: h = 0 everywhere (nested searches too), no dominance."""
    p = load("toy_cups", "tiny")
    base = PlannerConfig(p)
    fast = PlannerConfig(p, use_heuristic=True, dominance=True)
    for root in sample_roots(p, 14, 4):
        for a, b in zip(planners(base), planners(fast)):
            assert b.plan(root).J == pytest.approx(a.plan(root).J, abs=1e-6), a.name


def test_spec_dominance_rule_loses_the_optimum() -> None:
    """Pins the finding reported for Sam and Greg: §8's dominance as written assumes the earlier
    node can wait until any t', but ω waits only until the next event (Def 2.5). On toy_oven
    it prunes IA-AP's optimal plan; the "safe" rule does not."""
    p = load("toy_oven", "tiny")
    root = SysState.initial(p)
    est = ExactDelta(h=ModelHeuristic(p).for_values)
    exact = ia_ap(PlannerConfig(p, estimator=est, use_heuristic=True)).plan(root).J
    safe = ia_ap(PlannerConfig(p, estimator=est, use_heuristic=True, dominance=True)).plan(root).J
    spec = ia_ap(PlannerConfig(p, estimator=est, use_heuristic=True, dominance=True,
                               dominance_rule="spec")).plan(root).J
    assert safe == pytest.approx(exact)
    assert spec > exact + 1.0
