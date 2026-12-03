"""M11: experiments share worlds across planners; reports are in minutes with failures shown."""

from __future__ import annotations

from pathlib import Path

import pytest

from iaap.eval.experiment import Job, experiment, run, world_for
from iaap.eval.report import markdown, summary, write_report
from tests.conftest import ROOT

CUPS = str(ROOT / "domains" / "toy_cups" / "problems" / "tiny.yaml")


def test_worlds_are_shared_and_seeded() -> None:
    a = world_for(Job(CUPS, "myopic", 4))
    b = world_for(Job(CUPS, "ia-ap", 4))
    assert a.arrivals == b.arrivals
    assert world_for(Job(CUPS, "ia-ap", 5)).arrivals != a.arrivals or not a.arrivals


def test_tuning_seeds_must_be_disjoint() -> None:
    with pytest.raises(ValueError, match="disjoint"):
        experiment(CUPS, ["keep-free"], range(5), range(3, 6), [1.0])


def test_parallel_equals_serial() -> None:
    jobs = [Job(CUPS, name, s) for s in range(3) for name in ("end-ap", "ia-ap")]
    a = [(r.planner, r.seed, r.cost_s) for r in run(jobs, 1)]
    b = [(r.planner, r.seed, r.cost_s) for r in run(jobs, 2)]
    assert a == b


def test_report(tmp_path: Path) -> None:
    rows = experiment(CUPS, ["oracle", "myopic", "end-ap", "keep-free", "ia-ap"], range(6),
                      range(1000, 1003), [1.0, 5.0], workers=2)
    s = summary(rows)
    assert s["end-ap"]["delta_vs_end_ap"][0] == 0.0
    assert s["ia-ap"]["regret_vs_oracle"][0] >= -1e-9
    for name in ("myopic", "end-ap", "ia-ap"):
        assert {"exhaustions", "cap_hits", "R_share"} <= set(s[name])
    cost_min = s["ia-ap"]["cost"][0]
    assert cost_min == pytest.approx(sum(r.cost_s for r in rows if r.planner == "ia-ap") / 6 / 60)
    csv_path, md_path = write_report(rows, tmp_path / "out")
    assert csv_path.read_text().splitlines()[0].endswith("cost_min")
    text = md_path.read_text()
    assert "δ vs End-AP" in text and "minutes" in text
    assert markdown(rows) == text


def test_robustness_options_change_the_world() -> None:
    plain = world_for(Job(CUPS, "ia-ap", 2))
    noisy = world_for(Job(CUPS, "ia-ap", 2, duration_noise=0.15))
    assert noisy.duration_factors and not plain.duration_factors
    more = world_for(Job(CUPS, "ia-ap", 2, true_rate_scale=3.0))
    assert len(more.arrivals) >= len(plain.arrivals)
