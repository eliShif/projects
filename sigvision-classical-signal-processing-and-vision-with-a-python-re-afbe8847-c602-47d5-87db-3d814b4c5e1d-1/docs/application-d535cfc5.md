# Differentiable Gaussian splatting extension (`sigvision/splat3d.py`)

This extension adds a small 3D reconstruction component to sigvision. A seeded synthetic
scene made of isotropic, coloured 3D Gaussians is rendered from known pinhole cameras on a
ring. A new set of Gaussians is then fitted from a random initialisation to the training
views by gradient descent through a differentiable splatting renderer written in PyTorch.
The fitted model is scored by PSNR on held-out camera views, with the number of iterations
selected on separate validation views. It is a CPU-only teaching prototype of the rendering
model used by 3D Gaussian Splatting, not an implementation of the full method.

Existing source files, tests and documentation lines are unchanged. The module reuses
`learned.TorchUnavailable` and `learned._require_int` (the same optional-PyTorch pattern)
and `perf.time_calls_us` (nearest-rank p50/p95) for render timing. PyTorch comes from the
existing optional `requirements-learned.txt`, so no new dependency is introduced.

## Setup and run

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install -r requirements-learned.txt   # CPU-only PyTorch wheels
make build                                          # C++ core, used by the existing parity tests
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m sigvision.splat3d --quick
```

Useful options: `--seed N`, `--json splat.json`, `--quiet` (no per-evaluation lines),
`--image-size`, `--views`, `--gt-gaussians`, `--gaussians`, `--iterations` and
`--eval-every` to override the run size. `--quick` uses 32x32 images, 24 cameras
(12 train / 6 validation / 6 test), 24 ground-truth Gaussians, 48 fitted Gaussians and
300 Adam iterations with validation every 25 iterations. Without `--quick` the defaults are
48x48 images, 36 cameras, 32 ground-truth Gaussians, 96 fitted Gaussians and 800 iterations.

Exit codes: 0 on success, 2 for invalid sizes or seed, 3 when PyTorch is not installed.
Without PyTorch, the NumPy-only tests in `tests/test_splat3d.py` still run, and the two
PyTorch-dependent test classes are reported as skipped.

## Method

| Step | Implementation | Function |
| --- | --- | --- |
| Ground-truth scene | N isotropic Gaussians: means uniform in [-0.8, 0.8]^3, world-space std 0.12-0.3, RGB colour 0.1-1.0, opacity 0.6-0.95, drawn from `SeedSequence([seed, 0])` | `random_gaussian_scene`, `GaussianScene` |
| Cameras | Pinhole, square pixels, principal point at the image centre, 55 degree horizontal field of view. Cameras sit on a tilted ring of radius 4 (azimuth `2 pi i / n`, elevation `0.35 sin(azimuth)` rad) and look at the origin. Axes: +x right, +y down, +z forward; world +z maps to image up. | `Camera`, `look_at`, `focal_from_fov`, `ring_cameras`, `project_points` |
| View split | Interleaved: `i % 4` in {0, 2} train, 1 validation, 3 test. Every held-out view lies between two training views in azimuth and (for `n` divisible by 4) in elevation. A held-out view that reuses a training camera is rejected. | `split_view_indices`, `check_disjoint_views`, `min_angle_deg` |
| Projection | Mean: `u = f x / z + cx`, `v = f y / z + cy`. Covariance: `s^2 J J^T + 0.3 I` with `J` the Jacobian of the projection at the camera-space mean (local affine/EWA approximation; the rotation cancels for an isotropic Gaussian). The 0.3 px^2 term is a screen-space low-pass that also keeps the covariance invertible. | `project_gaussians` |
| Rendering | Per pixel `alpha_i = min(o_i exp(-0.5 d^T Sigma_i^-1 d), 0.99)`, zero for Gaussians with centre depth <= 0.2. Gaussians are sorted front to back by centre depth and composited: `C = sum_i T_i alpha_i c_i + T_N bg`, `T_i = prod_{j<i} (1 - alpha_j)`. Dense over all pixels and Gaussians (no tiles, no culling). | `render` |
| Parameterisation | Means directly, `exp(log_scale)`, `sigmoid(colour_logit)`, `sigmoid(opacity_logit)`. Initialisation: means uniform in the scene cube from `SeedSequence([seed, 1])` (independent of the ground truth), scale 0.2, grey colour, opacity 0.5. | `SplatParams` |
| Fitting | Adam (lr 0.01 for means, 0.05 for the other parameters) on the mean per-view MSE over all training views. Training and validation PSNR are recorded at iteration 0, every `eval_every` iterations and at the end. The iteration with the best validation PSNR is restored (ties keep the earlier one). Test views are never passed to the fit. | `fit_splats`, `FitConfig` |
| Metric | PSNR in dB for images in [0, 1], computed from the MSE pooled over every pixel of every view in a split. | `psnr`, `split_psnr`, `views_psnr` |
| Baselines | On the same splits: the initialisation without optimisation, and a constant image filled with the mean colour of the training views. | `run_splat_experiment` |
| Efficiency | The fitted Gaussians are pruned to the most opaque 100/75/50/25 %. For each level the CLI reports validation and test PSNR, the smallest opacity kept and the CPU render time of one test view (p50/p95 via `perf.time_calls_us`). | `prune_by_opacity`, `run_splat_experiment` |

## Requirement mapping

| Requirement | What the extension implements | Implementation | Tests |
| --- | --- | --- | --- |
| F1 3D imaging and scene reconstruction with a focus on 3D Gaussian Splatting | Differentiable projection and alpha compositing of 3D Gaussians, fitted from random initialisation to multi-view images and evaluated on held-out views | `sigvision/splat3d.py` (`project_gaussians`, `render`, `SplatParams`, `fit_splats`, `run_splat_experiment`) | `tests/test_splat3d.py` (`TorchRenderTests`, `TorchFitTests`) |
| A2 3D reconstruction / 3D graphics | Pinhole camera model, look-at extrinsics, perspective projection of means and covariances, depth-sorted compositing | `sigvision/splat3d.py` (`Camera`, `look_at`, `ring_cameras`, `project_points`, `project_gaussians`, `render`) | `tests/test_splat3d.py` (`CameraTests`, `RingAndSplitTests`, `TorchRenderTests`) |
| I1 camera projection, differentiable rendering, evaluation on held-out views | Projection checked against the closed-form pinhole formula, covariance checked against a finite-difference Jacobian, render gradients checked with `torch.autograd.gradcheck`, disjoint interleaved view splits with a leakage check, selection on validation and scoring on test | `sigvision/splat3d.py` (`project_points`, `project_gaussians`, `split_view_indices`, `check_disjoint_views`, `fit_splats`) | `tests/test_splat3d.py` (`CameraTests`, `RingAndSplitTests`, `TorchRenderTests.test_render_gradients_match_finite_differences`, `TorchFitTests`) |
| R4 Python and PyTorch | Autograd-based renderer and Adam optimisation loop in PyTorch, NumPy camera geometry, argparse CLI with validated inputs and exit codes | `sigvision/splat3d.py` | `tests/test_splat3d.py` |
| R3 computer vision and deep learning (technical side only) | Gradient-based multi-view reconstruction with PyTorch next to the existing CNN corner detector in `sigvision/learned.py`. This is project code, not research or industry experience. | `sigvision/splat3d.py`, `sigvision/learned.py` | `tests/test_splat3d.py`, `tests/test_learned.py` |
| F2 analysing strengths and weaknesses of methods | Comparison with two baselines on the same held-out views, a pruning trade-off (PSNR vs Gaussian count vs render time), and an explicit list of what this renderer omits compared with 3D Gaussian Splatting | `sigvision/splat3d.py` (`run_splat_experiment`, `prune_by_opacity`), this document | `tests/test_splat3d.py` (`TorchFitTests.test_experiment_report_is_consistent`, `TorchRenderTests.test_prune_keeps_most_opaque_gaussians`) |

## What the tests check

- Camera geometry (NumPy, always run): `look_at` returns a proper rotation whose centre is
  the eye; the target projects to the principal point; a point in front of an axis-aligned
  camera projects to the closed-form pinhole coordinates; ring cameras all sit at radius 4,
  look at the origin and are 15 degrees apart for 24 views; `focal_from_fov(32, 90) = 16`.
- View splits (always run): train/validation/test are disjoint and cover all views; every
  held-out view has training neighbours on both sides; every held-out elevation lies between
  the elevations of its two training neighbours; a shared camera between splits is detected.
- Scenes and metrics (always run): seeded parameter ranges, same-seed equality and different
  seeds giving different scenes; PSNR of a known MSE (0.01 gives 20 dB), `inf` for identical
  images, pooled split PSNR.
- Rendering (PyTorch): projection agrees with the NumPy pinhole projection; the projected
  covariance equals `s^2 J J^T + blur I` with `J` from central finite differences; a single
  on-axis Gaussian reproduces the analytic alpha profile at the centre, 3 px off-centre and at
  the image corner; two Gaussians composite in depth order regardless of input order; a
  Gaussian behind the camera has no effect; `torch.autograd.gradcheck` agrees with finite
  differences for means, scales, colours and opacities; the ground-truth parameters reproduce
  the target images exactly; pruning keeps the most opaque Gaussians and full pruning is a no-op.
- Fitting (PyTorch): validation schedule; training PSNR rises above the initial value on a
  tiny scene; the restored parameters reproduce the validation PSNR recorded for the selected
  iteration; the selected iteration is the first with the best validation PSNR; same-seed
  fits are reproducible; the initial state matches the seeded initialisation.
- Experiment and CLI (PyTorch): split sizes, finite PSNR for the fitted model and both
  baselines, Gaussian counts per pruning level, keep-all pruning equal to the unpruned test
  PSNR, p50 <= p95, JSON serialisation, a tiny CLI run writing JSON.
- Failure paths: non-orthonormal or reflecting rotations, non-positive focal length or image
  size, coincident eye and target, `up` parallel to the viewing direction, invalid field of
  view, points behind the camera, fewer than 4 views, excessive elevation, invalid scene
  ranges and shapes, mismatched or non-finite PSNR inputs, wrong view image shapes, every
  invalid `FitConfig` field, invalid render inputs (shapes, dtype mix, negative scale,
  opacity > 1, NaN, non-tensor input, bad background), invalid prune counts, a validation
  view that reuses a training camera, empty splits, invalid experiment settings, CLI exit code
  2 for invalid sizes or seed and exit code 3 when PyTorch is missing.

The tests do not assert a minimum PSNR on held-out views and do not assert that the fitted
model beats the baselines on test views. Those figures are produced by the CLI.

## Results

Recorded from the latest worker validation: `.venv/bin/python -m sigvision.splat3d --quick`
(exit code 0), default seed, host CPU with 1 thread, and PyTorch 2.15.0+cpu installed from the
CPU-only index. In the same validation, the test suite ran 169 tests with no failures. These
included `TorchRenderTests` and `TorchFitTests`, which were not skipped. `make build` reported
nothing to do, because the existing binary was reused.

Run setup: one seeded synthetic scene of 24 ground-truth Gaussians, 32x32 images, focal
length 30.74 px, and 24 ring cameras split 12/6/6 into train/validation/test. The minimum
angle from a held-out view to its nearest training camera was 14.1 degrees (validation and
test). 48 Gaussians were fitted from random initialisation with 300 Adam iterations, and
validation PSNR was measured every 25 iterations. Fit time was 28.2 s (this run only).

| Model | Train PSNR | Validation PSNR | Test PSNR |
| --- | --- | --- | --- |
| Fitted (selected iteration 300) | 43.33 dB | 42.35 dB | 45.04 dB |
| Initialisation, no optimisation | 19.27 dB | 19.28 dB | 19.26 dB |
| Mean training colour | 13.59 dB | 13.60 dB | 13.59 dB |

Validation PSNR during the fit: 19.28 dB at iteration 0, then 37.25 (100), 41.10 (200),
42.12 (275) and 42.35 (300).

Opacity pruning. The render time is for one test view, p50/p95 over 10 repeats.

| Kept | Gaussians | Min opacity kept | Validation PSNR | Test PSNR | Render p50 / p95 |
| --- | --- | --- | --- | --- | --- |
| 1.00 | 48 | 0.143 | 42.35 dB | 45.04 dB | 2875 / 3584 us |
| 0.75 | 36 | 0.344 | 38.55 dB | 39.46 dB | 1529 / 1600 us |
| 0.50 | 24 | 0.537 | 27.55 dB | 27.91 dB | 1320 / 1355 us |
| 0.25 | 12 | 0.728 | 17.00 dB | 17.01 dB | 1090 / 1154 us |

Reading these figures:

- One seed, one scene and small images, with no confidence intervals. The targets are
  rendered by the same model family that is fitted, so the problem is well-specified and
  easier than real-image reconstruction.
- The selected iteration was the last one, and validation PSNR was still rising, so the
  selection never stopped early and the quick budget may be under-converged. The default
  configuration (48x48 images, 36 cameras, 800 iterations) was not run.
- Test PSNR above train PSNR, with 6 test views and one seed, is a small-sample effect.
  It is not evidence of generalisation.
- The two baselines are lower bounds, not competing reconstruction methods.
- Pruning removes a lot of quality quickly in this scene, while render time falls by less
  than a factor of 3. Timings are host wall-clock figures for a dense renderer, not GPU or
  production latency.

## Limitations

- Synthetic data only: the target images are rendered by the same model that is fitted, from
  a scene of isotropic Gaussians. There is no real photograph, no structure-from-motion
  initialisation, no camera-pose noise, no lens distortion and no exposure or lighting change.
  Good held-out PSNR here would not show anything about real scenes.
- Compared with 3D Gaussian Splatting, this renderer has isotropic Gaussians only (no
  rotation or anisotropic scale), constant RGB colour (no spherical harmonics, so no
  view-dependent appearance), no adaptive densification or splitting, no opacity reset, no
  tile-based rasteriser, no frustum culling beyond a near-plane test, and per-Gaussian rather
  than per-pixel depth sorting. Its cost is dense in pixels times Gaussians.
- CPU only. There is no CUDA, OpenCL or Vulkan code and no GPU measurement. Render times are
  host wall-clock times for one run and one thread configuration, not a performance claim.
- Held-out views are interpolated between training cameras on one ring. Extrapolation to
  far-off viewpoints, sparse-view settings and occlusion-heavy scenes is not tested.
- The number of fitted Gaussians is fixed by the configuration and is not matched to the
  ground-truth count. The fitted Gaussians are not compared one-to-one with the ground-truth
  Gaussians; only image-space PSNR is reported, with no SSIM or LPIPS.
- Iteration selection and pruning-level comparison use the same validation views; the
  selection is not nested. The recorded figures come from one seed, with no multi-seed spread
  or confidence intervals.
- Reproducibility is tested within one machine and one PyTorch build with a tolerance.
  Results may differ across machines, PyTorch versions or thread counts.
- The existing limitations of the project still apply, including those in README.md,
  `docs/application-afbe8847.md`, `docs/application-94735bca.md` and
  `docs/application-a6b2da3f.md`. Earlier figures recorded there are not re-validated by
  this extension.
