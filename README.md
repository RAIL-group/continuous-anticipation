# IA-AP: interruption-aware anticipatory planning

A robot works through a list of **chores**, each with a deadline: bake the tray by 7:15, clean the dishes by 8:00.
While it works, people make **requests** ("bring me water") at random times. Every task, whether chore or request,
costs one unit per second that it is late.

A planner that ignores requests may tie the robot up at the wrong moment, for example by hand-washing dishes just when
water requests are most likely. **IA-AP** chooses plans that price each possible request at the moment it could
arrive, in the state the robot would be in then. This repository implements IA-AP and the baselines it is compared
against, on top of the [railroad](https://github.com/RAIL-group/railroad) temporal-planning library.

The spec is [`docs/formal_model.md`](docs/formal_model.md). Every function that computes a model quantity cites the
definition it implements (`"""Def 6.1."""`). Where the code departs from the spec on purpose, the departure is listed
in [`docs/departures.md`](docs/departures.md).

## The planners in one table

Every planner minimizes the same kind of objective over plans that finish all open tasks:

$$
J(p \mid \hat s) = \underbrace{\text{lateness of open tasks}}_{\text{no arrivals}}
\;+\; \underbrace{\int \text{price of requests arriving during the plan}}_{\text{in-plan term}}
\;+\; \underbrace{\Phi(\text{end state})}_{\text{end term}}
$$

| planner | in-plan term | end term |
|---|---|---|
| myopic | none | none |
| End-AP | none | expected requests in the whole window, each served from the end state |
| Keep-Free@c | a flat `c` per expected request while the robot is busy | same as End-AP |
| **IA-AP** | $D(\hat s_u) = \sum_k \hat\lambda_k\,\Delta_k(\hat s_u)$: rate × extra cost of one request, in the state at that moment | expected requests *after* the plan, served from the end state |
| hindsight oracle | knows the arrivals in advance (a lower bound, not a real planner) | — |

[`docs/PLANNERS.md`](docs/PLANNERS.md) explains each term and which parts are exact and which are approximations.

## Quick start

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). railroad is installed from a pinned git commit.

```bash
uv sync                              # install
uv run ty check                      # type check (run before tests)
uv run pytest -m 'not slow'          # fast tests (~446)
uv run pytest                        # full suite, required before finishing a module
```

Plan once and run one episode on the toy oven domain:

```bash
uv run python scripts/example.py
```

```
J = 142.3
   drive r1 counter stove
   preheat r1 oven1 stove
   ...
arrivals: [('call-0', 348), ('call-1', 430), ('call-2', 444)]
end-ap total cost (s): 92.08
ia-ap total cost (s): 70.0
```

Run an experiment: planners × seeded worlds, with every planner facing the same arrivals. It writes CSV and Markdown to
`results/`:

```bash
uv run python -m iaap.eval.experiment domains/toy_oven/problems/busy.yaml \
    --planners oracle,myopic,end-ap,keep-free,ia-ap --seeds 50 --workers 8
```

For the household morning scenario, see `scripts/household_report.py --help`.

## Repository layout

```
docs/
  formal_model.md          the spec: definitions, equations, open decisions
  IMPLEMENTATION_PLAN.md   modules M0–M12, each with acceptance tests
  departures.md            where the code knowingly differs from the spec
  ARCHITECTURE.md          code map: layers, modules, how one decision is computed
  PLANNERS.md              the objective, term by term; exact vs approximate
  WRITING_A_DOMAIN.md      how to add a domain and a problem file
src/iaap/                  the framework (domain-agnostic)
  model/                   world, tasks, system state, cost, rates (spec §2–§4)
  search/                  generic A*
  planning/                values V_∅, Δ and D, objective, planners, heuristic (§5–§8)
  sim/                     arrival sampling, worlds, episode runner (§9)
  exact/                   value iteration and the first-order expansion, for the toys
  eval/                    experiments and reports
domains/                   toy_oven, toy_cups, household (outside the package)
scripts/                   example, reports, figures
tests/                     one file per module, plus layer and domain-agnostic checks
results/                   generated reports and slide figures
typings/                   generated stubs for railroad's C++ module
```

## Ground rules

These are the main rules; [`CLAUDE.md`](CLAUDE.md) has the full set.

- **The framework is domain-agnostic.** Nothing in `src/iaap/` names `oven`, `cup` or any other domain term. The only
  predicate it reads is `free`, through `iaap.model.reserved.FREE`. `tests/test_domain_agnostic.py` enforces this.
- **railroad is used, not forked.** A railroad `State` *is* the world state $s = (t, F, Q)$, and `transition` *is*
  `step`. Behaviors we depend on are pinned in `tests/test_railroad_assumptions.py`.
- **Deterministic world.** Only the request arrivals are random. Effects cannot be probabilistic or conditional.
- **Time homogeneity.** Durations depend on action arguments only, never on the clock. Caches are keyed by the
  *untimed* state (`world.untimed_key`), never by a `State`, whose hash includes the time.
- **Seconds everywhere**, minutes only in reports. All randomness comes from seeded `numpy` generators.

## Status

Modules M0–M12 of the implementation plan are done. Decisions still open in the spec (§12):

- **D1:** preemption.
- **D5:** idle preparation inside the search, or as a shared policy.
- **D6:** a sampling baseline.
- Whether a learned $\hat\Delta$ is in scope.
