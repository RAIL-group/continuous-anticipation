"""toy_oven: an appliance whose effects fire after the robot is free (Def 2.2, κ in Def 5.1).

Preheating takes 10 s of robot time; the oven is hot 200 s after the start. Baking takes 20 s of
robot time; the dish is baked 120 s later, so a chore can be completed by an appliance effect.
Guests ask for service at the table.
"""

from railroad.core import Effect, Fluent as F, Operator

TYPES = {"bot": None, "spot": None, "oven": None, "dish": None, "guest": None}

TRAVEL = {
    frozenset({"counter", "stove"}): 20.0,
    frozenset({"counter", "table"}): 20.0,
    frozenset({"stove", "table"}): 30.0,
}


def travel(a: str, b: str) -> float:
    return TRAVEL[frozenset({a, b})]


OPERATORS = [
    Operator(
        "drive",
        [("?r", "bot"), ("?a", "spot"), ("?b", "spot")],
        [F("free ?r"), F("at ?r ?a")],
        [
            Effect(0, resulting_fluents={F("not free ?r"), F("not at ?r ?a")}),
            Effect((travel, ["?a", "?b"]), resulting_fluents={F("free ?r"), F("at ?r ?b")}),
        ],
    ),
    Operator(
        "preheat",
        [("?r", "bot"), ("?o", "oven"), ("?s", "spot")],
        [F("free ?r"), F("at ?r ?s"), F("oven-at ?o ?s"), F("cold ?o")],
        [
            Effect(0, resulting_fluents={F("not free ?r"), F("not cold ?o")}),
            Effect(10, resulting_fluents={F("free ?r")}),
            Effect(200, resulting_fluents={F("hot ?o")}),
        ],
    ),
    Operator(
        "bake",
        [("?r", "bot"), ("?o", "oven"), ("?s", "spot"), ("?d", "dish")],
        [F("free ?r"), F("at ?r ?s"), F("oven-at ?o ?s"), F("hot ?o"), F("raw ?d")],
        [
            Effect(0, resulting_fluents={F("not free ?r"), F("not raw ?d")}),
            Effect(20, resulting_fluents={F("free ?r")}),
            Effect(120, resulting_fluents={F("baked ?d")}),
        ],
    ),
    Operator(
        "serve",
        [("?r", "bot"), ("?g", "guest")],
        [F("free ?r"), F("at ?r table"), F("asking ?g")],
        [
            Effect(0, resulting_fluents={F("not free ?r")}),
            Effect(10, resulting_fluents={F("free ?r"), F("served ?g"), F("not asking ?g")}),
        ],
    ),
]
