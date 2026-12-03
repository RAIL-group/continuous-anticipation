"""Sampling the arrivals N ~ PPP(λ) on [0, E) × K (Def 3.1), exactly."""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np

from ..model.rates import PiecewiseRate


def sample_arrivals(
    rates: Mapping[str, PiecewiseRate], E: float, rng: np.random.Generator
) -> tuple[tuple[float, str], ...]:
    """Per kind (in sorted order) and per piece where λ_k is constant, a Poisson count with mean
    λ·length, placed uniformly. Returns (u, kind) sorted by time, then kind."""
    points: list[tuple[float, str]] = []
    for kind in sorted(rates):
        for lo, hi, lam in rates[kind].pieces(0.0, E):
            if lam <= 0:
                continue
            n = int(rng.poisson(lam * (hi - lo)))
            points.extend((float(u), kind) for u in rng.uniform(lo, hi, n))
    return tuple(sorted(points))
