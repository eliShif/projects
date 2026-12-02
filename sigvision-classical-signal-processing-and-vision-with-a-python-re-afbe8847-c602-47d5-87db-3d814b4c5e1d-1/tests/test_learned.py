"""Tests for sigvision.learned (CNN corner detection on synthetic scenes).

NumPy-only parts (data splits, leakage checks, targets, augmentation, decoding,
metrics, failure slices, CLI without PyTorch) always run. PyTorch parts are
skipped cleanly when torch is not installed.
"""

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from sigvision import learned
from sigvision.learned import (
    Counts,
    Scene,
    TrainConfig,
    apply_dihedral,
    augment,
    build_dataset,
    build_split,
    corner_heatmap,
    decode_peaks,
    dihedral_points,
    evaluate,
    failure_slices,
    layout_key,
    random_rects,
    select_best_epoch,
    select_harris_threshold,
    split_overlap,
)
from sigvision.vision import make_scene, rect_corners

HAVE_TORCH = learned.torch_available()


def _scene(rects, noise=0.0, shape=(48, 48)):
    return Scene(
        image=make_scene(shape, rects, noise_std=noise, seed=1),
        rects=tuple(rects),
        corners=tuple(rect_corners(rects)),
        noise_std=noise,
    )


class DataTests(unittest.TestCase):
    def test_random_rects_stay_inside_cells_and_apart(self):
        rng = np.random.default_rng(0)
        for _ in range(200):
            rects = random_rects(rng)
            self.assertTrue(1 <= len(rects) <= 4)
            for r0, c0, r1, c1, v in rects:
                self.assertTrue(learned.MIN_SIDE <= r1 - r0 <= learned.MAX_SIDE)
                self.assertTrue(learned.MIN_SIDE <= c1 - c0 <= learned.MAX_SIDE)
                self.assertTrue(learned.CONTRAST_RANGE[0] <= v <= learned.CONTRAST_RANGE[1])
                # rectangle lies in one cell, at least MARGIN pixels inside it
                gr, gc = r0 // learned.CELL, c0 // learned.CELL
                self.assertGreaterEqual(r0 - gr * learned.CELL, learned.MARGIN)
                self.assertLessEqual(r1, gr * learned.CELL + learned.CELL - learned.MARGIN)
                self.assertGreaterEqual(c0 - gc * learned.CELL, learned.MARGIN)
                self.assertLessEqual(c1, gc * learned.CELL + learned.CELL - learned.MARGIN)
            corners = rect_corners(rects)
            for i, p in enumerate(corners):
                for q in corners[i + 1 :]:
                    self.assertGreater(max(abs(p[0] - q[0]), abs(p[1] - q[1])), 3)

    def test_random_rects_rejects_bad_settings(self):
        rng = np.random.default_rng(0)
        with self.assertRaises(ValueError):
            random_rects(rng, shape=(16, 48))
        with self.assertRaises(ValueError):
            random_rects(rng, max_side=learned.CELL)
        with self.assertRaises(ValueError):
            random_rects(rng, min_side=10, max_side=9)
        with self.assertRaises(ValueError):
            random_rects(rng, contrast=(0.0, 1.0))

    def test_dataset_is_deterministic_and_seed_dependent(self):
        a = build_dataset(3, 12, 6, 8)
        b = build_dataset(3, 12, 6, 8)
        c = build_dataset(4, 12, 6, 8)
        for sa, sb in zip(a.test, b.test):
            np.testing.assert_array_equal(sa.image, sb.image)
            self.assertEqual(sa.rects, sb.rects)
        self.assertNotEqual([layout_key(s.rects) for s in a.train], [layout_key(s.rects) for s in c.train])

    def test_splits_share_no_layout_and_noise_is_balanced(self):
        data = build_dataset(0, 120, 30, 40)
        summary = data.summary()
        self.assertEqual(summary["layout_overlap"], {"train_val": 0, "train_test": 0, "val_test": 0})
        self.assertEqual(len({layout_key(s.rects) for s in data.train}), 120)
        self.assertEqual(summary["train"]["scenes_per_noise_std"], {"0": 40, "0.05": 40, "0.1": 40})
        self.assertEqual(summary["test"]["scenes_per_noise_std"], {"0": 10, "0.05": 10, "0.1": 10, "0.2": 10})
        self.assertEqual(set(s.noise_std for s in data.val), set(learned.TRAIN_NOISE))
        self.assertNotIn(0.2, {s.noise_std for s in data.train})
        json.dumps(summary)  # serialisable

    def test_split_overlap_detects_injected_duplicate(self):
        data = build_dataset(1, 20, 5, 5)
        leaked = list(data.test) + [data.train[7]]
        self.assertEqual(split_overlap(data.train, leaked), 1)
        # same geometry with another intensity is still a duplicate layout
        r = data.train[0].rects
        recoloured = tuple((r0, c0, r1, c1, 0.123) for r0, c0, r1, c1, _ in r)
        self.assertEqual(layout_key(r), layout_key(recoloured))

    def test_build_split_excludes_given_layouts_and_validates(self):
        first, _ = build_split(30, 9, [0.0])
        keys = {layout_key(s.rects) for s in first}
        second, rejected = build_split(30, 9, [0.0], exclude=keys)  # same seed -> must reject
        self.assertGreater(rejected, 0)
        self.assertEqual(split_overlap(first, second), 0)
        with self.assertRaises(ValueError):
            build_split(0, 0, [0.0])
        with self.assertRaises(ValueError):
            build_split(3, 0, [])
        with self.assertRaises(ValueError):
            build_split(3, 0, [-0.1])
        with self.assertRaises(ValueError):
            build_dataset(-1, 3, 3, 3)


