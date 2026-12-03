"""Reserved names (Def 2.6, §13).

railroad gives four predicates special meaning. The framework reads exactly one of them, the
robot-freedom predicate, and only through ``FREE``.
"""

FREE = "free"
"""Robot freedom: the robot is free exactly when ``free <robot>`` holds (Def 2.1)."""

RAILROAD_RESERVED = frozenset({"free", "waiting", "at", "found"})
"""Predicates railroad treats specially (Def 2.6). Domains may not use ``waiting`` or ``found``."""

FORBIDDEN_IN_DOMAINS = frozenset({"waiting", "found"})

HYPOTHETICAL_PREFIX = "__hyp_"
"""Object-name prefix of the hypothetical request used for Δ (Def 6.1): ``__hyp_<kind>``."""
