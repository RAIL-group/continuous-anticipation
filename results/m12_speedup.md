# M12 speed-up: heuristic + dominance vs h = 0

Same roots for both (6 sampled decision states per toy). The h = 0 search keeps exact
duplicate pruning; nested Δ searches use the heuristic in both columns (it does not
change their values, tests/test_m12_heuristic.py). J agreed on every root.

| toy | planner | expanded h=0 | expanded h+dom | ratio | wall h=0 (s) | wall h+dom (s) | ratio |
|---|---|---|---|---|---|---|---|
| toy_cups | myopic | 1931 | 1266 | 1.5× | 0.32 | 0.29 | 1.1× |
| toy_cups | end-ap | 2089 | 1374 | 1.5× | 0.37 | 0.36 | 1.0× |
| toy_cups | keep-free@2 | 2787 | 2068 | 1.3× | 0.48 | 0.46 | 1.0× |
| toy_cups | ia-ap | 2185 | 1512 | 1.4× | 60.00 | 58.33 | 1.0× |
| toy_oven | myopic | 9978 | 114 | 87.5× | 1.63 | 0.03 | 47.7× |
| toy_oven | end-ap | 11995 | 163 | 73.6× | 1.98 | 0.05 | 37.9× |
| toy_oven | keep-free@2 | 12310 | 357 | 34.5× | 2.07 | 0.09 | 23.1× |
| toy_oven | ia-ap | 11515 | 461 | 25.0× | 239.09 | 10.45 | 22.9× |
