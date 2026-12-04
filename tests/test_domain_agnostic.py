"""CLAUDE.md hard rule 1: nothing under src/iaap/ names a domain concept.

Every string literal under ``src/iaap/`` (docstrings included) is collected with ``ast`` and
checked against every type, operator and predicate name declared by ``domains/*/domain.py``.
"Contains" means the name appears as a whole word, where a word is a run of letters, digits,
``_`` and ``-``. So the literal ``"oven-3 is hot"`` contains ``oven``, but ``"occupied"`` does not
contain ``cup``.

railroad's reserved predicates (``free``, ``waiting``, ``at``, ``found``) appear in every domain and
are not domain concepts, so they are not forbidden words. The framework may still read ``free`` only
through ``iaap.model.reserved.FREE``: a literal equal to ``"free"`` is allowed in that file alone.
"""

from __future__ import annotations

import ast
import importlib.util
import re
from collections.abc import Iterable, Iterator
from pathlib import Path
from types import ModuleType

import pytest

from iaap.model.reserved import FREE, RAILROAD_RESERVED

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "iaap"
DOMAINS = ROOT / "domains"

FREE_LITERAL = FREE
RESERVED_FILE = Path("model") / "reserved.py"


# ---------------------------------------------------------------------------------- collection


def string_literals(source: str) -> Iterator[tuple[int, str]]:
    """Yield (line, value) for every str constant, f-string parts included."""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value


def _load_domain(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"_agnostic_{path.parent.name}", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _effect_fluent_names(effect: object) -> Iterator[str]:
    """Predicate names in an (ungrounded) railroad Effect, walking every kind of branch so that a
    domain the validator would reject still contributes its names."""
    for f in getattr(effect, "resulting_fluents", ()):
        yield f.name
    for _prob, subs in getattr(effect, "prob_effects", ()):
        for sub in subs:
            yield from _effect_fluent_names(sub)
    for conds, subs in getattr(effect, "cond_effects", ()):
        yield from (f.name for f in conds)
        for sub in subs:
            yield from _effect_fluent_names(sub)
    for fe in getattr(effect, "forall_effects", ()):
        yield from (typ for _var, typ in fe.variables)
        yield from (f.name for f in fe.conditions)
        for sub in fe.effects:
            yield from _effect_fluent_names(sub)


def domain_names(module: ModuleType) -> set[str]:
    """Types, operator names, parameter types and predicate names declared by one domain."""
    types, operators = getattr(module, "TYPES", {}), getattr(module, "OPERATORS", [])
    build = getattr(module, "build", None)
    if build is not None:  # a domain parameterized by domain_params: its default build
        types, operators = build({})
    found: set[str] = set(types)
    found |= {parent for parent in types.values() if parent}
    for op in operators:
        found.add(op.name)
        found |= {typ for _var, typ in op.parameters}
        found |= {f.name for f in op.preconditions}
        for eff in op.effects:
            found |= set(_effect_fluent_names(eff))
    return found - RAILROAD_RESERVED


def all_domain_names() -> set[str]:
    names: set[str] = set()
    for path in sorted(DOMAINS.glob("*/domain.py")):
        names |= domain_names(_load_domain(path))
    return names


# ---------------------------------------------------------------------------------- checking


def _word_pattern(word: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![A-Za-z0-9_-]){re.escape(word)}(?![A-Za-z0-9_-])")


def violations(
    files: Iterable[tuple[Path, str]], forbidden: Iterable[str]
) -> list[str]:
    """Every (file, line, literal, reason) that breaks hard rule 1. ``files`` holds paths
    relative to src/iaap/ with their source text."""
    patterns = {w: _word_pattern(w) for w in sorted(forbidden)}
    found: list[str] = []
    for rel, source in files:
        for line, value in string_literals(source):
            for word, pat in patterns.items():
                if pat.search(value):
                    found.append(f"{rel}:{line}: {value!r} names domain concept {word!r}")
            if value == FREE_LITERAL and rel != RESERVED_FILE:
                found.append(
                    f"{rel}:{line}: literal {value!r}; read it from iaap.model.reserved.FREE"
                )
    return found


def framework_files() -> list[tuple[Path, str]]:
    return [
        (p.relative_to(SRC), p.read_text(encoding="utf-8")) for p in sorted(SRC.rglob("*.py"))
    ]


# ---------------------------------------------------------------------------------- tests


def test_framework_names_no_domain_concept() -> None:
    bad = violations(framework_files(), all_domain_names())
    assert not bad, "hard rule 1 violated:\n" + "\n".join(bad)


def test_every_domain_declares_names() -> None:
    """A domain file that loads but yields no names would make the main test vacuous."""
    for path in sorted(DOMAINS.glob("*/domain.py")):
        assert domain_names(_load_domain(path)), f"{path} declares no TYPES or OPERATORS"


# The checker itself, on synthetic input: domains/ is empty until M2.


@pytest.fixture
def fake_domain(tmp_path: Path) -> ModuleType:
    src = '''
from railroad.core import Effect, Fluent as F, Operator
TYPES = {"vessel": None, "mug": "vessel"}
OPERATORS = [
    Operator(
        name="brew",
        parameters=[("?r", "robot"), ("?m", "mug")],
        preconditions=[F("free ?r"), F("empty ?m")],
        effects=[
            Effect(time=0, resulting_fluents={F("not free ?r")}),
            Effect(time=5, resulting_fluents={F("free ?r"), F("full ?m"), F("at ?m counter")}),
        ],
    )
]
'''
    path = tmp_path / "fake" / "domain.py"
    path.parent.mkdir()
    path.write_text(src)
    return _load_domain(path)


def test_checker_collects_domain_names(fake_domain: ModuleType) -> None:
    assert domain_names(fake_domain) == {"vessel", "mug", "brew", "robot", "empty", "full"}


@pytest.mark.parametrize(
    "literal",
    ['"mug"', '"mug-3 is full"', '"(empty ?m)"', 'f"brew {x}"', '"""Docstring about a mug."""'],
)
def test_checker_flags_domain_words(fake_domain: ModuleType, literal: str) -> None:
    files = [(Path("planning") / "x.py", f"x = 1\ny = {literal}\n")]
    assert violations(files, domain_names(fake_domain))


@pytest.mark.parametrize("literal", ['"mugger"', '"fullness"', '"brewed"', '"at"', '"found"'])
def test_checker_allows_other_words(fake_domain: ModuleType, literal: str) -> None:
    files = [(Path("planning") / "x.py", f"y = {literal}\n")]
    assert not violations(files, domain_names(fake_domain))


def test_checker_free_literal_only_in_reserved() -> None:
    src = 'FREE = "free"\n'
    assert not violations([(RESERVED_FILE, src)], [])
    assert violations([(Path("model") / "world.py", src)], [])
