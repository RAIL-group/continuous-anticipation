"""The layer rule of IMPLEMENTATION_PLAN.md, and CLAUDE.md hard rule 2, checked with ``ast``.

Inside ``iaap``:
- ``model`` imports no other iaap layer (it uses railroad).
- ``search`` imports nothing from iaap, and not railroad either (A* is generic, M5).
- ``planning`` imports ``model`` and ``search``.
- ``sim`` imports ``model`` and ``planning``.
- ``exact`` and ``eval`` may import everything.
- Files directly in ``src/iaap/`` import no layer: importing ``iaap`` must not pull in ``planning``.
- Nothing in ``iaap`` imports ``domains``.

Domains: ``domains/*/domain.py`` never imports ``iaap``, and its only railroad import is
``railroad.core``.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "iaap"
DOMAINS = ROOT / "domains"

LAYERS = ("model", "search", "planning", "sim", "exact", "eval")
ALLOWED: dict[str, set[str]] = {
    "": set(),
    "model": {"model"},
    "search": {"search"},
    "planning": {"planning", "model", "search"},
    "sim": {"sim", "model", "planning"},
    "exact": set(LAYERS),
    "eval": set(LAYERS),
}
NO_RAILROAD = {"search"}


def imported_modules(source: str, module: str, is_package: bool) -> Iterator[tuple[int, str]]:
    """Absolute dotted names imported by a module, relative imports resolved. For ``from X
    import y`` both ``X`` and ``X.y`` are yielded, since ``y`` may be a submodule."""
    package = module if is_package else module.rpartition(".")[0]
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                base_parts = parts[: len(parts) - (node.level - 1)]
                base = ".".join(base_parts + ([node.module] if node.module else []))
            else:
                base = node.module or ""
            yield node.lineno, base
            for alias in node.names:
                yield node.lineno, f"{base}.{alias.name}"


def layer_of(module: str) -> str | None:
    """'' for the iaap package root, the layer for iaap.<layer>..., None outside iaap."""
    parts = module.split(".")
    if parts[0] != "iaap":
        return None
    return parts[1] if len(parts) > 1 and parts[1] in LAYERS else ""


def layer_violations(rel: Path, source: str) -> list[str]:
    """``rel`` is relative to src/ (e.g. iaap/model/world.py)."""
    is_package = rel.name == "__init__.py"
    parts = list(rel.with_suffix("").parts)
    if is_package:
        parts = parts[:-1]
    module = ".".join(parts)
    own = layer_of(module)
    assert own is not None and own in ALLOWED, f"{rel}: unknown layer"
    bad: list[str] = []
    for line, name in imported_modules(source, module, is_package):
        top = name.split(".")[0]
        if top == "domains":
            bad.append(f"{rel}:{line}: imports {name}; iaap never imports domains/")
        elif top == "railroad" and own in NO_RAILROAD:
            bad.append(f"{rel}:{line}: imports {name}; layer {own!r} may not use railroad")
        elif top == "iaap":
            target = layer_of(name)
            if target and target not in ALLOWED[own]:
                bad.append(f"{rel}:{line}: layer {own or 'iaap'!r} imports {name}")
    return bad


def domain_violations(rel: Path, source: str) -> list[str]:
    bad: list[str] = []
    for line, name in imported_modules(source, "domain", is_package=False):
        top = name.split(".")[0]
        if top == "iaap":
            bad.append(f"{rel}:{line}: domain imports {name}")
        elif top == "railroad" and not (name == "railroad.core" or name.startswith("railroad.core.")):
            bad.append(f"{rel}:{line}: domain imports {name}; only railroad.core is allowed")
    return bad


def test_framework_respects_layers() -> None:
    bad: list[str] = []
    for path in sorted(SRC.rglob("*.py")):
        bad += layer_violations(path.relative_to(SRC.parent), path.read_text(encoding="utf-8"))
    assert not bad, "\n".join(bad)


def test_domains_import_only_railroad_core() -> None:
    bad: list[str] = []
    for path in sorted(DOMAINS.glob("*/*.py")):
        bad += domain_violations(path.relative_to(ROOT), path.read_text(encoding="utf-8"))
    assert not bad, "\n".join(bad)


def test_every_layer_exists() -> None:
    for layer in LAYERS:
        assert (SRC / layer / "__init__.py").is_file(), layer


# The checker itself, on synthetic input (the layers are empty in M0).

BAD = [
    ("iaap/model/world.py", "from iaap.planning import values"),
    ("iaap/model/world.py", "from ..search.astar import astar"),
    ("iaap/model/world.py", "from .. import planning"),
    ("iaap/search/astar.py", "import iaap.model.world"),
    ("iaap/search/astar.py", "from railroad.core import State"),
    ("iaap/planning/values.py", "from iaap.sim import runner"),
    ("iaap/sim/runner.py", "from iaap.exact.vi import solve"),
    ("iaap/__init__.py", "from .planning import planners"),
    ("iaap/eval/report.py", "import domains.toy.domain"),
]
GOOD = [
    ("iaap/model/world.py", "from railroad.core import State, transition\nfrom .reserved import FREE"),
    ("iaap/model/__init__.py", "from .world import step"),
    ("iaap/search/astar.py", "import heapq\nfrom .space import SearchSpace"),
    ("iaap/planning/values.py", "from ..model.world import step\nfrom ..search.astar import astar"),
    ("iaap/sim/runner.py", "from iaap.planning.planners import ia_ap\nfrom iaap.model import state"),
    ("iaap/eval/report.py", "from iaap.exact import vi\nfrom iaap.sim import runner"),
]


@pytest.mark.parametrize(("rel", "src"), BAD)
def test_checker_flags(rel: str, src: str) -> None:
    assert layer_violations(Path(rel), src)


@pytest.mark.parametrize(("rel", "src"), GOOD)
def test_checker_allows(rel: str, src: str) -> None:
    assert not layer_violations(Path(rel), src)


def test_domain_checker() -> None:
    rel = Path("domains/x/domain.py")
    assert not domain_violations(rel, "import math\nfrom railroad.core import Operator, Effect")
    assert domain_violations(rel, "from iaap.model.reserved import FREE")
    assert domain_violations(rel, "from railroad.planner import MCTSPlanner")
