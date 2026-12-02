# sigvision: learned corner detection (PyTorch FCN) next to the Harris baseline

Classical corner detectors such as Harris depend on hand-set response thresholds, and they lose recall on low-contrast or small structures. Learned detectors are often reported in ways that make the comparison hard to trust: no tuned classical baseline, splits that may leak, thresholds chosen on test data, or no breakdown of where the model fails. This component adds a learned corner detector to the existing sigvision project (Python/NumPy reference with a C++17 core). It evaluates the detector against the existing Harris detector on the same ground truth, the same held-out scenes and the same matching rule, with thresholds for both selected on validation.

## What it does

sigvision/learned.py adds a PyTorch fully-convolutional corner heat-map detector to the sigvision Python/C++17 project. It has seeded, leakage-checked train/validation/test splits, dihedral and noise augmentation, and checkpoint and threshold selection on validation, plus a validation-tuned Harris baseline, a no-augmentation ablation and failure slices. In one worker-observed seeded synthetic run (96 test scenes, 1,016 corners), the CNN reached F1 0.858 against 0.787 for Harris and 0.816 for the ablation. Its precision dropped to 0.449 at a noise level absent from training.

1) Train a small fully-convolutional PyTorch network that predicts corner heat maps on seeded synthetic rectangle scenes. 2) Build train, validation and test splits from independent seed streams, with duplicate-layout rejection, a leakage check and balanced noise levels. The test split adds a noise level (0.2) that is not used in training. 3) Use Gaussian heat-map targets and dihedral rotation/flip plus noise augmentation, with coordinate maps that match the image transforms. 4) Select the checkpoint and the decoding threshold on validation, and tune the Harris threshold on the same validation split. 5) Report precision, recall and F1 against ground truth for the CNN, a no-augmentation ablation and Harris. Break the results down by noise level, rectangle count, contrast and size, and list the worst scenes. 6) Keep PyTorch optional: the existing NumPy/C++ project and its requirements stay unchanged.

## Solution and technologies

The new module sigvision/learned.py reuses the existing vision.make_scene, vision.rect_corners, vision.harris_corners and metrics.match_points.

Data: random_rects places 1 to 4 non-overlapping, axis-aligned rectangles in 48x48 images (2x2 grid, side 8–14 px, intensity 0.3–1.0). build_dataset and build_split draw train, validation and test from SeedSequence(seed).spawn(3). layout_key and split_overlap reject repeated geometry within and across splits. Noise levels are assigned round-robin: {0, 0.05, 0.1} for train and validation, plus 0.2 for test only. Dataset.summary reports split sizes, overlap and rejected duplicates.

Targets and augmentation: corner_heatmap builds max-combined Gaussian blobs (sigma 1 px). augment applies one of the 8 dihedral transforms to the image and the heat map (apply_dihedral and dihedral_points) and adds up to 0.05 extra Gaussian noise. Non-square inputs get only 0/180-degree rotations.

Model and training: build_model is conv3(1→8), conv3(8→16), dilated conv3(16→16, d=2), conv3(16→16), conv1(16→1), with ReLU between layers. It has an 11x11 px receptive field, outputs the input's H x W, and starts with a final bias of -4. train_model uses pixel-wise BCE-with-logits (pos_weight 5) and Adam (lr 3e-3, batch 16). It measures validation loss and P/R/F1 every epoch, and restores the best epoch by validation F1 (ties go to lower loss, then the earlier epoch) via select_best_epoch. TrainConfig validates every field.

Decoding and evaluation: decode_peaks takes 3x3 local maxima above a threshold and applies 3 px Chebyshev suppression. select_cnn_threshold searches {0.3…0.7} and select_harris_threshold searches rel_threshold {0.01, 0.05, 0.1, 0.2}, both on validation. evaluate and Counts score detections with match_points at a 3 px radius. failure_slices reports results by noise level and rectangle count (P/R), by contrast and size (recall), and lists the worst scenes.

Experiment and CLI: run_learned_experiment trains the CNN and the no-augmentation ablation, then evaluates both and Harris on the same test split. `python -m sigvision.learned` supports --quick, --json, --save-checkpoint (torch.save), --seed, --no-ablation and size overrides. It exits with 2 on invalid input and 3 when torch is missing. torch is imported in this module only, behind a guarded import, and installed from requirements-learned.txt (CPU-only index). The existing C++17 core (FFT, CA-CFAR, conv2d) is unchanged, and the network is not ported to it.

Python 3 · PyTorch · NumPy · convolutional neural networks · heat-map keypoint detection · data augmentation · precision/recall evaluation · unittest · C++17 (existing core, unchanged) · make

