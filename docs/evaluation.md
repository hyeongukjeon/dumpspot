# Evaluation

98 frames labelled by hand without seeing model output (0 unsure, left out; 2 drawn but not labelled): 49 from tuning sites, 49 from test sites. No site is in both.

Threshold chosen on tuning sites: **0.30**

The filter rules (carried, look-alike, ballast, off the ground) were set earlier by looking at unlabelled detections from all sites, so only the threshold is fully held out.

## Test sites

| Measure | Value | 95 % interval |
|---|---|---|
| Frame precision | 0.73 | 0.56 to 0.89 |
| Frame recall (weighted) | 0.50 | 0.21 to 1.00 |
| Bags, boxes and large items found | 10 of 15 | |
| Small litter found | 10 of 14 | |

## Threshold curve, tuning sites

| Threshold | Precision | Recall | F1 |
|---|---|---|---|
| 0.25 | 0.55 | 0.34 | 0.42 |
| 0.30 | 0.58 | 0.34 | 0.43 |
| 0.35 | 0.59 | 0.32 | 0.42 |
| 0.40 | 0.59 | 0.30 | 0.40 |
| 0.45 | 0.66 | 0.29 | 0.40 |
| 0.50 | 0.65 | 0.27 | 0.38 |
| 0.55 | 0.60 | 0.22 | 0.32 |
| 0.60 | 0.60 | 0.22 | 0.32 |
| 0.65 | 0.57 | 0.19 | 0.29 |
| 0.70 | 0.50 | 0.15 | 0.23 |
| 0.75 | 0.60 | 0.15 | 0.23 |
| 0.80 | 0.60 | 0.15 | 0.23 |
| 0.85 | 0.75 | 0.15 | 0.24 |
| 0.90 | 0.86 | 0.15 | 0.25 |
