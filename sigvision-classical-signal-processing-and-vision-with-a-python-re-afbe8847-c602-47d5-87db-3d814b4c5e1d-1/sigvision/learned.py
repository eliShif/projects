"""Learned corner detection: a small fully-convolutional network in PyTorch.

A compact convolutional network is trained to predict a corner heat map on the
synthetic rectangle scenes produced by ``vision.make_scene``. Ground truth comes
from ``vision.rect_corners``. Detections are scored with ``metrics.match_points``
against the same ground truth as the classical Harris baseline
(``vision.harris_corners``), on the same held-out scenes and noise levels.

Pipeline
--------
1. **Data** - seeded train / validation / test splits drawn from independent
   ``SeedSequence`` streams. Scenes whose rectangle layout already occurs in an
   earlier split (or earlier in the same split) are rejected, so no layout is
   shared between splits. Validation uses the training noise levels; the test
   split adds a noise level that is not in the training set.
2. **Targets** - a Gaussian heat map (``sigma = 1`` px) centred on every
   ground-truth corner.
3. **Augmentation** - random 90-degree rotation, horizontal flip and extra
   Gaussian noise, applied identically to the image and its heat map.
4. **Training** - Adam on a pixel-wise weighted binary cross-entropy. After every
   epoch the model is scored on the validation split, and the checkpoint with the
   best validation F1 (ties: lower validation loss, then the earlier epoch) is kept.
5. **Decoding** - 3x3 local maxima above a probability threshold, followed by the
   same Chebyshev-distance suppression rule that ``harris_corners`` uses. The
   threshold is chosen on the validation split; the Harris ``rel_threshold`` is
   chosen on the same split from its own grid.
6. **Evaluation** - precision / recall / F1 on the test split, plus failure slices
   by noise level, rectangle count, corner contrast and rectangle size, and the
   scenes with the most errors.

PyTorch is an optional dependency imported only by this module. The data,
augmentation, decoding and metric helpers are NumPy-only and usable without it.
Every number printed by the CLI is computed by that run on seeded synthetic data;
nothing here describes real cameras or real images.

Run: ``python -m sigvision.learned --quick``
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from .metrics import match_points
from .vision import Rect, harris_corners, make_scene, rect_corners

try:  # optional dependency
    import torch
    from torch import nn
    from torch.nn import functional as F
except (ImportError, OSError) as _exc:  # pragma: no cover - depends on the environment
    torch = None  # type: ignore[assignment]
    nn = None  # type: ignore[assignment]
    F = None  # type: ignore[assignment]
    _TORCH_IMPORT_ERROR: Optional[BaseException] = _exc
else:
    _TORCH_IMPORT_ERROR = None

Point = Tuple[int, int]

SCENE_SHAPE = (48, 48)
CELL = 24  # one rectangle at most per CELL x CELL grid cell
MARGIN = 4  # minimum distance of a rectangle from its cell border
MIN_SIDE = 8
MAX_SIDE = 14
CONTRAST_RANGE = (0.3, 1.0)
LOW_CONTRAST = 0.6
SMALL_SIDE = 10
MATCH_TOL = 3.0
HEATMAP_SIGMA = 1.0
TRAIN_NOISE = (0.0, 0.05, 0.1)
TEST_NOISE = (0.0, 0.05, 0.1, 0.2)
CNN_THRESHOLD_GRID = (0.3, 0.4, 0.5, 0.6, 0.7)
HARRIS_THRESHOLD_GRID = (0.01, 0.05, 0.1, 0.2)
HARRIS_MIN_DISTANCE = 5  # the harris_corners default


class TorchUnavailable(RuntimeError):
    """Raised when a PyTorch-dependent function is called without PyTorch."""


def torch_available() -> bool:
    return torch is not None


def _require_torch() -> None:
    if torch is None:
        raise TorchUnavailable(
            "PyTorch is not installed; install it with "
            "'.venv/bin/pip install -r requirements-learned.txt' "
            f"(import error: {_TORCH_IMPORT_ERROR})"
        )


def _require_int(name: str, value, minimum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")
    return int(value)


def _require_nonneg(name: str, value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a non-negative finite number") from None
    if not (np.isfinite(v) and v >= 0.0):
        raise ValueError(f"{name} must be a non-negative finite number")
    return v


# --------------------------------------------------------------------------
# data: scenes, splits, leakage checks
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Scene:
    """One synthetic image with its rectangles, ground-truth corners and noise level."""

    image: np.ndarray
    rects: Tuple[Rect, ...]
    corners: Tuple[Point, ...]
    noise_std: float


def random_rects(
    rng: np.random.Generator,
    shape: Tuple[int, int] = SCENE_SHAPE,
    min_side: int = MIN_SIDE,
    max_side: int = MAX_SIDE,
    contrast: Tuple[float, float] = CONTRAST_RANGE,
) -> List[Rect]:
    """Between one rectangle and one per grid cell, never touching or overlapping.

    The image is split into ``CELL x CELL`` cells; each chosen cell holds one
    axis-aligned rectangle at least ``MARGIN`` pixels inside the cell, so corners
    of different rectangles are at least ``2 * MARGIN + 1`` pixels apart.
    """
    h, w = int(shape[0]), int(shape[1])
    rows, cols = h // CELL, w // CELL
    if rows < 1 or cols < 1:
        raise ValueError(f"shape must be at least {CELL}x{CELL}")
    min_side = _require_int("min_side", min_side, 2)
    max_side = _require_int("max_side", max_side, min_side)
    if max_side + 2 * MARGIN > CELL:
        raise ValueError(f"max_side must be <= {CELL - 2 * MARGIN}")
    lo, hi = float(contrast[0]), float(contrast[1])
    if not (0.0 < lo <= hi):
        raise ValueError("contrast must satisfy 0 < low <= high")
    n_cells = rows * cols
    count = int(rng.integers(1, n_cells + 1))
    cells = sorted(int(c) for c in rng.choice(n_cells, size=count, replace=False))
    rects: List[Rect] = []
    for cell in cells:
        gr, gc = divmod(cell, cols)
        rh = int(rng.integers(min_side, max_side + 1))
        rw = int(rng.integers(min_side, max_side + 1))
        r0 = int(rng.integers(gr * CELL + MARGIN, gr * CELL + CELL - MARGIN - rh + 1))
        c0 = int(rng.integers(gc * CELL + MARGIN, gc * CELL + CELL - MARGIN - rw + 1))
        rects.append((r0, c0, r0 + rh, c0 + rw, float(rng.uniform(lo, hi))))
    return rects


def layout_key(rects: Iterable[Rect]) -> Tuple[Tuple[int, int, int, int], ...]:
    """Geometry-only identity of a scene (intensity and noise ignored)."""
    return tuple(sorted((int(r0), int(c0), int(r1), int(c1)) for r0, c0, r1, c1, _ in rects))


def split_overlap(reference: Sequence[Scene], other: Sequence[Scene]) -> int:
    """Number of scenes in ``other`` whose layout also occurs in ``reference``."""
    keys = {layout_key(s.rects) for s in reference}
    return sum(1 for s in other if layout_key(s.rects) in keys)


def build_split(
    n_scenes: int,
    seed,
    noise_levels: Sequence[float],
    shape: Tuple[int, int] = SCENE_SHAPE,
    exclude: Optional[Iterable] = None,
) -> Tuple[List[Scene], int]:
    """Draw ``n_scenes`` distinct-layout scenes; returns ``(scenes, rejected_duplicates)``.

    Noise levels are assigned round-robin so every level has the same number of
    scenes (up to one). ``exclude`` holds layout keys that must not be reused,
    e.g. the layouts of an earlier split.
    """
    n = _require_int("n_scenes", n_scenes, 1)
    levels = [_require_nonneg("noise level", v) for v in noise_levels]
    if not levels:
        raise ValueError("noise_levels must not be empty")
    rng = np.random.default_rng(seed)
    seen = set(exclude or ())
    scenes: List[Scene] = []
    rejected = 0
    attempts = 0
    while len(scenes) < n:
        attempts += 1
        if attempts > 50 * n + 100:
            raise RuntimeError("could not draw enough distinct scene layouts")
        rects = random_rects(rng, shape)
        key = layout_key(rects)
        if key in seen:
            rejected += 1
            continue
        seen.add(key)
        noise = levels[len(scenes) % len(levels)]
        noise_seed = int(rng.integers(0, 2**31 - 1))
        image = make_scene(shape, rects, noise_std=noise, seed=noise_seed)
        scenes.append(
            Scene(
                image=image,
                rects=tuple(rects),
                corners=tuple(rect_corners(rects)),
                noise_std=noise,
            )
        )
    return scenes, rejected


@dataclass
class Dataset:
    train: List[Scene]
    val: List[Scene]
    test: List[Scene]
    rejected_duplicates: Dict[str, int]
    train_noise: Tuple[float, ...]
    test_noise: Tuple[float, ...]

    def summary(self) -> Dict[str, object]:
        def describe(scenes: Sequence[Scene]) -> Dict[str, object]:
            per_noise: Dict[str, int] = {}
            for s in scenes:
                per_noise[f"{s.noise_std:g}"] = per_noise.get(f"{s.noise_std:g}", 0) + 1
            return {
                "scenes": len(scenes),
                "corners": int(sum(len(s.corners) for s in scenes)),
                "mean_rects_per_scene": float(np.mean([len(s.rects) for s in scenes])),
                "scenes_per_noise_std": per_noise,
            }

        return {
            "shape": list(self.train[0].image.shape),
            "train_noise_levels": list(self.train_noise),
            "test_noise_levels": list(self.test_noise),
            "train": describe(self.train),
            "val": describe(self.val),
            "test": describe(self.test),
            "rejected_duplicate_layouts": dict(self.rejected_duplicates),
            "layout_overlap": {
                "train_val": split_overlap(self.train, self.val),
                "train_test": split_overlap(self.train, self.test),
                "val_test": split_overlap(self.val, self.test),
            },
        }


def build_dataset(
    seed: int,
    n_train: int,
    n_val: int,
    n_test: int,
    train_noise: Sequence[float] = TRAIN_NOISE,
    test_noise: Sequence[float] = TEST_NOISE,
    shape: Tuple[int, int] = SCENE_SHAPE,
) -> Dataset:
    """Train / val / test splits from independent seed streams with no shared layout."""
    seed = _require_int("seed", seed, 0)
    train_ss, val_ss, test_ss = np.random.SeedSequence(seed).spawn(3)
    train, rej_train = build_split(n_train, train_ss, train_noise, shape)
    keys = {layout_key(s.rects) for s in train}
    val, rej_val = build_split(n_val, val_ss, train_noise, shape, exclude=keys)
    keys |= {layout_key(s.rects) for s in val}
    test, rej_test = build_split(n_test, test_ss, test_noise, shape, exclude=keys)
    return Dataset(
        train=train,
        val=val,
        test=test,
        rejected_duplicates={"train": rej_train, "val": rej_val, "test": rej_test},
        train_noise=tuple(float(v) for v in train_noise),
        test_noise=tuple(float(v) for v in test_noise),
    )


# --------------------------------------------------------------------------
# targets and augmentation
# --------------------------------------------------------------------------


def corner_heatmap(
    corners: Iterable[Point], shape: Tuple[int, int], sigma: float = HEATMAP_SIGMA
) -> np.ndarray:
    """Max-combined Gaussian blobs (peak 1.0) centred on each corner pixel."""
    h, w = int(shape[0]), int(shape[1])
    if h < 1 or w < 1:
        raise ValueError("shape must be positive")
    if not (np.isfinite(sigma) and sigma > 0):
        raise ValueError("sigma must be positive")
    yy, xx = np.mgrid[0:h, 0:w]
    out = np.zeros((h, w))
    for r, c in corners:
        if not (0 <= r < h and 0 <= c < w):
            raise ValueError(f"corner {(r, c)} outside image {(h, w)}")
        blob = np.exp(-((yy - r) ** 2 + (xx - c) ** 2) / (2.0 * sigma * sigma))
        np.maximum(out, blob, out=out)
    return out


def apply_dihedral(arr: np.ndarray, k: int, flip: bool) -> np.ndarray:
    """Rotate by ``k`` x 90 degrees (``np.rot90``), then optionally mirror columns."""
    out = np.rot90(np.asarray(arr), int(k) % 4)
    if flip:
        out = out[:, ::-1]
    return np.ascontiguousarray(out)


def dihedral_points(
    points: Iterable[Point], shape: Tuple[int, int], k: int, flip: bool
) -> Tuple[List[Point], Tuple[int, int]]:
    """Map pixel coordinates through ``apply_dihedral``; returns ``(points, new_shape)``."""
    h, w = int(shape[0]), int(shape[1])
    pts = [(int(r), int(c)) for r, c in points]
    for _ in range(int(k) % 4):
        # np.rot90 (counter-clockwise): out[i, j] = in[j, w - 1 - i]
        pts = [(w - 1 - c, r) for r, c in pts]
        h, w = w, h
    if flip:
        pts = [(r, w - 1 - c) for r, c in pts]
    return pts, (h, w)


def augment(
    image: np.ndarray,
    heatmap: np.ndarray,
    rng: np.random.Generator,
    max_noise: float = 0.05,
) -> Tuple[np.ndarray, np.ndarray]:
    """Random dihedral transform of image and heat map, then extra noise on the image.

    The extra noise standard deviation is drawn uniformly from ``[0, max_noise]``.
    Non-square inputs only receive 0 or 180 degree rotations so their shape is kept.
    """
    img = np.asarray(image, dtype=float)
    hm = np.asarray(heatmap, dtype=float)
    if img.ndim != 2 or img.shape != hm.shape:
        raise ValueError("image and heatmap must be 2-D arrays of the same shape")
    max_noise = _require_nonneg("max_noise", max_noise)
    if img.shape[0] == img.shape[1]:
        k = int(rng.integers(0, 4))
    else:
        k = 2 * int(rng.integers(0, 2))
    flip = bool(rng.integers(0, 2))
    img = apply_dihedral(img, k, flip)
    hm = apply_dihedral(hm, k, flip)
    if max_noise > 0.0:
        std = float(rng.uniform(0.0, max_noise))
        img = img + rng.normal(0.0, std, img.shape)
    return img, hm


# --------------------------------------------------------------------------
# decoding and metrics
# --------------------------------------------------------------------------


def _nms_peaks(resp: np.ndarray, mask: np.ndarray, min_distance: int) -> List[Point]:
    """3x3 local maxima inside ``mask``, strongest first, Chebyshev suppression."""
    h, w = resp.shape
    padded = np.pad(resp, 1, constant_values=-np.inf)
    is_max = np.ones(resp.shape, dtype=bool)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == 0 and dx == 0:
                continue
            is_max &= resp >= padded[1 + dy : 1 + dy + h, 1 + dx : 1 + dx + w]
    candidates = [(int(r), int(c)) for r, c in np.argwhere(is_max & mask)]
    candidates.sort(key=lambda rc: (-float(resp[rc[0], rc[1]]), rc[0], rc[1]))
    kept: List[Point] = []
    for r, c in candidates:
        if all(max(abs(r - kr), abs(c - kc)) > min_distance for kr, kc in kept):
            kept.append((r, c))
    return kept


def decode_peaks(prob, threshold: float = 0.5, min_distance: int = 3) -> List[Point]:
    """Corner positions from a probability map: local maxima above ``threshold``."""
    p = np.asarray(prob, dtype=float)
    if p.ndim != 2 or p.size == 0:
        raise ValueError("prob must be a non-empty 2-D array")
    if not (0.0 < threshold < 1.0):
        raise ValueError("threshold must lie in (0, 1)")
    min_distance = _require_int("min_distance", min_distance, 0)
    return _nms_peaks(p, p > threshold, min_distance)


@dataclass
class Counts:
    """Aggregated matching counts; detections near a true corner count as true positives."""

    truth: int = 0
    matched: int = 0
    detections: int = 0
    false: int = 0

    def add(self, truth: int, matched: int, detections: int, false: int) -> None:
        self.truth += int(truth)
        self.matched += int(matched)
        self.detections += int(detections)
        self.false += int(false)

    @property
    def precision(self) -> float:
        # An empty detector gets precision 0 so it cannot look good by saying nothing.
        if self.detections == 0:
            return 0.0
        return (self.detections - self.false) / self.detections

    @property
    def recall(self) -> float:
        return self.matched / self.truth if self.truth else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2.0 * p * r / (p + r) if (p + r) > 0 else 0.0

    def as_dict(self) -> Dict[str, float]:
        return {
            "truth": self.truth,
            "matched": self.matched,
            "detections": self.detections,
            "false": self.false,
            "precision": self.precision,
            "recall": self.recall,
            "f1": self.f1,
        }


def evaluate(
    scenes: Sequence[Scene], detections: Sequence[Sequence[Point]], tol: float = MATCH_TOL
) -> Counts:
    """Aggregate ``match_points`` over scenes."""
    if len(scenes) != len(detections):
        raise ValueError("scenes and detections must have the same length")
    counts = Counts()
    for scene, det in zip(scenes, detections):
        matched, false = match_points(scene.corners, det, tol)
        counts.add(len(scene.corners), matched, len(det), false)
    return counts


def _bucket_contrast(value: float) -> str:
    return f"low (<{LOW_CONTRAST:g})" if value < LOW_CONTRAST else f"high (>={LOW_CONTRAST:g})"


def _bucket_side(rect: Rect) -> str:
    side = min(rect[2] - rect[0], rect[3] - rect[1])
    return f"small (<{SMALL_SIDE})" if side < SMALL_SIDE else f"large (>={SMALL_SIDE})"


def failure_slices(
    scenes: Sequence[Scene],
    detections: Sequence[Sequence[Point]],
    tol: float = MATCH_TOL,
    worst: int = 5,
) -> Dict[str, object]:
    """Precision/recall per scene slice, recall per corner slice and the worst scenes.

    Scene slices (``noise_std``, ``rect_count``) carry full counts. Corner slices
    (``corner_contrast``, ``rect_min_side``) carry recall only, because a false
    detection cannot be attributed to one rectangle.
    """
    if len(scenes) != len(detections):
        raise ValueError("scenes and detections must have the same length")
    scene_slices: Dict[str, Dict[str, Counts]] = {"noise_std": {}, "rect_count": {}}
    corner_slices: Dict[str, Dict[str, List[int]]] = {"corner_contrast": {}, "rect_min_side": {}}
    per_scene = []
    for idx, (scene, det) in enumerate(zip(scenes, detections)):
        matched, false = match_points(scene.corners, det, tol)
        for name, bucket in (
            ("noise_std", f"{scene.noise_std:g}"),
            ("rect_count", str(len(scene.rects))),
        ):
            scene_slices[name].setdefault(bucket, Counts()).add(
                len(scene.corners), matched, len(det), false
            )
        for rect in scene.rects:
            rc = rect_corners([rect])
            hit, _ = match_points(rc, det, tol)
            for name, bucket in (
                ("corner_contrast", _bucket_contrast(rect[4])),
                ("rect_min_side", _bucket_side(rect)),
            ):
                acc = corner_slices[name].setdefault(bucket, [0, 0])
                acc[0] += len(rc)
                acc[1] += hit
        per_scene.append(
            {
                "index": idx,
                "noise_std": scene.noise_std,
                "rects": len(scene.rects),
                "missed": len(scene.corners) - matched,
                "false": false,
            }
        )
    per_scene.sort(key=lambda d: (-(d["missed"] + d["false"]), d["index"]))
    out: Dict[str, object] = {}
    for name, buckets in scene_slices.items():
        out[name] = {b: c.as_dict() for b, c in sorted(buckets.items())}
    for name, buckets in corner_slices.items():
        out[name] = {
            b: {"corners": t, "matched": m, "recall": (m / t if t else 0.0)}
            for b, (t, m) in sorted(buckets.items())
        }
    out["worst_scenes"] = [d for d in per_scene[:worst] if d["missed"] + d["false"] > 0]
    return out


def harris_detect(scenes: Sequence[Scene], rel_threshold: float) -> List[List[Point]]:
    return [harris_corners(s.image, rel_threshold=rel_threshold) for s in scenes]


def select_harris_threshold(
    scenes: Sequence[Scene], grid: Sequence[float] = HARRIS_THRESHOLD_GRID, tol: float = MATCH_TOL
) -> Tuple[float, List[Dict[str, float]]]:
    """Pick the Harris ``rel_threshold`` with the best F1 on ``scenes`` (first wins ties)."""
    if not grid:
        raise ValueError("grid must not be empty")
    table = []
    for t in grid:
        c = evaluate(scenes, harris_detect(scenes, t), tol)
        table.append({"threshold": float(t), **c.as_dict()})
    best = max(table, key=lambda row: row["f1"])
    return best["threshold"], table


# --------------------------------------------------------------------------
# model and training (PyTorch)
# --------------------------------------------------------------------------


def build_model(width: int = 16):
    """Fully-convolutional corner network; output logits have the input's H x W.

    Receptive field 11 x 11 px: conv3 -> conv3 -> dilated conv3 (d=2) -> conv3 -> conv1.
    The last bias starts at -4 so the initial output is close to "no corner".
    """
    _require_torch()
    width = _require_int("width", width, 2)
    if width % 2:
        raise ValueError("width must be even")
    model = nn.Sequential(
        nn.Conv2d(1, width // 2, 3, padding=1),
        nn.ReLU(),
        nn.Conv2d(width // 2, width, 3, padding=1),
        nn.ReLU(),
        nn.Conv2d(width, width, 3, padding=2, dilation=2),
        nn.ReLU(),
        nn.Conv2d(width, width, 3, padding=1),
        nn.ReLU(),
        nn.Conv2d(width, 1, 1),
    )
    with torch.no_grad():
        model[-1].bias.fill_(-4.0)
    return model


def _to_batch(arrays: Sequence[np.ndarray]):
    stacked = np.stack([np.asarray(a, dtype=np.float32) for a in arrays])[:, None, :, :]
    return torch.from_numpy(np.ascontiguousarray(stacked))


def predict_heatmaps(model, images: Sequence[np.ndarray], batch_size: int = 64) -> np.ndarray:
    """Sigmoid probability maps, shape ``(N, H, W)``."""
    _require_torch()
    if len(images) == 0:
        raise ValueError("images must not be empty")
    batch_size = _require_int("batch_size", batch_size, 1)
    model.eval()
    outs = []
    with torch.no_grad():
        for s in range(0, len(images), batch_size):
            logits = model(_to_batch(images[s : s + batch_size]))
            outs.append(torch.sigmoid(logits)[:, 0].cpu().numpy().astype(float))
    return np.concatenate(outs, axis=0)


def cnn_detect(
    model, scenes: Sequence[Scene], threshold: float, min_distance: int = 3
) -> List[List[Point]]:
    probs = predict_heatmaps(model, [s.image for s in scenes])
    return [decode_peaks(p, threshold, min_distance) for p in probs]


def select_cnn_threshold(
    prob_maps: Sequence[np.ndarray],
    scenes: Sequence[Scene],
    grid: Sequence[float] = CNN_THRESHOLD_GRID,
    min_distance: int = 3,
    tol: float = MATCH_TOL,
) -> Tuple[float, List[Dict[str, float]]]:
    """Pick the decoding threshold with the best F1 (first wins ties)."""
    if not grid:
        raise ValueError("grid must not be empty")
    if len(prob_maps) != len(scenes):
        raise ValueError("prob_maps and scenes must have the same length")
    table = []
    for t in grid:
        dets = [decode_peaks(p, t, min_distance) for p in prob_maps]
        table.append({"threshold": float(t), **evaluate(scenes, dets, tol).as_dict()})
    best = max(table, key=lambda row: row["f1"])
    return best["threshold"], table


@dataclass
class TrainConfig:
    epochs: int = 15
    batch_size: int = 16
    lr: float = 3e-3
    augment: bool = True
    aug_noise: float = 0.05
    pos_weight: float = 5.0
    width: int = 16
    seed: int = 0
    decode_threshold: float = 0.5
    min_distance: int = 3

    def __post_init__(self) -> None:
        _require_int("epochs", self.epochs, 1)
        _require_int("batch_size", self.batch_size, 1)
        _require_int("width", self.width, 2)
        if self.width % 2:
            raise ValueError("width must be even")
        _require_int("seed", self.seed, 0)
        _require_int("min_distance", self.min_distance, 0)
        if not (np.isfinite(self.lr) and self.lr > 0):
            raise ValueError("lr must be positive")
        if not (np.isfinite(self.pos_weight) and self.pos_weight > 0):
            raise ValueError("pos_weight must be positive")
        _require_nonneg("aug_noise", self.aug_noise)
        if not (0.0 < self.decode_threshold < 1.0):
            raise ValueError("decode_threshold must lie in (0, 1)")


def _selection_key(record: Dict[str, float]) -> Tuple[float, float]:
    return (record["val_f1"], -record["val_loss"])


def select_best_epoch(history: Sequence[Dict[str, float]]) -> int:
    """1-based epoch with the best validation F1; ties -> lower val loss -> earlier epoch."""
    if not history:
        raise ValueError("history must not be empty")
    best = history[0]
    for record in history[1:]:
        if _selection_key(record) > _selection_key(best):
            best = record
    return int(best["epoch"])


@dataclass
class TrainResult:
    model: object
    history: List[Dict[str, float]]
    best_epoch: int
    config: TrainConfig
    train_seconds: float


def _mean_loss(model, images, heatmaps, pos_weight, batch_size: int = 64) -> float:
    model.eval()
    total = 0.0
    with torch.no_grad():
        for s in range(0, len(images), batch_size):
            x = _to_batch(images[s : s + batch_size])
            y = _to_batch(heatmaps[s : s + batch_size])
            loss = F.binary_cross_entropy_with_logits(model(x), y, pos_weight=pos_weight)
            total += float(loss.item()) * x.shape[0]
    return total / len(images)


def train_model(
    train: Sequence[Scene],
    val: Sequence[Scene],
    config: Optional[TrainConfig] = None,
    log: Optional[Callable[[str], None]] = None,
) -> TrainResult:
    """Train with per-epoch validation and keep the best checkpoint (``select_best_epoch``)."""
    _require_torch()
    cfg = config if config is not None else TrainConfig()
    if len(train) == 0 or len(val) == 0:
        raise ValueError("train and val must not be empty")
    torch.manual_seed(cfg.seed)
    rng = np.random.default_rng(cfg.seed)
    model = build_model(cfg.width)
    optimiser = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    pos_weight = torch.tensor([float(cfg.pos_weight)])
    train_heat = [corner_heatmap(s.corners, s.image.shape) for s in train]
    val_images = [s.image for s in val]
    val_heat = [corner_heatmap(s.corners, s.image.shape) for s in val]

    history: List[Dict[str, float]] = []
    best_state = None
    best_record: Optional[Dict[str, float]] = None
    start = time.perf_counter()
    for epoch in range(1, cfg.epochs + 1):
        model.train()
        order = rng.permutation(len(train))
        total, seen = 0.0, 0
        for s in range(0, len(order), cfg.batch_size):
            idx = order[s : s + cfg.batch_size]
            imgs, hms = [], []
            for i in idx:
                img, hm = train[i].image, train_heat[i]
                if cfg.augment:
                    img, hm = augment(img, hm, rng, cfg.aug_noise)
                imgs.append(img)
                hms.append(hm)
            logits = model(_to_batch(imgs))
            loss = F.binary_cross_entropy_with_logits(
                logits, _to_batch(hms), pos_weight=pos_weight
            )
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
            total += float(loss.item()) * len(idx)
            seen += len(idx)
        val_loss = _mean_loss(model, val_images, val_heat, pos_weight)
        val_counts = evaluate(val, cnn_detect(model, val, cfg.decode_threshold, cfg.min_distance))
        record = {
            "epoch": epoch,
            "train_loss": total / seen,
            "val_loss": val_loss,
            "val_precision": val_counts.precision,
            "val_recall": val_counts.recall,
            "val_f1": val_counts.f1,
        }
        history.append(record)
        if best_record is None or _selection_key(record) > _selection_key(best_record):
            best_record = record
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        if log is not None:
            log(
                f"epoch {epoch:2d} train_loss={record['train_loss']:.4f} "
                f"val_loss={val_loss:.4f} val_P={val_counts.precision:.3f} "
                f"val_R={val_counts.recall:.3f} val_F1={val_counts.f1:.3f}"
            )
    elapsed = time.perf_counter() - start
    model.load_state_dict(best_state)
    model.eval()
    return TrainResult(
        model=model,
        history=history,
        best_epoch=select_best_epoch(history),
        config=cfg,
        train_seconds=elapsed,
    )


# --------------------------------------------------------------------------
# experiment and CLI
# --------------------------------------------------------------------------

QUICK_SIZES = {"train": 160, "val": 48, "test": 96, "epochs": 15}
FULL_SIZES = {"train": 800, "val": 160, "test": 400, "epochs": 30}


def _evaluate_cnn(result: TrainResult, data: Dataset) -> Dict[str, object]:
    cfg = result.config
    val_probs = predict_heatmaps(result.model, [s.image for s in data.val])
    threshold, table = select_cnn_threshold(val_probs, data.val, min_distance=cfg.min_distance)
    test_det = cnn_detect(result.model, data.test, threshold, cfg.min_distance)
    return {
        "config": asdict(cfg),
        "best_epoch": result.best_epoch,
        "history": result.history,
        "train_seconds": result.train_seconds,
        "val_threshold": threshold,
        "val_threshold_table": table,
        "test": evaluate(data.test, test_det).as_dict(),
        "slices": failure_slices(data.test, test_det),
    }


def run_learned_experiment(
    seed: int = 0,
    quick: bool = True,
    n_train: Optional[int] = None,
    n_val: Optional[int] = None,
    n_test: Optional[int] = None,
    epochs: Optional[int] = None,
    ablation: bool = True,
    log: Optional[Callable[[str], None]] = None,
) -> Dict[str, object]:
    """Train the CNN (with augmentation), tune Harris, evaluate both on the test split.

    With ``ablation`` a second CNN is trained with identical settings but no
    augmentation, to measure the effect of augmentation on this run only.
    """
    _require_torch()
    sizes = dict(QUICK_SIZES if quick else FULL_SIZES)
    for key, value in (("train", n_train), ("val", n_val), ("test", n_test), ("epochs", epochs)):
        if value is not None:
            sizes[key] = _require_int(key, value, 1)
    data = build_dataset(seed, sizes["train"], sizes["val"], sizes["test"])
    say = log if log is not None else (lambda _msg: None)

    report: Dict[str, object] = {
        "seed": seed,
        "quick": bool(quick),
        "torch_version": str(torch.__version__),
        "match_tol_px": MATCH_TOL,
        "dataset": data.summary(),
    }

    say("== Training CNN (augmentation on) ==")
    main_cfg = TrainConfig(epochs=sizes["epochs"], augment=True, seed=seed)
    main_result = train_model(data.train, data.val, main_cfg, log=say)
    report["cnn"] = _evaluate_cnn(main_result, data)
    report["_model"] = main_result.model  # removed before JSON serialisation

    say("== Tuning Harris rel_threshold on validation ==")
    h_threshold, h_table = select_harris_threshold(data.val)
    h_det = harris_detect(data.test, h_threshold)
    report["harris"] = {
        "min_distance": HARRIS_MIN_DISTANCE,
        "val_rel_threshold": h_threshold,
        "val_threshold_table": h_table,
        "test": evaluate(data.test, h_det).as_dict(),
        "slices": failure_slices(data.test, h_det),
    }

    if ablation:
        say("== Training CNN (augmentation off, ablation) ==")
        abl_cfg = TrainConfig(epochs=sizes["epochs"], augment=False, seed=seed)
        abl_result = train_model(data.train, data.val, abl_cfg, log=say)
        report["ablation_no_augmentation"] = _evaluate_cnn(abl_result, data)
    else:
        report["ablation_no_augmentation"] = None
    return report


def _fmt_counts(c: Dict[str, float]) -> str:
    return (
        f"P={c['precision']:.3f} R={c['recall']:.3f} F1={c['f1']:.3f} "
        f"(matched {c['matched']}/{c['truth']}, false {c['false']}/{c['detections']})"
    )


def print_learned_report(report: Dict[str, object]) -> None:
    ds = report["dataset"]
    print("== Dataset (synthetic rectangles, seeded) ==")
    print(
        f"train={ds['train']['scenes']} val={ds['val']['scenes']} test={ds['test']['scenes']} "
        f"train/val noise={ds['train_noise_levels']} test noise={ds['test_noise_levels']} "
        f"layout overlap={ds['layout_overlap']} rejected duplicates={ds['rejected_duplicate_layouts']}"
    )
    cnn = report["cnn"]
    harris = report["harris"]
    abl = report.get("ablation_no_augmentation")
    print(f"== Test split, match radius {report['match_tol_px']:g} px ==")
    print(
        f"cnn (aug, epoch {cnn['best_epoch']}, thr {cnn['val_threshold']:g}): "
        + _fmt_counts(cnn["test"])
    )
    if abl is not None:
        print(
            f"cnn (no aug, epoch {abl['best_epoch']}, thr {abl['val_threshold']:g}): "
            + _fmt_counts(abl["test"])
        )
    print(f"harris (rel_threshold {harris['val_rel_threshold']:g}): " + _fmt_counts(harris["test"]))
    print("== Test slices by noise_std (precision / recall) ==")
    for bucket, c in cnn["slices"]["noise_std"].items():
        line = f"noise {bucket}: cnn P={c['precision']:.3f} R={c['recall']:.3f}"
        if abl is not None:
            a = abl["slices"]["noise_std"][bucket]
            line += f" | cnn-noaug P={a['precision']:.3f} R={a['recall']:.3f}"
        h = harris["slices"]["noise_std"][bucket]
        line += f" | harris P={h['precision']:.3f} R={h['recall']:.3f}"
        print(line)
    print("== Corner recall by slice (cnn | harris) ==")
    for name in ("corner_contrast", "rect_min_side"):
        for bucket, c in cnn["slices"][name].items():
            h = harris["slices"][name][bucket]
            print(f"{name} {bucket}: {c['recall']:.3f} | {h['recall']:.3f} ({c['corners']} corners)")
    print("== Worst test scenes for the CNN (index, noise, rects, missed, false) ==")
    for d in cnn["slices"]["worst_scenes"]:
        print(f"#{d['index']} noise={d['noise_std']:g} rects={d['rects']} missed={d['missed']} false={d['false']}")
    print(
        f"train time: cnn {cnn['train_seconds']:.1f} s"
        + (f", ablation {abl['train_seconds']:.1f} s" if abl is not None else "")
        + " (host CPU, this run only)"
    )
    print(
        "Note: one seeded synthetic run; figures describe these scenes and noise levels only."
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Learned corner detection on synthetic scenes")
    parser.add_argument("--quick", action="store_true", help="small CPU-friendly run")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--train-scenes", type=int, default=None)
    parser.add_argument("--val-scenes", type=int, default=None)
    parser.add_argument("--test-scenes", type=int, default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--no-ablation", action="store_true", help="skip the no-augmentation model")
    parser.add_argument("--json", type=Path, default=None, help="also write the report as JSON")
    parser.add_argument(
        "--save-checkpoint", type=Path, default=None, help="save the selected model state_dict"
    )
    parser.add_argument("--quiet", action="store_true", help="do not print per-epoch lines")
    args = parser.parse_args(argv)

    if torch is None:
        print(
            "error: PyTorch is not installed; run "
            "'.venv/bin/pip install -r requirements-learned.txt'",
            file=sys.stderr,
        )
        return 3
    try:
        report = run_learned_experiment(
            seed=args.seed,
            quick=bool(args.quick),
            n_train=args.train_scenes,
            n_val=args.val_scenes,
            n_test=args.test_scenes,
            epochs=args.epochs,
            ablation=not args.no_ablation,
            log=None if args.quiet else print,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    model = report.pop("_model")
    print_learned_report(report)
    if args.save_checkpoint is not None:
        torch.save(
            {"state_dict": model.state_dict(), "config": report["cnn"]["config"]},
            args.save_checkpoint,
        )
    if args.json is not None:
        args.json.write_text(json.dumps(report, indent=2, default=float) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
