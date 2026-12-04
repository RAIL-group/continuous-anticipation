"""Model-derived admissible heuristics (§8), from operators and goals only.

**Relaxed earliest times.** A temporal relaxation (h_max with durations): every fluent of F holds
at t; a pending effect's fluents at its time; an action can start once all its positive
preconditions hold, and adds each effect's fluents d_a(e) later. Deletes, negative preconditions
and the robot's serialization are ignored. By induction over any real schedule, no fluent becomes
true earlier than its relaxed time, so a task's completion C_j is at least the latest relaxed time
of its goal fluents (Def 2.2, 2.6).

**Lateness bound.** Σ_j max(0, EC_j − max(t, d_j)) <= the lateness still to accrue (Def 4.4).

**Arrival bound.** Every Δ_k (in-plan or after the plan) is at least β_k, the least time any
achiever needs to add the request's goal (its own wait; the other tasks cost no less with it, §5).
So the arrival pricing still to come is at least Σ_k Λ̂_k(t, E) max(0, β_k − f_k) for IA-AP, and
End-AP's and Keep-Free's Φ at least Σ_k Λ̂_k(t_i, E) max(0, β_k − f_k).

At a goal the heuristic is the arrival bound on what is still to pay (0 without pricing).
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from railroad.core import Action, Fluent

from ..model import world as W
from ..model.problem import Problem
from ..model.rates import PiecewiseRate
from ..model.state import SysState
from ..model.task import hypothetical_name


@dataclass
class _Compiled:
    actions: tuple[Action, ...]
    pre: list[tuple[Fluent, ...]]
    effects: list[list[tuple[float, tuple[Fluent, ...]]]]
    by_pre: dict[Fluent, list[int]]
    work: list[list[tuple[float, tuple[Fluent, ...]]]]
    """The same adds, all at the action's robot time b_a: the relaxation for robot work."""
    # The same, over integer fluent ids (railroad Fluents are slow to hash): the fast path.
    fid: dict[Fluent, int]
    n_pre: list[int]
    i_effects: list[list[tuple[float, tuple[int, ...]]]]
    i_work: list[list[tuple[float, tuple[int, ...]]]]
    i_by_pre: list[list[int]]
    no_pre: list[int]


def _compile(actions: Sequence[Action]) -> _Compiled:
    pre: list[tuple[Fluent, ...]] = []
    effs: list[list[tuple[float, tuple[Fluent, ...]]]] = []
    by_pre: dict[Fluent, list[int]] = {}
    for i, a in enumerate(actions):
        pos, _neg = W.preconditions(a)
        pre.append(tuple(pos))
        effs.append([(float(e.time), tuple(f for f in e.resulting_fluents if not f.negated))
                     for e in a.effects])
        for f in pos:
            by_pre.setdefault(f, []).append(i)
    work = [[(W.busy_time(a), tuple(f for adds in (fs for _d, fs in e) for f in adds))]
            for a, e in zip(actions, effs)]
    fid: dict[Fluent, int] = {}
    for p in pre:
        for f in p:
            fid.setdefault(f, len(fid))
    for e in effs:
        for _d, adds in e:
            for f in adds:
                fid.setdefault(f, len(fid))
    i_by_pre: list[list[int]] = [[] for _ in fid]
    for i, p in enumerate(pre):
        for f in p:
            i_by_pre[fid[f]].append(i)

    def ids(e: list[tuple[float, tuple[Fluent, ...]]]) -> list[tuple[float, tuple[int, ...]]]:
        return [(d, tuple(fid[f] for f in adds)) for d, adds in e]

    return _Compiled(tuple(actions), pre, effs, by_pre, work, fid, [len(p) for p in pre],
                     [ids(e) for e in effs], [ids(e) for e in work], i_by_pre,
                     [i for i, p in enumerate(pre) if not p])


