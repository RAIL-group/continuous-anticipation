# The planners and their objective

A plain-language companion to §5–§8 of `formal_model.md`. Read it for intuition; the spec is authoritative.

## The real goal, and why no planner computes it

The true objective is the **expected** total lateness over random request arrivals (Def 4.3), minimized over policies
that replan as requests come in. Its Bellman equation (Def 4.4) can be solved only on tiny problems. `exact/vi.py`
does this for the toys, to give the approximations below a reference.

Every real planner instead does the following at each decision:

1. Plan as if **nothing more arrives**: a deterministic search for a plan that finishes all open tasks (§5, D4).
2. Add a **price for the requests it expects** to that plan's cost.
3. Execute the first step and replan.

The planners differ only in step 2.

## One objective, three parts

$$
J(p \mid \hat s_i) = \sum_{\text{steps}} \Big[\, c(\hat s, a;\varnothing) + \int_t^{t'} \sum_k \hat\lambda_k(u)\,\hat\Delta_k(u)\,du \Big] + \Phi(s_g)
$$

1. **Lateness of the open tasks**, $c(\hat s, a;\varnothing)$: the same for every planner.
2. **In-plan term**: requests that arrive *while the plan runs*. The rate $\hat\lambda_k$ times a price $\hat\Delta_k$
   for each kind $k$.
3. **End term** $\Phi(s_g)$: a price that depends only on where the plan leaves the world.

## The in-plan term (what makes IA-AP different)

### What a request costs: Δ

The price of one request of kind $k$ arriving now, in system state $\hat s$, is the extra cost it adds (Def 6.1):

$$
\Delta_k(\hat s) = V^*_\varnothing(\hat s + k@t) - V^*_\varnothing(\hat s)
$$

That is, the best cost of finishing everything with the new request, minus the best cost without it, both assuming
nothing else arrives. $\Delta_k$ is small when the robot is free and nearby, and large when it is tied up or far away.
`ExactDelta` computes $\Delta_k$ with two nested A* searches.

The interruption cost rate is $D(\hat s) = \sum_k \hat\lambda_k(t)\,\Delta_k(\hat s)$ (Def 6.2). IA-AP's in-plan term
is $\int D\,dt$ along the plan.

### Why this is the right price, to first order

Arrivals form a Poisson process. Expand the expected cost by the number of arrivals and keep the "none" and "exactly
one" terms (§6.2):

$$
\mathbb E[\text{cost}_p] = V^p_\varnothing(\hat s_i) + \sum_k \int \lambda_k(t)\,\Delta_k(t;p)\,dt + \mathcal O(\Lambda^2)
$$

$\Lambda$ is the expected number of arrivals in the window. IA-AP's objective is this expansion with $\hat\lambda$ in
place of $\lambda$.

### Exact vs approximate

**Approximations** (each one deliberate):

| | what | effect |
|---|---|---|
| 1 | **First order in Λ.** Each request is priced as if it came alone; the interaction of two or more requests (a second one waiting behind the first) is dropped. | usually *underestimates* interruption cost when rates are high; size checked against `exact/vi.py` and `exact/expansion.py` (§10) |
| 2 | **No further arrivals inside Δ.** $V^*_\varnothing$ assumes nothing else arrives after replanning. | the same truncation as 1, seen from inside |
| 3 | **State-only Δ.** The exact form subtracts the cost of *this* plan's continuation, $V^p_\varnothing$. The code subtracts the best continuation, $V^*_\varnothing$. They are equal along an optimal plan. | makes a step's cost depend only on its start state, which A* needs (§7) |
| 4 | **Believed rates** $\hat\lambda$ | a modelling input; misspecification is studied with `--rate-scale` |
| 5 | **Search budget.** A nested search that runs out of budget gives an inexact Δ. | counted in `DeltaStats.exhausted` and reported |

**Exact:**

- **Δ itself**, by search, within the budget.
- **The integral while the robot is committed.** A request arriving at $u$ must wait for the commitment to end at $t'$,
  so $\Delta_k(\hat s_u) = (t'-u) + \Delta_k(\hat s_{t'})$. The integral then has a closed form that needs only one Δ
  per step (`StepCost._committed_exact`). `midaction="search"` evaluates it numerically instead; a test checks that the
  two agree.
- **Idle waits.** The integral uses 3-point Gauss–Legendre on each piece where $\hat\lambda$ is constant. Nothing fires
  inside an idle wait.

## The end term

Requests that arrive after the plan ends find the robot free with nothing open. Each is priced at
$\Delta^{\text{idle}}_k(\bar s_g)$, the cost of serving one request from the end state (§6.3, approximation 2: the
state is frozen, so idle preparation the robot could still do is missed).

- **End-AP** charges every request expected in the **whole** window $[t_i, E)$ at this price: it ignores *when* the
  robot is busy.
- **IA-AP** charges only those expected in $[T_p, E)$, after the plan. The ones during the plan are already in the
  in-plan term.

The design rule (§7) requires both planners to use the same after-plan approximation, so that a comparison isolates
in-plan pricing. `EndTerm` builds both from the same `window_price`.

## Floors

Floors subtract $f_k$, the cheapest possible service cost of kind $k$, from every Δ-based price (§6.4). This shifts
every plan's $J$ by the same constant over $[t_i, E)$, so the chosen plan does not change. It helps the search: without
floors, every second of waiting costs something even in a well-prepared world, and A* favors short partial plans.

## Consistency requirement

Appending an idle wait to a plan must leave $J$ unchanged (§7). Waiting has to cost the same inside the plan as after
it. Otherwise planners learn exploits such as "start the oven so that waiting is cheap". This is tested, not patched
with rules.

## Search speed-ups (M12)

- **`ModelHeuristic`**: admissible bounds derived from the operators. Domain authors never write a heuristic.
- **Idle-slack dominance**: a state reached earlier, with cost $g$ plus the price of waiting, dominates the same state
  reached later.
- **Lazy pricing of goals** using a lower bound on $\Phi$.

None of these changes $J$; the tests check this. The departures of the dominance rule from the spec's wording are in
`departures.md`.

## Using the planners

```python
from iaap.model.problem import Problem
from iaap.model.state import SysState
from iaap.planning.planners import PlannerConfig, end_ap, ia_ap, keep_free, myopic

p = Problem.load("domains/toy_oven/problems/busy.yaml")
cfg = PlannerConfig(p, use_heuristic=True, dominance=True)   # use_floors=True, rates=..., goal_cap=...
result = ia_ap(cfg).plan(SysState.initial(p))                # result.plan, result.J, result.exhausted
```

A new planner is a new `(pricing, end)` pair passed to `PlannerConfig.make`. A learned Δ is any object implementing
the `DeltaEstimator` protocol, passed as `PlannerConfig(estimator=...)`.
