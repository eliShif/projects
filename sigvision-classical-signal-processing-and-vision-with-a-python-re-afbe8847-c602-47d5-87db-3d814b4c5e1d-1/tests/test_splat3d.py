"""Tests for sigvision.splat3d (differentiable Gaussian splatting on synthetic scenes).

Camera geometry, view splits, scene generation, PSNR and config validation are
NumPy-only and always run. Rendering, gradients, fitting, the experiment and the
CLI need PyTorch and are skipped cleanly when it is not installed.
"""

import contextlib
import io
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from sigvision import splat3d
from sigvision.learned import TorchUnavailable
from sigvision.splat3d import (
    BLUR,
    Camera,
    FitConfig,
    GaussianScene,
    View,
    check_disjoint_views,
    focal_from_fov,
    look_at,
    min_angle_deg,
    project_points,
    psnr,
    random_gaussian_scene,
    ring_cameras,
    split_psnr,
    split_view_indices,
)

HAVE_TORCH = splat3d.torch_available()


def _axis_camera(size=33, focal=20.0):
    """Camera on the -y axis at distance 4 looking at the origin; world +z is image up."""
    return look_at((0.0, -4.0, 0.0), (0.0, 0.0, 0.0), focal, size, size)


def _elevation(cam):
    c = cam.center
    return math.asin(c[2] / np.linalg.norm(c))


class CameraTests(unittest.TestCase):
    def test_look_at_builds_proper_rotation_and_centre(self):
        eye = np.array([1.0, -3.0, 0.5])
        target = np.array([0.2, 0.1, -0.1])
        cam = look_at(eye, target, 25.0, 32, 24)
        np.testing.assert_allclose(cam.rotation @ cam.rotation.T, np.eye(3), atol=1e-12)
        self.assertAlmostEqual(float(np.linalg.det(cam.rotation)), 1.0, places=12)
        np.testing.assert_allclose(cam.center, eye, atol=1e-12)
        uv, depth = project_points(target, cam)
        np.testing.assert_allclose(uv[0], [15.5, 11.5], atol=1e-12)  # principal point
        self.assertAlmostEqual(float(depth[0]), float(np.linalg.norm(target - eye)), places=12)

    def test_axis_camera_projection_matches_pinhole_formula(self):
        cam = _axis_camera(size=32, focal=30.0)
        uv, depth = project_points([[0.5, 0.0, 0.25]], cam)
        # x_cam = 0.5, y_cam = -0.25 (world up is image up), z_cam = 4
        np.testing.assert_allclose(uv[0], [30 * 0.5 / 4 + 15.5, 30 * -0.25 / 4 + 15.5], atol=1e-12)
        self.assertAlmostEqual(float(depth[0]), 4.0, places=12)

    def test_project_points_rejects_points_behind_camera_and_bad_shapes(self):
        cam = _axis_camera()
        for bad in ([0.0, -6.0, 0.0], [0.0, -4.0, 0.0]):
            with self.subTest(point=bad), self.assertRaises(ValueError):
                project_points(bad, cam)
        for bad in (np.zeros((0, 3)), np.zeros((2, 2)), [[0.0, np.nan, 0.0]]):
            with self.subTest(points=bad), self.assertRaises(ValueError):
                project_points(bad, cam)

    def test_camera_and_look_at_reject_invalid_input(self):
        with self.assertRaises(ValueError):
            Camera(2.0 * np.eye(3), np.zeros(3), 10.0, 8, 8)  # not orthonormal
        with self.assertRaises(ValueError):
            Camera(np.diag([1.0, 1.0, -1.0]), np.zeros(3), 10.0, 8, 8)  # reflection
        for kwargs in ({"focal": 0.0}, {"focal": float("nan")}, {"width": 0}, {"height": 2.5}):
            args = {"focal": 10.0, "width": 8, "height": 8, **kwargs}
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Camera(np.eye(3), np.zeros(3), **args)
        with self.assertRaises(ValueError):
            look_at((1.0, 2.0, 3.0), (1.0, 2.0, 3.0), 10.0, 8, 8)
        with self.assertRaises(ValueError):
            look_at((0.0, 0.0, 4.0), (0.0, 0.0, 0.0), 10.0, 8, 8)  # up parallel to view

    def test_focal_from_fov(self):
        self.assertAlmostEqual(focal_from_fov(32, 90.0), 16.0, places=12)
        for bad in ((32, 0.0), (32, 180.0), (0, 60.0)):
            with self.subTest(args=bad), self.assertRaises(ValueError):
                focal_from_fov(*bad)


