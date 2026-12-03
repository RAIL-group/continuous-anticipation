"""The planners' common objective J(p | ŝ) = Σ ĉ + Φ (§7).

ĉ(ŝ, a) = c(ŝ, a; ∅) + ∫_t^{t'} Σ_k λ̂_k(u) Δ̂_k(u) du. The integrand is piecewise in u: the state
changes at happenings and λ̂ at its breaks.

**Committed spans.** While the robot is committed until t' (an action, or κ), the state-only
Δ of Def 6.1 is exactly affine in u:

    Δ_k(ŝ_u) = (t' − u) + Δ_k(ŝ_{t'}),

because replanning from ŝ_u + k@u must first finish the commitment (Def 5.1): the request waits
t' − u, and from t' on the problem is ŝ_{t'} with a request that is already late, which costs the
same to go as one arriving at t'. So the integral over a committed span is exact with one Δ per
step (``midaction="exact"``, the default). ``midaction="search"`` instead evaluates Δ̂ at the
mid-action states adv(s, u) with Gauss–Legendre points, as the implementation plan describes; the
tests check that both agree.

**Idle spans.** While the robot is idle (ω), Δ̂ is evaluated at adv(s, u) at ``gl_points``
Gauss–Legendre points in each piece where λ̂ is constant.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from railroad.core import Action

from ..model import world as W
from ..model.rates import PiecewiseRate
from ..model.state import StepResult, SysState, sys_step
from .delta import DeltaEstimator

PRICING = ("none", "delta", "keep_free")
END_TERMS = ("none", "vap", "after_plan_idle")


@dataclass
class StepCost:
    """ĉ (§7). ``pricing``: "none" (myopic, End-AP), "delta" (IA-AP: Δ̂_k = Δ_k(ŝ_u), so the
    integrand is D, Def 6.2) or "keep_free" (Δ̂_k = c while the robot is committed, 0 while idle)."""

    pricing: str
    rates: Mapping[str, PiecewiseRate]
    estimator: DeltaEstimator | None = None
    floors: Mapping[str, float] = field(default_factory=dict)
    """f_k, subtracted from every Δ-based price (§6.4); Keep-Free's c is not a Δ and is not shifted."""
    c: float = 0.0
    gl_points: int = 3
    midaction: str = "exact"

    def __post_init__(self) -> None:
        if self.pricing not in PRICING:
            raise ValueError(f"pricing must be one of {PRICING}")
        if self.pricing == "delta" and self.estimator is None:
            raise ValueError("delta pricing needs an estimator")

    def __call__(self, sys: SysState, step: W.Step, result: StepResult) -> float:
        return result.cost + self.pricing_integral(sys, step, result)

    # ------------------------------------------------------------------ the arrival integral

    def pricing_integral(self, sys: SysState, step: W.Step, result: StepResult) -> float:
        """∫_t^{t'} Σ_k λ̂_k(u) Δ̂_k(u) du for one step."""
        t0, t1 = sys.t, result.sys.t
        if self.pricing == "none" or t1 <= t0:
            return 0.0
        committed = not isinstance(step, W.IdleWait)
        if self.pricing == "keep_free":
            if not committed:
                return 0.0
            return self.c * sum(r.integral(t0, t1) for r in self.rates.values())
        if not committed:
            return self._gl(sys, t0, t1, lambda u: self._idle_state(sys, u))
        if self.midaction == "exact":
            return self._committed_exact(result.sys, t0, t1)
        started = W.start(sys.world, step) if isinstance(step, Action) else sys.world
        return self._gl(sys, t0, t1, lambda u: self._mid_state(sys, started, u, t1, result.sys))

    def _committed_exact(self, end: SysState, t0: float, t1: float) -> float:
        total = 0.0
        for kind in sorted(self.rates):
            pieces = [(lo, hi, v) for lo, hi, v in self.rates[kind].pieces(t0, t1) if v > 0]
            if not pieces:
                continue
            assert self.estimator is not None
            base = self.estimator.marginal_cost(end, kind) - self.floors.get(kind, 0.0)
            for lo, hi, v in pieces:
                wait = ((t1 - lo) ** 2 - (t1 - hi) ** 2) / 2.0  # ∫_lo^hi (t' − u) du
                total += v * (wait + base * (hi - lo))
        return total

    def _gl(self, sys: SysState, t0: float, t1: float, state_at) -> float:
        nodes, weights = np.polynomial.legendre.leggauss(self.gl_points)
        cuts = sorted({t0, t1, *(x for r in self.rates.values() for x in (*r.breaks, r.end) if t0 < x < t1)})
        total = 0.0
        for lo, hi in zip(cuts, cuts[1:]):
            lams = {k: r.rate(lo) for k, r in self.rates.items()}
            if not any(v > 0 for v in lams.values()):
                continue
            for x, w in zip(nodes, weights):
                u = float(lo + (hi - lo) * (x + 1) / 2)
                s_u = state_at(u)
                assert self.estimator is not None
                total += (hi - lo) / 2 * float(w) * sum(
                    lam * (self.estimator.marginal_cost(s_u, k) - self.floors.get(k, 0.0))
                    for k, lam in sorted(lams.items()) if lam > 0
                )
        return total

    @staticmethod
    def _idle_state(sys: SysState, u: float) -> SysState:
        """ŝ_u during an idle wait: nothing fires strictly inside it (it ends at the next event)."""
        return sys.with_world(W.adv(sys.world, u))

    @staticmethod
    def _mid_state(sys: SysState, started, u: float, t1: float, end: SysState) -> SysState:
        """ŝ_u partway through a commitment (Def 2.3): adv((t, F, Q⁺), u), O_u = tasks not yet done."""
        world = W.adv(started, u)
        fl = W.fluents(world)
        return SysState(world, frozenset(j for j in sys.open_tasks if not j.done_in(fl)), sys.actions,
                        sys.problem, sys.extra_objects)


