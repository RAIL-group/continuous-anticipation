# Results

Costs in minutes (Def 3.3); ± is one standard error over worlds. δ = cost(End-AP) − cost(planner), paired on the same worlds (positive: the planner saves).

| planner | n | cost | δ vs End-AP | regret vs oracle | gap to π* | exhausted | capped | R share |
|---|---|---|---|---|---|---|---|---|
| end-ap | 20 | 3.12 ± 0.22 | 0.00 ± 0.00 | 0.98 ± 0.14 |  | 0 | 0 | 0.000 |
| ia-ap | 20 | 2.60 ± 0.24 | 0.51 ± 0.13 | 0.47 ± 0.14 |  | 0 | 0 | 0.000 |
| keep-free | 20 | 3.28 ± 0.23 | -0.16 ± 0.07 | 1.14 ± 0.15 |  | 0 | 0 | 0.000 |
| myopic | 20 | 3.28 ± 0.23 | -0.16 ± 0.07 | 1.14 ± 0.15 |  | 0 | 0 | 0.000 |
| oracle | 20 | 2.13 ± 0.17 | 0.98 ± 0.14 |  |  | 0 | 0 | 0.000 |

## δ vs End-AP by load band (ρ under End-AP; cuts 0.332, 0.390)

| planner | low | mid | high |
|---|---|---|---|
| end-ap | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ia-ap | 0.50 ± 0.22 | 0.46 ± 0.31 | 0.58 ± 0.20 |
| keep-free | -0.03 ± 0.02 | 0.00 ± 0.00 | -0.43 ± 0.17 |
| myopic | -0.03 ± 0.02 | 0.00 ± 0.00 | -0.43 ± 0.17 |
| oracle | 0.70 ± 0.27 | 1.05 ± 0.27 | 1.21 ± 0.19 |
