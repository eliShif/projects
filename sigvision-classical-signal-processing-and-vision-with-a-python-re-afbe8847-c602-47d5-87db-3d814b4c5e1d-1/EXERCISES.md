# Exercises

These exercises are for studying and extending the project. Run the test suite
before and after each change.

## Walkthrough

1. Read `sigvision/spectral.py:fft_radix2` and `cpp/src/sigcore.cpp:fft_radix2`
   side by side. Identify the bit-reversal step and the butterfly loop in each.
2. Trace `detect_tones` for a two-tone signal: window, FFT, power spectrum,
   `cfar_alpha`, `cfar_ca_detect`. Print the intermediate arrays in a scratch script.
3. Follow one CFAR call through `cpp_bridge.cfar_payload`, `build/sigcore cfar`
   (`read_cfar` / `run_cfar` in `cpp/src/main.cpp`) and back to NumPy.
4. Run `.venv/bin/python -m sigvision.experiment --quick --require-cpp` and map each
   printed section to the function in `experiment.py` that produced it.

## Questions

1. Why does the Hann window reduce leakage compared with a rectangular window, and
   what does it cost in main-lobe width? Which test demonstrates the benefit?
2. `cfar_alpha` assumes exponentially distributed noise power. Which step of the
   pipeline makes that assumption reasonable for a windowed FFT of white noise?
   What changes for heavy-tailed noise?
3. Why do guard cells matter when two targets are adjacent? Which unit test
   shows masking without them?
4. At the array edges the training window is truncated. How does this change the
   effective false-alarm rate, and how could the multiplier be adapted per cell?
5. Why is CFAR parity exact while FFT parity needs a tolerance? What in the build
   flags (`-ffp-contract=off`) and the code (prefix-sum order) supports this?
6. Why does Harris give a negative response along an edge and a positive one at a
   corner? Relate this to the eigenvalues of the structure tensor.
7. The C++ `bench` command excludes process start-up and text parsing. What would
   the numbers look like if each call went through `CppCore.fft` instead, and why?
8. Python memory uses `tracemalloc` while C++ uses peak RSS. What does each
   include, and why can the two not be compared directly?

## Change exercises

1. **Inverse FFT:** add `ifft_radix2` in Python and C++ (conjugate trick or
   reversed twiddles), a round-trip test in both, and a parity test.
2. **OS-CFAR:** implement ordered-statistic CFAR (k-th smallest training cell) in
   Python, compare its false-alarm behaviour with CA-CFAR on noise containing a
   second strong target in the training window.
3. **Sub-bin frequency estimate:** add parabolic interpolation around each
   detected bin and test the estimate error for off-grid tones.
4. **Separable convolution:** exploit that Sobel kernels are outer products to
   implement `conv2d_separable`; assert equality with `conv2d` and compare latency.
5. **Rotated scenes:** extend `make_scene` with a rotated rectangle and decide
   how the Harris pipeline and the metric tolerance should change.
6. **Border handling:** add reflect padding as an option to `conv2d` in Python
   and C++, with parity tests for both modes.
7. **Non-power-of-two FFT:** add Bluestein or a mixed-radix path and relax the
   length check, keeping the failure tests for invalid lengths that remain invalid.
8. **Benchmark hygiene:** add a warm-up/outlier policy to `time_calls_us` and the
   C++ `bench`, keeping their percentile definitions identical.

## Estimation extension

### Walkthrough

1. Read `monte_carlo_noise_estimator` and `noise_estimator_theory` side by side, then
   run `.venv/bin/python -m sigvision.estimation --quick` and match each printed
   bias/variance/RMSE pair to its analytic value.
2. Trace `estimate_tone_frequency`: Hann `power_spectrum`, peak search, `_interpolate_bin`.
   Print the three log-power samples around the peak for a tone at 40.3 Hz.
3. Follow `kalman_cv_filter` for one step (predict, innovation covariance, gain,
   Joseph update) and compare the matrices with `_cv_matrices`.
4. Run `.venv/bin/python -m sigvision.experiment --quick --require-cpp --estimation`
   and locate where the estimation section is appended in `main`.

### Questions

1. Why is the maximum-likelihood variance estimator biased by `-sigma^2 / n` when the
   mean is unknown, and which test checks the sign and size of that bias?
2. Why does the training-cell average in CA-CFAR have a relative standard deviation of
   `1 / sqrt(2 * num_train)`, and how does that spread affect the realised threshold?
3. Which effects keep the tone-frequency RMSE above the Cramer-Rao bound at high SNR?
   How would a different window or interpolation formula change the bias?
4. What does a mean NEES near the state dimension indicate, and why does the matched
   test fail to say anything about real target motion?
5. In the mismatched run the filter underestimates process noise. What happens to the
   covariance, the gain and the NEES?

### Change exercises

1. **Bias correction:** measure the bias of the parabolic estimator as a function of the
   fractional bin offset and add a correction table; add a test that the corrected
   error is smaller.
2. **Other interpolators:** compare interpolation on magnitude, log-magnitude and
   Jacobsen's complex-ratio estimator for the same Monte Carlo setup.
3. **Mean-estimate error:** add an estimator for the mean of noisy data and report
   its variance against `sigma^2 / n`.
4. **Adaptive noise:** estimate the measurement noise from innovations and feed it
   back into the filter; test it on a track with a wrong initial `meas_std`.
5. **Consistency band:** replace the loose NEES interval in the tests with a
   chi-square confidence interval for the number of runs and steps used.
6. **C++ port:** port the Kalman filter to `cpp/` with a native test and a parity
   test against `kalman_cv_filter`.

