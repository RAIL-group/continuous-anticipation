# Results

Costs in minutes (Def 3.3); ± is one standard error over worlds. δ = cost(End-AP) − cost(planner), paired on the same worlds (positive: the planner saves).

| planner | n | cost | δ vs End-AP | regret vs oracle | gap to π* | exhausted | capped | R share |
|---|---|---|---|---|---|---|---|---|
| end-ap | 20 | 2.82 ± 0.84 | 0.00 ± 0.00 | 0.76 ± 0.23 |  | 0 | 0 | 0.000 |
| ia-ap | 20 | 2.82 ± 0.84 | 0.00 ± 0.00 | 0.76 ± 0.23 |  | 0 | 0 | 0.000 |
| keep-free | 20 | 5.78 ± 1.17 | -2.96 ± 0.41 | 3.72 ± 0.60 |  | 0 | 0 | 0.000 |
| myopic | 20 | 5.78 ± 1.17 | -2.96 ± 0.41 | 3.72 ± 0.60 |  | 0 | 0 | 0.000 |
| oracle | 20 | 2.06 ± 0.69 | 0.76 ± 0.23 |  |  | 0 | 0 | 0.000 |

## δ vs End-AP by load band (ρ under End-AP; cuts 0.463, 0.624)

| planner | low | mid | high |
|---|---|---|---|
| end-ap | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| ia-ap | 0.00 ± 0.00 | 0.00 ± 0.00 | 0.00 ± 0.00 |
| keep-free | -1.53 ± 0.36 | -2.74 ± 0.26 | -4.58 ± 0.74 |
| myopic | -1.53 ± 0.36 | -2.74 ± 0.26 | -4.58 ± 0.74 |
| oracle | 0.23 ± 0.15 | 0.56 ± 0.29 | 1.47 ± 0.51 |