class TargetAndAugmentationTests(unittest.TestCase):
    def test_heatmap_peaks_at_corners(self):
        hm = corner_heatmap([(5, 7), (20, 30)], (32, 40))
        self.assertEqual(hm.shape, (32, 40))
        self.assertAlmostEqual(hm[5, 7], 1.0)
        self.assertAlmostEqual(hm[20, 30], 1.0)
        self.assertAlmostEqual(hm[5, 8], np.exp(-0.5))
        self.assertLess(hm[0, 39], 1e-6)
        self.assertEqual(corner_heatmap([], (4, 4)).max(), 0.0)

    def test_heatmap_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            corner_heatmap([(4, 0)], (4, 4))
        with self.assertRaises(ValueError):
            corner_heatmap([(0, 0)], (4, 4), sigma=0.0)
        with self.assertRaises(ValueError):
            corner_heatmap([], (0, 4))

    def test_dihedral_points_match_array_transform(self):
        rects = [(4, 6, 14, 16, 1.0), (28, 30, 40, 42, 0.5)]
        scene = _scene(rects, shape=(48, 48))
        hm = corner_heatmap(scene.corners, (48, 48))
        for k in range(4):
            for flip in (False, True):
                pts, shape = dihedral_points(scene.corners, (48, 48), k, flip)
                np.testing.assert_allclose(apply_dihedral(hm, k, flip), corner_heatmap(pts, shape), atol=1e-12)
                img = apply_dihedral(scene.image, k, flip)
                for r, c in pts:
                    self.assertGreater(img[r, c], 0.0)  # still a rectangle pixel

    def test_dihedral_points_non_square(self):
        arr = np.zeros((3, 5))
        arr[0, 4] = 1.0
        for k in range(4):
            for flip in (False, True):
                pts, shape = dihedral_points([(0, 4)], (3, 5), k, flip)
                out = apply_dihedral(arr, k, flip)
                self.assertEqual(out.shape, shape)
                self.assertEqual(out[pts[0]], 1.0)

    def test_augment_keeps_alignment_and_adds_bounded_noise(self):
        scene = _scene([(4, 6, 14, 16, 1.0)])
        hm = corner_heatmap(scene.corners, (48, 48))
        rng = np.random.default_rng(5)
        for _ in range(16):
            img, aug_hm = augment(scene.image, hm, rng, max_noise=0.0)
            peaks = {tuple(p) for p in np.argwhere(aug_hm == aug_hm.max())}
            self.assertEqual(len(peaks), 4)
            for r, c in peaks:
                self.assertEqual(img[r, c], 1.0)
        img, _ = augment(scene.image, hm, np.random.default_rng(6), max_noise=0.05)
        # noise added, but the image is still the same scene (rotated or flipped)
        self.assertFalse(any(np.array_equal(img, apply_dihedral(scene.image, k, f)) for k in range(4) for f in (0, 1)))
        self.assertTrue(any(np.abs(img - apply_dihedral(scene.image, k, f)).max() < 0.5 for k in range(4) for f in (0, 1)))

    def test_augment_rejects_invalid_input(self):
        rng = np.random.default_rng(0)
        with self.assertRaises(ValueError):
            augment(np.zeros((4, 4)), np.zeros((4, 5)), rng)
        with self.assertRaises(ValueError):
            augment(np.zeros((4, 4)), np.zeros((4, 4)), rng, max_noise=-1.0)

    def test_augment_non_square_keeps_shape(self):
        rng = np.random.default_rng(2)
        for _ in range(8):
            img, hm = augment(np.zeros((4, 6)), np.zeros((4, 6)), rng)
            self.assertEqual(img.shape, (4, 6))
            self.assertEqual(hm.shape, (4, 6))


