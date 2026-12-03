"""A world W_i drawn from seed i alone, before any planner runs (§9, common random numbers)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
from railroad.core import Action, GroundedEffect

from ..model.problem import Problem
from ..model.rates import PiecewiseRate
from ..model.state import Arrival
from ..model.task import request_name
from .arrivals import sample_arrivals


@dataclass(frozen=True, eq=False)
class World:
    """Everything random about one episode: the arrivals N^(i) and the true durations.

    ``duration_factors[op]`` scales every effect time of operator ``op`` in the real world
    (robustness, §9); planners keep the nominal durations."""

    seed: int
    problem: Problem
    arrivals: tuple[Arrival, ...]
    duration_factors: Mapping[str, float] = field(default_factory=dict)
    _actual: dict[str, Action] = field(default_factory=dict, compare=False, repr=False)

    @staticmethod
    def draw(problem: Problem, seed: int, duration_noise: float = 0.0,
             rates: Mapping[str, PiecewiseRate] | None = None) -> World:
        """Draw W_seed. ``rates`` are the true λ (default: the problem's); ``duration_noise`` x
        draws a factor in [1 − x, 1 + x] per operator."""
        rng = np.random.default_rng(seed)
        points = sample_arrivals(rates if rates is not None else problem.rates(), problem.E, rng)
        counts: dict[str, int] = {}
        arrivals = []
        for u, kind in points:
            arrivals.append(Arrival(u, kind, request_name(kind, counts.get(kind, 0))))
            counts[kind] = counts.get(kind, 0) + 1
        factors: dict[str, float] = {}
        if duration_noise > 0:
            for op in sorted(o.name for o in problem.domain.operators):
                factors[op] = float(rng.uniform(1 - duration_noise, 1 + duration_noise))
        return World(seed, problem, tuple(arrivals), factors)

    def actual(self, action: Action) -> Action:
        """The action the world really executes for a nominal one."""
        f = self.duration_factors.get(action.name.split(" ")[0], 1.0)
        if f == 1.0:
            return action
        real = self._actual.get(action.name)
        if real is None:
            effects = [GroundedEffect(e.time * f, set(e.resulting_fluents)) for e in action.effects]
            real = self._actual[action.name] = Action(set(action.preconditions), effects, name=action.name)
        return real