@dataclass
class EndTerm:
    """Φ(s_g) (§7). "vap": End-AP's V_AP(s_g) = Σ_k Λ̂_k(t_i, E) Δ^idle_k(s̄_g); "after_plan_idle":
    Σ_k Λ̂_k(T_p, E) Δ^idle_k(s̄_g). Both are built from ``window_price`` (the design rule of
    §7): V_AP = window_price(t_i, T_p) + window_price(T_p, E)."""

    kind: str
    rates: Mapping[str, PiecewiseRate]
    estimator: DeltaEstimator | None = None
    floors: Mapping[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in END_TERMS:
            raise ValueError(f"end term must be one of {END_TERMS}")
        if self.kind != "none" and self.estimator is None:
            raise ValueError("an end term needs an estimator")

    def window_price(self, goal: SysState, a: float, b: float) -> float:
        """Σ_k Λ̂_k(a, b)(Δ^idle_k(s̄_g) − f_k): arrivals in [a, b] priced at the goal state."""
        total = 0.0
        for kind in sorted(self.rates):
            lam = self.rates[kind].integral(a, b)
            if lam > 0:
                assert self.estimator is not None
                total += lam * (self.estimator.idle_cost(goal, kind) - self.floors.get(kind, 0.0))
        return total

    def after_plan(self, goal: SysState) -> float:
        """IA-AP's term: arrivals after the plan ends, in [T_p, E)."""
        return self.window_price(goal, goal.t, goal.problem.E)

    def __call__(self, goal: SysState, t_i: float) -> float:
        if self.kind == "none":
            return 0.0
        if self.kind == "after_plan_idle":
            return self.after_plan(goal)
        return self.window_price(goal, t_i, goal.t) + self.after_plan(goal)


@dataclass
class Objective:
    """J(p | ŝ) with a step cost and an end term (§7)."""

    step_cost: StepCost
    end_term: EndTerm

    def evaluate(self, sys: SysState, plan: Sequence[W.Step]) -> float:
        """J(p | ŝ) = Σ ĉ + Φ(s_g) along the plan's no-arrival trajectory."""
        t_i = sys.t
        total = 0.0
        for step in plan:
            r = sys_step(sys, step)
            total += self.step_cost(sys, step, r)
            sys = r.sys
        if sys.open_tasks:
            raise ValueError("J is defined for plans that complete every open task (D4)")
        return total + self.end_term(sys, t_i)

    def wait_cost(self, sys: SysState, until: float) -> float:
        """ĉ of idling from ``sys`` until ``until`` with nothing else changing (§8 dominance)."""
        step = W.IdleWait(until)
        return self.step_cost(sys, step, sys_step(sys, step))
