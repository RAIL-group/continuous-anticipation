"""A domain: types and railroad operators, with the validation rules of the domain format.

Rules checked by ``Domain.validate`` (IMPLEMENTATION_PLAN, "The domain and problem format"):

- every operator removes ``free ?r`` with an effect at time 0, and exactly one effect restores it;
  that effect's time is the robot-busy time b_a (Def 2.2);
- no ``prob_effects``, ``cond_effects`` or ``forall_effects`` (A1);
- no operator uses the reserved predicates ``waiting`` or ``found`` (Def 2.6);
- every parameter type is declared.

Effect times are railroad bindables built from constants or ``(fn, [params])``, so they depend on
arguments only (H1 by construction). Their values are checked once grounded, by
``validate_action``: finite, ``>= 0``, the free-removing effect at 0.
"""

from __future__ import annotations

import importlib.util
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from railroad.core import Action, Effect, Fluent, Operator

from .reserved import FORBIDDEN_IN_DOMAINS, FREE


class DomainError(ValueError):
    """A domain or grounded action breaks a rule of the domain format."""


@dataclass(frozen=True, eq=False)
class Domain:
    types: Mapping[str, str | None]
    operators: tuple[Operator, ...]
    path: Path | None = None

    @staticmethod
    def load(path: str | Path, params: Mapping[str, object] | None = None) -> Domain:
        """Import a domain file by path. It exports ``TYPES`` and ``OPERATORS``, or a function
        ``build(params) -> (TYPES, OPERATORS)`` for a domain whose numbers (durations, counts) a
        problem file sets through ``domain_params``. ``params`` on a domain without ``build`` is
        an error, so a typo cannot be silently ignored."""
        path = Path(path).resolve()
        module = _import_file(path)
        build = getattr(module, "build", None)
        if build is not None:
            types_raw, ops_raw = build(dict(params or {}))
        elif params:
            raise DomainError(f"{path.name} takes no domain_params (it has no build function)")
        else:
            types_raw, ops_raw = getattr(module, "TYPES"), getattr(module, "OPERATORS")
        types = dict(types_raw)
        operators = tuple(ops_raw)
        domain = Domain(types, operators, path)
        domain.validate()
        return domain

    # ------------------------------------------------------------------ type hierarchy

    def ancestors(self, typ: str) -> list[str]:
        """``typ`` and every type above it."""
        chain: list[str] = []
        current: str | None = typ
        while current is not None:
            if current in chain:
                raise DomainError(f"type cycle through {current!r}")
            chain.append(current)
            current = self.types.get(current)
        return chain

    def is_subtype(self, typ: str, parent: str) -> bool:
        return parent in self.ancestors(typ)

    # ------------------------------------------------------------------ validation

    def validate(self) -> None:
        for typ in self.types:
            self.ancestors(typ)
            parent = self.types[typ]
            if parent is not None and parent not in self.types:
                raise DomainError(f"type {typ!r}: parent {parent!r} is not declared")
        names = [op.name for op in self.operators]
        for name in names:
            if names.count(name) > 1:
                raise DomainError(f"operator {name!r}: declared twice")
        for op in self.operators:
            validate_operator(op, self.types)


def _rule(op: Operator, rule: str, detail: str) -> DomainError:
    return DomainError(f"operator {op.name!r} breaks rule [{rule}]: {detail}")


def _fluent_names(fluents: Iterable[Fluent]) -> set[str]:
    return {f.name for f in fluents}


def validate_operator(op: Operator, types: Mapping[str, str | None]) -> None:
    for var, typ in op.parameters:
        if typ not in types:
            raise _rule(op, "types", f"parameter {var} has undeclared type {typ!r}")
    for eff in op.effects:
        if not isinstance(eff, Effect):
            raise _rule(op, "effects", f"{eff!r} is not a railroad Effect")
        if eff.prob_effects:
            raise _rule(op, "A1", "prob_effects are not allowed (deterministic world)")
        if eff.cond_effects:
            raise _rule(op, "A1", "cond_effects are not allowed (effects are unconditional)")
        if eff.forall_effects:
            raise _rule(op, "A1", "forall_effects are not allowed (effects are unconditional)")
    used = _fluent_names(op.preconditions)
    for eff in op.effects:
        used |= _fluent_names(eff.resulting_fluents)
    bad = sorted(used & FORBIDDEN_IN_DOMAINS)
    if bad:
        raise _rule(op, "reserved", f"uses railroad-reserved predicate(s) {bad}")

    removers = [
        e for e in op.effects if any(f.name == FREE and f.negated for f in e.resulting_fluents)
    ]
    restorers = [
        e for e in op.effects if any(f.name == FREE and not f.negated for f in e.resulting_fluents)
    ]
    if not removers:
        raise _rule(op, "busy", f"no effect removes '{FREE} ?r' (needed at time 0, Def 2.2)")
    if len(removers) > 1:
        raise _rule(op, "busy", f"more than one effect removes '{FREE} ?r'")
    if len(restorers) != 1:
        raise _rule(
            op, "busy", f"exactly one effect must restore '{FREE} ?r'; found {len(restorers)}"
        )
    removed = {tuple(f.args) for f in removers[0].resulting_fluents if f.name == FREE}
    restored = {tuple(f.args) for f in restorers[0].resulting_fluents if f.name == FREE}
    if removed != restored:
        raise _rule(op, "busy", f"removes {FREE} for {removed} but restores it for {restored}")
    if removers[0] is restorers[0]:
        raise _rule(op, "busy", "the same effect removes and restores the robot")
    try:  # a constant time can be checked before grounding; a bound one is checked when grounded
        t0 = float(removers[0].time({}))
    except Exception:
        t0 = 0.0
    if t0 != 0.0:
        raise _rule(op, "busy", f"'{FREE} ?r' must be removed at time 0, not {t0}")
    if getattr(op, "grounding_constraints", None):
        raise _rule(op, "grounding", "Eq/Neq grounding constraints are not supported")


def validate_action(action: Action) -> None:
    """The time rules on a grounded action (Def 2.2): every effect time finite and ``>= 0``,
    ``free`` removed at time 0, and restored at a time ``b_a`` no earlier than that."""
    op_name = action.name.split(" ")[0]
    for eff in action.effects:
        if not math.isfinite(eff.time) or eff.time < 0:
            raise DomainError(
                f"operator {op_name!r} breaks rule [times]: action {action.name!r} has an "
                f"effect at {eff.time}"
            )
        for f in eff.resulting_fluents:
            if f.name == FREE and f.negated and eff.time != 0:
                raise DomainError(
                    f"operator {op_name!r} breaks rule [busy]: action {action.name!r} removes "
                    f"'{FREE}' at {eff.time}, not at time 0"
                )


def _import_file(path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"iaap_domain_{path.parent.name}", path)
    if spec is None or spec.loader is None:
        raise DomainError(f"cannot import domain file {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

