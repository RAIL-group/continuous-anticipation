# Formal model (draft for the rewrite)

Status: draft, 2026-11-29. This is the spec the rewrite is built against. Every planner, estimator and test should
point to a numbered definition or equation here. Items marked **Decision** are open questions for Sam and Greg.
Section 11 lists where the current code (`iaap-dev`) departs from this model.

The model adopts railroad's definition of a state: **the clock is part of the world state**, and pending effects are
stored at absolute times. §13 lists what that choice gains and costs.

---

## 1. Notation

| symbol | meaning |
|---|---|
| $t \ge 0$ | clock time (s) |
| $E$ | end of the arrival window: requests arrive only in $[0, E)$ |
| $T_{\text{end}}$ | the end of the episode: the first time $t \ge E$ at which nothing is open and no chore remains to be released (D3) |
| $H$ | the simulator's safety cap on the clock (§9); not part of the model |
| $\mathcal{P}$, $\tau(p, q)$ | places, and travel time between them |
| $\mathcal{F}$ | all ground fluents of the setting (its predicates applied to its objects); finite, and $F \subseteq \mathcal{F}$ |
| $s = (t, F, Q)$ | world state (a railroad `State`): clock time $t$, fluents $F$, and pending effects $Q$, each at an absolute time |
| $s' = (t', F', Q')$, $s_i = (t_i, F_i, Q_i)$ | a state's clock, fluents and pending effects carry its marks: the clock of $s$ is $t$, of $s'$ is $t'$, of $s_i$ is $t_i$ |
| $\bar s = (F, Q - t)$ | the untimed part of $s$: fluents, and pending effects as time remaining (§2.4) |
| $\mathcal{A}(s)$ | actions applicable in $s$, including the idle wait $\omega$ |
| $j = (g_j, r_j, d_j)$ | a task: goal predicate, release time, due time (every task costs the same per second late, Def 3.3) |
| $O$ | the open tasks (released, not yet done) |
| $\hat s = (s, O)$ | the system state at a decision epoch; its clock is $t$ |
| $\hat s_0$ | the system state at the start of the episode |
| $t_i$ | the decision time, when the planner chooses a plan; the robot is free and the system state is $\hat s_i = (s_i, O)$ |
| $k \in \mathcal{K}$, $\lambda_k(t)$ | request kinds and their arrival rates |
| $\Lambda_k(a, b) = \int_a^b \lambda_k$ | expected arrivals of kind $k$ in $[a, b]$ |
| $\hat\lambda_k$ | the rate the planner believes ($= \lambda_k$ unless studying misspecification) |
| $s_g$, $V_{\text{AP}}(s_g)$ | the goal state $s_p(T_p)$ where a plan ends; End-AP's arrival term: expected requests in the window times the cost of one from $s_g$ (§7) |
| $p = (a_1, \dots, a_n)$ | a plan; $s_p(t)$ its state trajectory, $T_p$ its end time |
| $\kappa$ | the rest of the robot's current commitment: the only step in a committed state (Def 5.1) |
| $V^\pi_\varnothing(\hat s)$, $V^*_\varnothing(\hat s)$ | a policy's (or plan's) value and the optimal value with no more arrivals: the cost to finish the open tasks of $\hat s$ (Def 5.1) |
| $\hat s + k@t$ | $\hat s$ with a request of kind $k$ arriving at $t$ added to its open tasks: $(s, O \cup \{k@t\})$ |
| $R(\hat s)$ | the cost to finish the open tasks of $\hat s$ with no more arrivals, from $t$ on (§9) |

## 2. World and actions

### 2.1 State

**Def 2.1 (World state).** A world state is $s = (t, F, Q)$:

- $t$: the clock.
- $F \subseteq \mathcal{F}$: the set of fluents true now. Robot location is a fluent (`at r1 counter`), and so are object states (`clean
  cup-2`) and appliance states (`oven-on`).
- $Q$: the pending effects.

The state space is $\mathcal{S} = [0, \infty) \times 2^{\mathcal{F}} \times \mathcal{Q}$, where $\mathcal{Q}$ is the set of
finite sets of pending effects. In a state $s = (t, F, Q)$, every pending effect fires in the future: $t_e > t$
for all $(t_e, e) \in Q$.

**Effects.** An *effect* $e = (F_e^+, F_e^-)$, with $F_e^+, F_e^- \subseteq \mathcal{F}$, adds and deletes fluents; it
carries no time of its own. When an action $a$ starts at decision time $t_i$, each of its effects $e$ takes effect
after a duration $d_a(e) \ge 0$ determined by the action, at the absolute time

$$
t_e = t_i + d_a(e),
$$

and $q = (t_e, e)$ is a *pending effect* in $Q$. Firing $e$ gives $F' = (F \setminus F_e^-) \cup F_e^+$.

**Robot commitment.** The robot is free exactly when `free r1` $\in F$. While it is committed, `free r1` is absent and
$Q$ holds the *pending effect* that restores it, at the time the commitment ends.

Example: the robot starts the oven at $t = 100$ (30 s of robot time, preheated 600 s after the start). At the next
decision epoch,

$$
s = (t, F, Q) = \big(130,\; \{\texttt{free r1}, \texttt{oven-on}, \dots\},\; \{(700,\, (\{\texttt{preheated}\}, \varnothing))\}\big)
$$

### 2.2 Actions and transitions

**Def 2.2 (Durative action).** An action $a$ (a railroad `Action`) has preconditions
$\text{pre}_a \subseteq \mathcal{F}$, and is applicable in $s$ when $\text{pre}_a \subseteq F$. It has a set of effects
$\text{eff}(a)$, each with an action-defined duration $d_a(e)$ (Def 2.1). Its **robot-busy time** $b_a$ is the
duration of the effect that restores `free r1`. Effects with $d_a(e) > b_a$ are appliance events: the oven finishes
while the robot does something else.

An action's effects and their durations are fixed when it starts, but may depend on the state $s$ it starts in
(subject to H1, §2.4). Starting the dishwasher, for example, schedules an effect that cleans exactly what is loaded at
that moment; its contents are locked while it runs, so nothing that happens later changes that effect.

**Def 2.3 (Advance).** For $s = (t, F, Q)$ and $u \ge t$, let $(t_1, e_1), \dots, (t_m, e_m)$ be the pending effects in
$Q$ with $t_k \le u$, ordered so that $t_1 \le \dots \le t_m$. Then