class RingAndSplitTests(unittest.TestCase):
    def test_ring_cameras_look_at_origin(self):
        cams = ring_cameras(24, 32)
        self.assertEqual(len(cams), 24)
        for i, cam in enumerate(cams):
            self.assertAlmostEqual(float(np.linalg.norm(cam.center)), splat3d.CAMERA_RADIUS, places=12)
            uv, depth = project_points([0.0, 0.0, 0.0], cam)
            np.testing.assert_allclose(uv[0], [15.5, 15.5], atol=1e-9)
            az = math.degrees(math.atan2(cam.center[1], cam.center[0])) % 360.0
            self.assertAlmostEqual(az, 15.0 * i, places=9)

    def test_split_is_disjoint_interleaved_and_covers_all_views(self):
        n = 24
        idx = split_view_indices(n)
        train, val, test = set(idx["train"]), set(idx["val"]), set(idx["test"])
        self.assertEqual((len(train), len(val), len(test)), (12, 6, 6))
        self.assertFalse(train & val or train & test or val & test)
        self.assertEqual(train | val | test, set(range(n)))
        for i in val | test:
            self.assertIn((i - 1) % n, train)
            self.assertIn((i + 1) % n, train)
        cams = ring_cameras(n, 32)
        for a, b in (("train", "val"), ("train", "test"), ("val", "test")):
            check_disjoint_views([cams[i] for i in idx[a]], [cams[i] for i in idx[b]])
        angle = min_angle_deg([cams[i] for i in idx["train"]], [cams[i] for i in idx["test"]])
        self.assertTrue(10.0 < angle < 20.0, angle)

    def test_held_out_elevation_lies_between_training_neighbours(self):
        n = 24
        cams = ring_cameras(n, 32)
        idx = split_view_indices(n)
        for i in idx["val"] + idx["test"]:
            lo, hi = sorted((_elevation(cams[(i - 1) % n]), _elevation(cams[(i + 1) % n])))
            self.assertTrue(lo - 1e-12 <= _elevation(cams[i]) <= hi + 1e-12, i)

    def test_split_and_ring_reject_invalid_settings(self):
        with self.assertRaises(ValueError):
            split_view_indices(3)
        with self.assertRaises(ValueError):
            ring_cameras(3, 32)
        with self.assertRaises(ValueError):
            ring_cameras(8, 2)
        with self.assertRaises(ValueError):
            ring_cameras(8, 32, elevation_amplitude=1.5)
        with self.assertRaises(ValueError):
            ring_cameras(8, 32, radius=0.0)

    def test_check_disjoint_views_detects_shared_camera(self):
        cams = ring_cameras(8, 16)
        check_disjoint_views(cams[:4], cams[4:])
        with self.assertRaises(ValueError):
            check_disjoint_views(cams[:4], [cams[5], cams[2]])
        with self.assertRaises(ValueError):
            min_angle_deg([], cams)


