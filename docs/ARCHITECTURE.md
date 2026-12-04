# Architecture

A map of `src/iaap/` for someone reading the code for the first time. The spec is `formal_model.md`; spec names map to
code names as in the table in `CLAUDE.md` ("Notation in code").

## Layers

```
          railroad.core (State, Operator, Action, transition)
                │
   model ───────┤   world, tasks, system state, cost, rates      no search, no randomness
                │
   search       │   generic A*                                    imports nothing from iaap
     │          │
   planning ◄───┘   values, Δ / D, objective, planners, heuristic  model + search
     │
   sim              arrivals, worlds, episode runner              model + planning
     │
   exact, eval      value iteration, experiments, reports         may import everything
```

`tests/test_layers.py` checks these import rules with `ast`. Domains (`domains/<name>/`) import only `railroad.core`.
The framework never imports a domain; it loads one by file path through `Problem.load`.

## Modules

| file | what it holds | spec |
|---|---|---|
| `model/reserved.py` | `FREE = "free"` and railroad's other reserved names | Def 2.6, §13 |
| `model/domain.py` | `Domain`: types and operators, plus validation (no probabilistic or conditional effects, exactly one effect restores `free`) | Def 2.2, A1 |
| `model/problem.py` | `Problem.load(yaml)`: objects, initial state, chores, request kinds, `E`; grounds the actions | Def 3.1, 3.2 |
| `model/world.py` | pure functions on a railroad `State`: `step`, `adv`, `idle_wait`, `finish_commitment`, `untimed_key`, `dup_key`, `shift` | Def 2.3–2.5, §2.4 |
| `model/task.py` | `Task(goal, release, due, kind)`, `ChoreSpec`, `RequestKind`; a request creates a fresh object and its actions are grounded incrementally | Def 3.1, 3.2 |
| `model/state.py` | `SysState(world, open_tasks)` = $\hat s$, `sys_step`, `with_request` ($\hat s + k@t$) | Def 4.1, 5.1 |
| `model/cost.py` | lateness $\ell$ and the cost of an interval | Def 3.3, 4.4 |
| `model/rates.py` | `PiecewiseRate`: $\lambda_k(t)$ and $\Lambda_k(a,b)$ | Def 3.1 |
| `search/astar.py`, `space.py` | A* over a `SearchSpace` protocol, with node budget, tie-break, dominance hook | §8 |
| `planning/values.py` | `DeterministicSpace`; $V^p_\varnothing$, $V^*_\varnothing$, cost-to-finish $R$ | Def 5.1, §9 |
| `planning/delta.py` | `ExactDelta` ($\Delta_k$, $\Delta^{\text{idle}}_k$ with a value cache), `interruption_rate` ($D$), `floors` | Def 6.1, 6.2, §6.3, §6.4 |
| `planning/objective.py` | `StepCost` ($\hat c$), `EndTerm` ($\Phi$), `Objective` ($J$) | §7 |
| `planning/planners.py` | `PlannerConfig`, `myopic`, `end_ap`, `keep_free`, `ia_ap`, `HindsightOracle`, `GoalCap` | §7 |
| `planning/heuristic.py` | `ModelHeuristic`: admissible bounds derived from the operators (relaxed completion times, robot-serial bound, arrival bound) | §8 |
| `sim/arrivals.py` | exact sampling of the Poisson process of arrivals | Def 3.1 |
| `sim/worlds.py` | `World.draw(problem, seed)`: arrivals fixed before any planner runs | §9 |
| `sim/runner.py` | `run_episode`: decision epochs, replanning (`every_epoch` or `on_events`), cap $H$, charge $R$ at the cap | §4, §5, §9 |
| `exact/vi.py` | discretized value iteration for the toys: the reference optimum $\pi^*$ | §4 |
| `exact/expansion.py` | the first-order expansion of §6.2 for a fixed plan, to check it against simulation | §6.2 |
| `eval/experiment.py`, `report.py` | planners × worlds in parallel; paired differences against End-AP, regret, failures | §9 |

## How one decision is computed

`run_episode` reaches a decision epoch when the robot is free. It asks the planner for a plan from the current
`SysState`. The planner sees the open tasks and its believed rates $\hat\lambda$, never the future arrivals.

```
Planner.plan(ŝ_i)
└─ astar over plan states (search/astar.py)
   ├─ successors: sys_step(ŝ, a) for each applicable action, plus the idle wait ω (waits to the next event)
   ├─ edge cost:  StepCost(ŝ, a, result)  =  lateness of open tasks  +  pricing_integral
   │                 └─ IA-AP: ∫ Σ_k λ̂_k(u) (Δ_k(ŝ_u) − f_k) du
   │                      └─ ExactDelta.marginal_cost(ŝ, k) = V*_∅(ŝ + k@t) − V*_∅(ŝ)
   │                           └─ nested astar over DeterministicSpace (no arrivals), cached by value_key
   ├─ at a goal (every open task done): EndTerm(s_g)
   └─ heuristic and dominance (optional, from PlannerConfig)
```

The runner executes the plan's first step. In `on_events` mode it keeps following the plan until something happens:
an arrival, a chore release, the end of an idle wait, or the plan running out. It then advances the world, adds any
arrivals, and repeats until the episode ends. If the clock reaches the cap $H = E + \text{overtime}$ first, the runner
charges $R$ for the tasks still open.

**Where the time goes.** IA-AP is far slower than the other planners. Every edge of the plan search needs $\Delta$ for
every request kind, and each $\Delta$ costs two nested searches unless the cache hits. The cache key is the untimed
world plus due times relative to now (`delta.value_key`). This is why rule 5 in `CLAUDE.md` matters: a key that
includes the clock almost never hits. `results/m12_speedup.md` shows how much the heuristic and dominance help.

## Tests

There is one test file per implementation-plan module (`test_m1_…` to `test_m12_…`), and each one holds that module's
acceptance tests. The other files check cross-cutting rules:

| test | checks |
|---|---|
| `test_layers.py` | the import rules above |
| `test_domain_agnostic.py` | no domain term appears in `src/iaap/` |
| `test_railroad_assumptions.py` | railroad behaviors the model relies on |
| `test_household.py` | the household domain end to end |

Tests marked `slow` are deselected with `-m 'not slow'`. §10 of the spec maps each equation to the test that checks it.

## Scripts and results

| script | output |
|---|---|
| `scripts/example.py` | one plan and one episode, printed |
| `scripts/household_report.py` | household runs, water requests split by whether they arrived during a hold |
| `scripts/m12_speedup.py` | `results/m12_speedup.md` |
| `scripts/slides_figures.py` | `results/slides/` |
| `scripts/gen_railroad_stubs.sh` | `typings/railroad/_bindings.pyi`; re-run after changing the railroad pin |
