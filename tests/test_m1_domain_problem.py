"""M1: domain validation, rates, problem loading and incremental grounding."""

from __future__ import annotations

import textwrap
from pathlib import Path

import numpy as np
import pytest
from railroad.core import Effect, Fluent as F, ForallEffect, Operator
from scipy.integrate import quad

from iaap.model.domain import Domain, DomainError
from iaap.model.problem import Problem
from iaap.model.rates import PiecewiseRate
from iaap.model.reserved import FREE, RAILROAD_RESERVED

TYPES = {"agent": None, "spot": None, "thing": None, "gadget": "thing"}


def good_effects(extra_at_5: set | None = None) -> list[Effect]:
    return [
        Effect(time=0, resulting_fluents={F("not free ?r")}),
        Effect(time=5, resulting_fluents={F("free ?r"), *(extra_at_5 or set())}),
    ]


def op(effects=None, params=(("?r", "agent"),), pre=(F("free ?r"),), name="op") -> Operator:
    return Operator(name, list(params), list(pre), good_effects() if effects is None else effects)


def test_reserved_names() -> None:
    assert RAILROAD_RESERVED == {"free", "waiting", "at", "found"}
    assert FREE == "free"


# ---------------------------------------------------------------- validation rules


BAD = [
    ("types", op(params=(("?r", "robotish"),))),
    ("A1", op(effects=[*good_effects(), Effect(time=1, prob_effects=[(1.0, [])])])),
    ("A1", op(effects=[*good_effects(), Effect(time=1, cond_effects=[({F("p")}, [])])])),
    ("A1", op(effects=[*good_effects(),
                       Effect(time=1, forall_effects=[ForallEffect([("?x", "spot")], set(), [])])])),
    ("reserved", op(effects=good_effects({F("waiting ?r")}))),
    ("reserved", op(pre=(F("free ?r"), F("found ?r")))),
    ("busy", op(effects=[Effect(time=5, resulting_fluents={F("free ?r")})])),
    ("busy", op(effects=[Effect(time=0, resulting_fluents={F("not free ?r")})])),
    ("busy", op(effects=[*good_effects(), Effect(time=9, resulting_fluents={F("free ?r")})])),
    ("busy", op(effects=[*good_effects(), Effect(time=0, resulting_fluents={F("not free ?r")})])),
    ("busy", op(effects=[Effect(time=2, resulting_fluents={F("not free ?r")}),
                         Effect(time=5, resulting_fluents={F("free ?r")})])),
    ("busy", op(params=(("?r", "agent"), ("?s", "agent")),
                effects=[Effect(time=0, resulting_fluents={F("not free ?r")}),
                         Effect(time=5, resulting_fluents={F("free ?s")})])),
]


@pytest.mark.parametrize(("rule", "bad"), BAD)
def test_validation_rule(rule: str, bad: Operator) -> None:
    with pytest.raises(DomainError, match=rf"operator 'op' breaks rule \[{rule}\]"):
        Domain(TYPES, (bad,)).validate()


def test_good_operator_validates() -> None:
    Domain(TYPES, (op(),)).validate()


def write_problem(tmp_path: Path, operators_src: str, problem_yaml: str) -> Path:
    (tmp_path / "dom").mkdir()
    (tmp_path / "dom" / "domain.py").write_text(textwrap.dedent(operators_src))
    (tmp_path / "dom" / "problems").mkdir()
    p = tmp_path / "dom" / "problems" / "p.yaml"
    p.write_text(textwrap.dedent(problem_yaml))
    return p


DOMAIN_SRC = """
from railroad.core import Effect, Fluent as F, Operator
TYPES = {"agent": None, "spot": None, "thing": None, "gadget": "thing", "ticket": None}
def travel(a, b):
    return 10.0 if a < b else 12.0
OPERATORS = [
    Operator("go", [("?r", "agent"), ("?a", "spot"), ("?b", "spot")],
             [F("free ?r"), F("on ?r ?a")],
             [Effect(0, resulting_fluents={F("not free ?r"), F("not on ?r ?a")}),
              Effect((travel, ["?a", "?b"]), resulting_fluents={F("free ?r"), F("on ?r ?b")})]),
    Operator("use", [("?r", "agent"), ("?t", "thing"), ("?s", "spot")],
             [F("free ?r"), F("on ?r ?s"), F("near ?t ?s")],
             [Effect(0, resulting_fluents={F("not free ?r")}),
              Effect(4, resulting_fluents={F("free ?r"), F("used ?t")})]),
    Operator("swap", [("?r", "agent"), ("?t", "thing"), ("?u", "thing")],
             [F("free ?r"), F("used ?t")],
             [Effect(0, resulting_fluents={F("not free ?r")}),
              Effect(3, resulting_fluents={F("free ?r"), F("used ?u"), F("not used ?t")})]),
    Operator("handle", [("?r", "agent"), ("?k", "ticket")],
             [F("free ?r"), F("open ?k")],
             [Effect(0, resulting_fluents={F("not free ?r")}),
              Effect(6, resulting_fluents={F("free ?r"), F("closed ?k"), F("not open ?k")})]),
]
"""