## Quick start

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-learned.txt
.venv/bin/python -m sigvision.learned --quick
```

## Results

Source: one worker-observed run of `.venv/bin/python -m sigvision.learned --quick` (exit code 0) with the default seed, on host CPU, using PyTorch 2.15.0+cpu. Setup: seeded synthetic 48x48 rectangle scenes, 160/48/96 train/validation/test scenes, 15 epochs per model, 3 px match radius and 1,016 test corners. The dataset summary reported layout overlap 0 for train–val, train–test and val–test, and 1 duplicate layout rejected and redrawn in the test split.

Test split (thresholds selected on validation):
- CNN with augmentation (epoch 15, threshold 0.5): P 0.753, R 0.998, F1 0.858 (matched 1014/1016; 333 false of 1347 detections).
- CNN without augmentation (epoch 15, threshold 0.6): P 0.692, R 0.993, F1 0.816 (matched 1009/1016; 449 false of 1460).
- Harris (rel_threshold 0.05): P 0.817, R 0.759, F1 0.787 (matched 771/1016; 173 false of 944).

By test noise level (precision / recall), CNN | no-aug CNN | Harris:
- 0: 1.000/1.000 | 1.000/1.000 | 1.000/0.785
- 0.05: 1.000/1.000 | 1.000/1.000 | 1.000/0.775
- 0.1: 0.992/1.000 | 0.988/1.000 | 0.995/0.754
- 0.2 (not in training or validation): 0.449/0.993 | 0.374/0.974 | 0.534/0.724

Corner recall by slice, CNN | Harris:
- High contrast: 0.998 | 0.881
- Low contrast: 0.998 | 0.606
- Large rectangles: 0.998 | 0.828
- Small rectangles: 0.998 | 0.677

Failure mode: all five worst CNN test scenes are noise-0.2 scenes with no missed corners and 17–25 false detections each. This precision loss explains the gap between validation F1 (1.000 at the selected epoch) and test F1 (0.858). The validation split contains no noise-0.2 scenes, so checkpoint and threshold selection could not see this condition.

Training on host CPU took 16.7 s for the CNN and 18.3 s for the ablation (wall clock, this run only).

These figures describe one seed on these synthetic scenes and threshold grids. They are not general claims that a CNN beats Harris or that augmentation causes the gain.

## Scope and limitations

All data is synthetic: axis-aligned, non-overlapping, uniformly filled rectangles in 48x48 images with additive Gaussian noise. There is no real camera, ADAS, radar or lidar data, and nothing shows performance on real images.

The figures come from one seeded quick run with small splits (160/48/96 scenes, 15 epochs). There are no multi-seed statistics or confidence intervals. The default configuration (800/160/400 scenes, 30 epochs) was not run.

Both CNNs selected their final epoch while validation loss was still falling, so the quick budget may not have converged. It is unknown whether more epochs would change the test figures.

The augmentation-vs-ablation difference (F1 0.858 vs 0.816) comes from a single seed. Augmentation also adds up to 0.05 extra noise, so the ablation does not isolate the geometric transforms, and noise 0.2 is only partly out of distribution for the augmented model.

The validation split has no noise-0.2 scenes, and the same validation split is used for both checkpoint selection and threshold tuning (not nested). The CNN's precision fell to 0.449 at the unseen noise level.

Matching is many-to-one (match_points: any detection within 3 px of a true corner counts), so duplicate detections near one corner can inflate precision. Per-corner slices report recall only.

The comparison is limited to these scenes and threshold grids. Harris keeps its default min_distance of 5 and only rel_threshold is tuned (4 values), while CNN decoding uses 3 px suppression.

The network is not exported to C++, TorchScript or ONNX, and no inference latency is measured. Training times are host wall-clock figures for one run.

Reproducibility is tested only within one machine, with a tolerance. Results may differ across machines or PyTorch versions, and requirements-learned.txt pins only torch>=2.1.

The make build step reused an existing binary, so the latest validation did not show a fresh C++ compile. The C++ evidence rests on the unchanged core's native and parity tests.

Earlier figures in the README Results section (`sigvision.experiment --quick --require-cpp`) and in the estimation report were not re-run in this validation. The combined `--require-cpp --estimation` command has not been run.

## Documentation

[Technical guide and current validation](DOCUMENTATION.md) · [Code map](CODE_MAP.md) · [Walkthrough](EXERCISES.md) · [Source provenance](UPSTREAM.md)

[Historical and supporting records](HISTORY.md) retain earlier reports and validation records. Earlier published versions remain available through Git history.
