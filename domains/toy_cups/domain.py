"""toy_cups: a consumable that preparation creates and a guest uses (§6.3 idle preparation, §6.4
floors).

A glass is washed at the sink, filled at the bar (preparation), and handed over at the bar. A
guest served from a filled glass waits 10 s; from a clean one, 30 s.
"""

from railroad.core import Effect, Fluent as F, Operator

TYPES = {"bot": None, "spot": None, "glass": None, "patron": None}

OPERATORS = [
    Operator(
        "drive",
        [("?r", "bot"), ("?a", "spot"), ("?b", "spot")],
        [F("free ?r"), F("at ?r ?a")],
        [
            Effect(0, resulting_fluents={F("not free ?r"), F("not at ?r ?a")}),
            Effect(20, resulting_fluents={F("free ?r"), F("at ?r ?b")}),
        ],
    ),
    Operator(
        "wash",
        [("?r", "bot"), ("?c", "glass")],
        [F("free ?r"), F("at ?r sink"), F("dirty ?c")],
        [
            Effect(0, resulting_fluents={F("not free ?r"), F("not dirty ?c")}),
            Effect(30, resulting_fluents={F("free ?r"), F("clean ?c")}),
        ],
    ),
    Operator(
        "pour",
        [("?r", "bot"), ("?c", "glass")],
        [F("free ?r"), F("at ?r bar"), F("clean ?c")],
        [
            Effect(0, resulting_fluents={F("not free ?r"), F("not clean ?c")}),
            Effect(20, resulting_fluents={F("free ?r"), F("poured ?c")}),
        ],
    ),
    Operator(
        "hand",
        [("?r", "bot"), ("?p", "patron"), ("?c", "glass")],
        [F("free ?r"), F("at ?r bar"), F("asking ?p"), F("poured ?c")],
        [
            Effect(0, resulting_fluents={F("not free ?r"), F("not poured ?c")}),
            Effect(10, resulting_fluents={F("free ?r"), F("served ?p"), F("not asking ?p"),
                                          F("dirty ?c")}),
        ],
    ),
]
