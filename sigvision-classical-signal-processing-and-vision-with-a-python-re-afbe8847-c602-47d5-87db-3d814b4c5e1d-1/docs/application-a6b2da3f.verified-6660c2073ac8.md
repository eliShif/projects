# Learned corner detection extension (`sigvision/learned.py`)

This extension adds a deep-learning component to sigvision. A small fully-convolutional
PyTorch network is trained to predict a corner heat map on the synthetic rectangle scenes
from the existing `vision.make_scene`. It is evaluated with the existing
`metrics.match_points` against the same ground truth (`vision.rect_corners`) as the
existing Harris baseline (`vision.harris_corners`), on the same held-out scenes.

No existing source file, test or document line was changed. PyTorch is an optional
dependency, imported only by `sigvision/learned.py` and installed from
`requirements-learned.txt`. The existing `requirements.txt` install stays NumPy-only.

## Setup and run

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-learned.txt   # CPU-only PyTorch wheels
make build                                          # C++ core, used by the existing parity tests
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m sigvision.learned --quick
```

Useful options: `--seed N`, `--json report.json`, `--save-checkpoint cnn.pt`,
`--no-ablation` (skip the second, no-augmentation model), `--quiet` (no per-epoch lines),
and `--train-scenes/--val-scenes/--test-scenes/--epochs` to override the split sizes.
Without `--quick` the defaults are 800/160/400 scenes and 30 epochs.

Exit codes: 0 on success, 2 for invalid sizes or seed, 3 when PyTorch is not installed.
Without PyTorch, the NumPy-only tests in `tests/test_learned.py` still run, and the
PyTorch-dependent test class is reported as skipped.

## Method

| Step | Implementation | Function |
| --- | --- | --- |
| Scenes | 48x48 images, one to four non-overlapping rectangles (side 8-14 px, intensity 0.3-1.0) placed in a 2x2 grid of 24x24 cells, at least 4 px inside each cell | `random_rects`, `build_split` |
| Splits | Train, validation and test drawn from independent `SeedSequence(seed).spawn(3)` streams. A scene whose rectangle geometry already occurs in an earlier split, or earlier in the same split, is rejected and redrawn. The summary reports the number of rejected duplicates and the train/val/test layout overlap (expected 0). | `build_dataset`, `layout_key`, `split_overlap` |
| Noise levels | Train and validation use noise std {0, 0.05, 0.1}, assigned round-robin. Test uses {0, 0.05, 0.1, 0.2}, so 0.2 is a level not present in training. | `TRAIN_NOISE`, `TEST_NOISE` |
| Targets | Max-combined Gaussian blobs (sigma 1 px, peak 1.0) at each ground-truth corner | `corner_heatmap` |
| Augmentation | Random 90-degree rotation, horizontal flip (all 8 dihedral transforms), then extra Gaussian noise with std drawn from [0, 0.05]. The same geometric transform is applied to the heat map. | `augment`, `apply_dihedral`, `dihedral_points` |
| Network | conv3(1->8) -> conv3(8->16) -> dilated conv3(16->16, d=2) -> conv3(16->16) -> conv1(16->1), ReLU between layers, 11x11 px receptive field, output the same size as the input. The last bias starts at -4. | `build_model` |
| Loss and optimiser | Pixel-wise binary cross-entropy with logits, `pos_weight=5`, Adam with lr 3e-3, batch 16 | `train_model`, `TrainConfig` |
| Checkpoint selection | After every epoch the model is decoded at threshold 0.5 on validation. The epoch with the best validation F1 is kept (ties: lower validation loss, then the earlier epoch), and its weights are restored. | `select_best_epoch`, `train_model` |
| Decoding | 3x3 local maxima above a probability threshold, strongest first, Chebyshev suppression within 3 px (the same rule as `harris_corners`) | `decode_peaks` |
| Threshold tuning | The CNN decoding threshold is chosen on validation from {0.3, ..., 0.7}. The Harris `rel_threshold` is chosen on the same validation split from {0.01, 0.05, 0.1, 0.2}, with its default `min_distance` of 5. | `select_cnn_threshold`, `select_harris_threshold` |
| Metrics | `match_points` with a 3 px radius. Recall = matched truth / truth. Precision = (detections - false detections) / detections, set to 0 when there are no detections. F1 is their harmonic mean. | `evaluate`, `Counts` |
| Failure analysis | Per-scene slices by noise std and rectangle count (precision and recall). Per-corner slices by rectangle contrast (< 0.6 or >= 0.6) and smallest rectangle side (< 10 or >= 10 px), recall only. The five scenes with the most misses plus false detections are listed. | `failure_slices` |
| Augmentation ablation | A second network with identical settings and seed but no augmentation, evaluated in the same way | `run_learned_experiment` |

`--quick` uses 160 training, 48 validation and 96 test scenes and 15 epochs per model, on the CPU.

## Requirement mapping

| Requirement | What the extension implements | Implementation | Tests |
| --- | --- | --- | --- |
| R03 deep-learning framework | PyTorch model, training loop, checkpoint restore and `torch.save` export | `sigvision/learned.py` (`build_model`, `train_model`, `main`) | `tests/test_learned.py` (`TorchModelTests`) |
| R04 Python | NumPy data pipeline, CLI, validation of every public input | `sigvision/learned.py` | `tests/test_learned.py` |
| R07, R16 CNN for a vision task, scored by precision/recall against ground truth | Fully-convolutional corner heat-map network with peak decoding, scored with `match_points` next to Harris | `sigvision/learned.py` (`build_model`, `decode_peaks`, `evaluate`, `run_learned_experiment`) | `tests/test_learned.py` (`DecodeAndMetricTests`, `TorchModelTests`) |
| R08 training, evaluation, failure modes | Validation-based checkpoint and threshold selection, test-split slices, worst-scene list, augmentation ablation | `sigvision/learned.py` (`select_best_epoch`, `select_cnn_threshold`, `failure_slices`) | `tests/test_learned.py` (`SelectionAndConfigTests`, `DecodeAndMetricTests`, `TorchModelTests`) |
| R09 dataset preparation | Seeded split construction, duplicate-layout rejection, leakage check, balanced noise levels, dataset summary | `sigvision/learned.py` (`build_dataset`, `build_split`, `split_overlap`, `Dataset.summary`) | `tests/test_learned.py` (`DataTests`) |
| R17 mathematical foundations | Dihedral coordinate maps that are checked to commute with the array transforms, Gaussian targets, precision/recall/F1 definitions | `sigvision/learned.py` (`dihedral_points`, `corner_heatmap`, `Counts`) | `tests/test_learned.py` (`TargetAndAugmentationTests`, `DecodeAndMetricTests`) |
| R06 C++ | Unchanged. The existing C++17 core (FFT, CA-CFAR, conv2d) and its native and parity tests remain in the suite. The extension adds no C++ code, and the network is not ported. | `cpp/src/sigcore.cpp` | `cpp/tests/test_sigcore.cpp`, `tests/test_cpp_parity.py` |

## What the tests check

- Success paths: rectangle placement constraints, deterministic and seed-dependent splits,
  zero layout overlap between splits, balanced noise levels, Gaussian target values, the
  dihedral point maps commuting with `np.rot90`/flip for square and non-square arrays,
  alignment of augmented image and heat map, peak decoding with suppression, known
  precision/recall/F1 values, slice and worst-scene bookkeeping, Harris threshold selection,
  and the checkpoint tie-break rules.
- PyTorch paths (skipped without torch): output shape equals input shape for two sizes, the
  training loss decreases, predicted probability at true corners exceeds the mean background
  probability after a short run, the returned model reproduces the validation F1 recorded for
  the selected epoch, two runs with the same seed give the same losses, the experiment report
  contains both models and Harris with consistent truth counts, and a tiny CLI run writes JSON
  and a checkpoint that loads back into `build_model`.
- Failure paths: invalid rectangle settings, empty or negative noise lists, negative seeds,
  out-of-image corners, non-positive sigma, mismatched augmentation shapes, negative noise,
  out-of-range decoding thresholds, invalid training settings (each field), empty splits,
  injected duplicate layouts detected by `split_overlap`, CLI exit code 3 when PyTorch is
  missing, and exit code 2 for invalid sizes or seeds.

The tests do not assert a minimum precision or recall for the network, and they do not assert
that the network beats Harris. Those figures are reported by the CLI, not by the tests.

## Results

Figures from one observed run of `python -m sigvision.learned --quick` (worker validation of
2026-12-02, exit code 0, default seed, CPU, PyTorch 2.15.0+cpu) are recorded with their
reading notes in [application-a6b2da3f.verified-67313da737c7.md](application-a6b2da3f.verified-67313da737c7.md).
That run was not repeated in later validations. Each run of the CLI prints the dataset summary,
test precision/recall/F1 for the augmented CNN, the no-augmentation CNN and the tuned Harris
baseline, per-noise-level slices for all three, corner recall by contrast and rectangle size,
the worst test scenes and the host training time.

## Limitations

- All data is synthetic: axis-aligned, non-overlapping, uniformly filled rectangles with
  additive Gaussian noise. There are no real images, camera data, lens effects, occlusion,
  clutter, rotation other than multiples of 90 degrees, or perspective. Nothing here shows
  performance on real sensor data, ADAS scenes or any other domain.
- Any figures come from one seeded run with small split sizes. They are not statistical
  performance estimates, and a different seed, PyTorch version or CPU can change them.
  No confidence intervals and no multi-seed comparison are computed.
- The CNN-vs-Harris comparison is limited to these scenes, noise levels and threshold grids.
  Harris uses its defaults apart from the tuned `rel_threshold`. A difference in either
  direction says nothing general about learned versus classical detectors.
- The noise level 0.2 is outside the training noise range, but augmentation adds up to 0.05
  extra noise, so the augmented model sees noise up to about 0.15. The ablation therefore
  mixes the effect of geometric augmentation with that of extra noise.
- Precision counts every detection within 3 px of a true corner as correct, so two detections
  near one corner (possible when they are more than 3 px apart in Chebyshev distance) both
  count as true positives. There is no one-to-one assignment.
- Per-corner slices report recall only, because a false detection cannot be attributed to one
  rectangle.
- The "large-scale data" aspect is only a seeded generator with duplicate rejection and a
  leakage check. There is no data loading from disk, no data cleaning of real labels and no
  distributed processing.
- Reproducibility within one machine is tested with a tolerance. Bit-identical results across
  machines or PyTorch versions are not guaranteed.
- The network is not exported to C++ or ONNX, and no inference latency is measured. The
  training time printed by the CLI is host wall-clock time for that run only.
- The existing limitations of the project still apply, including those in README.md,
  `docs/application-afbe8847.md` and `docs/application-94735bca.md`. Earlier figures
  recorded there are not re-validated by this extension.
