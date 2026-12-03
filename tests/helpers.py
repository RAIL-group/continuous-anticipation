"""Test helpers: state comparison and seeded random walks over reachable states."""

from __future__ import annotations

import numpy as np
from railroad.core import Action, State

from iaap.model import world as W
from iaap.model.problem import Problem


def same_state(a: State, b: State, time: bool = True) -> bool:
    return (not time or abs(a.time - b.time) < 1e-9) and W.dup_key(a) == W.dup_key(b)


def random_walk_states(
    problem: Problem, n_walks: int, length: int, seed: int, actions: tuple[Action, ...] | None = None
) -> list[State]:
    """Free-robot states reached by random actions and idle waits from the initial state."""
    rng = np.random.default_rng(seed)
    acts = problem.ground() if actions is None else actions
    out: list[State] = []
    for _ in range(n_walks):
        s = problem.init
        for _ in range(length):
            out.append(s)
            options: list[Action | None] = list(W.applicable(s, acts))
            nxt = W.next_event_time(s)
            if nxt is not None:
                options.append(None)
            if not options:
                break
            choice = options[int(rng.integers(len(options)))]
            if choice is None:
                assert nxt is not None
                s = W.idle_wait(s, nxt)
            else:
                s = W.step(s, choice)
    return out
