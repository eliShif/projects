# pandas Feature Analysis and Supervised Detector

Data: **synthetic** (telemetry lab generator).

## Held-out test split

| Model | Precision | Recall | F1 | False-positive rate | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| Supervised logistic_regression | 100.00% | 100.00% | 1.000 | 0.00% | 1.000 |
| Isolation Forest (existing protocol) | 52.63% | 66.67% | 0.588 | 20.00% | 0.849 |
| Majority baseline | 0.00% | 0.00% | 0.000 | 0.00% | 0.500 |

The threshold of each model was chosen on the validation split only.

## Candidate models on validation

| Model | Average precision | ROC-AUC |
|---|---:|---:|
| logistic_regression | 1.000 | 1.000 |
| random_forest | 1.000 | 1.000 |

## Features that matter most (validation permutation importance)

| Feature | Mean decrease in average precision |
|---|---:|
| n_prod_secret_reads | 0.0684 |
| n_secret_read | 0.0684 |
| span_seconds | 0.0269 |
| max_failures_120s | 0.0057 |
| failure_ratio | 0.0000 |
| n_countries | 0.0000 |

## Data quality

Rows: 4040. Actors: 160. Problems: none. SQL/pandas count mismatches: 0.

## Findings and recommendations

### Findings

- On the held-out test split logistic_regression reaches F1 1.000 (ROC-AUC 1.000); Isolation Forest reaches F1 0.588 and the majority baseline F1 0.000.
- The largest validation permutation importance belongs to n_prod_secret_reads (0.0684).
- The data-quality and SQL/pandas reconciliation checks found no problems.

### Recommendations

- Keep the supervised model as the candidate and the Isolation Forest as the reference baseline in later comparisons.
- Repeat the experiment over several seeds before relying on any score difference: this run uses one seed per split.

## Limits

- Synthetic scenario generator: these scores do not measure real attack detection.
- Features are hand-designed from the same scenario families that generate the labels, so the supervised scores are optimistic compared with unseen attack behaviour.
- Authorized production maintenance (role change then secret read) is deliberately ambiguous without external context, so errors on those episodes are expected.
- One seed per split and a single test evaluation: there is no repeated-seed variance estimate.
- The decision threshold is chosen on a small validation split.
- Per-actor pandas loops are fine for this size; no scale or latency claim is made.