@dataclass
class RelaxedTimes:
    """Earliest relaxed times of fluents, compiled once per action set."""

    _compiled: dict[int, _Compiled] = field(default_factory=dict, repr=False)
    _by_content: dict[tuple[int, ...], _Compiled] = field(default_factory=dict, repr=False)
    _keep: list[tuple[Action, ...]] = field(default_factory=list, repr=False)
    _cache: dict = field(default_factory=dict, repr=False)
    cache_limit: int = 500_000

    def compiled(self, actions: tuple[Action, ...]) -> _Compiled:
        """Compiled once per action set. Looked up by the tuple's identity first, then by its
        contents (each ŝ + k@t builds a new tuple from the same, cached, Action objects)."""
        c = self._compiled.get(id(actions))
        if c is None:
            content = tuple(id(a) for a in actions)
            c = self._by_content.get(content)
            if c is None:
                c = self._by_content[content] = _compile(actions)
            if len(self._keep) >= 20_000:  # bound memory; the content map keeps the work
                self._compiled.clear()
                self._keep.clear()
            self._compiled[id(actions)] = c
            self._keep.append(actions)  # keep the tuple alive so its id is not reused
        return c

    def earliest(self, sys: SysState, targets: frozenset[Fluent] | None = None) -> dict[Fluent, float]:
        """Relaxed earliest time of every reachable fluent (or until all ``targets`` are settled)."""
        return self._dijkstra(sys, targets, work=False)

    def work(self, sys: SysState, targets: frozenset[Fluent] | None = None) -> dict[Fluent, float]:
        """Relaxed robot work to reach each fluent: h_max with action cost b_a (§5's rt), every
        add of an action counted at its b_a, fluents of F and of pending effects at 0. Any real
        plan reaching f contains a chain of actions whose robot times sum to at least this."""
        return self._dijkstra(sys, targets, work=True)

    def targets(self, sys: SysState, targets: frozenset[Fluent], work: bool = False
                ) -> dict[Fluent, float]:
        """The relaxed times (``work=False``: absolute earliest times; ``True``: robot work) of
        ``targets`` only, inf if unreachable. Same values as ``earliest``/``work``, computed over
        integer ids and cached by the untimed state: under H1 (§2.4) the relaxation from
        (t, F, Q) is the one from (0, F, Q − t) shifted by t."""
        c = self.compiled(sys.actions)
        key = (id(c), work, W.untimed_key(sys.world, sys.fl), targets)
        rel = self._cache.get(key)
        if rel is None:
            rel = self._fast(c, sys, targets, work)
            if len(self._cache) >= self.cache_limit:
                self._cache.clear()
            self._cache[key] = rel
        if work:
            return dict(rel)
        return {f: sys.t + v for f, v in rel.items()}

    @staticmethod
    def _fast(c: _Compiled, sys: SysState, targets: frozenset[Fluent], work: bool
              ) -> dict[Fluent, float]:
        """Relaxed times of ``targets`` relative to t (the clock is 0 here)."""
        effects = c.i_work if work else c.i_effects
        fid = c.fid
        inf = math.inf
        out: dict[Fluent, float] = {}
        tid: dict[int, Fluent] = {}
        for f in targets:
            i = fid.get(f)
            if i is None:  # no action mentions it: it holds now, or never
                out[f] = 0.0 if f in sys.fl else inf
            else:
                tid[i] = f
        if not tid:
            return out
        est = [inf] * len(fid)
        heap: list[tuple[float, int]] = []
        for f in sys.fl:
            i = fid.get(f)
            if i is not None and est[i] > 0.0:
                est[i] = 0.0
                heap.append((0.0, i))
        t = sys.t
        for te, e in sys.world.upcoming_effects:
            at = 0.0 if work else te - t
            for f in e.resulting_fluents:
                if f.negated:
                    continue
                i = fid.get(f)
                if i is not None and at < est[i]:
                    est[i] = at
                    heap.append((at, i))
        for a in c.no_pre:
            for d, adds in effects[a]:
                for g in adds:
                    if d < est[g]:
                        est[g] = d
                        heap.append((d, g))
        heapq.heapify(heap)
        missing = list(c.n_pre)
        done = [False] * len(fid)
        remaining = len(tid)
        by_pre = c.i_by_pre
        pop, push = heapq.heappop, heapq.heappush
        while heap:
            tf, i = pop(heap)
            if done[i] or tf > est[i]:
                continue
            done[i] = True
            if i in tid:
                out[tid[i]] = tf
                remaining -= 1
                if not remaining:
                    break
            for a in by_pre[i]:
                missing[a] -= 1
                if missing[a] == 0:
                    for d, adds in effects[a]:
                        nt = tf + d
                        for g in adds:
                            if nt < est[g]:
                                est[g] = nt
                                push(heap, (nt, g))
        for i, f in tid.items():
            out.setdefault(f, inf)
        return out

    def _dijkstra(self, sys: SysState, targets: frozenset[Fluent] | None, work: bool
                  ) -> dict[Fluent, float]:
        c = self.compiled(sys.actions)
        effects = c.work if work else c.effects
        t0 = 0.0 if work else sys.t
        est: dict[Fluent, float] = {}
        heap: list[tuple[float, int, Fluent]] = []
        n = 0
        for f in sys.fl:
            est[f] = t0
            heap.append((t0, n, f))
            n += 1
        for te, e in sys.world.upcoming_effects:
            at = t0 if work else te
            for f in e.resulting_fluents:
                if not f.negated and at < est.get(f, math.inf):
                    est[f] = at
                    heap.append((at, n, f))
                    n += 1
        heapq.heapify(heap)
        missing = [len(p) for p in c.pre]
        done: set[Fluent] = set()
        remaining = set(targets) if targets is not None else None
        for i, p in enumerate(c.pre):
            if not p:
                for d, adds in effects[i]:
                    for f in adds:
                        if t0 + d < est.get(f, math.inf):
                            est[f] = t0 + d
                            heapq.heappush(heap, (t0 + d, n, f))
                            n += 1
        while heap:
            tf, _n, f = heapq.heappop(heap)
            if f in done or tf > est[f]:
                continue
            done.add(f)
            if remaining is not None:
                remaining.discard(f)
                if not remaining:
                    break
            for i in c.by_pre.get(f, ()):
                missing[i] -= 1
                if missing[i] == 0:  # every precondition settled; f was the last, at tf
                    for d, adds in effects[i]:
                        for g in adds:
                            if tf + d < est.get(g, math.inf):
                                est[g] = tf + d
                                heapq.heappush(heap, (tf + d, n, g))
                                n += 1
        return est


