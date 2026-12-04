"""household: a morning in a two-room house, with pancakes, last night's dishes and glasses of water.

Places: the kitchen counter (stove, oven, sink, dishwasher), the dining table and the
living-room seat. Every number below is a default that a problem file can override with
``domain_params`` (seconds, and the number of cups); ``build`` checks the names.

Modelling choices, all within A1 (unconditional effects, timing fixed at the start):

- Cups are anonymous. The state counts them: ``clean-cups-N`` (in the cupboard),
  ``dirty-cups-D`` (in the sink), ``dw-cups-M`` (locked in the dishwasher), and a glass of
  water is ``holding-glass ?r``. No goal names a cup, so which cup it is never matters, and the
  counts avoid symmetric states. Operators that change a count are generated per count value
  in Python (``fill-glass-2`` and so on), so each grounding is applicable in exactly one count
  state and no quantifier is needed.
- A used cup goes straight back to the sink dirty when the water is handed over.
- The dishwasher is open (loadable), running, or done. Loading needs it open; ``start-dw``
  needs something loaded; the cycle's end makes it done. Clean items come out through unload
  actions, the separate-action pattern A1 prescribes for an effect that depends on the state
  (which cups are inside). The last unload reopens it. Nothing can be loaded while it runs or
  before it is emptied, so a cup loaded later can never be counted clean by an earlier cycle.
- The oven is preheated (robot busy briefly, hot later) and then loaded; baking finishes on a
  pending effect, with the robot free throughout. The griddle holds the robot.
- The robot carries one thing at a time (``hands-empty``).
- A glass can be set out ahead of time at a serving spot (``serving-spot``: the table and the
  seat), at most one per spot. A request from that spot is then served by ``attend-glass``: the
  robot, free and at the spot, hands over the waiting glass (no fill, no carrying). This is
  option A of the household notes, with the robot attending at the spot: the person never
  serves themselves, so a request that arrives during a hold (griddling, hand-washing) still
  waits for the hold to end. That understates what a set-out glass is worth; report results
  with and without such requests (scripts/household_report.py).
"""

from __future__ import annotations

from railroad.core import Effect, Fluent as F, Operator

DEFAULTS: dict[str, float] = {
    # travel (s); counter–table and counter–seat are given, table–seat is assumed
    "travel_counter_table": 8.0,
    "travel_counter_seat": 21.0,
    "travel_table_seat": 15.0,
    # pancakes (given)
    "mix": 120.0,
    "griddle": 480.0,
    "oven_heat": 600.0,
    "oven_bake": 900.0,
    # pancakes (assumed)
    "preheat_robot": 10.0,
    "load_oven": 10.0,
    "plate": 30.0,
    "serve_pancakes": 10.0,
    # dishes (given)
    "wash_dishes": 480.0,
    "dw_cycle": 5400.0,
    # dishes and cups (assumed)
    "load_dishes": 60.0,
    "load_cup": 10.0,
    "start_dw": 5.0,
    "unload_cups": 20.0,
    "unload_dishes": 60.0,
    "wash_cup": 45.0,
    # water (assumed)
    "fill_glass": 15.0,
    "hand_water": 5.0,
    "set_glass": 5.0,
    "attend_glass": 3.0,
    # counts
    "cups": 4,
}

TYPES = {"bot": None, "spot": None, "thirst": None}


def clean(n: int) -> str:
    return f"clean-cups-{n}"


def dirty(n: int) -> str:
    return f"dirty-cups-{n}"


def in_dw(n: int) -> str:
    return f"dw-cups-{n}"