PROBLEM_YAML = """
domain: ../domain.py
robot: r1
objects:
  agent: [r1]
  spot: [s1, s2]
  thing: [t1]
  gadget: [g1]
init: [free r1, on r1 s1, near t1 s1]
arrival_window_end: 600
chores:
  - {id: c1, goal: [used t1], release: 0, due: 100}
request_kinds:
  - kind: call
    object_type: ticket
    on_arrival: ["open {req}"]
    goal: ["closed {req}"]
    rate: {breaks: [0, 300], values: [0.001, 0.002]}
  - kind: part
    object_type: gadget
    on_arrival: []
    goal: ["used {req}"]
    rate: {breaks: [0], values: [0.0005]}
sim: {overtime: 900}
"""


@pytest.fixture
def problem(tmp_path: Path) -> Problem:
    return Problem.load(write_problem(tmp_path, DOMAIN_SRC, PROBLEM_YAML))


def test_problem_loads(problem: Problem) -> None:
    assert problem.robot == "r1"
    assert problem.E == 600.0 and problem.H == 1500.0
    assert [c.id for c in problem.chores] == ["c1"]
    assert problem.request_kind("call").rate.rate(400) == 0.002
    assert problem.request_kind("call").rate.rate(600) == 0.0  # no arrivals from E on
    assert F("free r1") in problem.init.fluents
    assert problem.init.time == 0.0


def test_bound_effect_times(problem: Problem) -> None:
    times = {a.name: sorted(e.time for e in a.effects) for a in problem.ground()}
    assert times["go r1 s1 s2"] == [0.0, 10.0]
    assert times["go r1 s2 s1"] == [0.0, 12.0]


@pytest.mark.parametrize(("new", "typ"), [("k9", "ticket"), ("g7", "gadget"), ("t5", "thing")])
def test_incremental_grounding_equals_full(problem: Problem, new: str, typ: str) -> None:
    from dataclasses import replace

    incremental = {a.name for a in problem.ground()} | {a.name for a in problem.ground_for(new, typ)}
    objects = dict(problem.objects)
    objects[typ] = (*objects.get(typ, ()), new)
    full = replace(problem, objects=objects, _cache={})
    assert incremental == {a.name for a in full.ground()}
    assert all(new in a.name.split()[1:] for a in problem.ground_for(new, typ))


def test_grounded_time_rule(tmp_path: Path) -> None:
    src = DOMAIN_SRC.replace("return 10.0 if a < b else 12.0", "return -1.0")
    p = Problem.load(write_problem(tmp_path, src, PROBLEM_YAML))
    with pytest.raises(DomainError, match=r"operator 'go' breaks rule \[times\]"):
        p.ground()


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("robot: r1", "robot: r9", "robot 'r9' is not among"),
        ("init: [free r1,", "init: [", "init must contain 'free r1'"),
        ("object_type: ticket", "object_type: nope", "undeclared type 'nope'"),
    ],
)
def test_problem_validation(tmp_path: Path, old: str, new: str, message: str) -> None:
    with pytest.raises(DomainError, match=message):
        Problem.load(write_problem(tmp_path, DOMAIN_SRC, PROBLEM_YAML.replace(old, new)))


# ---------------------------------------------------------------- rates


def random_rate(rng: np.random.Generator) -> PiecewiseRate:
    n = int(rng.integers(1, 6))
    breaks = np.concatenate([[0.0], np.sort(rng.uniform(1, 1000, n - 1))])
    return PiecewiseRate(tuple(breaks), tuple(rng.uniform(0, 0.01, n)), end=float(rng.uniform(500, 1500)))


def test_integral_matches_quadrature() -> None:
    rng = np.random.default_rng(0)
    for _ in range(50):
        r = random_rate(rng)
        a, b = (float(x) for x in sorted(rng.uniform(-100, 1600, 2)))
        pts = [x for x in (*r.breaks, r.end) if a < x < b]
        ref, _ = quad(r.rate, a, b, points=pts or None, limit=200)
        assert r.integral(a, b) == pytest.approx(ref, abs=1e-9)
        assert r.integral(b, a) == 0.0
        assert r.max_rate() >= max(r.rate(t) for t in np.linspace(a, b, 50))


def test_rate_pieces_cover_interval() -> None:
    r = PiecewiseRate((0.0, 10.0), (1.0, 2.0), end=15.0)
    assert r.pieces(5, 20) == [(5, 10.0, 1.0), (10.0, 15.0, 2.0), (15.0, 20, 0.0)]
