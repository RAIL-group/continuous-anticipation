"""The first-order expansion of §6.2, computed for a fixed plan.

E[cost_p] for the policy "follow p, replan exactly (V*_∅) at each arrival" is written as the
Poisson sum over the number of arrivals (§6.2, "The expectation"), with ordered arrival times:

    E = e^{-Λ} [ c_0 + Σ_k ∫ λ_k(u) cost_1(u, k) du + Σ_{k,k'} ∬_{u<v} λ_k(u) λ_{k'}(v) cost_2 du dv ] + O(Λ³)

where c_0 = V^p_∅(ŝ_i), cost_1 = c_p[t_i, u] + V*_∅(ŝ_p(u) + k@u), and cost_2 follows the plan
replanned at u until v, then adds V*_∅ with the second request. The first-order prediction is
V^p_∅(ŝ_i) + Σ_k ∫ λ_k Δ_k(u; p) du (Def 6.1). Integrals use the midpoint rule on a grid.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from railroad.core import Action

from ..model import world as W
from ..model.rates import PiecewiseRate
from ..model.state import SysState, sys_step
from ..planning.values import HeuristicFn, optimal_value


def state_along(sys: SysState, plan: Sequence[W.Step], u: float) -> tuple[SysState, float]:
    """(ŝ_p(u), c_p[t, u]): the plan's state at u (mid-action if u falls inside an action, idle at
    the goal state after the plan ends) and the lateness accrued until u (Def 2.3, 5.1)."""
    cost = 0.0
    for step in plan:
        r = sys_step(sys, step)
        if r.sys.t <= u:
            cost += r.cost
            sys = r.sys
            continue
        base = sys.with_world(W.start(sys.world, step)) if isinstance(step, Action) else sys
        part = sys_step(base, W.IdleWait(u))
        return part.sys, cost + part.cost
    if u > sys.t:
        part = sys_step(sys, W.IdleWait(u))
        return part.sys, cost + part.cost
    return sys, cost


@dataclass
class Expansion:
    exact: float
    """E[cost_p] through two arrivals."""
    first_order: float
    """V^p_∅ + Σ_k ∫ λ_k Δ_k(u; p) du."""
    Lambda: float


def expand(
    sys: SysState,
    plan: Sequence[W.Step],
    rates: Mapping[str, PiecewiseRate],
    grid: int = 24,
    h: HeuristicFn | None = None,
) -> Expansion:
    E = sys.problem.E
    t_i = sys.t
    du = (E - t_i) / grid
    times = [t_i + (i + 0.5) * du for i in range(grid)]
    kinds = sorted(rates)
    Lam = Lam_grid(rates, times, du)
    _end, c0 = state_along(sys, plan, _plan_end(sys, plan))

    def V(s: SysState) -> float:
        return optimal_value(s, None, h=h)[0]

    I1 = 0.0
    I2 = 0.0
    for i, u in enumerate(times):
        s_u, c_u = state_along(sys, plan, u)
        for k in kinds:
            lam_u = rates[k].rate(u)
            if lam_u <= 0:
                continue
            s1 = s_u.arrive(k, f"{k}-a")
            v1, q, _ = optimal_value(s1, None, h=h)
            I1 += lam_u * du * (c_u + v1)
            for v in times[i + 1:]:
                s_v, c_uv = state_along(s1, q, v)
                for k2 in kinds:
                    lam_v = rates[k2].rate(v)
                    if lam_v > 0:
                        I2 += lam_u * du * lam_v * du * (c_u + c_uv + V(s_v.arrive(k2, f"{k2}-b")))
    exact = math.exp(-Lam) * (c0 + I1 + I2)
    first = c0 + I1 - Lam * c0
    return Expansion(exact, first, Lam)


def Lam_grid(rates: Mapping[str, PiecewiseRate], times: list[float], du: float) -> float:
    """Λ on the same grid as the integrals, so the two forms share their quadrature."""
    return sum(r.rate(u) * du for r in rates.values() for u in times)


def _plan_end(sys: SysState, plan: Sequence[W.Step]) -> float:
    for step in plan:
        sys = sys_step(sys, step).sys
    return sys.t