$$
\text{adv}(s, u) = \Big(u,\;\; \phi_{e_m} \circ \dots \circ \phi_{e_1}(F),\;\; Q \setminus \{(t_k, e_k)\}_{k=1}^{m}\Big),
\qquad \phi_e(F) = (F \setminus F_e^-) \cup F_e^+ .
$$

$\text{adv}$ also accepts a tuple with pending effects at $t_e = t$ (Def 2.4 creates them); the result is always in
$\mathcal{S}$. Pending effects that fire at the same time must not conflict: no fluent is added by one and deleted by
another, so their order does not matter. The state of a plan partway through an action $a$ that starts in $s = (t, F, Q)$ is
$s_p(u) = \text{adv}\big((t,\, F,\, Q^+),\; u\big)$ for $u \in [t, t + b_a]$, with $Q^+$ as in Def 2.4 ($a$'s own
effects queued). Its robot is still committed if $u < t + b_a$.

**Def 2.4 (Transition).** The world transition is a deterministic function on the state space,

$$
\text{step} : \mathcal{S} \times \mathcal{A} \to \mathcal{S},
$$

defined for $s = (t, F, Q)$ and $a$ applicable in $s$ ($\text{pre}_a \subseteq F$):

$$
\text{step}(s, a) = \text{adv}\big((t,\, F,\, Q^+),\; t + b_a\big), \qquad
Q^+ = Q \,\cup\, \{(t + d_a(e),\, e) : e \in \text{eff}(a)\}.
$$

Here $t = t_i$, the decision time: the action's effects become pending, and the clock advances to the next moment the
robot is free, firing everything due by then (effects with $d_a(e) = 0$ fire at once). In the MDP's notation,
$P(s' \mid s, a) = \mathbb{1}[\,s' = \text{step}(s, a)\,]$: the world itself is deterministic. The only randomness in
the decision problem is the request arrivals, which enter at the system level (Def 4.1). This is railroad's
`transition(s, a)`, which returns a distribution over successors; with deterministic effects it has one element.

**Def 2.5 (Idle wait).** $\omega$ keeps the robot free and preemptible: $\text{step}(s, \omega) = \text{adv}(s, u)$,
where $u$ is the next event (an arrival, the end $E$ of the arrival window, a chore release, or a pending effect in $Q$).

Durations may depend on $s$ (Greg, 11/5). They can come from a table, a function, or a simulator call. Since $s$
includes $t$, a duration could in principle depend on the time of day. The model rules this out (§2.4).

**Non-preemption.** Every action other than $\omega$ runs to completion. A request that arrives during
$[t, t + b_a]$ waits at least until $t + b_a$.

**Assumption A1 (fixed timing).** Entries are added to $Q$ only when an action starts, each at a fixed time; a firing
effect never adds to $Q$, and effects are unconditional. Anything that has to wait for or depend on a condition becomes
a separate action with that condition as a precondition: loading the oven requires it to be hot.

**Decision (D1).** Can actions be preempted at all, for example abandoning a preheat? Current answer: no.

### 2.3 Resources

**Def 2.6 (Resources).** Each action declares which resources it occupies, and over which interval relative to its
start. Resources are the robot (unary), appliances (unary or capacity $c$), consumables (counts: clean cups) and
regions (a wet floor). In railroad they compile to fluents and queued effects: `free r1`, `oven-on`, and an effect
that frees the oven at the end of the bake. "The robot is tied up" and "a region is unusable" are then queries on $s$,
not hooks written for each setting.

railroad gives `free`, `at`, `waiting` and `found` special meaning. The resource layer must generate fluent names that
stay clear of them.

### 2.4 Time homogeneity

The clock is in $s$, but **the physics does not read it**:

- **Requirement (H1).** Applicability and effect durations depend on $\bar s = (F, Q - t)$ only: frying
  takes the same time at 7:00 and at 19:00.

Everything that does depend on the clock comes from outside the house: the rates $\lambda(t)$, the deadlines in $O$,
and $E$. H1 is what lets quantities like $\Delta^{\text{idle}}$ (§6.3) be functions of $\bar s$. It must be tested,
since railroad cannot enforce it (§10).

## 3. Tasks and cost

**Def 3.1 (Requests).** A kind $k$ has a goal template $g_k$ (e.g. "water delivered at the seat") and a rate
$\lambda_k(t)$. The arrivals are a **marked Poisson point process** $N$ on $[0, E) \times \mathcal{K}$ with
intensity $\lambda_k(u)$, written $N \sim \text{PPP}(\lambda)$: $N$ is a random set of points $(u, k)$, each a request
of kind $k$ at time $u$; the number of points in any region $A$ is Poisson with mean $\int_A \lambda_k(u)\, du$, and
counts in disjoint regions are independent. Equivalently, the arrivals of each kind are an independent nonhomogeneous
Poisson process with rate $\lambda_k$. A request that arrives at $t$ is a task with $r = d = t$, so its lateness is its
wait.

**Def 3.2 (Chores).** A chore has a goal, a release time $r_j$ (when the robot learns of it), and a deadline $d_j$.
An episode has finitely many chores.

<!-- **Decision (D2).** Does the planner know about chores before they are released? Current answer: no. Releases are
revealed at $r_j$ and never anticipated. -->

**Def 3.3 (Cost).** Task $j$ is completed at $C_j$, and its lateness is $L_j = \max(0, C_j - d_j)$. (In scheduling
terms this is *tardiness*; there, lateness is $C_j - d_j$ and can be negative. We say lateness because a task is
never rewarded for being early.) The episode cost
is the **task lateness**

$$
\text{cost} = \frac{1}{60} \sum_j L_j \quad \text{(minutes)}.
$$

Every task counts equally: a minute of a chore's lateness costs the same as a minute of a request's wait, whatever
the kind. Robot time is not part of the cost.

It helps to write the same thing as a **cost rate**:

$$
\ell(O, u) = \big|\{j \in O : u > d_j\}\big|, \qquad \sum_j L_j = \int_0^{T_{\text{end}}} \ell(O_u, u)\, du ,
$$

the number of open tasks past their due time, where $O_u$ is the set of open tasks (released, not yet done) at time
$u$, and $T_{\text{end}}$ is the end of the episode (D3). This makes the cost additive over time intervals.
Every equation below relies on that.

