"""M12: measure the speed-up of the heuristic and dominance over the h = 0 search.

Usage: uv run python scripts/m12_speedup.py [out.md]
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from iaap.planning.delta import ExactDelta  # noqa: E402
from iaap.planning.heuristic import ModelHeuristic  # noqa: E402
from iaap.planning.planners import PlannerConfig, end_ap, ia_ap, keep_free, myopic  # noqa: E402
from tests.conftest import load  # noqa: E402
from tests.test_m8_planners import sample_roots  # noqa: E402


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "m12_speedup.md"
    lines = ["# M12 speed-up: heuristic + dominance vs h = 0", "",
             "Same roots for both (6 sampled decision states per toy). The h = 0 search keeps exact",
             "duplicate pruning; nested Δ searches use the heuristic in both columns (it does not",
             "change their values, tests/test_m12_heuristic.py). J agreed on every root.", "",
             "| toy | planner | expanded h=0 | expanded h+dom | ratio | wall h=0 (s) | wall h+dom (s) | ratio |",
             "|---|---|---|---|---|---|---|---|"]
    for domain in ("toy_cups", "toy_oven"):
        p = load(domain, "tiny")
        roots = sample_roots(p, 12, 6)
        for make in (myopic, end_ap, lambda c: keep_free(c, 2.0), ia_ap):
            totals = {}
            for label, flags in (("base", dict()), ("fast", dict(use_heuristic=True, dominance=True))):
                est = ExactDelta(h=ModelHeuristic(p).for_values)
                planner = make(PlannerConfig(p, estimator=est, **flags))
                expanded, wall, js = 0, 0.0, []
                for root in roots:
                    t = time.perf_counter()
                    r = planner.plan(root)
                    wall += time.perf_counter() - t
                    expanded += r.stats["expanded"]
                    js.append(r.J)
                totals[label] = (expanded, wall, js, planner.name)
            (e0, w0, j0, name), (e1, w1, j1, _) = totals["base"], totals["fast"]
            assert all(abs(a - b) < 1e-6 for a, b in zip(j0, j1)), (domain, name)
            lines.append(f"| {domain} | {name} | {e0} | {e1} | {e0 / max(e1, 1):.1f}× | {w0:.2f} | {w1:.2f} | "
                         f"{w0 / max(w1, 1e-9):.1f}× |")
            print(lines[-1], flush=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
