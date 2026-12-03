"""M9: arrivals, worlds and the episode runner (§4, §5, Def 4.2, D3, §9)."""

from __future__ import annotations

import math
import os
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest
from scipy import stats

from iaap.model.problem import Problem
from iaap.model.state import Arrival
from iaap.planning.planners import HindsightOracle, PlannerConfig, end_ap, ia_ap, keep_free, myopic
from iaap.sim.arrivals import sample_arrivals
from iaap.sim.runner import run_episode
from iaap.sim.worlds import World
from tests.conftest import ROOT, load


def cfg_for(p: Problem) -> PlannerConfig:
    return PlannerConfig(p, use_heuristic=True)


def all_planners(p: Problem):
    cfg = cfg_for(p)
    return [myopic(cfg), end_ap(cfg), keep_free(cfg, 2.0), ia_ap(cfg)]


@pytest.mark.slow
@pytest.mark.parametrize("domain", ["toy_oven", "toy_cups"])
def test_arrival_counts_are_poisson(domain: str) -> None:
    p = load(domain, "busy")
    windows = [(0.0, 150.0), (150.0, 300.0), (300.0, 600.0)]
    n = 3000
    counts = np.zeros((n, len(windows)))
    for i in range(n):
        pts = sample_arrivals(p.rates(), p.E, np.random.default_rng(i))
        for w, (a, b) in enumerate(windows):
            counts[i, w] = sum(1 for u, _ in pts if a <= u < b)
        assert all(0 <= u < p.E for u, _ in pts)
    for w, (a, b) in enumerate(windows):
        mean = sum(r.integral(a, b) for r in p.rates().values())
        z = (counts[:, w].mean() - mean) / math.sqrt(mean / n)
        assert abs(z) < 4, (w, counts[:, w].mean(), mean)
        assert counts[:, w].var() == pytest.approx(mean, rel=0.15)
        # disjoint windows are independent
    r, _p = stats.pearsonr(counts[:, 0], counts[:, 2])
    assert abs(r) < 0.08


def test_every_drawn_field_changes_the_world() -> None:
    p = load("toy_oven", "busy")
    a, b = World.draw(p, 1, duration_noise=0.15), World.draw(p, 2, duration_noise=0.15)
    assert a.arrivals != b.arrivals
    assert a.duration_factors != b.duration_factors
    assert World.draw(p, 1, duration_noise=0.15).arrivals == a.arrivals  # seed alone decides
    act = p.ground()[0]
    assert a.actual(act).effects[-1].time != b.actual(act).effects[-1].time
    assert World.draw(p, 1).actual(act) is act  # no noise: the nominal action


@pytest.mark.parametrize("domain", ["toy_oven", "toy_cups"])
def test_episode_accounts_every_task(domain: str) -> None:
    p = load(domain, "busy")
    for seed in range(3):
        world = World.draw(p, seed)
        for planner in all_planners(p):
            log = run_episode(p, world, planner)
            assert not log.capped
            assert {t.id for t in log.tasks} == {c.id for c in p.chores} | {x.name for x in world.arrivals}
            assert all(t.completion is not None for t in log.tasks)
            assert log.total_cost == pytest.approx(sum(t.lateness for t in log.tasks))
            assert log.end_time >= p.E


SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from tests.conftest import load
from iaap.planning.planners import PlannerConfig, ia_ap
from iaap.sim.runner import run_episode
from iaap.sim.worlds import World
p = load("toy_cups", "busy")
print(run_episode(p, World.draw(p, 7), ia_ap(PlannerConfig(p, use_heuristic=True))).to_json())
"""


def test_determinism_across_hash_seeds() -> None:
    """§10: the same seed gives byte-identical logs across PYTHONHASHSEED values."""
    outs = []
    for hs in ("0", "123", "random"):
        env = {**os.environ, "PYTHONHASHSEED": hs}
        out = subprocess.run([sys.executable, "-c", SCRIPT.format(root=str(ROOT))], env=env,
                             capture_output=True, text=True, check=True).stdout
        outs.append(out)
    assert outs[0] == outs[1] == outs[2]
    assert '"decisions"' in outs[0]


@pytest.mark.parametrize("domain", ["toy_oven", "toy_cups"])
def test_information_future_arrivals_do_not_change_past_decisions(domain: str) -> None:
    p = load(domain, "busy")
    world = next(w for w in (World.draw(p, s) for s in range(3, 100)) if len(w.arrivals) >= 2)
    cut = world.arrivals[len(world.arrivals) // 2].time
    rng = np.random.default_rng(9)
    later = sorted(float(u) for u in rng.uniform(cut + 1, p.E, 3))
    kind = p.request_kinds[0].kind
    keep = [x for x in world.arrivals if x.time < cut]
    other = replace(world, arrivals=(*keep, *(Arrival(u, kind, f"{kind}-x{i}") for i, u in enumerate(later))))
    for planner in all_planners(p):
        a = [d for d in run_episode(p, world, planner).decisions if d.t < cut]
        b = [d for d in run_episode(p, other, planner).decisions if d.t < cut]
        assert a == b, planner.name


@pytest.mark.parametrize("domain", ["toy_oven", "toy_cups"])
def test_oracle_is_a_lower_bound(domain: str) -> None:
    p = load(domain, "busy")
    for seed in range(3):
        world = World.draw(p, seed)
        oracle = HindsightOracle(world.arrivals, [c for c in p.chores if c.release > 0], world.actual)
        best = run_episode(p, world, oracle)
        for planner in all_planners(p):
            assert best.total_cost <= run_episode(p, world, planner).total_cost + 1e-6, planner.name


def test_cap_charges_cost_to_finish() -> None:
    p = load("toy_cups", "tiny")
    short = replace(p, overtime=0.0, E=50.0, _cache={})
    world = World(0, short, (Arrival(40.0, "drink", "drink-0"),))

    class Lazy:
        name = "lazy"

        def plan(self, sys):
            from iaap.planning.planners import PlanResult
            return PlanResult([], 0.0, False)

    log = run_episode(short, world, Lazy())
    assert log.capped and log.R > 0
    assert 0 < log.R_share <= 1
    assert log.total_cost == pytest.approx(sum(t.lateness for t in log.tasks))


@pytest.mark.parametrize("domain", ["toy_cups"])
def test_on_events_mode_runs(domain: str) -> None:
    p = load(domain, "busy")
    world = World.draw(p, 1)
    log = run_episode(p, world, ia_ap(cfg_for(p)), mode="on_events")
    assert not log.capped
    assert sum(d.replanned for d in log.decisions) <= len(log.decisions)
