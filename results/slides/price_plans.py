"""Price three household plans at 7:00 under each planner's objective, and trace Δ_k along them."""
import json, time
from iaap.model.problem import Problem
from iaap.model.state import SysState, sys_step
import iaap.model.world as W
from iaap.planning.planners import PlannerConfig, myopic, end_ap, ia_ap

p = Problem.load('domains/household/problems/morning.yaml')
root = SysState.initial(p)
cfg = PlannerConfig(p, use_heuristic=True, dominance=True, epsilon=0.0)
PL = {"myopic": myopic(cfg), "end-ap": end_ap(cfg), "ia-ap": ia_ap(cfg)}
est = cfg.estimator
kinds = [k.kind for k in p.request_kinds]

PLANS = {
 "griddle": ["mix r1", "griddle r1", "plate r1", "move r1 counter table", "serve-pancakes r1",
             "move r1 table counter", "wash-dishes r1"],
 "glasses+griddle": ["fill-glass-2 r1", "move r1 counter seat", "set-glass r1 seat", "move r1 seat counter",
             "mix r1", "griddle r1", "plate r1", "move r1 counter table", "serve-pancakes r1",
             "move r1 table counter", "wash-dishes r1", "fill-glass-1 r1", "move r1 counter table",
             "set-glass r1 table"],
 "oven": ["preheat r1", "mix r1", "wash-dishes r1", "load-oven r1", "wait", "plate r1",
          "move r1 counter table", "serve-pancakes r1"],
}

def build(names):
    sys, steps = root, []
    for n in names:
        if n == "wait":
            st = W.IdleWait(W.next_event_time(sys.world, [p.E]))
        else:
            m = [a for a in W.applicable(sys.world, sys.actions, sys.fl) if a.name == n]
            assert m, (n, sys.t)
            st = m[0]
        steps.append(st); r = sys_step(sys, st); sys = r.sys
        while not sys.free:
            st = W.Finish(); steps.append(st); sys = sys_step(sys, st).sys
    return steps

out = {"kinds": kinds, "plans": {}}
for name, names in PLANS.items():
    steps = build(names)
    # segments
    sys, segs = root, []
    for st in steps:
        r = sys_step(sys, st); end = r.sys
        d_end = {k: est.marginal_cost(end, k) for k in kinds}
        d_start = {k: est.marginal_cost(sys, k) for k in kinds}
        segs.append({"step": st.name, "t0": sys.t, "t1": end.t, "idle": isinstance(st, W.IdleWait),
                     "d_start": d_start, "d_end": d_end, "lateness": r.cost})
        sys = end
    J = {}
    for pn, pl in PL.items():
        t0 = time.time()
        step_total = sum(0 for _ in [])
        J[pn] = pl.objective.evaluate(root, steps)
    # components for ia-ap
    obj = PL["ia-ap"].objective
    s, late, integ = root, 0.0, 0.0
    for st in steps:
        r = sys_step(s, st); late += r.cost; integ += obj.step_cost.pricing_integral(s, st, r); s = r.sys
    comp = {"lateness": late, "in_plan": integ, "phi_ia": obj.end_term(s, root.t),
            "phi_end": PL["end-ap"].objective.end_term(s, root.t), "T_p": s.t}
    out["plans"][name] = {"segments": segs, "J": J, "components": comp}
    print(name, {k: round(v, 2) for k, v in J.items()}, {k: round(v, 2) for k, v in comp.items()}, flush=True)
json.dump(out, open('results/slides/household_plans.json', 'w'), indent=1)