## Learned corner detection extension

### Walkthrough

1. Read `build_dataset` and `build_split` in `sigvision/learned.py`. Follow how
   `SeedSequence.spawn` separates the splits and how `layout_key` rejects duplicates. Then
   print `build_dataset(0, 20, 5, 5).summary()`.
2. Plot (or print) one scene, its `corner_heatmap` and the result of `augment` with
   `max_noise=0`, and check that the heat-map peaks sit on the rotated rectangle corners.
3. Step through one epoch of `train_model`: batch assembly, augmentation, loss with
   `pos_weight`, validation decoding and the checkpoint rule in `_selection_key`.
4. Run `.venv/bin/python -m sigvision.learned --quick --json report.json` and map each
   printed block to `print_learned_report` and the matching keys in the JSON report.

### Questions

1. Why is the network fully convolutional, and what does its 11x11 px receptive field
   imply for rectangles smaller or larger than that?
2. Why is `pos_weight` needed for this target, and how would precision and recall move if
   it were raised to 20?
3. Why are the decoding threshold and the Harris `rel_threshold` chosen on validation
   rather than on the test split? What would tuning on test hide?
4. The augmented model also sees extra noise. How would you separate the effect of the
   geometric transforms from the effect of the noise in the ablation?
5. `evaluate` counts every detection near a true corner as a true positive. Construct a
   case where this inflates precision, and describe a one-to-one matching that would not.
6. Which slice in `failure_slices` would you expect to reveal a contrast-dependent miss,
   and why does it report recall only?

### Change exercises

1. **One-to-one matching:** add Hungarian or greedy one-to-one assignment to the metric,
   keep `match_points` for the existing code, and test a case with two detections on one corner.
2. **Multi-seed report:** run `run_learned_experiment` over several seeds and report the
   mean and spread of test F1 for the CNN, the ablation and Harris.
3. **Harder scenes:** add rotated, touching or overlapping rectangles to `random_rects`
   and record which slices degrade first for each detector.
4. **Augmentation split:** add `--aug-geometric-only` and `--aug-noise-only` modes and
   compare them with the current ablation on the same seed.
5. **Sub-pixel corners:** add an offset-regression head and score the localisation error
   against `rect_corners`.
6. **Deployment path:** export the selected checkpoint to TorchScript or ONNX, measure CPU
   inference latency with `perf.time_calls_us`, and decide which layers could move to the
   C++ core (`conv2d` already exists there).

## Differentiable Gaussian splatting extension

### Walkthrough

1. Read `look_at` and `project_points` in `sigvision/splat3d.py`. Build a camera at
   `(0, -4, 0)` looking at the origin, project a few points by hand, and compare the result
   with `test_axis_camera_projection_matches_pinhole_formula`.
2. Read `project_gaussians` and derive `J J^T` for the pinhole projection on paper. Check
   that the off-diagonal term vanishes on the optical axis and grows towards the image border.
3. Step through `render` for two Gaussians: per-pixel alpha, the depth sort, `cumprod`
   transmittance and the background term. Reproduce the centre pixel of
   `test_depth_order_and_input_order_invariance` by hand.
4. Run `.venv/bin/python -m sigvision.splat3d --quick --json splat.json` and map each printed
   block to `print_splat_report` and to the keys in the JSON report. Compare the training,
   validation and test PSNR at the selected iteration.

### Questions

1. Why does the 2-D covariance of an isotropic Gaussian not depend on the camera rotation,
   and what changes for an anisotropic Gaussian with its own rotation?
2. What does the `blur` term (0.3 px^2) do for aliasing and for the invertibility of the
   covariance? What would happen to tiny Gaussians without it?
3. Sorting by centre depth is not exact when Gaussians overlap in depth. Construct two
   Gaussians for which the per-pixel order differs from the centre order.
4. Why are the parameters stored as `log_scale` and logits rather than directly? What would
   Adam do to a raw opacity near 0 or 1?
5. The held-out views sit between training views. Which failure modes of reconstruction
   would this split hide, and how would you design a harder split?
6. Why is the mean-training-colour image a useful lower baseline, and why is the
   un-optimised initialisation a second, different one?
7. Opacity pruning removes Gaussians, but render time also depends on image size. Which term
   dominates the dense renderer's cost, and how does a tile-based rasteriser change it?

### Change exercises

1. **Anisotropic Gaussians:** add a per-Gaussian quaternion and three scales, build
   `Sigma = R S S^T R^T`, and project it with `J W Sigma W^T J^T`. Extend the
   finite-difference covariance test to the anisotropic case.
2. **View-dependent colour:** replace the constant colour with degree-1 spherical harmonics
   and add a scene whose colour depends on the viewing direction.
3. **Densification:** split or clone Gaussians with large positional gradients every k
   iterations, and compare the test PSNR and Gaussian count with the fixed-count fit on the
   same seed.
4. **Tile-based rendering:** bin Gaussians into 8x8 pixel tiles by their 3-sigma footprint,
   render only the Gaussians of each tile, assert equality with `render` and compare times
   with `perf.time_calls_us`.
5. **Pose noise:** perturb the training camera poses, measure the drop in test PSNR, and try
   optimising a small pose correction jointly with the Gaussians.
6. **More metrics:** add SSIM next to PSNR, and report the matching error between fitted and
   ground-truth Gaussian centres (for example with Hungarian assignment).
7. **Multi-seed report:** repeat `run_splat_experiment` over several seeds and report the
   mean and spread of test PSNR for the fitted model and both baselines.
