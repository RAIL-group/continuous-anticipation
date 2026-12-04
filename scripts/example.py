from iaap.model.problem import Problem
from iaap.model.state import SysState
from iaap.planning.planners import PlannerConfig, end_ap, ia_ap
from iaap.sim.runner import run_episode
from iaap.sim.worlds import World

p = Problem.load("domains/toy_oven/problems/busy.yaml")
cfg = PlannerConfig(p, use_heuristic=True, dominance=True)

# one plan from the initial state
r = ia_ap(cfg).plan(SysState.initial(p))
print("J =", r.J)
for step in r.plan:
    print("  ", getattr(step, "name", step))

# one simulated episode with random arrivals
world = World.draw(p, seed=3)
print("arrivals:", [(a.name, round(a.time)) for a in world.arrivals])
for planner in (end_ap(cfg), ia_ap(cfg)):
    log = run_episode(p, world, planner)
    print(planner.name, "total cost (s):", log.total_cost)
