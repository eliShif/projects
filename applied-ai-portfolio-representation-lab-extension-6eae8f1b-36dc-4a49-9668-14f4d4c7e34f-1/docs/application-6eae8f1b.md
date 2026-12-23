# Representation Lab: self-supervised pre-training, label efficiency and pruning

Additive extension of the Edge Vision Lab (`docs/edge-vision.md`). Existing code, tests, results and historical documents are unchanged. README.md gains an additive "Representation lab extension" section and .gitignore gains additional ignore patterns.

## Questions

1. Does denoising-autoencoder pre-training on unlabeled digit inputs improve accuracy when only a few labeled examples per class are available?
2. How far can the distilled student MLP be pruned (unstructured magnitude and structured hidden-unit) before accuracy drops outside a declared tolerance, and what happens to size and latency?

## Design

- Same data, fixed splits, MLP, training and evaluation helpers as Edge Vision (`portfolio/edge_vision.py`); a unit test compares the split against `results/edge_vision/splits.json`.
- Pre-training uses only unlabeled training inputs; validation reconstruction picks the checkpoint.
- Arms: `scratch`, `ssl_finetune`, `ssl_linear_probe`. Same label subset, same head initialization, same fixed training length, no validation labels, so the label budget is exact.
- Pruning: global/per-layer magnitude masks with mask-enforced fine-tuning, and structured hidden-unit removal producing a smaller network. A tolerance gate (default 1 percentage point, declared in advance) reports the most compressed setting that stays within tolerance, or none.
- The report lists accuracy, Wilson-compatible rows, dense serialized bytes, an analytic CSR size estimate and single-thread CPU p50/p95 latency.

## Requirement mapping

| Requirement | Implementation | Tests |
|---|---|---|
| R8 self-supervised, synthetic/corrupted data, unsupervised representation learning | `corrupt`, `DenoisingAutoencoder`, `pretrain_dae`, `label_efficiency` | `SelfSupervisedTests` |
| R7 pruning (alongside existing LoRA, distillation, INT8) | `magnitude_masks`, `finetune_masked`, `prune_hidden_units` | `PruningTests` |
| R2/D3 benchmarking quality and performance | `describe`, `summarize_pruning`, `gate_pruning` | `test_gate_selects_most_compressed_setting_within_tolerance`, `test_pruning_experiment_small_run` |
| R4/R5 Python design and PyTorch | whole module | `tests/test_representation_lab.py` |

## Limits

- Small 8x8 digit images; not a modern vision task. No VLM or multimodal component and no computer-vision claim beyond this toy dataset.
- Denoising autoencoding is one simple self-supervised objective; there is no contrastive or large-scale pre-training.
- Label efficiency is a supervised label-budget study, not few-shot prompting.
- One shared test split and shared pre-trained encoder per seed: paired intervals understate uncertainty.
- Unstructured pruning runs on dense kernels; size and latency do not improve. The sparse size is an estimate.
- CPU-only, single host; no scalability, power or deployment measurement.
- Outcomes (including SSL not helping or no pruning setting meeting the gate) are reported as measured. No results for this extension are committed; run the commands in `README.md` to produce them.
- Observed so far: the quick smoke run only (8 epochs, 8x8 digits, shared fixed test split). SSL fine-tune scored 0.221 vs scratch 0.489 at 2 labels per class, and 0.229 vs 0.600 at 5. This shows no SSL benefit in that configuration. It is not the full experiment, and no pruning accuracy, size or latency measurements exist. On 2026-12-23 the unit tests (65 passed), the compile check and the quick smoke run all exited 0; this verifies execution, not experiment quality.

## Reproduce

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m portfolio.representation_lab --quick --out /tmp/representation-lab-smoke
```
