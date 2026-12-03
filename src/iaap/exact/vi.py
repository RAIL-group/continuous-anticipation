"""Discretized value iteration for the toys: the Bellman equation of Def 4.4, solved exactly on a
time grid (§4: the toys must be solvable, so the approximations can be measured against it).

Discretization (time step ``dt``):

- every effect time of every action must be a multiple of dt (refused otherwise), so the world
  dynamics are exact on the grid;
- at a free epoch the robot starts an action or idles for dt; while committed it takes one dt of
  κ (so the idle wait of Def 2.5 is approximated by waits of dt, which can only help the policy);
- in each step [t, t + dt], each kind k gets at most one arrival, with probability
  p_k = Λ_k(t, t + dt), joining O at t + dt. This is the Bernoulli approximation of the Poisson
  process; it converges as dt → 0;
- at most ``max_requests`` requests arrive in an episode; arrivals beyond that are dropped, and
  the probability that π* meets a dropped arrival is reported (``dropped_mass``). A finished
  request leaves its fluents behind, so without a cap every arrival history is a new state;
- states at the cap H are charged R = V*_∅ (§9); states that meet D3 are worth 0.

States at one grid time are merged on (s̄, open tasks with due times relative to t, objects), which
is exact under H1 (§2.4).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Hashable, Mapping
from dataclasses import dataclass, field

import numpy as np
from railroad.core import Action

from ..model import world as W
from ..model.problem import Problem
from ..model.rates import PiecewiseRate
from ..model.state import Arrival, SysState, is_terminal, sys_step
from ..model.task import request_name
from ..planning.heuristic import ModelHeuristic
from ..planning.planners import PlanResult
from ..planning.values import optimal_value
from ..sim.runner import PlannerLike

IDLE = "(idle dt)"
KAPPA = "(finish dt)"


class TooLarge(RuntimeError):
    """The problem's discretized state space exceeds the limit: the solver is for toys only."""


def _snap(x: float, dt: float) -> int:
    return int(round(x / dt))


def vi_key(sys: SysState, dt: float) -> Hashable:
    """The merge key on the grid: s̄ and due times relative to t, in units of dt, clamped at 0
    (a task already past due costs the same to go whatever its due time, Def 5.1)."""
    q = tuple(sorted((_snap(t - sys.t, dt), W.effect_key(e)) for t, e in sys.world.upcoming_effects))
    tasks = tuple(sorted((j.goal_strs(), max(0, _snap(j.due - sys.t, dt))) for j in sys.open_tasks))
    return (sys.fl, q, tasks, sys.extra_objects)


Branch = tuple[float, Hashable, float]  # (probability, next key, step cost)


@dataclass
class Solution:
    problem: Problem
    dt: float
    N: int
    values: list[dict[Hashable, float]]
    policy: list[dict[Hashable, str]]
    transitions: list[dict[Hashable, dict[str, list[Branch]]]]
    states: list[dict[Hashable, SysState]]
    dropped_mass: float
    R_exhausted: int = 0
    root_key: Hashable = None

    @property
    def value(self) -> float:
        """V*(ŝ_0) of the discretized problem, seconds."""
        return self.values[0][self.root_key]

    @property
    def n_states(self) -> int:
        return sum(len(layer) for layer in self.states)

    def rollout(self, rng: np.random.Generator) -> float:
        """One Monte Carlo run of π* in the discretized model (tests the Bellman equation)."""
        key, total = self.root_key, 0.0
        for n in range(self.N):
            choice = self.policy[n].get(key)
            if choice is None:  # terminal
                return total
            branches = self.transitions[n][key][choice]
            probs = np.array([b[0] for b in branches])
            i = int(rng.choice(len(branches), p=probs / probs.sum()))
            _p, key, cost = branches[i]
            total += cost
        return total + self.values[self.N][key]


def _pending_releases(problem: Problem, t: float):
    return [c for c in problem.chores if c.release > t]


def _counts(sys: SysState, kinds: list[str]) -> dict[str, int]:
    out = {k: 0 for k in kinds}
    for name, _typ in sys.extra_objects:
        base = name.rsplit("-", 1)[0]
        if base in out:
            out[base] += 1
    return out


