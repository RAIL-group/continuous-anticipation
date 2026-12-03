# Implementation plan: the formal model on railroad

Each module below is one Claude Code session. Start a session with the prompt in its **Prompt** box.
Modules are ordered by dependency, and each one names what it needs. Spec references (§, Def, D) point
to `docs/formal_model.md`.

```
M0 scaffold ─ M1 domain/problem ─ M2 toy domains ─ M3 world ─ M4 tasks & cost ─┬─ M5 A* ─ M6 values ─ M7 Δ ─ M8 planners ─┐
                                                                               └─ M9 simulator ────────────────────────────┴─ M10 exact solver ─ M11 evaluation
                                                                                                                M12 heuristic & dominance (after M8)
```

---

## Target layout

```
docs/
  formal_model.md            # the spec (copy in, never edit from code sessions)
  IMPLEMENTATION_PLAN.md     # this file
  departures.md              # deliberate departures, §11 format
src/iaap/
  model/                     # the model of §2–§4; no search, no randomness
    reserved.py              # FREE and railroad's reserved names
    domain.py                # Domain: types + operators, validation
    problem.py               # Problem: objects, init, chores, request kinds, E; loader from YAML
    world.py                 # step, adv, idle_wait, finish_commitment, keys (Def 2.3–2.5, 5.1)
    task.py                  # Task, RequestKind, request instantiation
    state.py                 # SysState and the system transition (Def 4.1)
    cost.py                  # ℓ and c(ŝ, a; N) (Def 3.3, 4.4)
    rates.py                 # λ_k(t), Λ_k(a, b): piecewise-constant rates
  search/
    astar.py                 # generic A*; knows nothing about tasks or rates
    space.py                 # SearchSpace protocol
  planning/
    values.py                # V^p_∅, V*_∅, R (Def 5.1, §9)
    delta.py                 # Δ_k, Δ^idle_k, floors, D (Def 6.1, 6.2, §6.3, §6.4)
    objective.py             # StepCost, EndTerm, Objective (§7)
    planners.py              # myopic, End-AP, Keep-Free@c, IA-AP, hindsight oracle
    heuristic.py             # model-derived admissible heuristics (§8)
  sim/
    arrivals.py              # PPP sampling (Def 3.1)
    worlds.py                # world W_i from seed i (§9)
    runner.py                # episode loop, replanning, cap H (§4, §5, §9)
  exact/
    vi.py                    # discretized value iteration for toys (§4)
  eval/
    experiment.py, report.py # §9
domains/
  toy_oven/   domain.py  problems/*.yaml
  toy_cups/   domain.py  problems/*.yaml
tests/
```

**Layer rule.** `model` imports railroad only. `search` imports nothing from `iaap`. `planning`
imports `model` and `search`. `sim` imports `model` and `planning`. `exact` and `eval` may import
everything. `tests/test_layers.py` checks this with `ast`.

---

## The domain and problem format

This keeps the framework domain-free. The framework understands only three things: **operators**
(railroad), **conjunctive goals over fluents**, and **one reserved fluent**, `free <robot>`.
Everything else is data.

**`domains/<name>/domain.py`** imports `railroad.core` and nothing from `iaap`. It exports:

```python
TYPES: dict[str, str | None]          # type -> parent type (None for a root)
OPERATORS: list[railroad.core.Operator]
```

Rules, all checked by `Domain.validate()`:
- Every operator has an `Effect(time=0, ...)` that removes `free ?r`, and exactly one effect that
  restores it. That effect's time is the robot-busy time $b_a$ (Def 2.2).
