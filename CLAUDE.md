# CLAUDE.md: iaap rewrite on railroad

This repository implements the planning framework specified in `docs/formal_model.md`. That file is the
spec. Every function that computes a quantity from the model cites its definition or equation in its
docstring (e.g. `"""Def 2.4."""`, `"""Def 6.1, state-only form."""`). If the code needs something the
spec does not define, stop and ask; do not invent model behavior. Record any deliberate departure in
`docs/departures.md` (same format as §11 of the spec).

Work proceeds module by module, following `docs/IMPLEMENTATION_PLAN.md`. Do only the module you were
asked for. Do not start the next one.

## Hard rules

1. **The framework is domain-agnostic.** Nothing under `src/iaap/` may name a domain predicate,
   object, type or operator (`oven`, `cup`, `water`, `kitchen`, ...). The only fluent name the
   framework may read is the reserved robot-freedom predicate, and it reads that name from
   `iaap.model.reserved.FREE` (value `"free"`), never as a literal. `tests/test_domain_agnostic.py`
   enforces this and must stay green.
2. **Domains live outside the package**, in `domains/<name>/`. A domain is `domain.py` (types and
   railroad `Operator`s; imports `railroad.core` only, never `iaap`) plus `problems/*.yaml`.
   `src/iaap/` never imports from `domains/`. Tests load domains through the loader, like any user.
3. **railroad is used, not forked.** Use `railroad.core.State`, `Operator`, `Effect`, `Fluent`,
   `Goal`, and `railroad.core.transition`. Do not modify railroad. If railroad behaves differently
   from the spec, wrap it in `iaap.model.world` and add a test that pins the behavior.
4. **The world is deterministic (Assumption A1).** Domains may not use `prob_effects`,
   `cond_effects` or `forall_effects`. The domain validator rejects them, and `world.step` asserts
   that `transition` returned exactly one outcome with probability 1.
5. **Time homogeneity (H1).** Effect times may depend on action arguments only, never on the clock.
   Anything cached is keyed by the *untimed* key (`world.untimed_key`), never by a `State` or its
   hash: railroad's `State.__hash__` includes the time, so caches keyed on it almost never hit.
6. **Units:** seconds internally, everywhere. Convert to minutes only in reports (Def 3.3).
7. **Determinism:** every random draw goes through a `numpy.random.Generator` built from an explicit
   seed. No global RNG, and no iteration over unordered sets where the order can change a result:
   sort by `str()` first.
8. **Performance discipline:** reading fluents out of railroad's C++ state is expensive. Convert a
   state's fluents to a Python `frozenset` once per node and pass that around.

## Notation in code

Use the spec's names, so code and equations can be read side by side:

| spec | code |
|---|---|
| $s = (t, F, Q)$ | `railroad.core.State` (`.time`, `.fluents`, `.upcoming_effects`) |
| $\hat s = (s, O)$ | `iaap.model.state.SysState(world, open_tasks)` |
| $j = (g_j, r_j, d_j)$ | `iaap.model.task.Task(goal, release, due, kind)` |
| $\text{step}(s,a)$, $\text{adv}(s,u)$, $\omega$, $\kappa$ | `world.step`, `world.adv`, `world.idle_wait`, `world.finish_commitment` |
| $\ell$, $c(\hat s, a; \mathcal N)$ | `cost.late_count`, `cost.step_cost` |
| $V^p_\varnothing$, $V^*_\varnothing$ | `values.plan_value`, `values.optimal_value` |
| $\Delta_k$, $\Delta^{\text{idle}}_k$, $D$ | `delta.marginal_cost`, `delta.idle_cost`, `delta.interruption_rate` |
| $\hat c$, $\Phi$, $J(p \mid \hat s)$ | `objective.StepCost`, `objective.EndTerm`, `objective.Objective` |

## Commands

- Install: `uv sync`. railroad is a git dependency pinned to a commit in `pyproject.toml`.
- Types: `uv run ty check` (run before tests).
- Tests: `uv run pytest -m 'not slow'` while iterating; `uv run pytest` before finishing a module.
- A module is done only when its acceptance tests in the plan pass and the full suite is green.

## When you finish a module

Report, in this order: what the module's public interface is now, which spec items it implements,
any departure you recorded, and any question for Sam or Greg. Do not summarize the code.