**Decision (D3), resolved: the episode runs until the work is done.** No request arrives after $E$, and there are
finitely many chores, so the episode ends at $T_{\text{end}}$, the first time $t \ge E$ at which nothing is open and no
chore remains to be released. Every task is then completed, $C_j$ is defined for all of them, and nothing is
truncated. There is no fixed horizon in the model: a finite one would make leaving a task unfinished near the end
cheap, and any penalty for unfinished tasks would be one more constant to justify. The simulator still stops at a
safety cap $H$; what it charges then is defined in §9.

## 4. The decision problem (semi-MDP)

Decision epochs are the moments the robot is free: when an action ends, or when an event ends an idle wait. The state
at an epoch is $\hat s = (s \equiv (t, F, Q), O)$.

An epoch is the only time a decision is made. Between two epochs the robot is committed to the action it chose
(non-preemption, §2.2), so a request that arrives meanwhile joins $O$ but changes nothing until the next epoch; its
wait until then is part of what the action costs. When the robot is idle ($\omega$), the next event (Def 2.5: an
arrival, the end $E$ of the arrival window, a chore release or a pending effect) ends the wait, and the next epoch
is at that event. Epochs are therefore not evenly spaced: the gap after a decision is the action's busy time $b_a$, which varies from action to action, or, for $\omega$, the time to
the next event, which is random. Because decisions happen at these irregular times rather than at fixed steps, the
problem is a semi-MDP, and the cost between two epochs is an integral over the gap (Def 4.4). The $i$-th epoch is at
the decision time $t_i$, with system state $\hat s_i$ (§5).

**Information.** The planner knows the operators, durations, chores already released, and $\hat\lambda$. It does not
know the realized arrivals.

**Believed rates.** $\hat\lambda_k$ is the arrival rate of kind $k$ that the planner believes; $\lambda_k$ is the rate
that generates the arrivals (Def 3.1). The true rate belongs to the world: it drives the arrivals and defines the true
objective $J(\pi)$ (Def 4.3). The believed rate belongs to the planner: it appears wherever a planner prices future
requests, in the objective (§7), the interruption cost rate $D$ (Def 6.2), the search's step cost and heuristic (§8),
and the sampled futures of the baseline (D6). The two are equal unless misspecification is being studied.

**Def 4.1 (Transition).** Take action $a$ in $s$, with busy time $b_a$. Let $\mathcal{N}$ be the
arrivals in $(t, t + b_a]$. Then

$$
\hat s' = \big(\text{step}(s, a),\; (O \setminus \text{done}) \cup \mathcal{N} \cup \text{released}\big).
$$

The pending effects still to fire travel inside $\text{step}(s, a)$.

**Policy.** A policy $\pi$ maps the system state $\hat s$ at a decision epoch to an action in $\mathcal{A}(s)$. It sees
only $\hat s$: the arrivals so far, never the future ones. (In a committed state, Def 5.1, the only action is $\kappa$,
so a policy that is also defined there has no choice to make.)

**Def 4.2 (Episode cost).** Fix a policy $\pi$ and an arrival set $N$: a point $(u, k)$ for every request, of kind
$k$ at time $u$, in $[0, E)$ (Def 3.1). Starting from $\hat s_0$, at each epoch $\pi$ chooses an action and
the system moves by Def 4.1, with the arrivals taken from $N$, until the episode ends at $T_{\text{end}}$ (D3). Given
$\pi$ and $N$ this is deterministic, so every task $j$ has a completion time $C_j(\pi, N)$ and a lateness
$L_j(\pi, N) = \max\big(0, C_j(\pi, N) - d_j\big)$, as in Def 3.3. The **episode cost** is

$$
\text{cost}(\pi, N) = \sum_j L_j(\pi, N) = \int_0^{T_{\text{end}}} \ell(O_u, u)\, du ,
$$

summed over every task of the episode: the chores and the requests in $N$. It is in seconds; results are reported in
minutes (Def 3.3).

**Def 4.3 (True objective and optimal policy).** The arrivals are random, drawn from the true rates $\lambda_k$
(Def 3.1). A policy is scored by its expected episode cost, and the optimal policy minimizes it:

$$
J(\pi) = \mathbb{E}_{N \sim \text{PPP}(\lambda)}\big[\text{cost}(\pi, N)\big], \qquad \pi^* \in \arg\min_\pi J(\pi).
$$

Averaging over $N$ makes $J$ a score for a policy, not for one particular day. In the evaluation (§9), each world
$W_i$ is one draw of $N$, shared by all planners, so $\text{cost}(\pi, N^{(i)})$ is what a run measures and the
mean over worlds estimates $J(\pi)$.

**Def 4.4 (Value function).** $V^\pi(\hat s)$ is the expected cost still to come from $\hat s$ when the robot follows
$\pi$. The **cost function** $c(\hat s, a; \mathcal{N}) = \int_t^{t + b_a} \ell(O_u, u)\, du$ is the cost incurred
while $a$ runs when the arrivals during it are $\mathcal{N}$ (they join $O_u$ as they arrive). Then