- No `prob_effects`, `cond_effects` or `forall_effects` (A1).
- Effect times are constants or `(fn, [params])` bindings (railroad's form). These depend on
  arguments only, which gives H1 by construction.
- No operator uses `waiting` or `found`. `at` is allowed: our heuristic does not use railroad's
  `at`⇒`found` rule.

**`domains/<name>/problems/<p>.yaml`:**

```yaml
domain: ../domain.py
robot: r1
objects:                    # type -> names
  place: [counter, sink, seat]
init:                       # fluent strings, as railroad's F("...") parses them
  - free r1
  - at r1 counter
arrival_window_end: 3600    # E, seconds
chores:                     # Def 3.2
  - id: dishes
    goal: [clean plate1, clean plate2]      # conjunction
    release: 0
    due: 1800
request_kinds:              # Def 3.1
  - kind: water
    object_type: request    # a fresh object of this type per arrival
    on_arrival: [requested {req} water]     # fluents added when it arrives
    goal: [served {req}]                    # {req} = the new object's name
    rate:                   # piecewise constant, per second
      breaks: [0, 1800]
      values: [0.0008, 0.0016]
sim:
  overtime: 1800            # H = E + overtime
```

**Requests create objects.** Each arrival makes a fresh object (`water-17`), adds its `on_arrival`
fluents, and grounds the domain's operators *incrementally*: only the bindings that mention the new
object are instantiated, then merged into the action set. There is no slot pool, so $O$ is unbounded,
as the spec requires (§11 lists `n_slots` as a departure). A hypothetical request for $\Delta$ uses the
same path with the reserved object name `__hyp_<kind>`.

**Open item for Sam/Greg (raise it, do not resolve it).** Def 2.2 lets effects depend on the start
state (the dishwasher cleans what is loaded). railroad grounds effects from arguments, so in v1 that
must be modeled with fluents set by other actions. If a domain truly needs state-dependent effects,
the fix is lazy grounding at decision time, which goes in M3. Ask before building it.

---

## M0: Scaffold and railroad probe

**Needs:** nothing.

**Do.** Create the layout above, `pyproject.toml` (uv, Python 3.12, railroad as a git dependency
pinned to a commit), `ty` and `pytest` config, a `slow` marker, and the two guard tests:
- `tests/test_domain_agnostic.py`: collect every string literal under `src/iaap/` with `ast`, and fail
  if any equals or contains a predicate, type or operator name from any `domains/*/domain.py`.
- `tests/test_layers.py`: the import rule above.

Write `tests/test_railroad_assumptions.py`. It pins the railroad behaviors the spec relies on, using
tiny operators defined in the test:
1. `State.upcoming_effects` stores **absolute** times: queue at $t=100$ an effect with offset 600 and
   check that it is at 700.
2. `transition(s, a)` with deterministic effects returns one `(State, 1.0)`.
3. `transition` advances to the first moment some `free` fluent holds and fires every effect due by
   then, including effects at offset 0 (Def 2.4).
4. Effects that fire after the robot is free stay queued (appliance events, Def 2.2).
5. `State.__hash__` changes when only the time changes. This is why M3 needs its own key.
6. Deletes apply before adds within one effect.

**Accept.** `uv run pytest` is green and `uv run ty check` is clean.

> **Prompt.** Read CLAUDE.md and IMPLEMENTATION_PLAN.md. Do module M0 only. Move formal_model.md and
> IMPLEMENTATION_PLAN.md into docs/ if they are at the top level (CLAUDE.md stays at the root). The old
> codebase (iaap-dev) is not a base for this repo: do not copy from it. If any railroad assumption test
> fails, do not work around it: report which one failed and what railroad actually does.

---

## M1: Domain and problem

**Needs:** M0. **Spec:** Def 2.2, 2.6, 3.1, 3.2, A1, H1, the format section above.

**Do.**
- `model/reserved.py`: `FREE = "free"` and `RAILROAD_RESERVED = {"free", "waiting", "at", "found"}`.
- `model/domain.py`: `Domain(types, operators)`, `Domain.load(path)` (imports a domain file by path
  with `importlib`), and `validate()` with every rule above. Errors name the operator and the rule.
- `model/rates.py`: `PiecewiseRate(breaks, values)` with `rate(t)`, `integral(a, b)` (exact), and
  `max_rate()` (for thinning in M9).
- `model/problem.py`: `Problem` (frozen dataclass): `domain`, `robot`, `objects`, `init: State`,
  `chores: tuple[ChoreSpec]`, `request_kinds: tuple[RequestKind]`, `E`, `overtime`.
  `Problem.load(yaml_path)` resolves the domain path relative to the YAML file.
- `Problem.ground()` returns the action set for the initial objects, and
  `Problem.ground_for(new_object, obj_type)` returns only the actions that mention the new object.

**Accept.**
- Every validation rule has a test with a bad operator that fails with the right message.
- `ground()` followed by `ground_for(x)` equals grounding everything with `x` added (compare as
  sets of action names).
- `integral` matches numeric quadrature on random piecewise rates.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md, and §2–§3 of docs/formal_model.md. Do module M1
> only. The framework may not name any domain concept. Test it with small operators defined inside the
> tests, not with domains/ (those come in M2).

---

## M2: Toy domains

**Needs:** M1. **Spec:** §4 last paragraph (toys must be solvable exactly), §10.

**Do.** Two domains, each small enough for exact value iteration (M10): at most ~3 places, ~5 operators,
1–2 request kinds.
- `toy_oven`: an appliance effect that fires after the robot is free (start oven → preheated later →
  load requires preheated). Exercises Def 2.2, pending effects and $\kappa$.
- `toy_cups`: a consumable that preparation creates and a request uses (set out a glass, then serve).
  Exercises idle preparation (§6.3) and floors (§6.4).

Each domain gets `problems/tiny.yaml` (one chore, one request kind, low rate, $E$ = 10–20 min) and
`problems/busy.yaml` (higher rate).

**Accept.** Both domains validate, every problem loads, and `test_domain_agnostic.py` now has real
names to check against.

> **Prompt.** Read CLAUDE.md and the format section of docs/IMPLEMENTATION_PLAN.md. Do module M2 only.
> Domain files import railroad.core only. Keep them tiny: they exist to be solved exactly.

---

## M3: World layer

**Needs:** M2. **Spec:** Def 2.1–2.5, §2.4 H1, Def 5.1 (committed states), §8 (duplicate key).

**Do.** `model/world.py`. Pure functions over `railroad.core.State`:
- `applicable(state, actions) -> list[Action]` (`pre_a ⊆ F`, robot free).
- `step(state, action) -> State`: Def 2.4 via `railroad.core.transition`. Asserts one outcome.
- `step_trace(state, action) -> (State, list[Happening])`: the same transition, but it also returns
  every effect firing as `(time, added, deleted)`, in order. railroad does not report these, so
  implement it with `State.queue_effect`, `pop_effect` and fluent updates. `step` and `step_trace` must
  agree; that equality is the spec's Def 2.4 test.
- `adv(state, u) -> State` (Def 2.3), for any $u \ge t$, with the robot committed or free.
- `next_event_time(state, extra_times) -> float | None`: earliest pending effect after $t$, or the
  earliest of `extra_times` (chore releases, $E$, the next arrival, supplied by the caller).
- `idle_wait(state, until) -> State` (Def 2.5): `adv(state, until)` with the robot still free.
  Implement it with a transient railroad `Action` (`not free` at 0, `free` at `until − t`), so it goes
  through railroad's firing code.
- `is_free(state)`, `free_time(state)` ($t_\text{free}$), and `finish_commitment(state)` ($\kappa$,
  Def 5.1).
- `busy_time(action)` ($b_a$): the time of the effect that restores `free`.
- `dup_key(state)`: `(frozenset(fluents), frozenset((t_abs, effect_hash)))`, with the clock left out
  (§8).
- `untimed_key(state)`: `(frozenset(fluents), frozenset((t_abs − t, effect_hash)))` ($\bar s$, §2.4).
- `shift(state, dt)`: the same state with the clock and every pending effect moved by `dt`. Test only.

**Accept.**
- `step == step_trace[0]` on every action of every toy problem, from many reachable states (random
  walks with a fixed seed).
- **H1 test (§10):** for random reachable `s`, `a`, `dt`: `step(shift(s, dt), a) == shift(step(s, a), dt)`,
  comparing fluents and pending effects.
- The firing order of same-time effects does not change the result. Detect conflicting same-time
  effects (one adds what another deletes) and raise (Def 2.3).
- `finish_commitment(adv(s, u))` equals `step(s, a)` for `u` inside the action (Def 2.3/5.1).

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §2 and Def 5.1 of docs/formal_model.md.
> Do module M3 only. Reuse railroad's transition for every firing; do not reimplement effect semantics
> except in step_trace, which must be tested equal to railroad.

---

## M4: Tasks, system state, cost

**Needs:** M3. **Spec:** Def 3.1–3.3, D3, §4 (epochs, Def 4.1, 4.2, 4.4), Def 5.1 ($\hat s + k@t$).

**Do.**
- `model/task.py`: `Task(id, goal: frozenset[Fluent], release, due, kind)`; chores from `ChoreSpec`;
  `make_request(kind, t, name) -> (Task, added_fluents, new_actions)` with $r = d = t$.
- `model/state.py`: `SysState(world: State, open_tasks: frozenset[Task], actions)`. `actions` is the
  grounded set, shared and copy-on-write when a request adds actions. Provide:
  - `with_request(kind, t)`, which is $\hat s + k@t$: same world state, one more open task, plus its
    fluents and actions. Note that `on_arrival` fluents change $F$, so the spec's "same world state"
    means same robot and appliances. Record this in `docs/departures.md` as a clarification.
  - `sys_step(sys, action, arrivals, releases) -> (SysState, cost)`: Def 4.1. It runs `step_trace`,
    finds each open task's completion time $C_j$ (the first happening after which $g_j \subseteq F$),
    adds arrivals and releases at their times, and returns the exact cost $c(\hat s, a; \mathcal N)$.
- `model/cost.py`: `late_count(open_tasks, u)` ($\ell$) and `interval_cost(...)`, the exact integral of a
  piecewise-constant $\ell$ between happenings, completions and arrivals (Def 4.4).
- `is_terminal(sys, t, pending_releases)`: $t \ge E$, nothing open, no chore left to release (D3).

**Accept.**
- Hand-computed lateness on three scripted scenarios per toy, including a request arriving mid-action
  (non-preemption, §2.2) and a task completed by an appliance effect after the robot is free.
- Additivity (Def 3.3): splitting an idle wait into two waits gives the same total cost.
- $\ell$-integral form equals $\sum_j L_j$ on random scripted episodes.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §3–§4 and Def 5.1 of
> docs/formal_model.md. Do module M4 only. Cost is exact, not sampled on a time grid.

---

## M5: Generic A*

**Needs:** M0 only (it is generic), but test it with M4. **Spec:** §8, §5 tie-break.

**Do.** `search/space.py` defines the protocol, and `search/astar.py` implements it. A* knows nothing
about tasks, rates or railroad.

```python
class SearchSpace(Protocol[N, A]):
    def key(self, n: N) -> Hashable: ...                    # duplicate key
    def successors(self, n: N) -> Iterable[tuple[A, N, float]]:  # (action, child, step cost ≥ 0)
    def is_goal(self, n: N) -> bool: ...
    def terminal_cost(self, n: N) -> float: ...             # Φ, charged once at a goal
    def heuristic(self, n: N) -> float: ...                 # admissible for g + Φ
    def tiebreak(self, a: A) -> float: ...                  # robot time; ε-weighted
    def dominates(self, a: tuple[N, float], b: tuple[N, float]) -> bool: ...  # optional, default False
```

- A goal is expanded like other nodes and enters the open list with $f = g + \Phi$. A plan is
  optimal only when a goal is popped (Φ ≥ 0 is required, and asserted).
- `budget` limits node expansions. On exhaustion, return the best goal found so far (or none) and
  `SearchResult.exhausted = True` (§8: always recorded).
- Return `SearchResult(plan, cost, expanded, generated, exhausted, nodes_by_key)`.

**Accept.**
- Matches brute-force enumeration on random small graphs, including zero-cost edges and ties.
- **Tie-break test (§5):** the chosen plan's cost is the same with ε = 0, ε = 1e-6, and the tie-break
  reversed.
- With `dominates` always False, the result is identical to plain A*.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §5 and §8 of docs/formal_model.md. Do
> module M5 only. search/ must import nothing from iaap. Test it on synthetic graphs first, then once on
> a toy problem through a minimal adapter written in the test.

---

## M6: Deterministic values

**Needs:** M4, M5. **Spec:** Def 5.1, Plans, D4, §9 ($R$).

**Do.** `planning/values.py`:
- `DeterministicSpace(sys, step_cost, end_term)`: a `SearchSpace` over `SysState` with no arrivals.
  Its successors are `applicable` actions plus `idle_wait` to the next known event, and only
  `finish_commitment` when the robot is committed. Its goal is "every task open at the root is done"
  (D4). The key is `(dup_key(world), frozenset(open task ids))`.
- `plan_value(sys, plan) -> float`: $V^p_\varnothing$, by simulating the plan with no arrivals.
- `optimal_value(sys, budget) -> (value, plan, exhausted)`: $V^*_\varnothing$, via A* with
  $\hat c = c(\cdot;\varnothing)$ and $\Phi = 0$.
- `cost_to_finish(sys)` = `optimal_value` ($R$, §9).

**Accept.**
- `optimal_value ≤ plan_value(p)` for every enumerated plan on tiny problems, with equality for the
  best.
- Monotonicity (§5): `optimal_value(sys.with_request(k, t)) ≥ optimal_value(sys)`.
- Values are costs to go: lateness accrued before $t$ is not counted. Test a state whose task is
  already late.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §5 and §9 of docs/formal_model.md. Do
> module M6 only.

---

## M7: Marginal cost Δ and the interruption rate D

**Needs:** M6. **Spec:** Def 6.1, 6.2, §6.3, §6.4.

**Do.** `planning/delta.py`, behind a protocol so a learned estimator can be added later:

```python
class DeltaEstimator(Protocol):
    def marginal_cost(self, sys: SysState, kind: str) -> float: ...   # Δ_k(ŝ), state-only form
    def idle_cost(self, world: State, kind: str) -> float: ...        # Δ^idle_k(s̄)
```

- `ExactDelta`: `optimal_value(sys.with_request(k, t)) − optimal_value(sys)`. Cache it by
  `(untimed_key(world), open tasks with due times relative to t, kind)`. Under H1 that key gives the
  full answer (§2.4).
- `idle_cost` caches by `untimed_key` alone.
- `floors(problem) -> dict[kind, float]`: $f_k$, the minimum `idle_cost` over a supplied set of
  prepared states (§6.4). Say in a docstring how the set is chosen, and ask if unsure.
- `interruption_rate(sys, rates, estimator)`: $D(\hat s)$ (Def 6.2).
- Record cache hit rates and nested-search budget exhaustions.

**Accept.**
- $\Delta_k \ge 0$ along optimal plans (§10, Def 5.1 row).
- Shift invariance: $\Delta$ is unchanged by `shift(s, dt)` when due times shift with it.
- The cache returns identical values to the uncached computation on random states.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §6 of docs/formal_model.md. Do module M7
> only. Start with ExactDelta; do not add approximations beyond what §6.3 lists.

---

## M8: Objectives and planners

**Needs:** M7. **Spec:** §7 (all), §6.4, D5.

**Do.** `planning/objective.py` and `planning/planners.py`.
- `StepCost` adds $c(\hat s, a; \varnothing)$ to the arrival-pricing integral
  $\int_t^{t'} \sum_k \hat\lambda_k(u)\hat\Delta_k(u)\,du$. The integrand is piecewise in $u$, because
  the state changes at happenings and $\hat\lambda$ changes at its breaks. Evaluate $\hat\Delta$ at
  mid-action states, `adv(s, u)` with `finish_commitment` first, at Gauss–Legendre points inside each
  piece. Make the number of points a parameter and test convergence.
- `EndTerm` options: `VAP` (End-AP's term over $[t_i, E)$) and `AfterPlanIdle` ($\hat\Lambda_k(T_p, E)
  \cdot \Delta^{\text{idle}}_k(\bar s_g)$).
- `Objective(step_cost, end_term, floors: bool)`.
- Planners, as named constructors that only choose a `StepCost` and an `EndTerm`:
  `myopic`, `end_ap`, `keep_free(c)`, `ia_ap`. **Design rule (§7):** `end_ap` and `ia_ap` share one
  after-plan computation. Structure the code so that End-AP's term is IA-AP's after-plan term plus the
  $[t_i, T_p)$ part priced at $\Delta^{\text{idle}}(\bar s_g)$, using the same function.
- `Planner.plan(sys) -> PlanResult(plan, J, exhausted, stats)`.
- `HindsightOracle(arrivals)`: plans with every task known in advance (§7).
- Preparation needs no module (D5 default: inside the search). Preparation actions are ordinary
  successors.

**Accept.**
- **Consistency (§7, §10):** appending an idle wait to any goal plan leaves $J$ unchanged, for every
  planner, on random states. This is the test that rules out the idle-wait exploits. Do not add gating
  rules to make it pass.
- **Floors lemma (§6.4):** with and without floors, every planner picks the same plan, and the
  objectives differ by exactly $\sum_k f_k \hat\Lambda_k(t_i, E)$.
- End-AP's $\Phi$ decomposes as described, to 1e-9.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §6–§7 of docs/formal_model.md. Do module
> M8 only. If the consistency test fails, find which term charges waiting differently inside and after
> the plan, and report it; do not patch around it.

---

## M9: Simulator and runner

**Needs:** M4 (simulation) and M8 (planners). **Spec:** §4 (epochs, information), §5 (replanning),
Def 4.2, D3, §9.

**Do.**
- `sim/arrivals.py`: sample $N \sim \text{PPP}(\lambda)$ on $[0, E) \times \mathcal K$ exactly, per kind,
  by piecewise-homogeneous sampling (or thinning). Return a time-sorted tuple of `(u, kind)`.
- `sim/worlds.py`: `World(seed, problem, arrivals, duration_noise)` is drawn from `seed` alone, before
  any planner runs (common random numbers, §9). Every drawn field must change the world (test).
- `sim/runner.py`: `run_episode(problem, world, planner, mode="every_epoch"|"on_events") -> EpisodeLog`.
  Epochs are when the robot is free (§4). In `every_epoch` mode, replan at every epoch (§5). In
  `on_events` mode, replan only on an arrival, a chore release, or the end of an idle wait; this
  exists for the §10 comparison. Chores are revealed at release (D2, current answer). The planner sees
  only `SysState` and $\hat\lambda$, never the future arrivals.
- At the cap $H = E + \text{overtime}$, charge open tasks $R$ (§9), and log that the cap was reached
  and $R$'s share of the cost.
- `EpisodeLog`: per-task $C_j$ and $L_j$, total cost (s), decisions, search stats, every budget
  exhaustion, and the cap flag.

**Accept.**
- Arrival counts per window match Poisson means (statistical test, fixed seeds, `slow`).
- Determinism: the same seed gives byte-identical logs across `PYTHONHASHSEED` values (§10).
- Information test: perturbing future arrivals does not change any decision made before them.
- The hindsight oracle's cost is ≤ every planner's cost on the same world.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §4, §5 and §9 of docs/formal_model.md. Do
> module M9 only.

---

## M10: Exact solver for the toys

**Needs:** M9. **Spec:** §4 Bellman equation, §6.2, §10.

**Do.** `exact/vi.py`: discretize time with step `dt` (a parameter), enumerate reachable
`(untimed world, open tasks, t)` states, and solve the Bellman equation of Def 4.4 by backward
induction from the D3 terminal states. In each step, arrivals are Bernoulli with
$p = \lambda_k(t)\,dt$. Expose `pi_star` as a planner so M9 can run it.

**Accept (the §10 rows).**
- VI's value matches Monte-Carlo rollouts of `pi_star` within CI (`slow`).
- Halving `dt` changes the value by less than a stated tolerance.
- **First-order expansion (§6.2):** for a fixed plan, simulated $\mathbb E[\text{cost}_p]$ minus
  $V^p_\varnothing + \int\lambda\Delta$ shrinks like $\lambda^2$ as $\lambda \to 0$ (fit the slope on a
  log–log plot, and assert it is ≈ 2).
- Ordering (§10): oracle ≤ $\pi^*$ ≤ IA-AP(exact Δ) in aggregate over worlds.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §4, §6.2 and §10 of docs/formal_model.md.
> Do module M10 only. Toys only; refuse to run on a problem whose state count exceeds a set limit.

---

## M11: Evaluation

**Needs:** M9, M10. **Spec:** §9.

**Do.** `eval/experiment.py` runs planners × worlds in parallel, with every planner sharing the same
worlds (CRN). `eval/report.py` produces:
- paired $\delta_i = \text{cost}_i(\text{End-AP}) - \text{cost}_i(\text{planner})$: mean ± SE and
  distribution;
- savings by load band (ρ = robot utilization under End-AP);
- regret against the oracle, and the gap to $\pi^*$ on toys;
- failure counts next to every number: budget exhaustions, cap hits, and $R$'s share;
- robustness runs: durations ±15% and $\hat\lambda \ne \lambda$;
- Keep-Free's $c$ tuned on a disjoint seed range.

Results are in minutes. Output is CSV plus one Markdown summary.

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §9 of docs/formal_model.md. Do module M11
> only.

---

## M12: Heuristic and dominance (performance)

**Needs:** M8. **Spec:** §8.

**Do.** Everything so far runs with $h = 0$, which is correct but slow. Now add:
- `planning/heuristic.py`: a model-derived admissible bound. Lateness lower bound from relaxed earliest
  completion times (each open goal needs at least the minimum busy time of an achieving chain, and one
  robot serializes them), plus $\int \hat\lambda \min \hat\Delta$ over the remaining minimum busy time.
  It is derived from operators and goals only; domain authors never write bounds. It is 0 at goals.
  **Two clocks in the bound.** A goal that an appliance effect completes after the robot is free
  (Def 2.2, $d_a(e) > b_a$) has an earliest completion time that includes the appliance's delay, but
  only $b_a$ counts toward the one-robot serial bound. So a goal's completion-time bound is the larger
  of the robot-serial bound and the critical path through the appliance delays, never their sum.
  Pending effects already in $Q$ give fixed earliest times. Test this case on `toy_oven` explicitly.
- Idle-slack dominance (§8): same key, $t \le t'$, and
  $g + \int_t^{t'} D(\text{adv}(s,u))\,du \le g'$.

**Accept.**
- Admissibility against exhaustive search on toys, and 0 at goals.
- With the heuristic and dominance on, every planner returns the same optimal $J$ as with $h = 0$ and
  dominance off, on all small instances.
- Report the speed-up (expansions and wall time).

> **Prompt.** Read CLAUDE.md, docs/IMPLEMENTATION_PLAN.md and §8 of docs/formal_model.md. Do module M12
> only. Correctness against the h = 0 search is the acceptance test; speed is secondary.

---

## Later, not now

- **D6** sampling baseline (hindsight optimization or MCTS); railroad's MCTS is a candidate.
- Learned $\hat\Delta$: implement `DeltaEstimator`, trained on `ExactDelta` labels.
- **D1** preemption, if decided.
- Porting the A* inner loop to C++ inside railroad, only if profiling after M12 shows it is needed.