def build(params: dict) -> tuple[dict, list[Operator]]:
    unknown = sorted(set(params) - set(DEFAULTS))
    if unknown:
        raise ValueError(f"household: unknown domain_params {unknown}")
    d = {**DEFAULTS, **params}
    cups = int(d["cups"])
    travel = {
        frozenset({"counter", "table"}): float(d["travel_counter_table"]),
        frozenset({"counter", "seat"}): float(d["travel_counter_seat"]),
        frozenset({"table", "seat"}): float(d["travel_table_seat"]),
    }

    def travel_time(a: str, b: str) -> float:
        return travel[frozenset({a, b})]

    def busy(name: str, pre: list[str], at0: list[str], dur: float, at_end: list[str],
             later: tuple[float, list[str]] | None = None, params_=None) -> Operator:
        """An operator on bot ?r: takes ``free ?r`` at 0, gives it back at ``dur``."""
        effects = [
            Effect(0, resulting_fluents={F("not free ?r"), *(F(s) for s in at0)}),
            Effect(dur, resulting_fluents={F("free ?r"), *(F(s) for s in at_end)}),
        ]
        if later is not None:
            effects.append(Effect(later[0], resulting_fluents={F(s) for s in later[1]}))
        return Operator(name, params_ or [("?r", "bot")],
                        [F("free ?r"), *(F(s) for s in pre)], effects)

    at_counter = ["at ?r counter", "hands-empty ?r"]
    ops: list[Operator] = [
        Operator(
            "move",
            [("?r", "bot"), ("?a", "spot"), ("?b", "spot")],
            [F("free ?r"), F("at ?r ?a")],
            [
                Effect(0, resulting_fluents={F("not free ?r"), F("not at ?r ?a")}),
                Effect((travel_time, ["?a", "?b"]), resulting_fluents={F("free ?r"), F("at ?r ?b")}),
            ],
        ),
        # ---- pancakes
        busy("mix", [*at_counter, "batter-unmixed"], ["not batter-unmixed"], d["mix"],
             ["batter-ready"]),
        busy("griddle", [*at_counter, "batter-ready"], ["not batter-ready"], d["griddle"],
             ["pancakes-cooked"]),
        busy("preheat", [*at_counter, "oven-cold"], ["not oven-cold"], d["preheat_robot"], [],
             later=(d["oven_heat"], ["oven-hot"])),
        busy("load-oven", [*at_counter, "oven-hot", "batter-ready"],
             ["not oven-hot", "not batter-ready"], d["load_oven"], [],
             later=(d["oven_bake"], ["pancakes-cooked"])),
        busy("plate", [*at_counter, "pancakes-cooked"], ["not pancakes-cooked", "not hands-empty ?r"],
             d["plate"], ["holding-plate ?r"]),
        busy("serve-pancakes", ["at ?r table", "holding-plate ?r"], ["not holding-plate ?r"],
             d["serve_pancakes"], ["hands-empty ?r", "pancakes-served"]),
        # ---- dishes
        busy("wash-dishes", [*at_counter, "dishes-dirty"], ["not dishes-dirty"], d["wash_dishes"],
             ["dishes-clean"]),
        busy("load-dishes", [*at_counter, "dw-open", "dishes-dirty"],
             ["not dishes-dirty", "dishes-in-dw", "dw-loaded"], d["load_dishes"], []),
        busy("start-dw", [*at_counter, "dw-open", "dw-loaded"],
             ["not dw-open", "not dw-loaded", "dw-running"], d["start_dw"], [],
             later=(d["dw_cycle"], ["not dw-running", "dw-done"])),
    ]
    # unload-dishes: the last item out reopens the machine
    ops.append(busy("unload-dishes-last", [*at_counter, "dw-done", "dishes-in-dw", in_dw(0)],
                    ["not dishes-in-dw", "dishes-clean", "not dw-done", "dw-open"],
                    d["unload_dishes"], []))
    ops.append(busy("unload-dishes", [*at_counter, "dw-done", "dishes-in-dw", f"not {in_dw(0)}"],
                    ["not dishes-in-dw", "dishes-clean"], d["unload_dishes"], []))

    # ---- cups: one operator per count value
    for n in range(cups + 1):
        for m in range(1, cups + 1 - n):
            counts = [f"not {clean(n)}", clean(n + m), f"not {in_dw(m)}", in_dw(0)]
            ops.append(busy(f"unload-cups-{n}-{m}-last",
                            [*at_counter, "dw-done", clean(n), in_dw(m), "not dishes-in-dw"],
                            [*counts, "not dw-done", "dw-open"], d["unload_cups"], []))
            ops.append(busy(f"unload-cups-{n}-{m}",
                            [*at_counter, "dw-done", clean(n), in_dw(m), "dishes-in-dw"],
                            counts, d["unload_cups"], []))
    for k in range(1, cups + 1):  # k dirty cups in the sink
        for m in range(cups + 1 - k):
            ops.append(busy(f"load-cup-{k}-{m}", [*at_counter, "dw-open", dirty(k), in_dw(m)],
                            [f"not {dirty(k)}", dirty(k - 1), f"not {in_dw(m)}", in_dw(m + 1),
                             "dw-loaded"], d["load_cup"], []))
        for n in range(cups + 1 - k):
            ops.append(busy(f"wash-cup-{k}-{n}", [*at_counter, dirty(k), clean(n)],
                            [f"not {dirty(k)}", dirty(k - 1), f"not {clean(n)}", clean(n + 1)],
                            d["wash_cup"], []))
    for n in range(1, cups + 1):
        ops.append(busy(f"fill-glass-{n}", [*at_counter, clean(n)],
                        [f"not {clean(n)}", clean(n - 1), "not hands-empty ?r"],
                        d["fill_glass"], ["holding-glass ?r"]))
    for k in range(cups):
        ops.append(busy(
            f"hand-water-{k}",
            ["at ?r ?s", "holding-glass ?r", "wants-water ?q", "req-at ?q ?s", dirty(k)],
            ["not holding-glass ?r", f"not {dirty(k)}", dirty(k + 1)],
            d["hand_water"], ["hands-empty ?r", "water-served ?q", "not wants-water ?q"],
            params_=[("?r", "bot"), ("?q", "thirst"), ("?s", "spot")],
        ))
    # Set out a glass ahead of time: one per serving spot. It is served from by the robot,
    # which must be free and at that spot (the person does not help themselves; see the module
    # doc), so a set-out glass saves the fill and the trip from the counter, not a hold.
    ops.append(busy(
        "set-glass", ["at ?r ?s", "serving-spot ?s", "holding-glass ?r", "not set-at ?s"],
        ["not holding-glass ?r", "set-at ?s"], d["set_glass"], ["hands-empty ?r"],
        params_=[("?r", "bot"), ("?s", "spot")],
    ))
    for k in range(cups):
        ops.append(busy(
            f"attend-glass-{k}",
            ["at ?r ?s", "set-at ?s", "wants-water ?q", "req-at ?q ?s", dirty(k)],
            ["not set-at ?s", f"not {dirty(k)}", dirty(k + 1)],
            d["attend_glass"], ["water-served ?q", "not wants-water ?q"],
            params_=[("?r", "bot"), ("?q", "thirst"), ("?s", "spot")],
        ))
    return dict(TYPES), ops
