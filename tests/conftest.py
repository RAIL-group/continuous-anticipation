"""Shared fixtures: toy problems are loaded through the loader, like any user (CLAUDE.md rule 2)."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import pytest

from iaap.model.problem import Problem

ROOT = Path(__file__).resolve().parents[1]
TOY_PROBLEMS = sorted((ROOT / "domains").glob("toy_*/problems/*.yaml"))


@cache
def load(domain: str, problem: str) -> Problem:
    return Problem.load(ROOT / "domains" / domain / "problems" / f"{problem}.yaml")


@pytest.fixture(params=[("toy_oven", "tiny"), ("toy_cups", "tiny")], ids=lambda p: p[0])
def tiny(request: pytest.FixtureRequest) -> Problem:
    return load(*request.param)
