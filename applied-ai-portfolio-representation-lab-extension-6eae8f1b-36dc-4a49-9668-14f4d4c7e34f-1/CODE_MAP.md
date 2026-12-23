# Code Map

Scope: the representation-lab extension and the existing modules it reuses.
Other modules (agents, retrieval, service, telemetry, LoRA) are documented in `README.md` and `docs/`.

## New files

| Path | Purpose |
|---|---|
| `portfolio/representation_lab.py` | Self-supervised pre-training, label-efficiency study, pruning, tolerance gate, report writer, CLI |
| `tests/test_representation_lab.py` | Unit tests (success and failure paths) and a quick end-to-end run |
| `docs/application-6eae8f1b.md` | Design, requirement mapping, limits |
| `EXERCISES.md` | Walkthrough, questions and change exercises |

## Reused existing code

| Symbol | Origin | Used for |
|---|---|---|
| `model(width)` | `portfolio/edge_vision.py` | 64-W-10 MLP for every arm; student for pruning |
| `fit(...)` | `portfolio/edge_vision.py` | Teacher/student (distillation) training; structured fine-tune |
| `evaluate`, `predict`, `measure` | `portfolio/edge_vision.py` | Accuracy, Wilson CI, state bytes, p50/p95 latency |
| `wilson`, `clustered_difference`, `write_json`, `sha256_json`, `provenance` | `portfolio/common.py` | Statistics, provenance, JSON output |

## `representation_lab.py` layout

- **Data**: `load_split` (same split seeds as Edge Vision), `stratified_subsample` (exact per-class budget).
- **Self-supervised**: `corrupt` (mask + Gaussian noise), `DenoisingAutoencoder`, `pretrain_dae` (unlabeled, validation-selected), `reconstruction_report` (denoised vs. corrupted-input MSE), `classifier_from_encoder` (optional frozen encoder), `train_fixed`.
- **Label efficiency**: `label_efficiency` runs the arms `scratch`, `ssl_finetune`, `ssl_linear_probe` with identical head initialization; `summarize_label_efficiency` computes paired differences.
- **Pruning**: `magnitude_masks` (global or per-layer), `apply_masks`, `finetune_masked` (mask re-applied each step, best validation checkpoint, pruned start is a candidate), `prune_hidden_units` (structured, builds a smaller network), `sparse_bytes_estimate` (analytic CSR estimate), `describe`, `pruning_experiment`, `summarize_pruning`, `gate_pruning`.
- **Orchestration**: `FULL`/`QUICK` configs, `run`, `render_report`, `LIMITATIONS`, argparse entry point.

## Data flow

`load_digits` -> fixed train/val/test split -> (a) DAE on train inputs -> arms trained on class-balanced subsets -> test accuracy rows;
(b) teacher -> distilled student -> pruned variants (+ fine-tune) -> accuracy/size/latency rows -> summary -> gate -> `summary.json` + `REPORT.md`.

## Tests

`tests/test_representation_lab.py` classes: `DataTests`, `SelfSupervisedTests`, `PruningTests`, `RunTests`.