@dataclass
class JointBound:
    """A lower bound on arrival pricing that couples the request kinds through the robot (§8).

    Every price of a request of kind k, in the plan (Δ_k(ŝ_u), Def 6.1) or after it
    (Δ^idle_k(s̄_g), §6.3), is at least the request's own wait, hence at least its relaxed
    serving time from that state. All kinds are priced at the same state, and that state has one
    robot configuration: the fluents that mention the robot object. So with ``vectors`` holding,
    for each robot configuration ρ the robot can reach, v_k(ρ) = max(0, r_k(ρ ∪ U) − f_k), where
    U is every other fluent reachable from the root, every weighted sum of prices is at least
    min_ρ Σ_k w_k v_k(ρ). Exact reasons it is a lower bound: relaxed times never increase when
    fluents are added (deletes and negative preconditions are ignored), the robot configurations
    are over-approximated (non-robot preconditions are assumed to hold), and U contains every
    non-robot fluent of every reachable state."""

    vectors: list[dict[str, float]]
    rates: Mapping[str, PiecewiseRate]

    def at(self, weights: Mapping[str, float]) -> float:
        """min over robot configurations of Σ_k w_k v_k."""
        best = math.inf
        for v in self.vectors:
            total = 0.0
            for k, w in weights.items():
                if w > 0:
                    total += w * v[k]
            best = min(best, total)
        return 0.0 if math.isinf(best) and not any(w > 0 for w in weights.values()) else best

    def window(self, a: float, b: float) -> float:
        """For prices taken at one state over [a, b] (Φ: End-AP's V_AP, IA-AP's after-plan term)."""
        return self.at({k: r.integral(a, b) for k, r in self.rates.items()})

    def stream(self, a: float, b: float) -> float:
        """For prices that may be taken at a different state at each u in [a, b] (IA-AP's
        in-plan integral and its after-plan term together): ∫ min_ρ Σ_k λ_k(u) v_k(ρ) du."""
        if b <= a:
            return 0.0
        cuts = {a, b}
        for r in self.rates.values():
            cuts |= {x for x in (*r.breaks, r.end) if a < x < b}
        xs = sorted(cuts)
        return sum((hi - lo) * self.at({k: r.rate(lo) for k, r in self.rates.items()})
                   for lo, hi in zip(xs, xs[1:]))