class DecodeAndMetricTests(unittest.TestCase):
    def test_decode_peaks_finds_local_maxima_with_suppression(self):
        prob = np.zeros((20, 20))
        prob[5, 5] = 0.9
        prob[5, 7] = 0.8  # within min_distance of a stronger peak -> suppressed
        prob[15, 15] = 0.7
        prob[2, 18] = 0.4  # below threshold
        self.assertEqual(decode_peaks(prob, 0.5, 3), [(5, 5), (15, 15)])
        self.assertEqual(decode_peaks(prob, 0.5, 1), [(5, 5), (5, 7), (15, 15)])
        self.assertEqual(decode_peaks(prob, 0.3, 3), [(5, 5), (15, 15), (2, 18)])
        self.assertEqual(decode_peaks(np.zeros((5, 5)), 0.5), [])

    def test_decode_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            decode_peaks(np.zeros((4, 4)), 0.0)
        with self.assertRaises(ValueError):
            decode_peaks(np.zeros((4, 4)), 1.0)
        with self.assertRaises(ValueError):
            decode_peaks(np.zeros(4), 0.5)
        with self.assertRaises(ValueError):
            decode_peaks(np.zeros((4, 4)), 0.5, min_distance=-1)

    def test_counts_precision_recall_f1(self):
        c = Counts()
        c.add(truth=8, matched=6, detections=10, false=2)
        self.assertAlmostEqual(c.precision, 0.8)
        self.assertAlmostEqual(c.recall, 0.75)
        self.assertAlmostEqual(c.f1, 2 * 0.8 * 0.75 / 1.55)
        empty = Counts()
        empty.add(truth=4, matched=0, detections=0, false=0)
        self.assertEqual((empty.precision, empty.recall, empty.f1), (0.0, 0.0, 0.0))

    def test_evaluate_and_failure_slices(self):
        clean = _scene([(4, 6, 14, 16, 1.0)], noise=0.0)
        noisy = _scene([(4, 6, 14, 16, 0.4), (28, 30, 40, 42, 0.9)], noise=0.2)
        detections = [list(clean.corners), [(1, 1)]]
        counts = evaluate([clean, noisy], detections)
        self.assertEqual(counts.as_dict()["matched"], 4)
        self.assertEqual(counts.as_dict()["truth"], 12)
        self.assertEqual(counts.as_dict()["false"], 1)
        slices = failure_slices([clean, noisy], detections)
        self.assertEqual(slices["noise_std"]["0"]["recall"], 1.0)
        self.assertEqual(slices["noise_std"]["0.2"]["recall"], 0.0)
        self.assertEqual(slices["noise_std"]["0.2"]["precision"], 0.0)
        self.assertEqual(slices["rect_count"]["2"]["truth"], 8)
        self.assertEqual(slices["corner_contrast"]["low (<0.6)"], {"corners": 4, "matched": 0, "recall": 0.0})
        self.assertEqual(slices["corner_contrast"]["high (>=0.6)"]["corners"], 8)
        self.assertEqual(slices["worst_scenes"][0]["index"], 1)
        self.assertEqual(slices["worst_scenes"][0]["missed"], 8)
        self.assertEqual(len(slices["worst_scenes"]), 1)  # the perfect scene is not listed
        with self.assertRaises(ValueError):
            evaluate([clean], [])
        with self.assertRaises(ValueError):
            failure_slices([clean], [])

    def test_harris_threshold_selection_on_clean_scenes(self):
        scenes = [_scene([(4, 6, 14, 16, 1.0), (28, 30, 40, 42, 0.9)])]
        best, table = select_harris_threshold(scenes)
        self.assertEqual(len(table), len(learned.HARRIS_THRESHOLD_GRID))
        self.assertIn(best, learned.HARRIS_THRESHOLD_GRID)
        best_row = [row for row in table if row["threshold"] == best][0]
        self.assertEqual(best_row["f1"], max(row["f1"] for row in table))
        with self.assertRaises(ValueError):
            select_harris_threshold(scenes, grid=())


