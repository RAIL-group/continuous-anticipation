"""M8: objectives and planners (§7, §6.4)."""

from __future__ import annotations

import numpy as np
import pytest
from railroad.core import Action

from iaap.model import world as W
from iaap.model.problem import Problem
from iaap.model.state import SysState, sys_step
from iaap.planning.objective import StepCost
from iaap.planning.planners import Planner, PlannerConfig, end_ap, ia_ap, keep_free, myopic
from tests.conftest import load


def planners(cfg: PlannerConfig) -> list[Planner]:
    return [myopic(cfg), end_ap(cfg), keep_free(cfg, 2.0), ia_ap(cfg)]


def sample_roots(p: Problem, seed: int, n: int) -> list[SysState]:
    """Decision epochs from random walks, with a request sometimes added."""
    rng = np.random.default_rng(seed)
    kind = p.request_kinds[0].kind
    out: list[SysState] = []
    sys = SysState.initial(p)
    count = 0
    while len(out) < n:
        if rng.uniform() < 0.3:
            sys = sys.arrive(kind, f"{kind}-{count}")
            count += 1
        out.append(sys)
        options: list[W.Step] = list(W.applicable(sys.world, sys.actions, sys.fl))
        nxt = W.next_event_time(sys.world, [sys.t + float(rng.uniform(10, 200))])
        if nxt is not None:
            options.append(W.IdleWait(nxt))
        sys = sys_step(sys, options[int(rng.integers(len(options)))]).sys
        if sys.t > p.E + 300:
            sys = SysState.initial(p)
    return out


DOMAINS = ["toy_cups", "toy_oven"]


@pytest.mark.parametrize("domain", DOMAINS)
def test_consistency_appending_idle_wait(domain: str) -> None:
    """§7, §10: appending an idle wait to a goal plan leaves J unchanged, for every planner."""
    p = load(domain, "tiny")
    cfg = PlannerConfig(p, use_heuristic=True)
    checked = 0
    for root in sample_roots(p, 0, 6):
        for planner in planners(cfg):
            res = planner.plan(root)
            assert not res.exhausted
            goal = root
            for step in res.plan:
                goal = sys_step(goal, step).sys
            nxt = W.next_event_time(goal.world, [p.E])
            if nxt is None or not goal.free:
                continue
            j = planner.objective.evaluate(root, res.plan)
            assert j == pytest.approx(res.J, abs=1e-6)
            j_wait = planner.objective.evaluate(root, [*res.plan, W.IdleWait(nxt)])
            assert j_wait == pytest.approx(j, abs=1e-6), (planner.name, root.t, nxt)
            checked += 1
    assert checked >= 8


@pytest.mark.parametrize("domain", DOMAINS)
def test_floors_are_a_constant_shift(domain: str) -> None:
    """§6.4: with and without floors, every planner picks an equally good plan, and the
    objectives differ by exactly Σ_k f_k Λ̂_k(t_i, E) (0 for myopic, which prices no arrivals)."""
    p = load(domain, "tiny")
    plain = PlannerConfig(p, use_heuristic=True)
    floored = PlannerConfig(p, use_heuristic=True, use_floors=True, estimator=plain.estimator)
    f = floored.floors
    assert all(v > 0 for v in f.values())
    for root in sample_roots(p, 1, 4):
        shift = sum(f[k] * r.integral(root.t, p.E) for k, r in p.rates().items())
        for a, b in zip(planners(plain), planners(floored)):
            ra, rb = a.plan(root), b.plan(root)
            expected = 0.0 if a.name == "myopic" else shift
            assert ra.J - rb.J == pytest.approx(expected, abs=1e-6), a.name
            # the floored plan is optimal for the plain objective too
            assert a.objective.evaluate(root, rb.plan) == pytest.approx(ra.J, abs=1e-6), a.name


@pytest.mark.parametrize("domain", DOMAINS)
def test_end_ap_term_decomposes(domain: str) -> None:
    """§7 design rule: End-AP's Φ = IA-AP's after-plan term + the [t_i, T_p) part priced at
    Δ^idle(s̄_g), from the same function."""
    p = load(domain, "tiny")
    cfg = PlannerConfig(p, use_heuristic=True)
    e, i = end_ap(cfg).objective.end_term, ia_ap(cfg).objective.end_term
    for root in sample_roots(p, 2, 6):
        goal = root.without_tasks()
        for t_i in (0.0, root.t / 2, root.t):
            vap = e(goal, t_i)
            assert vap == pytest.approx(i.after_plan(goal) + e.window_price(goal, t_i, goal.t), abs=1e-9)
            est = cfg.estimator
            assert est is not None
            direct = sum(r.integral(t_i, p.E) * est.idle_cost(goal, k) for k, r in p.rates().items())
            assert vap == pytest.approx(direct, abs=1e-9)


