"""M2: the toy domains validate, their problems load, and the guard test has names to check."""

from __future__ import annotations

from pathlib import Path

import pytest

from iaap.model.domain import Domain
from iaap.model.problem import Problem
from tests.conftest import ROOT, TOY_PROBLEMS
from tests.test_domain_agnostic import all_domain_names


@pytest.mark.parametrize("path", sorted((ROOT / "domains").glob("toy_*/domain.py")), ids=str)
def test_domain_validates(path: Path) -> None:
    domain = Domain.load(path)
    assert len(domain.operators) <= 5


@pytest.mark.parametrize("path", TOY_PROBLEMS, ids=lambda p: f"{p.parents[1].name}/{p.stem}")
def test_problem_loads_and_grounds(path: Path) -> None:
    problem = Problem.load(path)
    assert problem.ground()
    assert 600 <= problem.E <= 1200
    assert len(problem.request_kinds) in (1, 2)
    assert sum(len(v) for t, v in problem.objects.items()) <= 12
    for k in problem.request_kinds:
        assert problem.ground_for(f"x-{k.kind}", k.object_type)


def test_both_toys_have_tiny_and_busy() -> None:
    found = {(p.parents[1].name, p.stem) for p in TOY_PROBLEMS}
    for d in ("toy_oven", "toy_cups"):
        assert {(d, "tiny"), (d, "busy")} <= found


def test_guard_has_real_names() -> None:
    names = all_domain_names()
    assert {"preheat", "oven", "glass", "pour"} <= names
    assert "at" not in names and "free" not in names
