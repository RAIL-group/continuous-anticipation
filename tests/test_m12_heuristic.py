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
            goal = root.without_tasks()
            assert h(goal, root.t) <= planner.objective.end_term(goal, root.t) + 1e-9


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


@pytest.mark.parametrize("domain", DOMAINS)
def test_lazy_phi_and_work_bound_keep_the_optimum(domain: str) -> None:
    """Lazy Φ and the robot-work term (both exact) give the same J as eager Φ with h = J-only."""
    from dataclasses import replace as dc_replace

    p = load(domain, "tiny")
    est = ExactDelta(h=ModelHeuristic(p).for_values)
    cfg = PlannerConfig(p, estimator=est, use_heuristic=True, dominance=True)
    for root in sample_roots(p, 15, 4):
        for planner in (end_ap(cfg), ia_ap(cfg)):
            eager = dc_replace(planner, end_bound=None,
                               heuristic=ModelHeuristic(p, p.rates(), {}).for_objective(
                                   planner.objective.step_cost.pricing,
                                   planner.objective.end_term.kind))
            a, b = planner.plan(root), eager.plan(root)
            assert a.J == pytest.approx(b.J, abs=1e-6), planner.name
            assert a.stats["phi_evaluated"] <= b.stats["phi_evaluated"]


def test_work_bound_is_admissible() -> None:
    """The relaxed robot work is at most the robot time of an optimal V*_∅ plan."""
    from iaap.model import world as W

    for domain in DOMAINS:
        p = load(domain, "tiny")
        mh = ModelHeuristic(p)
        for root in sample_roots(p, 16, 8):
            _v, plan, _ = optimal_value(root, h=mh.for_values)
            rt = sum(W.busy_time(s) for s in plan if not isinstance(s, (W.IdleWait, W.Finish)))
            assert mh.work_bound(root) <= rt + 1e-9


@pytest.mark.parametrize("domain", [*DOMAINS, "household"])
def test_fast_relaxed_times_match_the_reference(domain: str) -> None:
    """The integer-indexed, cached relaxation returns the same times as the plain one."""
    from iaap.planning.heuristic import RelaxedTimes

    p = load(domain, "tiny" if domain != "household" else "morning")
    roots = sample_roots(p, 17, 8) if domain != "household" else [SysState.initial(p)]
    rt = RelaxedTimes()
    for root in roots:
        # every state along an optimal plan, with each request kind added
        _v, plan, _ = optimal_value(root, h=ModelHeuristic(p).for_values)
        from iaap.model.state import sys_step

        states, s = [root], root
        for step in plan:
            s = sys_step(s, step).sys
            states.append(s)
        for st in states:
            for x in [st, *(st.with_request(k.kind) for k in p.request_kinds)]:
                if not x.open_tasks:
                    continue
                targets = frozenset().union(*(j.goal for j in x.open_tasks))
                for work in (False, True):
                    ref = (rt.work if work else rt.earliest)(x, None)
                    fast = rt.targets(x, targets, work)
                    again = rt.targets(x, targets, work)  # from the cache
                    for f in targets:
                        assert fast[f] == pytest.approx(ref.get(f, float("inf"))), (str(f), work)
                        assert again[f] == fast[f]


@pytest.mark.parametrize("domain", DOMAINS)
def test_joint_bound_is_admissible(domain: str) -> None:
    """The robot-coupled bound never exceeds Φ at a goal, or J from a root, for any planner."""
    p = load(domain, "tiny")
    est = ExactDelta(h=ModelHeuristic(p).for_values)
    cfg = PlannerConfig(p, estimator=est, use_heuristic=True)
    for root in sample_roots(p, 18, 6):
        mh = ModelHeuristic(p, p.rates())
        mh.prepare(root)
        assert mh.joint is not None
        assert mh.window_bound(root.t, p.E) >= mh.arrival_bound(root.t, p.E)
        for planner in (end_ap(cfg), ia_ap(cfg)):
            res = planner.plan(root)
            pricing = planner.objective.step_cost.pricing
            end = planner.objective.end_term.kind
            h = mh.for_objective(pricing, end)
            assert h(root, root.t) <= res.J + 1e-9, planner.name
            # and Φ at the plan's own goal state is at least the end bound
            from iaap.model.state import sys_step

            g = root
            for step in res.plan:
                g = sys_step(g, step).sys
            bound = mh.end_bound(end)
            assert bound is not None
            assert bound(g, root.t) <= planner.objective.end_term(g, root.t) + 1e-9


def test_joint_bound_on_household_matches_the_best_finish() -> None:
    p = load("household", "morning")
    mh = ModelHeuristic(p, p.rates())
    mh.prepare(SysState.initial(p))
    assert mh.joint is not None
    # glasses at both spots, robot at one: 3 s for that spot, 15 + 3 s for the other
    assert mh.joint.window(0.0, p.E) == pytest.approx(sum(r.integral(0.0, p.E) for r in p.rates().values()) / 2 * 21.0)