@pytest.mark.parametrize("domain", DOMAINS)
def test_midaction_closed_form_equals_quadrature(domain: str) -> None:
    """Over a committed span Δ_k(ŝ_u) is affine in u, so Gauss–Legendre at the mid-action
    states matches the closed form."""
    p = load(domain, "tiny")
    cfg = PlannerConfig(p, use_heuristic=True)
    exact = StepCost("delta", p.rates(), cfg.estimator)
    search = StepCost("delta", p.rates(), cfg.estimator, gl_points=2, midaction="search")
    checked = 0
    for root in sample_roots(p, 3, 8):
        for a in W.applicable(root.world, root.actions, root.fl):
            r = sys_step(root, a)
            assert exact.pricing_integral(root, a, r) == pytest.approx(
                search.pricing_integral(root, a, r), rel=1e-7, abs=1e-7)
            checked += 1
    assert checked > 10


def test_idle_quadrature_converges() -> None:
    p = load("toy_oven", "tiny")
    cfg = PlannerConfig(p, use_heuristic=True)
    sys = SysState.initial(p).arrive("call", "call-0")
    drive = next(a for a in sys.actions if a.name == "drive r1 counter stove")
    sys = sys_step(sys, drive).sys
    heat = next(a for a in sys.actions if a.name.startswith("preheat"))
    sys = sys_step(sys, heat).sys  # oven hot at 220: the robot can idle until then
    wait = W.IdleWait(220.0)
    r = sys_step(sys, wait)
    values = [StepCost("delta", p.rates(), cfg.estimator, gl_points=n).pricing_integral(sys, wait, r)
              for n in (1, 2, 4, 8, 16)]
    errors = [abs(v - values[-1]) for v in values[:-1]]
    # Δ along a wait is piecewise linear with kinks (lateness), so convergence is algebraic.
    assert errors[-1] <= errors[0] + 1e-12
    assert errors[-1] < 1e-2 * abs(values[-1])


def test_planners_differ_only_in_terms() -> None:
    p = load("toy_cups", "tiny")
    cfg = PlannerConfig(p)
    table = {pl.name: (pl.objective.step_cost.pricing, pl.objective.end_term.kind) for pl in planners(cfg)}
    assert table == {"myopic": ("none", "none"), "end-ap": ("none", "vap"),
                     "keep-free@2": ("keep_free", "vap"), "ia-ap": ("delta", "after_plan_idle")}


def test_ia_ap_prepares_when_idle() -> None:
    """§7: with O = ∅, IA-AP's plan is idle preparation (fill a glass at the bar)."""
    p = load("toy_cups", "tiny")
    cfg = PlannerConfig(p, use_heuristic=True)
    root = sys_step(SysState.initial(p), next(a for a in SysState.initial(p).actions
                                                if a.name == "wash r1 g1")).sys
    assert not root.open_tasks
    res = ia_ap(cfg).plan(root)
    assert [s.name for s in res.plan if isinstance(s, Action)][-1].startswith("pour")
    assert myopic(cfg).plan(root).plan == []


def test_goal_cap_plans_for_requests_and_near_chores() -> None:
    """§11's cap (off by default): requests always, chores only if due within the window."""
    from dataclasses import replace

    from iaap.planning.planners import GoalCap

    p = load("toy_cups", "tiny")
    root = SysState.initial(p).arrive("drink", "drink-0")
    far = replace(root, open_tasks=frozenset(
        replace(j, due=j.due + 10_000) if j.kind is None else j for j in root.open_tasks))
    cap = GoalCap(max_chores=3, window=600.0)
    assert {j.kind for j in cap.chores(far)} == {None}  # the nearest chore alone, none in window
    assert len(cap.chores(far)) == 1
    planned = myopic(PlannerConfig(p, use_heuristic=True, goal_cap=cap)).plan(root)
    plain = myopic(PlannerConfig(p, use_heuristic=True)).plan(root)
    assert planned.J == pytest.approx(plain.J)  # one chore in the window: the same problem
    assert planned.stats["capped_out"] == 0 and planned.stats["retried"] is False
