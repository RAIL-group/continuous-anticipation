"""A problem: objects, initial state, chores, request kinds, E; loaded from YAML (Def 3.1, 3.2).

Grounding is incremental. ``ground()`` grounds every operator over the initial objects;
``ground_for(x, type)`` grounds only the bindings that mention a new object ``x`` (a request,
Def 3.1), so the object set O is unbounded.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from railroad.core import Action, Fluent, Operator, State

from .domain import Domain, DomainError, validate_action
from .rates import PiecewiseRate
from .reserved import FREE
from .task import ChoreSpec, RequestKind

_NEW_TYPE = "__new_object__"


@dataclass(frozen=True, eq=False)
class Problem:
    domain: Domain
    robot: str
    objects: Mapping[str, tuple[str, ...]]
    """type -> object names (each object listed under its own, most specific, type)."""
    init: State
    chores: tuple[ChoreSpec, ...]
    request_kinds: tuple[RequestKind, ...]
    E: float
    """End of the arrival window (§1), seconds."""
    overtime: float
    """H = E + overtime is the simulator's cap (§9)."""
    path: Path | None = None
    _cache: dict[Any, Any] = field(default_factory=dict, compare=False, hash=False, repr=False)

    # ------------------------------------------------------------------ loading

    @staticmethod
    def load(yaml_path: str | Path) -> Problem:
        yaml_path = Path(yaml_path).resolve()
        data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        domain = Domain.load((yaml_path.parent / data["domain"]).resolve(), data.get("domain_params"))
        objects = {str(t): tuple(str(o) for o in names) for t, names in data["objects"].items()}
        E = float(data["arrival_window_end"])
        kinds = tuple(
            RequestKind(
                kind=str(k["kind"]),
                object_type=str(k["object_type"]),
                on_arrival=tuple(str(s) for s in k.get("on_arrival", [])),
                goal=tuple(str(s) for s in k["goal"]),
                rate=PiecewiseRate(
                    tuple(float(b) for b in k["rate"]["breaks"]),
                    tuple(float(v) for v in k["rate"]["values"]),
                    end=E,
                ),
            )
            for k in data.get("request_kinds", [])
        )
        chores = tuple(
            ChoreSpec(str(c["id"]), tuple(str(g) for g in c["goal"]), float(c["release"]),
                      float(c["due"]))
            for c in data.get("chores", [])
        )
        init = State(0.0, {Fluent(s) for s in data["init"]})
        problem = Problem(
            domain=domain,
            robot=str(data["robot"]),
            objects=objects,
            init=init,
            chores=chores,
            request_kinds=kinds,
            E=E,
            overtime=float(data.get("sim", {}).get("overtime", 0.0)),
            path=yaml_path,
        )
        problem.validate()
        return problem

    def validate(self) -> None:
        names = [o for objs in self.objects.values() for o in objs]
        if len(set(names)) != len(names):
            raise DomainError("an object is listed twice")
        for typ in self.objects:
            if typ not in self.domain.types:
                raise DomainError(f"objects of undeclared type {typ!r}")
        if self.robot not in names:
            raise DomainError(f"robot {self.robot!r} is not among the objects")
        if Fluent(f"{FREE} {self.robot}") not in self.init.fluents:
            raise DomainError(f"init must contain '{FREE} {self.robot}' (the robot starts free)")
        kinds = [k.kind for k in self.request_kinds]
        if len(set(kinds)) != len(kinds):
            raise DomainError("a request kind is declared twice")
        for k in self.request_kinds:
            if k.object_type not in self.domain.types:
                raise DomainError(f"request kind {k.kind!r}: undeclared type {k.object_type!r}")
        ids = [c.id for c in self.chores]
        if len(set(ids)) != len(ids):
            raise DomainError("a chore id is used twice")
        if not (self.E >= 0 and math.isfinite(self.E)):
            raise DomainError("arrival_window_end must be finite and >= 0")

    # ------------------------------------------------------------------ accessors

    @property
    def H(self) -> float:
        """The simulator's cap (§9)."""
        return self.E + self.overtime

    def request_kind(self, kind: str) -> RequestKind:
        for k in self.request_kinds:
            if k.kind == kind:
                return k
        raise KeyError(kind)

    def rates(self) -> dict[str, PiecewiseRate]:
        """λ_k for every kind, 0 from E on."""
        return {k.kind: k.rate for k in self.request_kinds}

    def object_type(self, name: str) -> str:
        for typ, objs in self.objects.items():
            if name in objs:
                return typ
        raise KeyError(name)

    def objects_by_type(self, extra: Mapping[str, str] | None = None) -> dict[str, list[str]]:
        """Every declared type -> the objects of it or of a subtype (``extra``: name -> type)."""
        typed = [(o, t) for t, objs in self.objects.items() for o in objs]
        typed += sorted((extra or {}).items())
        out: dict[str, list[str]] = {t: [] for t in self.domain.types}
        for obj, typ in typed:
            for anc in self.domain.ancestors(typ):
                out.setdefault(anc, []).append(obj)
        return out

    # ------------------------------------------------------------------ grounding

    def ground(self) -> tuple[Action, ...]:
        """The action set for the initial objects."""
        if "ground" not in self._cache:
            obt = self.objects_by_type()
            actions: list[Action] = []
            for op in self.domain.operators:
                actions.extend(op.instantiate(obt))
            for a in actions:
                validate_action(a)
            self._cache["ground"] = tuple(actions)
        return self._cache["ground"]

    def ground_for(self, new_object: str, obj_type: str) -> tuple[Action, ...]:
        """Only the actions whose binding mentions ``new_object``, of type ``obj_type``, over the
        initial objects plus it. Union with ``ground()`` = grounding everything with it added."""
        key = ("ground_for", new_object, obj_type)
        if key not in self._cache:
            base = self.objects_by_type()
            actions: dict[str, Action] = {}
            for op in self.domain.operators:
                for i, (_var, typ) in enumerate(op.parameters):
                    if not self.domain.is_subtype(obj_type, typ):
                        continue
                    params = list(op.parameters)
                    params[i] = (params[i][0], _NEW_TYPE)
                    pinned = Operator(op.name, params, list(op.preconditions), op.effects,
                                      op.extra_cost)
                    for a in pinned.instantiate({**base, _NEW_TYPE: [new_object]}):
                        actions.setdefault(a.name, a)
            for a in actions.values():
                validate_action(a)
            self._cache[key] = tuple(actions.values())
        return self._cache[key]