@dataclass
class ModelHeuristic:
    """The admissible bounds of §8 for one problem, with the believed rates and floors."""

    problem: Problem
    rates: Mapping[str, PiecewiseRate] = field(default_factory=dict)
    floors: Mapping[str, float] = field(default_factory=dict)
    relaxed: RelaxedTimes = field(default_factory=RelaxedTimes)
    _beta: dict[str, float] = field(default_factory=dict, repr=False)
    joint: JointBound | None = None
    """Set by ``prepare`` for the current decision's root; None means the per-kind β bound."""
    _joint_cache: dict = field(default_factory=dict, repr=False)

    def prepare(self, root: SysState) -> None:
        """Build the ``JointBound`` for plan searches from ``root`` (cached by its untimed
        state and action set)."""
        if not self.rates:
            self.joint = None
            return
        key = (W.untimed_key(root.world, root.fl), tuple(id(a) for a in root.actions),
               root.extra_objects)
        jb = self._joint_cache.get(key)
        if jb is None:
            jb = self._joint_cache[key] = self._build_joint(root)
        self.joint = jb

    def _build_joint(self, root: SysState) -> JointBound:
        robot = self.problem.robot

        def mine(f: Fluent) -> bool:
            return robot in tuple(f.args)

        # U: every fluent reachable from the root (relaxed), minus the robot's own.
        universe = frozenset(f for f, t in self.relaxed.earliest(root).items()
                             if not mine(f) and not math.isinf(t))
        # Robot configurations, over-approximated: non-robot preconditions are taken to hold
        # when they are in U, negative preconditions are ignored, and each action yields its
        # configuration when the robot is free again and after all its effects.
        def apply(conf: frozenset[Fluent], effects) -> frozenset[Fluent]:
            out = set(conf)
            for e in effects:
                fs = [f for f in e.resulting_fluents if mine(~f if f.negated else f)]
                out -= {~f for f in fs if f.negated}
                out |= {f for f in fs if not f.negated}
            return frozenset(out)

        start = frozenset(f for f in root.fl if mine(f))
        pending = [e for _t, e in W.pending(root.world)]
        configs = {start, apply(start, pending)}
        moves = []
        for a in root.actions:
            pos, _neg = W.preconditions(a)
            if not {f for f in pos if not mine(f)} <= universe:
                continue
            effs = sorted(a.effects, key=lambda e: e.time)
            b = W.busy_time(a)
            moves.append((frozenset(f for f in pos if mine(f)),
                          [e for e in effs if e.time <= b], effs))
        frontier = list(configs)
        while frontier:
            conf = frontier.pop()
            for need, upto_free, every in moves:
                if need <= conf:
                    for nxt in (apply(conf, upto_free), apply(conf, every)):
                        if nxt not in configs:
                            configs.add(nxt)
                            frontier.append(nxt)
        vectors = []
        for conf in sorted(configs, key=lambda c: sorted(map(str, c))):
            base = SysState(W.make_state(0.0, conf | universe, []), frozenset(), root.actions,
                            self.problem, root.extra_objects)
            v: dict[str, float] = {}
            for kind in sorted(self.rates):
                sk = base.with_request(kind)
                goal = frozenset().union(*(j.goal for j in sk.open_tasks))
                est = self.relaxed.targets(sk, goal)
                r = max(est[f] for f in goal) - sk.t
                v[kind] = max(0.0, r - self.floors.get(kind, 0.0))
            vectors.append(v)
        return JointBound(vectors, self.rates)

    def work_bound(self, sys: SysState) -> float:
        """A lower bound on the robot time rt still to spend (§5): the most relaxed work of any
        open task's goal fluent. 0 at goals."""
        if not sys.open_tasks:
            return 0.0
        targets = frozenset().union(*(j.goal for j in sys.open_tasks))
        est = self.relaxed.targets(sys, targets, work=True)
        return max((est[f] for f in targets), default=0.0)

    def end_bound(self, end: str):
        """A lower bound on Φ(s_g) (§7) for lazy pricing, as a function of (goal, t_i); None when
        Φ = 0. Δ^idle_k(s̄) >= β_k from any state, so Φ >= the arrival bound on its window; with
        a prepared ``joint`` bound, also >= its window value."""
        if end == "vap":
            return lambda g, t_i: self.window_bound(t_i, g.problem.E)
        if end == "after_plan_idle":
            return lambda g, t_i: self.window_bound(g.t, g.problem.E)
        return None

    def window_bound(self, a: float, b: float) -> float:
        """Prices of arrivals in [a, b] all taken at one state."""
        lo = self.arrival_bound(a, b)
        return lo if self.joint is None else max(lo, self.joint.window(a, b))

    def stream_bound(self, a: float, b: float) -> float:
        """Prices of arrivals in [a, b], each at the state current when it arrives."""
        lo = self.arrival_bound(a, b)
        return lo if self.joint is None else max(lo, self.joint.stream(a, b))

    def lateness_bound(self, sys: SysState) -> float:
        """Σ_j max(0, EC_j − max(t, d_j)), EC_j from relaxed earliest times."""
        if not sys.open_tasks:
            return 0.0
        targets = frozenset().union(*(j.goal for j in sys.open_tasks))
        est = self.relaxed.targets(sys, targets)
        total = 0.0
        for j in sys.open_tasks:
            ec = max((est.get(f, math.inf) for f in j.goal), default=sys.t)
            if math.isinf(ec):
                return math.inf  # some goal fluent is unreachable: no plan completes j
            total += max(0.0, ec - max(sys.t, j.due))
        return total

    def beta(self, kind: str) -> float:
        """β_k: the least wait of a request of ``kind``, from any state (see the module doc)."""
        if kind not in self._beta:
            spec = self.problem.request_kind(kind)
            name = hypothetical_name(kind)
            arrival = spec.arrival_fluents(name)
            actions = (*self.problem.ground(), *self.problem.ground_for(name, spec.object_type))
            best = 0.0
            for f in spec.goal_fluents(name):
                if f in arrival:
                    continue
                times = [e.time for a in actions for e in a.effects if f in e.resulting_fluents]
                best = max(best, min(times, default=math.inf))
            self._beta[kind] = best
        return self._beta[kind]

    def arrival_bound(self, a: float, b: float) -> float:
        """Σ_k Λ̂_k(a, b) max(0, β_k − f_k)."""
        total = 0.0
        for kind in sorted(self.rates):
            gap = self.beta(kind) - self.floors.get(kind, 0.0)
            if gap > 0:
                total += self.rates[kind].integral(a, b) * gap
        return total

    # ------------------------------------------------------------------ per objective

    def for_values(self, sys: SysState) -> float:
        """For V*_∅ (Def 5.1): the lateness bound."""
        return self.lateness_bound(sys)

    def for_objective(self, pricing: str, end: str, c: float = 0.0, epsilon: float = 0.0):
        """h(n, t_i) for the planner with this step-cost pricing and end term (§7). With
        ``epsilon`` > 0 it bounds J + ε·rt, the cost A* minimizes with the §5 tie-break, by adding
        ε times the robot-work bound."""

        def h(n: SysState, t_i: float) -> float:
            if not n.open_tasks:
                # A goal still has to pay Φ, or (continuing) step costs and a later Φ: both at
                # least the same arrival bound. 0 here would make every continuation after a goal
                # look cheaper than any unfinished node, so A* would explore them all first.
                if pricing == "delta":
                    return self.stream_bound(n.t, n.problem.E)
                if end == "vap":
                    return self.window_bound(t_i, n.problem.E)
                return 0.0
            total = self.lateness_bound(n)
            if epsilon > 0 and not math.isinf(total):
                total += epsilon * self.work_bound(n)
            if pricing == "delta":
                total += self.stream_bound(n.t, n.problem.E)
            elif end == "vap":
                total += self.window_bound(t_i, n.problem.E)
            if pricing == "keep_free" and not n.free:
                total += c * sum(r.integral(n.t, W.free_time(n.world)) for r in self.rates.values())
            return total

        return h