def solve(
    problem: Problem,
    dt: float,
    horizon: float | None = None,
    rates: Mapping[str, PiecewiseRate] | None = None,
    max_states: int = 400_000,
    max_requests: int = 2,
    budget_R: int | None = None,
) -> Solution:
    """Backward induction on the grid t_n = n·dt, n = 0..N, N·dt >= H (the cap, §9)."""
    rates = dict(rates if rates is not None else problem.rates())
    kinds = sorted(rates)
    H = problem.H if horizon is None else horizon
    N = int(math.ceil(H / dt - 1e-9))
    for a in problem.ground():
        _check_grid(a, dt)
    for k in problem.request_kinds:
        for a in problem.ground_for("__grid_check", k.object_type):
            _check_grid(a, dt)

    root = SysState.initial(problem)
    states: list[dict[Hashable, SysState]] = [{vi_key(root, dt): root}]
    transitions: list[dict[Hashable, dict[str, list[Branch]]]] = []
    cut_mass: dict[tuple[int, Hashable], float] = {}
    total = 1
    for n in range(N):
        t, t1 = n * dt, (n + 1) * dt
        nxt: dict[Hashable, SysState] = {}
        trans: dict[Hashable, dict[str, list[Branch]]] = {}
        releases = [c for c in problem.chores if t < c.release <= t1]
        probs = {k: min(1.0, rates[k].integral(t, t1)) for k in kinds}
        for key, sys in states[n].items():
            if is_terminal(sys, _pending_releases(problem, t)):
                continue
            choices: dict[str, SysState] = {}
            if sys.free:
                for a in W.applicable(sys.world, sys.actions, sys.fl):
                    choices[a.name] = sys.with_world(W.start(sys.world, a))
                choices[IDLE] = sys
            else:
                choices[KAPPA] = sys
            counts = _counts(sys, kinds)
            created = sum(counts.values())
            out: dict[str, list[Branch]] = {}
            for name, base in choices.items():
                branches: list[Branch] = []
                for pattern in itertools.product((False, True), repeat=len(kinds)):
                    p = 1.0
                    arrivals = []
                    for k, on in zip(kinds, pattern):
                        p *= probs[k] if on else 1.0 - probs[k]
                        if on:
                            arrivals.append(Arrival(t1, k, request_name(k, counts[k])))
                    if p <= 0.0:
                        continue
                    keep = max(0, max_requests - created)
                    if len(arrivals) > keep:
                        cut_mass[(n, key)] = cut_mass.get((n, key), 0.0) + (p if name == next(iter(choices)) else 0.0)
                        arrivals = arrivals[:keep]
                    r = sys_step(base, W.IdleWait(t1), arrivals, releases)
                    k2 = vi_key(r.sys, dt)
                    if k2 not in nxt:
                        nxt[k2] = r.sys
                        total += 1
                        if total > max_states:
                            raise TooLarge(f"more than {max_states} states at t = {t1}")
                    branches.append((p, k2, r.cost))
                out[name] = _merge(branches)
            trans[key] = out
        transitions.append(trans)
        states.append(nxt)

    values: list[dict[Hashable, float]] = [dict() for _ in range(N + 1)]
    policy: list[dict[Hashable, str]] = [dict() for _ in range(N)]
    h = ModelHeuristic(problem).for_values
    R_exhausted = 0
    for key, sys in states[N].items():
        if is_terminal(sys, _pending_releases(problem, N * dt)) or not sys.open_tasks:
            values[N][key] = 0.0
        else:
            v, _plan, exh = optimal_value(sys, budget_R, h=h)
            R_exhausted += int(exh)
            values[N][key] = v
    for n in range(N - 1, -1, -1):
        for key in states[n]:
            if key not in transitions[n]:
                values[n][key] = 0.0
                continue
            best, best_choice = math.inf, ""
            for choice in sorted(transitions[n][key]):
                q = sum(p * (c + values[n + 1][k2]) for p, k2, c in transitions[n][key][choice])
                if q < best - 1e-12:
                    best, best_choice = q, choice
            values[n][key] = best
            policy[n][key] = best_choice
    root_key = next(iter(states[0]))
    # The probability, under π*, that some arrival was dropped by the cap.
    dropped = 0.0
    dist: dict[Hashable, float] = {root_key: 1.0}
    for n in range(N):
        new: dict[Hashable, float] = {}
        for key, pr in dist.items():
            choice = policy[n].get(key)
            if choice is None:
                continue
            dropped += pr * cut_mass.get((n, key), 0.0)
            for p, k2, _c in transitions[n][key][choice]:
                new[k2] = new.get(k2, 0.0) + pr * p
        dist = new
    return Solution(problem, dt, N, values, policy, transitions, states, dropped, R_exhausted, root_key)


def _merge(branches: list[Branch]) -> list[Branch]:
    acc: dict[Hashable, list[float]] = {}
    order: list[Hashable] = []
    for p, k, c in branches:
        if k not in acc:
            acc[k] = [0.0, 0.0]
            order.append(k)
        acc[k][0] += p
        acc[k][1] += p * c
    return [(acc[k][0], k, acc[k][1] / acc[k][0]) for k in order]


def _check_grid(a: Action, dt: float) -> None:
    for e in a.effects:
        if abs(e.time / dt - round(e.time / dt)) > 1e-9:
            raise ValueError(f"action {a.name!r} has an effect at {e.time}, not a multiple of dt = {dt}")


@dataclass
class PiStar:
    """π* from a solution, as a planner for the runner (M9). Off-grid states are looked up at the
    nearest grid time with times rounded to dt; states the table lacks use ``fallback``."""

    solution: Solution
    fallback: PlannerLike
    name: str = "pi-star"
    misses: int = 0
    hits: int = 0
    stats: dict[str, int] = field(default_factory=dict)

    def plan(self, sys: SysState) -> PlanResult:
        n = _snap(sys.t, self.solution.dt)
        choice = None
        if n < self.solution.N:
            choice = self.solution.policy[n].get(vi_key(sys, self.solution.dt))
        if choice is None:
            self.misses += 1
            return self.fallback.plan(sys)
        self.hits += 1
        if choice == IDLE:
            return PlanResult([W.IdleWait(sys.t + self.solution.dt)], 0.0, False)
        action = next(a for a in sys.actions if a.name == choice)
        return PlanResult([action], 0.0, False)
