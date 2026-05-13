# Results Summary

This document summarizes selected non-private findings from the local research folder. Raw site data and full Excel outputs are intentionally excluded.

## Evaluation Setup

- Input signals: drilling speed, depth, rotation pressure, feed pressure
- Proxy target: RMR decrease interval
- Matching unit: 0.5m depth bin
- Metrics: Precision, Recall, F1 Score, Accuracy, OMC
- Post-processing: expansion, merge gap, and minimum interval length filtering

## Isolation Forest Notes

### Samcheok Site

Conditions noted in the local research memo:

- Excavation interval: about 1.0m to 1.5m
- Expansion: 1.4m
- Contamination: 0.15
- Merge gap: 1.0m

| Feature set | F1 Score |
|---|---:|
| Drilling | 71.72 |
| Rotation pressure | 71.21 |
| Drilling speed + Rotation pressure | 62.50 |
| Rotation pressure + Feed pressure | 63.49 |

### Jeonju-Saemangeum Site

Conditions noted in the local research memo:

- Excavation interval: about 0.8m to 1.2m
- Expansion: 0.6m
- Contamination: 0.15
- Merge gap: 1.0m

| Feature set | F1 Score |
|---|---:|
| Drilling | 84.45 |
| Rotation pressure | 82.05 |
| Drilling speed + Rotation pressure | 79.07 |
| Rotation pressure + Feed pressure | 75.68 |

## Interpretation

The experiments suggest that a simple unsupervised anomaly detector can produce useful warning intervals when the evaluation target is defined as RMR deterioration. Single-feature drilling signals were strong in the noted experiments, while multi-feature combinations did not always improve F1. This is a useful reminder that feature fusion should be validated per site rather than assumed to be better.

## Limitations

- RMR decrease is used as a proxy target, not a perfect ground truth for geological risk.
- The results are site-dependent and should not be interpreted as a deployed safety system.
- Raw data is excluded, so this public repository focuses on methodology and portfolio-level explanation rather than full reproduction.
