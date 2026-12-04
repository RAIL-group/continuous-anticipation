# Writing a domain and a problem

A **domain** is the physics: types and railroad operators. A **problem** is a scenario in that domain: objects, the
initial state, chores, request kinds and their rates. Both live under `domains/<name>/`, outside the package. The
framework knows nothing about them beyond what the files say.

`domains/toy_oven/` is the smallest complete example. `domains/household/` is the largest.

## `domains/<name>/domain.py`

Import `railroad.core` only, never `iaap`. Export either

```python
TYPES: dict[str, str | None]       # type -> parent type (None for a root)
OPERATORS: list[railroad.core.Operator]
```

or a function `build(params: dict) -> (TYPES, OPERATORS)`. Use `build` when a problem file should be able to set
durations or counts through `domain_params`; see `domains/household/domain.py`.

An operator, from `toy_oven`:

```python
Operator(
    "preheat",
    [("?r", "bot"), ("?o", "oven"), ("?s", "spot")],                 # parameters
    [F("free ?r"), F("at ?r ?s"), F("oven-at ?o ?s"), F("cold ?o")], # preconditions
    [
        Effect(0,   resulting_fluents={F("not free ?r"), F("not cold ?o")}),  # robot becomes busy
        Effect(10,  resulting_fluents={F("free ?r")}),                         # busy time b_a = 10 s
        Effect(200, resulting_fluents={F("hot ?o")}),                          # fires later; robot free
    ],
)
```

`Domain.validate()` enforces these rules:

- **Robot freedom.** Every operator has an `Effect(0, …)` that removes `free ?r`, and exactly one effect that restores
  it. That effect's time is the robot-busy time. Effects after it (the oven getting hot) fire while the robot does
  other things.
- **Deterministic.** No `prob_effects`, `cond_effects` or `forall_effects` (Assumption A1). An effect that would
  depend on the state ("the dishwasher cleans whatever is loaded") must be modeled with fluents set by other actions.
  `household` does this with explicit unload actions.
- **Time homogeneous.** An effect time is a constant or a `(fn, ["?a", "?b"])` binding over action arguments, as in
  `toy_oven`'s `travel`. It never depends on the clock.
- **Reserved names.** Do not use the predicates `waiting` or `found`. `free` means robot freedom. `at` is allowed.

Durations are in **seconds**.

## `domains/<name>/problems/<p>.yaml`

```yaml
domain: ../domain.py           # path relative to this file
domain_params: {}              # only if the domain has build(params)
robot: r1
objects:                       # type -> names
  bot: [r1]
  spot: [counter, stove, table]
init:                          # fluents true at t = 0, as railroad's F("...") parses them
  - free r1
  - at r1 counter
arrival_window_end: 600        # E (s): requests arrive only in [0, E)
chores:                        # Def 3.2
  - id: bake-tray
    goal: [baked tray]         # a conjunction of fluents
    release: 0                 # when the robot learns of it
    due: 300
request_kinds:                 # Def 3.1
  - kind: call
    object_type: guest         # each arrival creates a fresh object of this type (call-0, call-1, ...)
    on_arrival: ["asking {req}"]   # fluents added when it arrives; {req} is the new object
    goal: ["served {req}"]
    rate:                      # piecewise constant, per second
      breaks: [0, 300]         # rate values[i] applies from breaks[i] on
      values: [0.0015, 0.003]
sim:
  overtime: 1200               # safety cap H = E + overtime (s)
```

Each request kind needs an operator that can achieve its goal for any object of `object_type`. Actions for a new
request are grounded only when it arrives. A hypothetical request, used to compute Δ, uses the reserved object name
`__hyp_<kind>`.

## Checking a new domain

```python
from iaap.model.problem import Problem
from iaap.model.state import SysState
from iaap.planning.planners import PlannerConfig, myopic

p = Problem.load("domains/<name>/problems/<p>.yaml")   # validates the domain
print(myopic(PlannerConfig(p)).plan(SysState.initial(p)).plan)
```

Then:

- Run `uv run pytest tests/test_domain_agnostic.py`. It must stay green: the framework must not need to learn your
  domain's words.
- Keep toy problems small enough for `exact/vi.py`, so the planners can be compared with the true optimum.

## Modelling tips from the existing domains

- **Counts instead of identical objects.** `household` tracks `clean-cups-N` rather than naming each cup. This avoids
  symmetric states that multiply the search space.
- **Robot-free appliance time** (an oven baking, a dishwasher running) is what gives the planners something to exploit.
  Put it in effects *after* the one that restores `free`.
- **Preparation actions** (setting out a glass, preheating) are ordinary operators. Their value shows up through Δ and
  the end term, with no special code.