class SceneAndMetricTests(unittest.TestCase):
    def test_random_scene_ranges_and_seeding(self):
        scene = random_gaussian_scene(50, seed=4)
        self.assertEqual(len(scene), 50)
        self.assertTrue(np.all(np.abs(scene.means) <= splat3d.SCENE_EXTENT))
        lo, hi = splat3d.GT_SCALE_RANGE
        self.assertTrue(np.all((scene.scales >= lo) & (scene.scales <= hi)))
        lo, hi = splat3d.GT_OPACITY_RANGE
        self.assertTrue(np.all((scene.opacities >= lo) & (scene.opacities <= hi)))
        self.assertTrue(np.all((scene.colors >= 0) & (scene.colors <= 1)))
        again = random_gaussian_scene(50, seed=4)
        np.testing.assert_array_equal(scene.means, again.means)
        other = random_gaussian_scene(50, seed=5)
        self.assertFalse(np.allclose(scene.means, other.means))

    def test_scene_validation(self):
        with self.assertRaises(ValueError):
            random_gaussian_scene(0, seed=0)
        with self.assertRaises(ValueError):
            random_gaussian_scene(3, seed=-1)
        with self.assertRaises(ValueError):
            random_gaussian_scene(3, seed=0, opacity_range=(0.5, 1.5))
        good = dict(means=np.zeros((2, 3)), scales=np.ones(2), colors=np.ones((2, 3)), opacities=np.ones(2))
        GaussianScene(**good)
        for key, value in (
            ("means", np.zeros(3)),
            ("scales", np.ones(3)),
            ("scales", np.array([1.0, -1.0])),
            ("colors", np.full((2, 3), 1.5)),
            ("opacities", np.array([0.5, np.nan])),
        ):
            with self.subTest(field=key), self.assertRaises(ValueError):
                GaussianScene(**{**good, key: value})

    def test_psnr_known_values_and_failures(self):
        target = np.full((4, 4, 3), 0.1)
        self.assertAlmostEqual(psnr(np.zeros((4, 4, 3)), target), 20.0, places=10)
        self.assertEqual(psnr(target, target), math.inf)
        pooled = split_psnr([np.zeros((2, 2, 3)), np.zeros((2, 2, 3))],
                            [np.full((2, 2, 3), 0.1), np.full((2, 2, 3), 0.3)])
        self.assertAlmostEqual(pooled, 10.0 * math.log10(1.0 / 0.05), places=10)
        with self.assertRaises(ValueError):
            psnr(np.zeros((4, 4, 3)), np.zeros((4, 3, 3)))
        with self.assertRaises(ValueError):
            psnr(np.full((2, 2, 3), np.nan), np.zeros((2, 2, 3)))
        with self.assertRaises(ValueError):
            split_psnr([np.zeros((2, 2, 3))], [])
        with self.assertRaises(ValueError):
            split_psnr([], [])

    def test_view_validates_image_shape(self):
        cam = look_at((0.0, -4.0, 0.0), (0.0, 0.0, 0.0), 10.0, 16, 12)
        View(cam, np.zeros((12, 16, 3)))
        with self.assertRaises(ValueError):
            View(cam, np.zeros((16, 16, 3)))
        with self.assertRaises(ValueError):
            View(cam, np.full((12, 16, 3), np.inf))

    def test_fit_config_rejects_invalid_fields(self):
        FitConfig()
        for bad in (
            {"n_gaussians": 0},
            {"iterations": 0},
            {"eval_every": 0},
            {"lr_means": 0.0},
            {"lr_other": float("nan")},
            {"init_scale": -0.1},
            {"init_extent": 0.0},
            {"init_opacity": 1.0},
            {"seed": -1},
            {"iterations": True},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                FitConfig(**bad)


class WithoutTorchTests(unittest.TestCase):
    def test_cli_exits_3_when_torch_missing(self):
        err = io.StringIO()
        with mock.patch.object(splat3d, "torch", None), contextlib.redirect_stderr(err):
            self.assertEqual(splat3d.main(["--quick"]), 3)
        self.assertIn("PyTorch is not installed", err.getvalue())

    def test_torch_functions_raise_clear_error_when_missing(self):
        with mock.patch.object(splat3d, "torch", None):
            with self.assertRaises(TorchUnavailable):
                splat3d.render(None, None, None, None, _axis_camera())
            with self.assertRaises(TorchUnavailable):
                splat3d.build_splat_dataset(0, 8, 4, 1)
            with self.assertRaises(TorchUnavailable):
                splat3d.run_splat_experiment(image_size=8, n_views=4, n_gt=1, iterations=1)


@unittest.skipUnless(HAVE_TORCH, "PyTorch not installed (pip install -r requirements-learned.txt)")
class TorchRenderTests(unittest.TestCase):
    def _t(self, values):
        import torch

        return torch.tensor(values, dtype=torch.float64)

    def test_projection_matches_numpy_and_ewa_jacobian(self):
        cam = ring_cameras(8, 32)[1]
        p = np.array([0.3, -0.2, 0.5])
        s = 0.25
        uv, cov, depth = splat3d.project_gaussians(self._t([p.tolist()]), self._t([s]), cam)
        uv_np, depth_np = project_points(p, cam)
        np.testing.assert_allclose(uv.numpy()[0], uv_np[0], atol=1e-10)
        self.assertAlmostEqual(float(depth[0]), float(depth_np[0]), places=10)
        h = 1e-5
        jac = np.zeros((2, 3))
        for k in range(3):
            e = np.zeros(3)
            e[k] = h
            jac[:, k] = (project_points(p + e, cam)[0][0] - project_points(p - e, cam)[0][0]) / (2 * h)
        expected = s * s * jac @ jac.T + BLUR * np.eye(2)
        np.testing.assert_allclose(cov.numpy()[0], expected, rtol=1e-6, atol=1e-6)

    def test_single_gaussian_matches_analytic_profile(self):
        cam = _axis_camera(size=33, focal=20.0)
        colour = np.array([1.0, 0.5, 0.25])
        bg = np.array([0.1, 0.2, 0.3])
        img = splat3d.render(
            self._t([[0.0, 0.0, 0.0]]), self._t([0.4]), self._t([colour.tolist()]), self._t([0.8]), cam, bg
        ).numpy()
        self.assertEqual(img.shape, (33, 33, 3))
        var = 0.4**2 * 20.0**2 / 4.0**2 + BLUR  # screen-space variance on the optical axis
        np.testing.assert_allclose(img[16, 16], 0.8 * colour + 0.2 * bg, atol=1e-12)
        a3 = 0.8 * math.exp(-0.5 * 9.0 / var)
        np.testing.assert_allclose(img[16, 19], a3 * colour + (1 - a3) * bg, atol=1e-12)
        np.testing.assert_allclose(img[13, 16], a3 * colour + (1 - a3) * bg, atol=1e-12)
        np.testing.assert_allclose(img[0, 0], bg, atol=1e-12)

    def test_depth_order_and_input_order_invariance(self):
        cam = _axis_camera(size=17, focal=10.0)
        means = [[0.0, 0.0, 0.0], [0.0, 1.0, 0.0]]  # depths 4 (front) and 5 (back)
        colours = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]
        opac = [0.6, 0.7]
        a = splat3d.render(self._t(means), self._t([0.3, 0.3]), self._t(colours), self._t(opac), cam).numpy()
        np.testing.assert_allclose(a[8, 8], [0.6, 0.0, 0.4 * 0.7], atol=1e-12)
        b = splat3d.render(
            self._t(means[::-1]), self._t([0.3, 0.3]), self._t(colours[::-1]), self._t(opac[::-1]), cam
        ).numpy()
        np.testing.assert_allclose(a, b, atol=1e-14)

    def test_gaussian_behind_camera_is_not_rendered(self):
        cam = _axis_camera(size=17, focal=10.0)
        front = splat3d.render(
            self._t([[0.0, 0.0, 0.0]]), self._t([0.3]), self._t([[0.2, 0.9, 0.4]]), self._t([0.9]), cam
        ).numpy()
        both = splat3d.render(
            self._t([[0.0, 0.0, 0.0], [0.0, -6.0, 0.0]]),
            self._t([0.3, 0.3]),
            self._t([[0.2, 0.9, 0.4], [1.0, 1.0, 1.0]]),
            self._t([0.9, 0.9]),
            cam,
        ).numpy()
        np.testing.assert_allclose(both, front, atol=1e-14)

    def test_render_gradients_match_finite_differences(self):
        import torch

        cam = look_at((0.0, -4.0, 0.0), (0.0, 0.0, 0.0), 8.0, 8, 8)
        inputs = (
            self._t([[0.1, 0.2, 0.05], [-0.2, 0.5, -0.1]]).requires_grad_(True),
            self._t([0.4, 0.5]).requires_grad_(True),
            self._t([[0.9, 0.2, 0.1], [0.1, 0.6, 0.8]]).requires_grad_(True),
            self._t([0.4, 0.5]).requires_grad_(True),
        )
        self.assertTrue(
            torch.autograd.gradcheck(
                lambda m, s, c, o: splat3d.render(m, s, c, o, cam, (0.1, 0.1, 0.1)),
                inputs,
                eps=1e-6,
                atol=1e-5,
            )
        )

    def test_render_rejects_invalid_parameters(self):
        import torch

        cam = _axis_camera(size=9, focal=5.0)
        good = (self._t([[0.0, 0.0, 0.0]]), self._t([0.3]), self._t([[0.5, 0.5, 0.5]]), self._t([0.5]))
        splat3d.render(*good, cam)
        bad_cases = {
            "means shape": (self._t([[0.0, 0.0]]),) + good[1:],
            "scales length": (good[0], self._t([0.3, 0.3])) + good[2:],
            "negative scale": (good[0], self._t([-0.3])) + good[2:],
            "opacity > 1": good[:3] + (self._t([1.5]),),
            "nan mean": (self._t([[np.nan, 0.0, 0.0]]),) + good[1:],
            "mixed dtype": (good[0].to(torch.float32),) + good[1:],
            "numpy input": (np.zeros((1, 3)),) + good[1:],
        }
        for name, args in bad_cases.items():
            with self.subTest(case=name), self.assertRaises(ValueError):
                splat3d.render(*args, cam)
        with self.assertRaises(ValueError):
            splat3d.render(*good, cam, background=(0.0, 0.0))

    def test_prune_keeps_most_opaque_gaussians(self):
        import torch

        rng = np.random.default_rng(0)
        means = self._t(rng.uniform(-0.5, 0.5, (4, 3)))
        scales = self._t([0.3] * 4)
        colours = self._t(rng.uniform(0, 1, (4, 3)))
        opac = self._t([0.2, 0.9, 0.5, 0.7])
        pm, ps, pc, po = splat3d.prune_by_opacity(means, scales, colours, opac, 2)
        np.testing.assert_allclose(po.numpy(), [0.9, 0.7])
        np.testing.assert_allclose(pm.numpy(), means.numpy()[[1, 3]])
        np.testing.assert_allclose(pc.numpy(), colours.numpy()[[1, 3]])
        cam = _axis_camera(size=12, focal=10.0)
        full = splat3d.prune_by_opacity(means, scales, colours, opac, 4)
        self.assertTrue(torch.equal(splat3d.render(*full, cam), splat3d.render(means, scales, colours, opac, cam)))
        for bad in (0, 5, True):
            with self.subTest(keep=bad), self.assertRaises(ValueError):
                splat3d.prune_by_opacity(means, scales, colours, opac, bad)

    def test_ground_truth_parameters_reproduce_target_images(self):
        data = splat3d.build_splat_dataset(3, 16, 8, 4)
        self.assertEqual((len(data.train), len(data.val), len(data.test)), (4, 2, 2))
        gt = data.scene.tensors()
        self.assertEqual(splat3d.views_psnr(gt, data.test), math.inf)
        for v in data.train + data.val + data.test:
            self.assertEqual(v.image.shape, (16, 16, 3))
            self.assertTrue(np.all((v.image >= 0) & (v.image <= 1)))
            self.assertGreater(float(v.image.max()), 0.0)  # something is visible