class SelectionAndConfigTests(unittest.TestCase):
    def test_select_best_epoch_rules(self):
        history = [
            {"epoch": 1, "val_f1": 0.5, "val_loss": 0.30},
            {"epoch": 2, "val_f1": 0.8, "val_loss": 0.25},
            {"epoch": 3, "val_f1": 0.8, "val_loss": 0.20},  # same F1, lower loss
            {"epoch": 4, "val_f1": 0.8, "val_loss": 0.20},  # exact tie -> keep earlier
            {"epoch": 5, "val_f1": 0.7, "val_loss": 0.10},
        ]
        self.assertEqual(select_best_epoch(history), 3)
        with self.assertRaises(ValueError):
            select_best_epoch([])

    def test_train_config_validation(self):
        TrainConfig()
        for bad in (
            {"epochs": 0},
            {"batch_size": 0},
            {"lr": 0.0},
            {"lr": float("nan")},
            {"width": 3},
            {"aug_noise": -0.1},
            {"pos_weight": 0.0},
            {"decode_threshold": 1.0},
            {"seed": -1},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                TrainConfig(**bad)


class CliWithoutTorchTests(unittest.TestCase):
    def test_cli_exits_3_when_torch_missing(self):
        err = io.StringIO()
        with mock.patch.object(learned, "torch", None), contextlib.redirect_stderr(err):
            self.assertEqual(learned.main(["--quick"]), 3)
        self.assertIn("PyTorch is not installed", err.getvalue())

    def test_torch_functions_raise_clear_error_when_missing(self):
        with mock.patch.object(learned, "torch", None):
            with self.assertRaises(learned.TorchUnavailable):
                learned.build_model()
            with self.assertRaises(learned.TorchUnavailable):
                learned.run_learned_experiment(n_train=2, n_val=2, n_test=2, epochs=1)


@unittest.skipUnless(HAVE_TORCH, "PyTorch not installed (pip install -r requirements-learned.txt)")
class TorchModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build_dataset(11, 64, 12, 12)

    def test_model_is_fully_convolutional(self):
        import torch

        torch.manual_seed(0)
        model = learned.build_model(8)
        for shape in ((48, 48), (24, 40)):
            out = model(torch.zeros(2, 1, *shape))
            self.assertEqual(tuple(out.shape), (2, 1, *shape))
        probs = learned.predict_heatmaps(model, [np.zeros((48, 48))])
        self.assertEqual(probs.shape, (1, 48, 48))
        # last bias starts at -4 (sigmoid ~0.018); hidden biases shift it only slightly
        self.assertTrue(np.all((probs > 0) & (probs < 0.2)))
        with self.assertRaises(ValueError):
            learned.build_model(7)
        with self.assertRaises(ValueError):
            learned.predict_heatmaps(model, [])

    def test_training_reduces_loss_and_learns_corner_locations(self):
        cfg = TrainConfig(epochs=6, augment=False, seed=0)
        result = learned.train_model(self.data.train, self.data.val, cfg)
        losses = [h["train_loss"] for h in result.history]
        self.assertEqual(len(losses), 6)
        self.assertLess(losses[-1], losses[0])
        probs = learned.predict_heatmaps(result.model, [s.image for s in self.data.train])
        at_corner, background = [], []
        for p, s in zip(probs, self.data.train):
            far = corner_heatmap(s.corners, p.shape) < np.exp(-4.5)  # > 3 px from every corner
            at_corner.extend(p[r, c] for r, c in s.corners)
            background.append(p[far].mean())
        self.assertGreater(float(np.mean(at_corner)), float(np.mean(background)))

    def test_returned_model_is_the_selected_checkpoint(self):
        cfg = TrainConfig(epochs=4, augment=True, seed=1)
        result = learned.train_model(self.data.train[:32], self.data.val, cfg)
        self.assertEqual(result.best_epoch, select_best_epoch(result.history))
        best = result.history[result.best_epoch - 1]
        det = learned.cnn_detect(result.model, self.data.val, cfg.decode_threshold, cfg.min_distance)
        self.assertAlmostEqual(evaluate(self.data.val, det).f1, best["val_f1"], places=12)

    def test_training_is_reproducible_for_a_seed(self):
        cfg = TrainConfig(epochs=2, augment=True, seed=4)
        a = learned.train_model(self.data.train[:24], self.data.val[:4], cfg)
        b = learned.train_model(self.data.train[:24], self.data.val[:4], cfg)
        for ha, hb in zip(a.history, b.history):
            self.assertAlmostEqual(ha["train_loss"], hb["train_loss"], places=5)
            self.assertAlmostEqual(ha["val_loss"], hb["val_loss"], places=5)

    def test_train_model_rejects_empty_splits(self):
        with self.assertRaises(ValueError):
            learned.train_model([], self.data.val, TrainConfig(epochs=1))
        with self.assertRaises(ValueError):
            learned.train_model(self.data.train, [], TrainConfig(epochs=1))

    def test_experiment_report_with_ablation(self):
        report = learned.run_learned_experiment(
            seed=2, n_train=24, n_val=8, n_test=8, epochs=2, ablation=True
        )
        report.pop("_model")
        self.assertTrue(report["cnn"]["config"]["augment"])
        self.assertFalse(report["ablation_no_augmentation"]["config"]["augment"])
        self.assertIn(report["cnn"]["val_threshold"], learned.CNN_THRESHOLD_GRID)
        self.assertIn(report["harris"]["val_rel_threshold"], learned.HARRIS_THRESHOLD_GRID)
        for key in ("cnn", "harris", "ablation_no_augmentation"):
            test = report[key]["test"]
            self.assertEqual(test["truth"], report["dataset"]["test"]["corners"])
            self.assertTrue(0.0 <= test["precision"] <= 1.0)
            self.assertTrue(0.0 <= test["recall"] <= 1.0)
            self.assertEqual(set(report[key]["slices"]["noise_std"]), {"0", "0.05", "0.1", "0.2"})
        json.dumps(report, default=float)

    def test_cli_tiny_run_writes_json_and_checkpoint(self):
        import torch

        with tempfile.TemporaryDirectory() as tmp:
            out_json = Path(tmp) / "report.json"
            ckpt = Path(tmp) / "cnn.pt"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = learned.main(
                    [
                        "--train-scenes", "16", "--val-scenes", "8", "--test-scenes", "8",
                        "--epochs", "1", "--no-ablation", "--seed", "3",
                        "--json", str(out_json), "--save-checkpoint", str(ckpt),
                    ]
                )
            self.assertEqual(code, 0)
            self.assertIn("== Test split", buf.getvalue())
            report = json.loads(out_json.read_text())
            self.assertIsNone(report["ablation_no_augmentation"])
            self.assertEqual(report["dataset"]["train"]["scenes"], 16)
            state = torch.load(ckpt)
            model = learned.build_model(report["cnn"]["config"]["width"])
            model.load_state_dict(state["state_dict"])

    def test_cli_rejects_invalid_sizes(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(learned.main(["--train-scenes", "0", "--quiet"]), 2)
            self.assertEqual(learned.main(["--seed", "-1", "--quiet", "--epochs", "1"]), 2)
        self.assertIn("error:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