$$
V^\pi(\hat s) = \mathbb{E}_{\mathcal{N}}\big[c(\hat s, \pi(\hat s); \mathcal{N}) + V^\pi(\hat s')\big], \qquad
\mathcal{N} \sim \text{PPP}(\lambda) \text{ on } (t, t + b_{\pi(\hat s)}] \times \mathcal{K},
$$

with $V^\pi(\hat s) = 0$ once the episode has ended (D3), and $J(\pi) = V^\pi(\hat s_0)$. The optimal value
$V^* = V^{\pi^*}$ satisfies the same equation with the policy's action replaced by the best one,

$$
V^*(\hat s) = \min_{a \in \mathcal{A}(s)} \mathbb{E}_{\mathcal{N}}\big[c(\hat s, a; \mathcal{N}) + V^*(\hat s')\big],
$$

and $\pi^*$ takes an action that attains the minimum.

Here $\mathcal{N}$ is the part of $N$ in $(t, t + b_a]$ (Def 4.1), with $a$ the action taken ($a = \pi(\hat s)$ in
the first equation): the points of $N$ with times in that interval, which by Def 3.1 are themselves a marked Poisson
process there. Counts in disjoint regions are independent, so the expectation over $N$ splits into one expectation over
$\mathcal{N}$ per decision; that is what makes the recursion valid. For the idle wait, $b_\omega$ is set by $\mathcal{N}$, so the upper limit of the integral in
$c(\hat s, \omega; \mathcal{N})$ is random and sits inside the expectation.

Preparation (setting out a glass, sanitizing ahead) is not a separate concept. Those are ordinary actions in
$\mathcal{A}(s)$, and $\pi^*$ uses them when they lower $J$.

The problem is intractable to solve directly (continuous time, a large state space $\mathcal{S}$, exogenous arrivals). Every
planner below is an approximation. The toy settings must be small enough to solve this equation exactly
(discretized), so the approximations can be measured against it.

## 5. Replanning with a deterministic model

All the planners replan at every epoch. At epoch $\hat s_i = (s_i, O)$ a planner chooses a plan
$p$ that completes every open task in $O$ under a **deterministic model**: no more arrivals. The trajectory is computed as if
nothing more arrives; the expected cost of arrivals is added to the plan's objective in §7, without branching on them.
It executes $a_1$ and replans at the next epoch. The plan's trajectory is $s_p(t)$ for $t \in [t_i, T_p]$ (Def 2.3), with $s_p(t_i) = s_i$, and
$\hat s_p(t) = (s_p(t), O_t)$, where $O_t$ is the tasks of $O$ not yet done at $t$.

**Def 5.1 (Values with no arrivals).** For a policy $\pi$, $V^\pi_\varnothing$ is its value (Def 4.4) when no
requests arrive: the equations of Def 4.4 with $\mathcal{N} = \varnothing$, so the expectation drops out,

$$
V^\pi_\varnothing(\hat s) = c(\hat s, \pi(\hat s); \varnothing) + V^\pi_\varnothing(\hat s'), \qquad
V^*_\varnothing(\hat s) = \min_{a \in \mathcal{A}(s)} \big[c(\hat s, a; \varnothing) + V^*_\varnothing(\hat s')\big],
$$

with $\hat s' = (\text{step}(s, a), O')$, $O'$ the tasks of $O$ not yet done after $a$, and both values $0$ once $O$
is empty. Each step costs the lateness the open tasks accrue while it runs, and nothing joins them. Using the true cost
function with the arrivals set to none is exactly the deterministic model's approximation. Like every value in §4,
these are costs to go: they count lateness from the clock $t$ of $s$ on, not what the tasks accrued before.

**Committed states.** If the robot is committed in $s$ (`free r1` $\notin F$, as partway through an action, Def 2.3),
the only step available is $\kappa$, **the rest of the commitment**: $\mathcal{A}(s) = \{\kappa\}$, with busy time
$b_\kappa = t_{\text{free}}(s) - t$, where $t_{\text{free}}(s)$ is the time of the pending effect in $Q$ that restores
`free r1`, and $\text{step}(s, \kappa) = \text{adv}(s, t_{\text{free}}(s))$. Its cost is $c(\hat s, \kappa;
\varnothing)$. So the values above are defined at any state on a plan's trajectory, not only at decision epochs.

**Plans.** A plan $p = (a_1, \dots, a_n)$ from $\hat s = (s, O)$ is treated as a policy that takes its actions in
order, and it must leave every task in $O$ done. With no arrivals it visits one sequence of states, so its
value $V^p_\varnothing(\hat s)$ is the cost of that one trajectory, and the best plan attains $V^*_\varnothing(\hat s)$.

**Adding a request.** $k@t$ denotes a request of kind $k$ that arrives at time $t$, the task created by the point
$(t, k)$ of the arrivals $N$: a task with goal $g_k$ whose release and due time are both $t$ (Def 3.1), so it is late from the moment it exists. $\hat s + k@t = (s, O \cup
\{k@t\})$ is the system state $\hat s$ with that request added to its open tasks and nothing else changed: same world
state, same clock. This is how Def 6.1 asks what one more request would cost at a given moment of a plan. Adding a task
never lowers the best cost: $V^*_\varnothing(\hat s + k@t) \ge V^*_\varnothing(\hat s)$, since a plan that completes the
larger set also completes the smaller one, and costs at least as much with the extra task counted.

**Tie-break.** Among plans of equal cost, the planner prefers the one with less robot time, $\sum_m \text{rt}(a_m)$,
where $\text{rt}(a) = b_a$ for $a \ne \omega$ and $0$ for $\omega$. **Requirement:** the cost of the chosen plan must
not depend on the tie-break (checked in tests).

**Decision (D4), resolved: plan for every open task.** The planner's plan completes all of $O$. Planning for a subset
is an approximation of the implementation (§11), reported with its failure counts; it also breaks the after-plan term,
which assumes nothing is open at $T_p$ (§6.3).

## 6. The interruption cost and its justification

Every planner prices the requests that may arrive while it works. This section defines the price of one request,
$\Delta$ (§6.1), shows that to first order it is exactly the expected cost of interruptions (§6.2), and prices the
requests that arrive after the plan ends (§6.3).

### 6.1 Marginal request cost

Fix a plan $p$ chosen at decision time $t_i$ from $\hat s_i$ (§5). Along it, $\hat s_p(t)$ is the system state at time
$t$, and $V^p_\varnothing(\hat s_p(t))$ is the cost of the rest of the plan from there (starting with $\kappa$ if the
robot is committed at $t$).

**Def 6.1.** The marginal cost of a request of kind $k$ arriving at time $t$ is

$$
\Delta_k(t;\, p) = V^*_\varnothing\big(\hat s_p(t) + k@t\big) - V^{p}_\varnothing\big(\hat s_p(t)\big):
$$

the best cost of finishing with the new request, minus the cost of finishing as planned, both with no further arrivals
(Def 5.1). When $p$ is optimal the second term is $V^*_\varnothing(\hat s_p(t))$, so $\Delta_k \ge 0$ and it depends
only on the state; we then write $\Delta_k(\hat s) = V^*_\varnothing(\hat s + k@t) - V^*_\varnothing(\hat s)$.

**Why a difference.** Why price a possible request by how much it *adds* to the cost, rather than by the total cost
of finishing everything with it? Take a short stretch of the plan in which at most one request might arrive. There are
two cases:

- nothing arrives, and the robot pays the plan's own cost, $V^p_\varnothing(\hat s_p(t))$; or
- a request arrives, and the robot pays the total cost with it, $V^*_\varnothing(\hat s_p(t) + k@t)$.

The expected cost weights each case by its chance. Rewriting the total cost as "the plan's own cost plus the extra the
request adds" turns this into: the plan's own cost, always, plus the chance of a request times the extra it adds. The
extra is $\Delta_k$. Both forms give the same number, but the second is the one to use, for two reasons:

1. **Each cost is counted once.** Adding the total cost of each possible request on top of the plan's own cost would
   count the plan's own cost twice, once on its own and again inside every total.
2. **It shows what separates plans.** The lateness of the tasks already open is in both cases, and is about the same
   for every candidate plan. What differs between plans is the extra a request would add: small when the robot is free
   and nearby, large when it is tied up or far away. $\Delta_k$ is exactly that part.

Requests that have already arrived are not priced this way: they are in $O$, and every plan completes them.

A mid-action state is an ordinary state whose replanning starts with $\kappa$ (Def 5.1), so with no special cases
$\Delta_k$ includes the rest of the current commitment, the service, the walk back, and the knock-on delay to the open
tasks (part of which a running timer absorbs). The current code's $r$, service, back and $K$ terms are hand-written
pieces of this one quantity; its queueing term approximates the second-order term of §6.2.

**Def 6.2 (Interruption cost rate).** Under an optimal plan,

$$
D(\hat s) = \sum_k \hat\lambda_k(t)\, \Delta_k(\hat s)
$$

is the expected extra cost per unit time of requests arriving while the system is in $\hat s$: for each kind, the rate
at which such requests arrive times the extra cost one of them would add. Over a stretch of time, $\int D\, dt$ is the
expected extra cost of the requests that arrive during it, each priced as if it came alone. The clock enters only
through $\hat\lambda$ and the deadlines in $O$.

### 6.2 Why $\Delta$ is the right price: the first-order expansion

§6.1 argued for pricing by the extra cost using a short stretch with at most one request. This section makes that
argument exact to first order in the arrival rates, over the whole window. The result is

$$
\mathbb{E}[\text{cost}_p] = V^p_\varnothing(\hat s_i) + \sum_k \int_{t_i}^{E} \lambda_k(t)\, \Delta_k(t;\, p)\, dt
+ \mathcal{O}(\Lambda^2):
$$

a plan's expected cost is its cost if nothing arrives, plus, for every moment and kind, the rate times the extra cost
one request would add then. $\mathcal{O}(\Lambda^2)$ is the error of this approximation, where $\Lambda$ is the expected number of
requests in the window (defined below): it comes from cases with two or more requests, and it shrinks like $\Lambda^2$
as requests become rarer. With $\Lambda = 0.2$, say, it is of order $0.04$ times the cost of two requests interfering.
It says how the error scales, not its size at a given $\Lambda$; whether it is small at our rates is checked in §10.

**Setup.** Let $\text{cost}_p(\mathcal{N})$ be the cost from $t_i$ on of the policy "follow $p$, replan exactly at each
arrival" when the arrivals in $[t_i, E)$ are $\mathcal{N}$ (Def 4.2). Write an arrival as a point $x = (u, k)$ in
$\mathcal{X} = [t_i, E) \times \mathcal{K}$, with rate $\lambda(x) = \lambda_k(u)$; $\int_{\mathcal{X}} f\, dx$ means
$\sum_k \int_{t_i}^{E} f(u, k)\, du$: an integral over time, because a request can arrive at any instant and
$\lambda_k(u)\, du$ is the chance of one in $[u, u + du]$, and a sum over kinds, because there are finitely many. (A sum
is an integral that gives each kind weight 1, which is why one $\int_{\mathcal{X}}$ can cover both.)
$\Lambda = \int_{\mathcal{X}} \lambda\, dx$ is the expected number of arrivals. Then
$\mathcal{N} \sim \text{PPP}(\lambda)$ on $\mathcal{X}$.

**The expectation.** The number of arrivals $M = |\mathcal{N}|$ is Poisson with mean $\Lambda$, and given $M = m$ the
arrivals are $m$ independent points with density $\lambda(x)/\Lambda$, so

$$
\begin{aligned}
\mathbb{E}[\text{cost}_p]
&= \sum_{m=0}^{\infty} P(M = m)\; \mathbb{E}\big[\text{cost}_p(\mathcal{N}) \mid M = m\big] \\
&= \sum_{m=0}^{\infty} \frac{e^{-\Lambda}\Lambda^m}{m!} \int_{\mathcal{X}^m} \text{cost}_p\big(\{x_1, \dots, x_m\}\big)
\prod_{r=1}^m \frac{\lambda(x_r)}{\Lambda}\, dx_1 \cdots dx_m \\
&= \sum_{m=0}^{\infty} \frac{e^{-\Lambda}}{m!} \int_{\mathcal{X}^m} \text{cost}_p\big(\{x_1, \dots, x_m\}\big)
\prod_{r=1}^m \lambda(x_r)\, dx_1 \cdots dx_m \\
&= \sum_{m=0}^{\infty} \frac{e^{-\Lambda}}{m!} \sum_{k_1, \dots, k_m \in \mathcal{K}} \int_{t_i}^{E} \!\cdots\!
\int_{t_i}^{E} \text{cost}_p\big(\{(u_1, k_1), \dots, (u_m, k_m)\}\big) \prod_{r=1}^m \lambda_{k_r}(u_r)\,
du_1 \cdots du_m .
\end{aligned}
$$

For a fixed number of requests $m$, the integral averages the cost over every way they could arrive. Each point of
$\mathcal{X}^m$ is one scenario, a list $(x_1, \dots, x_m)$ of when each request comes and of which kind, and
$\int_{\mathcal{X}^m}$ is one sum over kinds and one time integral per request, as the last line writes out with
$x_r = (u_r, k_r)$. Weighted by $\lambda(x_r)/\Lambda$, it is
the average cost given that exactly $m$ requests arrive, and the outer sum averages that over $m$. The cost depends only
on the set of arrivals, so each set appears in $\mathcal{X}^m$ as $m!$ ordered lists; in the last two lines, the $1/m!$ from
$P(M = m)$ is what lets $e^{-\Lambda} \prod_r \lambda(x_r)$ be read as the density of that set. (The sum
converges because the cost grows at most polynomially in the number of arrivals.)

**To first order.** Keep the terms with no arrivals ($m = 0$) and one arrival ($m = 1$), and use
$e^{-\Lambda} = 1 - \Lambda + \mathcal{O}(\Lambda^2)$:

$$
\begin{aligned}
\mathbb{E}[\text{cost}_p]
&= (1 - \Lambda)\, \text{cost}_p(\varnothing) + \int_{\mathcal{X}} \lambda(x)\, \text{cost}_p(\{x\})\, dx
+ \mathcal{O}(\Lambda^2) \\
&= \text{cost}_p(\varnothing) + \int_{\mathcal{X}} \lambda(x)\, \big[\text{cost}_p(\{x\}) - \text{cost}_p(\varnothing)\big]\,
dx + \mathcal{O}(\Lambda^2).
\end{aligned}
$$

The first line is the two-case argument of §6.1 over the whole window: no request, with chance about $1 - \Lambda$, or
one request at $x$, with chance $\lambda(x)\, dx$. The second line moves the $-\Lambda\, \text{cost}_p(\varnothing)$
into the integral, which turns each request's total cost into the extra it adds. Both terms are values from §5:

- **No arrivals:** the policy never replans, so $\text{cost}_p(\varnothing) = V^p_\varnothing(\hat s_i)$.
- **One arrival** $x = (u, k)$: the runs agree until $u$, then the robot replans from $\hat s_p(u) + k@u$, so
  $\text{cost}_p(\{x\}) - \text{cost}_p(\varnothing) = \Delta_k(u; p)$, exactly Def 6.1.

This gives the result above. When $p$ is optimal, the second term is the interruption cost rate integrated along the
plan (Def 6.2, with $\lambda$ for $\hat\lambda$):

$$
\mathbb{E}[\text{cost}_p] \approx V^p_\varnothing(\hat s_i) + \int_{t_i}^{E} D\big(\hat s_p(t)\big)\, dt .
$$

IA-AP's objective (§7) is this first-order approximation, with $\hat\lambda$ for $\lambda$.

**What first order leaves out.** The terms with two or more arrivals, $\mathcal{O}(\Lambda^2)$. The second-order term is
$\tfrac{1}{2} \iint \lambda(x)\, \lambda(y)\, \big[\text{cost}_p(\{x, y\}) - \text{cost}_p(\{x\}) -
\text{cost}_p(\{y\}) + \text{cost}_p(\varnothing)\big]\, dx\, dy$, the interaction between two requests: zero if they
cost the sum of each alone, usually positive because the second waits behind the first. This is what "each priced as
if it came alone" in Def 6.2 ignores; the code's queueing term approximates it (§6.1). Whether it is small at our
rates is checked numerically (§10).

### 6.3 After the plan ends

Requests that arrive in $[T_p, E)$ find the robot free with $O$ done, in $s_p(T_p)$. They are priced by the
**idle-system value** $U(s) = V^*\big((s, \varnothing)\big)$, the optimal value (Def 4.4) of starting free in $s$ with
nothing open. It accounts for restocking: the first request uses the set-out glass, and the robot washes a cup while
idle.

**Idle preparation.** With nothing open, the robot's choices are to wait or to prepare: set out a glass, wash a cup,
move closer to where requests come from. These are ordinary actions (§4), so $U$ already includes the best way to use
idle time: the optimal policy prepares exactly when doing so lowers the expected cost of the requests still to come.
Preparing is worth it when a request is likely before the next chore and the preparation saves more than it costs;
it is not worth it if it ties the robot up just when a request is likely, or uses up something a later request needs.
Two consequences:

- A plan's end state matters through $U$: two plans that finish the same tasks can leave the house more or less
  prepared, and $U$ prices that difference.
- The approximations below hold the state fixed, so they price the house *as it is* at $T_p$ and miss preparation the
  robot could still do while idle. This overstates the cost of later requests whenever idle preparation would help,
  and treats every planner the same way only if they share the approximation (§7).

The current code does not plan idle preparation in the search; it runs a separate greedy one-step policy when nothing
is open (§11, D5).

Approximations, from exact to cheapest:

1. **Exact**, on toy settings only.
2. **First-order frozen state:** $\sum_k \Lambda_k(t, E)\, \Delta_k^{\text{idle}}(\bar s)$, where
   $\Delta_k^{\text{idle}} = V^*_\varnothing\big((s, \{k@t\})\big)$ is the cost of serving one request from an idle
   $s$. Under H1 it depends only on $\bar s$.
3. **Consumables reset once:** the first arrival of a kind uses the item; later ones pay the excess without it.

The current code uses (2) for IA-AP and (3) for End-AP, a confound (§7).

### 6.4 Floors are a constant shift (Lemma)

Let $f_k$ be the best-case service cost of kind $k$: the cost of serving it from the best-prepared state. Pricing
each request by $\Delta_k - f_k$ instead of $\Delta_k$ subtracts $\sum_k f_k \Lambda_k(t_i, E)$ from every plan's
objective, which changes no argmin if every planner prices arrivals over the **same window** $[t_i, E)$.

Floors do not change the optimal plan; they matter for the search. Without them every second costs at least
$\sum_k \lambda_k f_k$ even in the best-prepared state, a baseline that grows with elapsed time and makes A* favor
partial plans that have used less time unless the heuristic adds it back exactly. With them, waiting in a ready house
costs nothing ($\Delta_k - f_k \ge 0$, with equality in the ideal state), and the heuristic only has to bound the part
that differs between plans. They are harmless only if every planner subtracts them over the same window
$[t_i, E)$.

## 7. The planners, as one objective

Every planner scores a plan the same way: by its cost under the deterministic model (no arrivals, §5), with its own
step cost $\hat c$ and a term $\Phi$ charged where the plan ends. For a plan $p = (a_1, \dots, a_n)$ from $\hat s$,

$$
\boxed{\; J(p \mid \hat s) = \hat c(\hat s, a_1) + J\big((a_2, \dots, a_n) \mid \hat s_1\big), \qquad
J(() \mid \hat s) = \Phi(s) \;}
$$

$$
\hat c(\hat s, a) = c(\hat s, a; \varnothing) + \int_t^{t'} \sum_k \hat\lambda_k(u)\, \hat\Delta_k(u)\, du ,
$$

where $\hat s_1 = (\text{step}(s, a_1), O_1)$ is the next state along the plan and $t'$ is its clock. The first part of
$\hat c$ is the lateness of the open tasks (Def 5.1); the second prices the requests that may arrive while $a$ runs.
Unrolled, $J(p \mid \hat s)$ is the sum of the plan's step costs plus $\Phi$ at its **goal state** $s_g = s_p(T_p)$,
the world state in which it ends with every open task done. At decision time the planner chooses the plan that
minimizes $J(p \mid \hat s_i)$. The planners differ **only** in what they charge along the way and at the end:

| planner | priced during the plan ($\hat\Delta_k$ in $\hat c$) | end term $\Phi(s_g)$ |
|---|---|---|
| myopic | 0 | 0 |
| End-AP | 0 | $V_{\text{AP}}(s_g)$, over the whole window $[t_i, E)$ |
| Keep-Free@$c$ | $c$ while on attended work | $V_{\text{AP}}(s_g)$ |
| IA-AP | $\Delta_k(\hat s_u)$, so the integrand is $D(\hat s_u)$ (Def 6.2) | $\sum_k \hat\Lambda_k(T_p, E)\, \Delta_k^{\text{idle}}(\bar s_g)$, or $U(s_g)$ |

The **hindsight oracle** is not of this form: it knows the arrivals $N$ and solves the deterministic problem with every
task known.

End-AP charges every request expected in the window the cost of serving one from the state the plan ends in, the
**anticipatory-planning term**

$$
V_{\text{AP}}(s_g) = \sum_k \hat\Lambda_k(t_i, E)\; \Delta_k^{\text{idle}}(\bar s_g),
$$

where $\hat\Lambda_k(t_i, E) = \int_{t_i}^{E} \hat\lambda_k$ is the expected number of requests of kind $k$ in the
window (§6.3, approximation 2). Its pricing depends only on where the plan leaves the house, not on when the robot is
busy along the way; it is the same as pricing each arrival in $[t_i, E)$ at $\Delta_k^{\text{idle}}(\bar s_g)$, charged
in full at the end because that price is not known until the plan ends. IA-AP prices each arrival at the state the
system is actually in when it comes. Its step cost uses the state-only form $\Delta_k(\hat s)$ of Def 6.1, which equals
the exact $\Delta_k(t; p)$ only along an optimal plan. The exact form depends on the rest of the plan, so the cost of a
step would change with what comes after it; the state-only form makes each step's cost depend only on the state it
starts from. That is what the search needs (§8): two plans that reach the same state can then be compared by their
cost so far, and the worse one dropped.

Two consequences:

- **Design rule.** End-AP and IA-AP must use the **same after-plan term**. Then the comparison isolates the one thing
  the paper claims: pricing arrivals *during* the plan.
- **Consistency requirement (rules out the idle-wait exploits).** Appending an idle wait to a plan, with nothing else
  changing, must leave $J$ unchanged. Waiting in state $s$ must cost the same rate inside the plan as after it. The
  "start the oven to wait cheaply" and "preheat and never load" exploits are both violations of this requirement, and
  this should be tested, not patched with gating rules.

Preparation needs no separate policy. With $O = \varnothing$, minimizing $J$ over plans made only of preparation
actions and waits *is* idle preparation. With $O \ne \varnothing$, a preparation step before a hold lowers the
in-plan integral, and IA-AP finds it if the action is offered. End-AP would only find it if it lowers the end term.

**Decision (D5).** Keep preparation inside the search (principled; costs search effort, needs relevance pruning or
macro-actions), or keep a separate policy that must then be defined here and shared by all planners.

**Decision (D6).** A sampling-based baseline: sample arrival futures from $\hat\lambda$, plan against each, and
aggregate (hindsight optimization or MCTS). It targets $V^*$ directly, and reviewers will ask for it.

## 8. The search

Minimizing $J(p \mid \hat s_i)$ (§7) over plans is a shortest-path problem over railroad states $s$ with time-dependent
step costs. Successors are $\text{step}(s, a)$ (Def 2.4).

- **Step cost and terminal cost:** the $\hat c(\hat s, a)$ and $\Phi(s_g)$ of §7; the tie-break of §5 can be added
  to $\hat c$ as $\epsilon\, \text{rt}(a)$ with a small $\epsilon$.
- **Duplicate key:** $(F, Q)$, with $Q$ at absolute times; the clock $t$ is kept out of the key. Two states with the
  same key differ only in when the robot got there. The earlier one can become the later one by waiting, because its
  pending effects fire at the same absolute times.
- **Dominance:** $s$ (cost $g$) dominates $s'$ (cost $g'$) if they have the same key, $t \le t'$, and
  $g + \int_{t}^{t'} D\big((\text{adv}(s, u), O)\big)\, du \le g'$: the earlier copy must pay for waiting until $t'$
  (idle-slack dominance).
- **Heuristic:** derived from the model (Def 2.2, 2.6): a temporal relaxation or critical-path bound on completion
  times, which gives a lateness bound and a one-robot serial bound, plus $\int \hat\lambda \cdot \min \hat\Delta$ over
  the remaining minimum busy time. It must be admissible and 0 at goals. Setting authors never write bounds.
- **Budget:** a search that exhausts its budget is an approximation failure. It is always recorded and reported
  next to results.

## 9. Evaluation

- **World** $W_i$ is drawn from seed $i$ alone. Its arrivals $N^{(i)}$ are drawn before any planner runs and are
  shared by all planners (common random numbers).
- **Report** the paired difference $\delta_i = \text{cost}_i(\text{End-AP}) - \text{cost}_i(\text{planner})$:
  mean ± SE over worlds, its distribution, and savings by load band (load $\rho$ = robot utilization under the
  baseline).
- **Regret** against the hindsight oracle, which is a lower bound on $J(\pi^*)$. On toy settings, also report the gap
  to the exact $\pi^*$.
- **Tuning and test.** Keep-Free's $c$ is tuned on separate worlds.
- **Robustness.** Durations ±15%; $\hat\lambda \ne \lambda$.
- **Safety cap.** The simulator stops at $H = E + \text{overtime}$ even if the episode has not ended (a bug, a
  planner that never finishes, a task that cannot be done). Tasks open then are charged the **cost to finish**,

  $$
  R(\hat s) = V^*_\varnothing(\hat s),
  $$

  the lateness they would still accrue after $t$ under the best plan that completes them (Def 5.1;
  $V^*_\varnothing$ is a cost to go, so what they accrued before $t$ is already counted): each takes as $C_j$
  its completion time in that plan. With
  no arrivals after $E$, an exact planner would incur exactly this, so $R$ stands in for the rest of the episode. A
  search for $R$ that exhausts its budget is an approximation failure (§8). The overtime is set long enough that the
  cap is rarely reached; runs that reach it are counted and reported next to results, with the share of $R$ in their
  cost.

## 10. What the tests check (traceability)

| equation | test |
|---|---|
| §4 Bellman equation | exact value iteration on the toy agrees with Monte Carlo rollouts of $\pi^*$ |
| Def 2.4 | the simulator's step equals railroad's `transition` on every setting's actions |
| §2.4 H1 | shifting a state's clock and all its pending effects by the same amount shifts every successor by that amount, with the same fluents |
| §6.2 expansion | on the toy, $\mathbb{E}[\text{cost}_p]$ from simulation ≈ $V^p_\varnothing(\hat s_i) + \int\lambda\Delta$ as $\lambda \to 0$, with error $\mathcal{O}(\lambda^2)$ |
| Def 5.1 | $\Delta_k \ge 0$ when $p$ is optimal |
| §6.4 lemma | adding floors changes no plan |
| §7 consistency | appending an idle wait leaves $J$ unchanged |
| §7 ordering | toy: oracle ≤ $\pi^*$ ≤ IA-AP(exact $\Delta$) ≤ … (the last is an expected-value claim, tested in aggregate) |
| §8 heuristic | admissible (against exhaustive search) and 0 at goals |
| §8 dominance | the search with dominance finds the same optimum as without it on small instances |
| §5 tie-break | the cost of the chosen plan does not depend on the tie-break |
| §5 replanning | on small instances, run each planner both ways (replanning at every epoch, and only on events) on the same worlds; report how often they choose different actions and the paired cost difference |
| §9 | determinism across hash seeds; every drawn config field changes the world |

## 11. Where the current code departs from this model

| model | current `iaap-dev` | file |
|---|---|---|
| same after-plan term for End-AP and IA-AP (§7) | End-AP: mode `"ap"` over $[t_i, E)$; IA-AP: mode `"ct"` over $[T, E)$ | `src/iaap/planning/plan.py` (`plan`), `src/iaap/core/setting.py` (`end_cost`) |
| equal task weights (Def 3.3) | per-task weights relative to a request (`cost_unit`), scaled by `w_late` | `src/iaap/core/metrics.py`, `src/iaap/core/config.py` |
| the episode runs until the work is done (D3); at the cap $H$, open tasks pay $R$ (§9) | stops at a fixed end (`episode_min + overtime_min`); open tasks are charged lateness up to it only (truncation) and counted as `unfinished` | `src/iaap/core/runner.py`, `src/iaap/core/setting.py` |
| one $\Delta$ (Def 6.1) | hand-written $r$ + service − floor + back, then $Q$ + $K$; rates frozen at $t_i$ for $Q$ | `src/iaap/planning/estimator.py` |
| preparation is ordinary actions (§4) | greedy one-step policy outside the search; idle and in-task variants | `src/iaap/core/prep.py`, `src/iaap/settings/*/prep.py` |
| a heuristic derived from the model (§8) | per-setting `min_work`, `fastest`, `serial_work`, `term_bound` | `src/iaap/core/setting.py`, `src/iaap/planning/plan.py` (`make_heuristic`) |
| replan at every epoch (§5) | replans only on events (an arrival, a chore release, the end of an idle wait, the plan running out, a preparation step) and otherwise follows the last plan; the two agree only for a time-consistent objective, which End-AP's and IA-AP's are not in general | `src/iaap/core/runner.py` |
| plan costs count lateness from the current time on (Def 5.1) | a goal's full lateness is charged when it is first reached, including what it accrued before the decision; the two differ by a constant for each decision, so they choose the same plans, but their values differ | `src/iaap/planning/plan.py` |
| plan for every open task (D4) | at most 3 chores due within 45 min; retry with the nearest; best partial plan; chores left out are still open at the plan's end, which the after-plan term ignores | `src/iaap/core/config.py`, `src/iaap/core/runner.py` |
| exploits ruled out by consistency (§7) | gating rules + `exploit_pairs` check | `src/iaap/settings/`, `src/iaap/experiments/report.py` |
| unbounded $O$ | `n_slots = 8`, plus a backlog | `src/iaap/core/setting.py`, `src/iaap/core/runner.py` |
| resources declared (Def 2.6) | encoded as fluents; `attended`, `holds`, `lock_left` hooks per setting | `src/iaap/core/setting.py` |

## 12. Open decisions (summary)

- **D1:** Preemption: none, or some actions can be abandoned?
- **D3 (resolved):** no fixed horizon; the episode ends when the work is done (§3). The simulator's cap $H$ charges $R$
  (§9).
- **D4 (resolved):** the planner plans for every open task; a cap is an approximation of the implementation (§11).
- **D5:** Preparation inside the search, or a shared policy?
- **D6:** Should the sampling-based baseline be included?
- **Also:** is a learned $\hat\Delta$ in scope (trained on Def 6.1 labels, squared-error loss)? This model assumes
  railroad is kept.

## 13. Why the state follows railroad's: gains and costs

**Gains.**

- **One state object** from the model to the code: $s$ *is* a railroad `State`, and $\text{step}$ *is* `transition`.
  The simulator, the search and the estimators all pass the same object, and the formal model has nothing for the
  code to translate.
- **Mid-action states are ordinary states** (Def 2.3). The robot's remaining commitment is a pending effect, so
  Def 6.1 needs no extra component and no special case.
- **Dominance is a direct comparison** (§8): same key, earlier clock, plus the waiting cost.
- **One-argument values:** $U(s)$, $D(\hat s)$, $V^*_\varnothing(\hat s)$, because the clock travels with the state.

**Costs.**

- **Time homogeneity becomes a requirement, not a property of the definition.** With the clock kept outside the
  state (as in an earlier draft), a duration that depends on the time of day cannot even be written. Here it can, so
  H1 has to be stated and tested.
- **Quantities that should not depend on the clock need the untimed part $\bar s$:** $\Delta^{\text{idle}}$, features
  for a learned estimator, and caches. Using $s$ as a cache key caches by time and almost never hits.
- **railroad's conventions leak into the model:** reserved fluent names (`free`, `at`, `waiting`, `found`), robot
  freedom as a fluent, and a transition that returns a distribution. The resource layer (Def 2.6) has to hide these
  from setting authors.
- **Performance pitfalls** carry over from the current code: reading fluents from railroad's C++ state is expensive,
  so the rewrite needs the same convert-once discipline.