@unittest.skipUnless(HAVE_TORCH, "PyTorch not installed (pip install -r requirements-learned.txt)")
class TorchFitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = splat3d.build_splat_dataset(3, 16, 8, 4)
        cls.cfg = FitConfig(n_gaussians=8, iterations=40, eval_every=10, seed=0)
        cls.result = splat3d.fit_splats(cls.data.train, cls.data.val, cls.cfg)

    def test_history_schedule_and_training_improvement(self):
        hist = self.result.history
        self.assertEqual([h["iteration"] for h in hist], [0, 10, 20, 30, 40])
        self.assertGreater(max(h["train_psnr"] for h in hist[1:]), hist[0]["train_psnr"])

    def test_selected_iteration_is_best_on_validation_and_restored(self):
        hist = self.result.history
        best_val = max(h["val_psnr"] for h in hist)
        first_best = next(h for h in hist if h["val_psnr"] == best_val)
        self.assertEqual(self.result.best_iteration, first_best["iteration"])
        self.assertGreaterEqual(best_val, hist[0]["val_psnr"])
        restored = splat3d.views_psnr(self.result.params.activated(detach=True), self.data.val)
        self.assertAlmostEqual(restored, first_best["val_psnr"], places=9)

    def test_init_state_matches_seeded_initialisation(self):
        init = splat3d.SplatParams.random_init(8, 0, splat3d.SCENE_EXTENT, 0.2, 0.5)
        np.testing.assert_array_equal(self.result.init_state["means"].numpy(), init.means.detach().numpy())
        other = splat3d.SplatParams.random_init(8, 1, splat3d.SCENE_EXTENT, 0.2, 0.5)
        self.assertFalse(np.allclose(other.means.detach().numpy(), init.means.detach().numpy()))

    def test_fit_is_reproducible_for_a_seed(self):
        cfg = FitConfig(n_gaussians=6, iterations=6, eval_every=3, seed=5)
        a = splat3d.fit_splats(self.data.train, self.data.val, cfg)
        b = splat3d.fit_splats(self.data.train, self.data.val, cfg)
        for ha, hb in zip(a.history, b.history):
            self.assertAlmostEqual(ha["train_psnr"], hb["train_psnr"], places=6)
            self.assertAlmostEqual(ha["val_psnr"], hb["val_psnr"], places=6)

    def test_fit_rejects_leaking_or_empty_views(self):
        cfg = FitConfig(n_gaussians=2, iterations=1)
        with self.assertRaises(ValueError):
            splat3d.fit_splats(self.data.train, [self.data.train[0]], cfg)
        with self.assertRaises(ValueError):
            splat3d.fit_splats([], self.data.val, cfg)
        with self.assertRaises(ValueError):
            splat3d.fit_splats(self.data.train, [], cfg)

    def test_experiment_report_is_consistent(self):
        report = splat3d.run_splat_experiment(
            seed=1, image_size=16, n_views=8, n_gt=4, n_gaussians=8,
            iterations=20, eval_every=10, keep_fractions=(1.0, 0.5),
        )
        self.assertEqual(report["dataset"]["views"], {"train": 4, "val": 2, "test": 2})
        self.assertGreater(report["dataset"]["min_angle_to_train_deg"]["test"], 0.0)
        iters = [h["iteration"] for h in report["fit"]["history"]]
        self.assertEqual(iters, [0, 10, 20])
        self.assertIn(report["fit"]["best_iteration"], iters)
        for key in ("fitted", "init_no_optimisation", "mean_training_colour"):
            for split in ("train", "val", "test"):
                self.assertTrue(math.isfinite(report["psnr_db"][key][split]), (key, split))
        pruning = report["pruning"]
        self.assertEqual([row["gaussians"] for row in pruning], [8, 4])
        self.assertAlmostEqual(pruning[0]["test_psnr"], report["psnr_db"]["fitted"]["test"], places=9)
        for row in pruning:
            self.assertTrue(0.0 < row["render_p50_us"] <= row["render_p95_us"])
        json.dumps(report, default=float)

    def test_experiment_rejects_invalid_settings(self):
        for kwargs in (
            {"keep_fractions": ()},
            {"keep_fractions": (0.0,)},
            {"keep_fractions": (1.5,)},
            {"image_size": 2},
            {"n_views": 3},
            {"seed": -1},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                splat3d.run_splat_experiment(**{"iterations": 1, **kwargs})

    def test_cli_tiny_run_writes_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "splat.json"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = splat3d.main(
                    [
                        "--image-size", "16", "--views", "8", "--gt-gaussians", "4",
                        "--gaussians", "8", "--iterations", "10", "--eval-every", "5",
                        "--seed", "2", "--json", str(out_json), "--quiet",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("== PSNR in dB", buf.getvalue())
            report = json.loads(out_json.read_text())
            self.assertEqual(report["fit"]["config"]["n_gaussians"], 8)
            self.assertEqual(len(report["pruning"]), len(splat3d.KEEP_FRACTIONS))

    def test_cli_rejects_invalid_sizes(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(splat3d.main(["--image-size", "2", "--quiet"]), 2)
            self.assertEqual(splat3d.main(["--views", "3", "--quiet"]), 2)
            self.assertEqual(splat3d.main(["--seed", "-1", "--quiet"]), 2)
        self.assertIn("error:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
