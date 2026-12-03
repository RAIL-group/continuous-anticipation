"""Piecewise-constant arrival rates: λ_k(t) and Λ_k(a, b) (Def 3.1, §1)."""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class PiecewiseRate:
    """λ(t) = ``values[i]`` on ``[breaks[i], breaks[i+1])``, the last value holding until ``end``.

    Requests arrive only in ``[0, E)`` (Def 3.1), so a rate built by a ``Problem`` has ``end = E``
    and is 0 from ``E`` on. Before ``breaks[0]`` the rate is 0. Rates are per second.
    """

    breaks: tuple[float, ...]
    values: tuple[float, ...]
    end: float = math.inf

    def __post_init__(self) -> None:
        if len(self.breaks) != len(self.values) or not self.breaks:
            raise ValueError("rate needs one value per break, and at least one break")
        if any(b2 <= b1 for b1, b2 in zip(self.breaks, self.breaks[1:])):
            raise ValueError(f"rate breaks must increase strictly: {self.breaks}")
        if any(v < 0 or not math.isfinite(v) for v in self.values):
            raise ValueError(f"rate values must be finite and >= 0: {self.values}")

    @staticmethod
    def constant(value: float, end: float = math.inf) -> PiecewiseRate:
        return PiecewiseRate((0.0,), (float(value),), end)

    def rate(self, t: float) -> float:
        """λ(t)."""
        if t < self.breaks[0] or t >= self.end:
            return 0.0
        return self.values[bisect.bisect_right(self.breaks, t) - 1]

    def pieces(self, a: float, b: float) -> list[tuple[float, float, float]]:
        """``[(lo, hi, λ)]`` covering ``[a, b]`` on which λ is constant (and > 0 or not)."""
        if b <= a:
            return []
        cuts = sorted({a, b, *(x for x in (*self.breaks, self.end) if a < x < b)})
        return [(lo, hi, self.rate(lo)) for lo, hi in zip(cuts, cuts[1:])]

    def integral(self, a: float, b: float) -> float:
        """Λ(a, b) = ∫_a^b λ, exact; 0 when ``b <= a`` (§1)."""
        return sum((hi - lo) * v for lo, hi, v in self.pieces(a, b))

    def max_rate(self) -> float:
        """An upper bound on λ, for thinning."""
        return max(self.values)

    def scaled(self, factor: float) -> PiecewiseRate:
        return PiecewiseRate(self.breaks, tuple(v * factor for v in self.values), self.end)
