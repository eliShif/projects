"""Differentiable 3D Gaussian splatting on a synthetic scene (PyTorch, CPU).

A small, dense (non-tiled) re-implementation of the rendering model behind
3D Gaussian Splatting, sized for CPU experiments on tiny images:

1. **Scene** - a seeded set of isotropic, coloured 3D Gaussians inside a cube
   (``random_gaussian_scene``). This is the ground truth.
2. **Cameras** - pinhole cameras with known intrinsics and extrinsics on a ring
   around the scene, all looking at the origin (``ring_cameras``). Views are split
   into train / validation / test by interleaving, so every held-out view lies
   between two training views (``split_view_indices``); a shared camera between
   splits is rejected (``check_disjoint_views``).
3. **Projection** - each Gaussian mean is projected with the pinhole model and its
   covariance with the local (EWA) Jacobian of the projection:
   ``Sigma_2d = s^2 J J^T + blur * I`` (``project_gaussians``).
4. **Rendering** - per-pixel alpha from the 2-D Gaussian, sorted front to back by
   depth and alpha-composited over a background (``render``). Everything is
   differentiable with respect to means, scales, colours and opacities.
5. **Fitting** - a new set of Gaussians starts from seeded random positions and is
   optimised with Adam on the training views only (``fit_splats``). The validation
   PSNR is measured every ``eval_every`` iterations and the iteration with the best
   validation PSNR is restored.
6. **Evaluation** - PSNR on the held-out test views for the fitted model, for the
   un-optimised initialisation and for a constant image with the mean training colour.
7. **Efficiency** - Gaussians are pruned by opacity; PSNR and CPU render time are
   reported against the number of Gaussians kept.

This is a teaching-scale prototype: no CUDA rasteriser, no tiling, no anisotropic
covariances, no spherical harmonics, no densification and no real images. Every
number printed by the CLI is computed by that run on seeded synthetic data.

Run: ``python -m sigvision.splat3d --quick``
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from .learned import TorchUnavailable, _require_int
from .perf import time_calls_us

try:  # optional dependency
    import torch
except (ImportError, OSError) as _exc:  # pragma: no cover - depends on the environment
    torch = None  # type: ignore[assignment]
    _TORCH_IMPORT_ERROR: Optional[BaseException] = _exc
else:
    _TORCH_IMPORT_ERROR = None

NEAR = 0.2  # Gaussians whose centre depth is <= NEAR are not rendered
BLUR = 0.3  # screen-space dilation (px^2) added to every projected covariance
MAX_ALPHA = 0.99
CAMERA_RADIUS = 4.0
FOV_DEG = 55.0
ELEVATION_AMPLITUDE = 0.35  # radians; elevation = amplitude * sin(azimuth)
SCENE_EXTENT = 0.8  # Gaussian means lie in [-SCENE_EXTENT, SCENE_EXTENT]^3
GT_SCALE_RANGE = (0.12, 0.3)
GT_OPACITY_RANGE = (0.6, 0.95)
GT_COLOUR_RANGE = (0.1, 1.0)
KEEP_FRACTIONS = (1.0, 0.75, 0.5, 0.25)

QUICK_SIZES = {
    "image_size": 32,
    "n_views": 24,
    "n_gt": 24,
    "n_gaussians": 48,
    "iterations": 300,
    "eval_every": 25,
    "timing_repeats": 10,
}
FULL_SIZES = {
    "image_size": 48,
    "n_views": 36,
    "n_gt": 32,
    "n_gaussians": 96,
    "iterations": 800,
    "eval_every": 50,
    "timing_repeats": 20,
}
_MINIMUMS = {"image_size": 4, "n_views": 4}


def torch_available() -> bool:
    return torch is not None


def _require_torch() -> None:
    if torch is None:
        raise TorchUnavailable(
            "PyTorch is not installed; install it with "
            "'.venv/bin/pip install -r requirements-learned.txt' "
            f"(import error: {_TORCH_IMPORT_ERROR})"
        )


def _require_positive(name: str, value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a positive finite number") from None
    if not (math.isfinite(v) and v > 0.0):
        raise ValueError(f"{name} must be a positive finite number")
    return v


def _require_range(name: str, value: Sequence[float], low: float, high: float) -> Tuple[float, float]:
    try:
        lo, hi = float(value[0]), float(value[1])
    except (TypeError, ValueError, IndexError):
        raise ValueError(f"{name} must be a (low, high) pair") from None
    if not (math.isfinite(lo) and math.isfinite(hi) and low <= lo <= hi <= high):
        raise ValueError(f"{name} must satisfy {low} <= low <= high <= {high}")
    return lo, hi


# --------------------------------------------------------------------------
# cameras (NumPy only)
# --------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Camera:
    """Pinhole camera: ``x_cam = rotation @ x_world + translation``.

    Camera axes: +x right, +y down, +z forward (viewing direction). Pixel
    ``(row, col)`` has its centre at image coordinates ``(v, u) = (row, col)``, and
    the principal point is the image centre.
    """

    rotation: np.ndarray
    translation: np.ndarray
    focal: float
    width: int
    height: int

    def __post_init__(self) -> None:
        rot = np.asarray(self.rotation, dtype=float)
        trans = np.asarray(self.translation, dtype=float)
        if rot.shape != (3, 3) or not np.all(np.isfinite(rot)):
            raise ValueError("rotation must be a finite 3x3 matrix")
        if not np.allclose(rot @ rot.T, np.eye(3), atol=1e-6) or np.linalg.det(rot) <= 0.0:
            raise ValueError("rotation must be a proper rotation matrix")
        if trans.shape != (3,) or not np.all(np.isfinite(trans)):
            raise ValueError("translation must be a finite 3-vector")
        object.__setattr__(self, "rotation", rot)
        object.__setattr__(self, "translation", trans)
        object.__setattr__(self, "focal", _require_positive("focal", self.focal))
        object.__setattr__(self, "width", _require_int("width", self.width, 1))
        object.__setattr__(self, "height", _require_int("height", self.height, 1))

    @property
    def center(self) -> np.ndarray:
        """Camera centre in world coordinates."""
        return -self.rotation.T @ self.translation

    @property
    def principal_point(self) -> Tuple[float, float]:
        """``(cx, cy)`` in pixels."""
        return (self.width - 1) / 2.0, (self.height - 1) / 2.0


def focal_from_fov(width: int, fov_deg: float) -> float:
    """Focal length in pixels for a horizontal field of view."""
    width = _require_int("width", width, 1)
    fov = _require_positive("fov_deg", fov_deg)
    if fov >= 180.0:
        raise ValueError("fov_deg must lie in (0, 180)")
    return 0.5 * width / math.tan(math.radians(fov) / 2.0)


def look_at(
    eye: Sequence[float],
    target: Sequence[float],
    focal: float,
    width: int,
    height: int,
    up: Sequence[float] = (0.0, 0.0, 1.0),
) -> Camera:
    """Camera at ``eye`` looking at ``target``; world ``up`` maps to image up (-y)."""
    e = np.asarray(eye, dtype=float)
    tgt = np.asarray(target, dtype=float)
    u = np.asarray(up, dtype=float)
    for name, vec in (("eye", e), ("target", tgt), ("up", u)):
        if vec.shape != (3,) or not np.all(np.isfinite(vec)):
            raise ValueError(f"{name} must be a finite 3-vector")
    fwd = tgt - e
    norm = float(np.linalg.norm(fwd))
    if norm < 1e-12:
        raise ValueError("eye and target must differ")
    fwd = fwd / norm
    right = np.cross(fwd, u)
    rn = float(np.linalg.norm(right))
    if rn < 1e-9:
        raise ValueError("up must not be parallel to the viewing direction")
    right = right / rn
    down = np.cross(fwd, right)
    rot = np.stack([right, down, fwd])
    return Camera(rot, -rot @ e, focal, width, height)


def ring_cameras(
    n_views: int,
    image_size: int,
    radius: float = CAMERA_RADIUS,
    fov_deg: float = FOV_DEG,
    elevation_amplitude: float = ELEVATION_AMPLITUDE,
) -> List[Camera]:
    """``n_views`` cameras on a ring around the origin, all looking at the origin.

    Azimuth ``2 pi i / n``; elevation ``amplitude * sin(azimuth)``, so the ring is
    tilted and neighbouring views differ in both angles. When ``n`` is a multiple of
    4 the elevation extremes (``i = n/4`` and ``3n/4``) are training views under
    ``split_view_indices``, so every held-out elevation lies between the elevations
    of its two neighbouring training views.
    """
    n = _require_int("n_views", n_views, 4)
    size = _require_int("image_size", image_size, 4)
    r = _require_positive("radius", radius)
    amp = float(elevation_amplitude)
    if not (math.isfinite(amp) and 0.0 <= amp <= 1.2):
        raise ValueError("elevation_amplitude must lie in [0, 1.2] radians")
    focal = focal_from_fov(size, fov_deg)
    cams = []
    for i in range(n):
        az = 2.0 * math.pi * i / n
        el = amp * math.sin(az)
        eye = r * np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)])
        cams.append(look_at(eye, (0.0, 0.0, 0.0), focal, size, size))
    return cams


def project_points(points, camera: Camera) -> Tuple[np.ndarray, np.ndarray]:
    """Pinhole projection of world points; returns ``(uv, depth)``.

    Raises ``ValueError`` for points at depth <= ``NEAR`` (behind or at the camera).
    """
    p = np.asarray(points, dtype=float)
    if p.ndim == 1:
        p = p[None, :]
    if p.ndim != 2 or p.shape[1] != 3 or p.shape[0] == 0 or not np.all(np.isfinite(p)):
        raise ValueError("points must be a non-empty finite (N, 3) array")
    cam = p @ camera.rotation.T + camera.translation
    z = cam[:, 2]
    if np.any(z <= NEAR):
        raise ValueError(f"points must lie in front of the camera (depth > {NEAR})")
    cx, cy = camera.principal_point
    uv = np.stack([camera.focal * cam[:, 0] / z + cx, camera.focal * cam[:, 1] / z + cy], axis=1)
    return uv, z


def _centre(item) -> np.ndarray:
    cam = item.camera if hasattr(item, "camera") else item
    return cam.center


def check_disjoint_views(reference: Sequence, other: Sequence, tol: float = 1e-6) -> None:
    """Raise ``ValueError`` if a camera in ``other`` coincides with one in ``reference``.

    Items may be ``Camera`` or ``View`` objects. This is the leakage check for
    novel-view evaluation: a held-out view must not reuse a training camera.
    """
    ref = [_centre(x) for x in reference]
    for j, item in enumerate(other):
        c = _centre(item)
        for i, rc in enumerate(ref):
            if float(np.linalg.norm(c - rc)) <= tol:
                raise ValueError(f"view {j} reuses camera {i} of the reference split")


def min_angle_deg(reference: Sequence, other: Sequence) -> float:
    """Smallest angle (degrees, seen from the origin) between cameras of two splits."""
    if not reference or not other:
        raise ValueError("both splits must be non-empty")
    best = math.inf
    for a in other:
        ca = _centre(a)
        for b in reference:
            cb = _centre(b)
            cos = float(np.dot(ca, cb) / (np.linalg.norm(ca) * np.linalg.norm(cb)))
            best = min(best, math.degrees(math.acos(max(-1.0, min(1.0, cos)))))
    return best


def split_view_indices(n_views: int) -> Dict[str, List[int]]:
    """Interleaved split: ``i % 4`` in {0, 2} train, 1 validation, 3 test.

    Every validation and test view therefore sits between two training views on
    the ring (interpolation, not extrapolation, of the viewpoint).
    """
    n = _require_int("n_views", n_views, 4)
    return {
        "train": [i for i in range(n) if i % 4 in (0, 2)],
        "val": [i for i in range(n) if i % 4 == 1],
        "test": [i for i in range(n) if i % 4 == 3],
    }


# --------------------------------------------------------------------------
# scenes, views and metrics (NumPy only)
# --------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class GaussianScene:
    """Isotropic 3D Gaussians: means (N, 3), scales (N,), colours (N, 3), opacities (N,)."""

    means: np.ndarray
    scales: np.ndarray
    colors: np.ndarray
    opacities: np.ndarray

    def __post_init__(self) -> None:
        m = np.asarray(self.means, dtype=float)
        s = np.asarray(self.scales, dtype=float)
        c = np.asarray(self.colors, dtype=float)
        o = np.asarray(self.opacities, dtype=float)
        if m.ndim != 2 or m.shape[1] != 3 or m.shape[0] < 1:
            raise ValueError("means must have shape (N, 3) with N >= 1")
        n = m.shape[0]
        if s.shape != (n,) or c.shape != (n, 3) or o.shape != (n,):
            raise ValueError("scales (N,), colors (N, 3) and opacities (N,) must match means")
        if not all(np.all(np.isfinite(a)) for a in (m, s, c, o)):
            raise ValueError("scene parameters must be finite")
        if np.any(s <= 0):
            raise ValueError("scales must be positive")
        if np.any((c < 0) | (c > 1)) or np.any((o < 0) | (o > 1)):
            raise ValueError("colors and opacities must lie in [0, 1]")
        for name, arr in (("means", m), ("scales", s), ("colors", c), ("opacities", o)):
            object.__setattr__(self, name, arr)

    def __len__(self) -> int:
        return int(self.means.shape[0])

    def tensors(self, dtype=None):
        """``(means, scales, colors, opacities)`` as torch tensors (default float64)."""
        _require_torch()
        dt = torch.float64 if dtype is None else dtype
        return tuple(torch.as_tensor(a, dtype=dt) for a in (self.means, self.scales, self.colors, self.opacities))


def random_gaussian_scene(
    n: int,
    seed: int,
    extent: float = SCENE_EXTENT,
    scale_range: Tuple[float, float] = GT_SCALE_RANGE,
    opacity_range: Tuple[float, float] = GT_OPACITY_RANGE,
    colour_range: Tuple[float, float] = GT_COLOUR_RANGE,
) -> GaussianScene:
    """Seeded ground-truth scene (random stream ``SeedSequence([seed, 0])``)."""
    n = _require_int("n", n, 1)
    seed = _require_int("seed", seed, 0)
    ext = _require_positive("extent", extent)
    s_lo, s_hi = _require_range("scale_range", scale_range, 1e-6, 10.0)
    o_lo, o_hi = _require_range("opacity_range", opacity_range, 0.0, 1.0)
    c_lo, c_hi = _require_range("colour_range", colour_range, 0.0, 1.0)
    rng = np.random.default_rng(np.random.SeedSequence([seed, 0]))
    return GaussianScene(
        means=rng.uniform(-ext, ext, (n, 3)),
        scales=rng.uniform(s_lo, s_hi, n),
        colors=rng.uniform(c_lo, c_hi, (n, 3)),
        opacities=rng.uniform(o_lo, o_hi, n),
    )


@dataclass(frozen=True, eq=False)
class View:
    """One camera with its target image, shape ``(height, width, 3)``."""

    camera: Camera
    image: np.ndarray

    def __post_init__(self) -> None:
        img = np.asarray(self.image, dtype=float)
        expected = (self.camera.height, self.camera.width, 3)
        if img.shape != expected:
            raise ValueError(f"image must have shape {expected}, got {img.shape}")
        if not np.all(np.isfinite(img)):
            raise ValueError("image must be finite")
        object.__setattr__(self, "image", img)


def _sq_error(pred, target) -> Tuple[float, int]:
    p = np.asarray(pred, dtype=float)
    t = np.asarray(target, dtype=float)
    if p.shape != t.shape or p.size == 0:
        raise ValueError("pred and target must be non-empty arrays of the same shape")
    if not (np.all(np.isfinite(p)) and np.all(np.isfinite(t))):
        raise ValueError("pred and target must be finite")
    return float(np.sum((p - t) ** 2)), int(p.size)


def _psnr_from_mse(mse: float) -> float:
    return math.inf if mse == 0.0 else 10.0 * math.log10(1.0 / mse)


def psnr(pred, target) -> float:
    """Peak signal-to-noise ratio in dB for images in [0, 1] (``inf`` if identical)."""
    sse, count = _sq_error(pred, target)
    return _psnr_from_mse(sse / count)


def split_psnr(preds: Sequence, targets: Sequence) -> float:
    """PSNR of the MSE pooled over every pixel of every view in a split."""
    if len(preds) != len(targets) or len(preds) == 0:
        raise ValueError("preds and targets must be non-empty and of the same length")
    sse, count = 0.0, 0
    for p, t in zip(preds, targets):
        e, c = _sq_error(p, t)
        sse += e
        count += c
    return _psnr_from_mse(sse / count)


# --------------------------------------------------------------------------
# differentiable projection and rendering (PyTorch)
# --------------------------------------------------------------------------


def _check_gaussians(means, scales, colors, opacities) -> int:
    _require_torch()
    tensors = (means, scales, colors, opacities)
    if not all(isinstance(t, torch.Tensor) for t in tensors):
        raise ValueError("means, scales, colors and opacities must be torch tensors")
    if means.ndim != 2 or means.shape[1] != 3 or means.shape[0] < 1:
        raise ValueError("means must have shape (N, 3) with N >= 1")
    n = int(means.shape[0])
    if scales.shape != (n,) or colors.shape != (n, 3) or opacities.shape != (n,):
        raise ValueError("scales (N,), colors (N, 3) and opacities (N,) must match means")
    if any(t.dtype != means.dtype for t in tensors) or not means.dtype.is_floating_point:
        raise ValueError("all Gaussian parameters must share one floating-point dtype")
    with torch.no_grad():
        if not all(bool(torch.isfinite(t).all()) for t in tensors):
            raise ValueError("Gaussian parameters must be finite")
        if bool((scales <= 0).any()):
            raise ValueError("scales must be positive")
        if bool(((opacities < 0) | (opacities > 1)).any()):
            raise ValueError("opacities must lie in [0, 1]")
    return n


def project_gaussians(means, scales, camera: Camera, blur: float = BLUR):
    """Project isotropic 3D Gaussians; returns ``(uv (N, 2), cov2d (N, 2, 2), depth (N,))``.

    The 2-D covariance is ``s^2 J J^T + blur * I`` with ``J`` the Jacobian of the
    pinhole projection at the camera-space mean (the camera rotation cancels for an
    isotropic Gaussian). Depths <= ``NEAR`` are clamped inside the Jacobian; such
    Gaussians are masked out by ``render``.
    """
    _require_torch()
    blur = float(blur)
    if not (math.isfinite(blur) and blur >= 0.0):
        raise ValueError("blur must be a non-negative finite number")
    rot = torch.as_tensor(camera.rotation, dtype=means.dtype)
    trans = torch.as_tensor(camera.translation, dtype=means.dtype)
    cam = means @ rot.T + trans
    x, y, z = cam.unbind(-1)
    zs = torch.clamp(z, min=NEAR)
    f = float(camera.focal)
    cx, cy = camera.principal_point
    u = f * x / zs + cx
    v = f * y / zs + cy
    a = f / zs
    b = -f * x / (zs * zs)
    d = -f * y / (zs * zs)
    s2 = scales * scales
    c00 = s2 * (a * a + b * b) + blur
    c01 = s2 * (b * d)
    c11 = s2 * (a * a + d * d) + blur
    cov = torch.stack([torch.stack([c00, c01], -1), torch.stack([c01, c11], -1)], -2)
    return torch.stack([u, v], -1), cov, z


def render(means, scales, colors, opacities, camera: Camera, background=None, blur: float = BLUR):
    """Alpha-composited image ``(H, W, 3)`` of the Gaussians seen by ``camera``.

    ``alpha_i(p) = min(opacity_i * exp(-0.5 d^T Sigma_i^-1 d), MAX_ALPHA)``; Gaussians
    are composited front to back by depth: ``C = sum_i T_i alpha_i c_i + T_N * bg`` with
    ``T_i = prod_{j<i} (1 - alpha_j)``. Dense over all pixels and Gaussians.
    """
    _check_gaussians(means, scales, colors, opacities)
    dt = means.dtype
    if background is None:
        bg = torch.zeros(3, dtype=dt)
    else:
        bg = torch.as_tensor(np.asarray(background, dtype=float), dtype=dt)
        if bg.shape != (3,) or not bool(torch.isfinite(bg).all()):
            raise ValueError("background must be a finite RGB triple")
    uv, cov, depth = project_gaussians(means, scales, camera, blur)
    h, w = camera.height, camera.width
    rows = torch.arange(h, dtype=dt).view(1, h, 1)
    cols = torch.arange(w, dtype=dt).view(1, 1, w)
    du = cols - uv[:, 0].view(-1, 1, 1)
    dv = rows - uv[:, 1].view(-1, 1, 1)
    c00, c01, c11 = cov[:, 0, 0], cov[:, 0, 1], cov[:, 1, 1]
    det = c00 * c11 - c01 * c01
    i00 = (c11 / det).view(-1, 1, 1)
    i01 = (-c01 / det).view(-1, 1, 1)
    i11 = (c00 / det).view(-1, 1, 1)
    power = -0.5 * (i00 * du * du + 2.0 * i01 * du * dv + i11 * dv * dv)
    visible = (depth > NEAR).to(dt).view(-1, 1, 1)
    alpha = torch.clamp(opacities.view(-1, 1, 1) * torch.exp(power), max=MAX_ALPHA) * visible
    order = torch.argsort(depth.detach(), stable=True)
    alpha = alpha[order]
    col = colors[order]
    trans = torch.cumprod(1.0 - alpha, dim=0)
    before = torch.cat([torch.ones_like(alpha[:1]), trans[:-1]], dim=0)
    image = torch.einsum("nhw,nc->hwc", before * alpha, col)
    return image + trans[-1].unsqueeze(-1) * bg


def prune_by_opacity(means, scales, colors, opacities, keep: int):
    """Keep the ``keep`` most opaque Gaussians (original order preserved)."""
    n = _check_gaussians(means, scales, colors, opacities)
    keep = _require_int("keep", keep, 1)
    if keep > n:
        raise ValueError(f"keep must be <= the number of Gaussians ({n})")
    idx = torch.argsort(opacities.detach(), descending=True, stable=True)[:keep]
    idx = torch.sort(idx).values
    return means[idx], scales[idx], colors[idx], opacities[idx]


def render_views(gaussians, views: Sequence[View], background=None) -> List[np.ndarray]:
    """Render ``gaussians = (means, scales, colors, opacities)`` for every view (no grad)."""
    _require_torch()
    with torch.no_grad():
        return [render(*gaussians, v.camera, background).cpu().numpy().astype(float) for v in views]


def views_psnr(gaussians, views: Sequence[View], background=None) -> float:
    return split_psnr(render_views(gaussians, views, background), [v.image for v in views])


# --------------------------------------------------------------------------
# fitting
# --------------------------------------------------------------------------


def _logit(p: float) -> float:
    return math.log(p / (1.0 - p))


class SplatParams:
    """Unconstrained parameters: means, log-scales, colour logits, opacity logits."""

    def __init__(self, means, log_scales, color_logits, opacity_logits) -> None:
        _require_torch()
        self.means = means.detach().clone().requires_grad_(True)
        self.log_scales = log_scales.detach().clone().requires_grad_(True)
        self.color_logits = color_logits.detach().clone().requires_grad_(True)
        self.opacity_logits = opacity_logits.detach().clone().requires_grad_(True)
        _check_gaussians(*self.activated(detach=True))

    @classmethod
    def random_init(
        cls, n: int, seed: int, extent: float, init_scale: float, init_opacity: float
    ) -> "SplatParams":
        """Seeded random means in a cube (stream ``SeedSequence([seed, 1])``), grey colour."""
        _require_torch()
        n = _require_int("n", n, 1)
        rng = np.random.default_rng(np.random.SeedSequence([_require_int("seed", seed, 0), 1]))
        means = rng.uniform(-extent, extent, (n, 3))
        f32 = torch.float32
        return cls(
            torch.as_tensor(means, dtype=f32),
            torch.full((n,), math.log(init_scale), dtype=f32),
            torch.zeros((n, 3), dtype=f32),
            torch.full((n,), _logit(init_opacity), dtype=f32),
        )

    @classmethod
    def from_state(cls, state: Dict[str, object]) -> "SplatParams":
        return cls(state["means"], state["log_scales"], state["color_logits"], state["opacity_logits"])

    def __len__(self) -> int:
        return int(self.means.shape[0])

    def parameters(self) -> List[object]:
        return [self.means, self.log_scales, self.color_logits, self.opacity_logits]

    def activated(self, detach: bool = False):
        """``(means, scales, colors, opacities)`` in the form ``render`` expects."""
        out = (
            self.means,
            torch.exp(self.log_scales),
            torch.sigmoid(self.color_logits),
            torch.sigmoid(self.opacity_logits),
        )
        return tuple(t.detach() for t in out) if detach else out

    def state(self) -> Dict[str, object]:
        return {
            "means": self.means.detach().clone(),
            "log_scales": self.log_scales.detach().clone(),
            "color_logits": self.color_logits.detach().clone(),
            "opacity_logits": self.opacity_logits.detach().clone(),
        }

    def load_state(self, state: Dict[str, object]) -> None:
        with torch.no_grad():
            self.means.copy_(state["means"])
            self.log_scales.copy_(state["log_scales"])
            self.color_logits.copy_(state["color_logits"])
            self.opacity_logits.copy_(state["opacity_logits"])


@dataclass
class FitConfig:
    n_gaussians: int = 48
    iterations: int = 300
    eval_every: int = 25
    lr_means: float = 0.01
    lr_other: float = 0.05
    init_scale: float = 0.2
    init_extent: float = SCENE_EXTENT
    init_opacity: float = 0.5
    seed: int = 0

    def __post_init__(self) -> None:
        _require_int("n_gaussians", self.n_gaussians, 1)
        _require_int("iterations", self.iterations, 1)
        _require_int("eval_every", self.eval_every, 1)
        _require_int("seed", self.seed, 0)
        for name in ("lr_means", "lr_other", "init_scale", "init_extent"):
            _require_positive(name, getattr(self, name))
        p = float(self.init_opacity)
        if not (math.isfinite(p) and 0.0 < p < 1.0):
            raise ValueError("init_opacity must lie in (0, 1)")


@dataclass
class FitResult:
    params: SplatParams
    init_state: Dict[str, object]
    history: List[Dict[str, float]]
    best_iteration: int
    fit_seconds: float
    config: FitConfig


def _check_views(name: str, views: Sequence[View]) -> None:
    if len(views) == 0:
        raise ValueError(f"{name} views must not be empty")
    if not all(isinstance(v, View) for v in views):
        raise ValueError(f"{name} views must be View objects")


def fit_splats(
    train: Sequence[View],
    val: Sequence[View],
    config: Optional[FitConfig] = None,
    log: Optional[Callable[[str], None]] = None,
) -> FitResult:
    """Fit Gaussians to the training views; keep the iteration with the best validation PSNR.

    Validation PSNR is recorded at iteration 0 (the initialisation), every
    ``eval_every`` iterations and at the last iteration. Ties keep the earlier
    iteration. The loss is the mean per-view MSE over all training views.
    """
    _require_torch()
    cfg = config if config is not None else FitConfig()
    _check_views("train", train)
    _check_views("val", val)
    check_disjoint_views(train, val)
    params = SplatParams.random_init(
        cfg.n_gaussians, cfg.seed, cfg.init_extent, cfg.init_scale, cfg.init_opacity
    )
    init_state = params.state()
    targets = [torch.as_tensor(v.image, dtype=torch.float32) for v in train]
    optimiser = torch.optim.Adam(
        [
            {"params": [params.means], "lr": cfg.lr_means},
            {"params": [params.log_scales, params.color_logits, params.opacity_logits], "lr": cfg.lr_other},
        ]
    )
    history: List[Dict[str, float]] = []
    best: Dict[str, object] = {}

    def record(iteration: int) -> None:
        g = params.activated(detach=True)
        entry = {
            "iteration": iteration,
            "train_psnr": views_psnr(g, train),
            "val_psnr": views_psnr(g, val),
        }
        history.append(entry)
        if not best or entry["val_psnr"] > best["entry"]["val_psnr"]:
            best["entry"] = entry
            best["state"] = params.state()
        if log is not None:
            log(
                f"iter {iteration:4d} train_psnr={entry['train_psnr']:.2f} dB "
                f"val_psnr={entry['val_psnr']:.2f} dB"
            )

    start = time.perf_counter()
    record(0)
    for it in range(1, cfg.iterations + 1):
        optimiser.zero_grad()
        g = params.activated()
        loss = sum(torch.mean((render(*g, v.camera) - t) ** 2) for v, t in zip(train, targets))
        loss = loss / len(train)
        loss.backward()
        optimiser.step()
        if it % cfg.eval_every == 0 or it == cfg.iterations:
            record(it)
    elapsed = time.perf_counter() - start
    params.load_state(best["state"])
    return FitResult(
        params=params,
        init_state=init_state,
        history=history,
        best_iteration=int(best["entry"]["iteration"]),
        fit_seconds=elapsed,
        config=cfg,
    )


# --------------------------------------------------------------------------
# dataset, experiment and CLI
# --------------------------------------------------------------------------


@dataclass
class SplatDataset:
    scene: GaussianScene
    train: List[View]
    val: List[View]
    test: List[View]

    def summary(self) -> Dict[str, object]:
        def azimuths(views: Sequence[View]) -> List[float]:
            return [round(math.degrees(math.atan2(v.camera.center[1], v.camera.center[0])) % 360.0, 3) for v in views]

        cam = self.train[0].camera
        return {
            "image_size": [cam.height, cam.width],
            "gt_gaussians": len(self.scene),
            "focal_px": cam.focal,
            "camera_radius": float(np.linalg.norm(cam.center)),
            "views": {"train": len(self.train), "val": len(self.val), "test": len(self.test)},
            "azimuth_deg": {
                "train": azimuths(self.train),
                "val": azimuths(self.val),
                "test": azimuths(self.test),
            },
            "min_angle_to_train_deg": {
                "val": min_angle_deg(self.train, self.val),
                "test": min_angle_deg(self.train, self.test),
            },
        }


def build_splat_dataset(seed: int, image_size: int, n_views: int, n_gt: int) -> SplatDataset:
    """Ground-truth scene, ring cameras and rendered target images, split by view."""
    _require_torch()
    scene = random_gaussian_scene(n_gt, seed)
    cams = ring_cameras(n_views, image_size)
    gt = scene.tensors(torch.float64)
    views = [View(c, img) for c, img in zip(cams, render_views(gt, [_Blank(c) for c in cams]))]
    idx = split_view_indices(n_views)
    data = SplatDataset(
        scene=scene,
        train=[views[i] for i in idx["train"]],
        val=[views[i] for i in idx["val"]],
        test=[views[i] for i in idx["test"]],
    )
    check_disjoint_views(data.train, data.val)
    check_disjoint_views(data.train, data.test)
    check_disjoint_views(data.val, data.test)
    return data


@dataclass(frozen=True)
class _Blank:
    """Camera holder used to render ground truth before a ``View`` exists."""

    camera: Camera


def _mean_colour_images(train: Sequence[View], views: Sequence[View]) -> List[np.ndarray]:
    colour = np.mean(np.stack([v.image for v in train]), axis=(0, 1, 2))
    return [np.broadcast_to(colour, v.image.shape).copy() for v in views]


def run_splat_experiment(
    seed: int = 0,
    quick: bool = True,
    image_size: Optional[int] = None,
    n_views: Optional[int] = None,
    n_gt: Optional[int] = None,
    n_gaussians: Optional[int] = None,
    iterations: Optional[int] = None,
    eval_every: Optional[int] = None,
    keep_fractions: Sequence[float] = KEEP_FRACTIONS,
    log: Optional[Callable[[str], None]] = None,
) -> Dict[str, object]:
    """Fit on training views, select on validation, report test PSNR, baselines and pruning."""
    _require_torch()
    seed = _require_int("seed", seed, 0)
    sizes = dict(QUICK_SIZES if quick else FULL_SIZES)
    overrides = (
        ("image_size", image_size),
        ("n_views", n_views),
        ("n_gt", n_gt),
        ("n_gaussians", n_gaussians),
        ("iterations", iterations),
        ("eval_every", eval_every),
    )
    for key, value in overrides:
        if value is not None:
            sizes[key] = _require_int(key, value, _MINIMUMS.get(key, 1))
    fractions = [float(f) for f in keep_fractions]
    if not fractions or not all(math.isfinite(f) and 0.0 < f <= 1.0 for f in fractions):
        raise ValueError("keep_fractions must be a non-empty list of values in (0, 1]")
    say = log if log is not None else (lambda _msg: None)

    data = build_splat_dataset(seed, sizes["image_size"], sizes["n_views"], sizes["n_gt"])
    cfg = FitConfig(
        n_gaussians=sizes["n_gaussians"],
        iterations=sizes["iterations"],
        eval_every=sizes["eval_every"],
        seed=seed,
    )
    say("== Fitting Gaussians to the training views ==")
    fit = fit_splats(data.train, data.val, cfg, log=say)
    fitted = fit.params.activated(detach=True)
    init = SplatParams.from_state(fit.init_state).activated(detach=True)

    def scores(gaussians) -> Dict[str, float]:
        return {
            "train": views_psnr(gaussians, data.train),
            "val": views_psnr(gaussians, data.val),
            "test": views_psnr(gaussians, data.test),
        }

    mean_colour = {
        name: split_psnr(_mean_colour_images(data.train, views), [v.image for v in views])
        for name, views in (("train", data.train), ("val", data.val), ("test", data.test))
    }
    report: Dict[str, object] = {
        "seed": seed,
        "quick": bool(quick),
        "torch_version": str(torch.__version__),
        "torch_threads": int(torch.get_num_threads()),
        "device": "cpu",
        "dataset": data.summary(),
        "fit": {
            "config": asdict(cfg),
            "best_iteration": fit.best_iteration,
            "history": fit.history,
            "fit_seconds": fit.fit_seconds,
        },
        "psnr_db": {
            "fitted": scores(fitted),
            "init_no_optimisation": scores(init),
            "mean_training_colour": mean_colour,
        },
    }

    say("== Opacity pruning ==")
    pruning = []
    timing_cam = data.test[0].camera
    for frac in fractions:
        keep = max(1, int(round(frac * len(fit.params))))
        pruned = prune_by_opacity(*fitted, keep)

        def _render_once(g=pruned) -> None:
            with torch.no_grad():
                render(*g, timing_cam)

        timing = time_calls_us(_render_once, sizes["timing_repeats"], warmup=1)
        pruning.append(
            {
                "keep_fraction": frac,
                "gaussians": keep,
                "min_opacity_kept": float(pruned[3].min()),
                "val_psnr": views_psnr(pruned, data.val),
                "test_psnr": views_psnr(pruned, data.test),
                "render_p50_us": timing["p50_us"],
                "render_p95_us": timing["p95_us"],
                "timing_repeats": int(timing["repeats"]),
            }
        )
    report["pruning"] = pruning
    return report


def print_splat_report(report: Dict[str, object]) -> None:
    ds = report["dataset"]
    fit = report["fit"]
    ps = report["psnr_db"]
    print("== Synthetic Gaussian scene (seeded) ==")
    print(
        f"gt gaussians={ds['gt_gaussians']} image={ds['image_size'][0]}x{ds['image_size'][1]} "
        f"focal={ds['focal_px']:.2f} px views train={ds['views']['train']} val={ds['views']['val']} "
        f"test={ds['views']['test']} min angle to train: val={ds['min_angle_to_train_deg']['val']:.1f} deg "
        f"test={ds['min_angle_to_train_deg']['test']:.1f} deg"
    )
    print("== Fit (iteration selected on validation PSNR) ==")
    print(
        f"fitted gaussians={fit['config']['n_gaussians']} iterations={fit['config']['iterations']} "
        f"selected={fit['best_iteration']} fit time {fit['fit_seconds']:.1f} s "
        f"(host CPU, {report['torch_threads']} threads, this run only)"
    )
    print("== PSNR in dB (pooled MSE per split) ==")
    for key, label in (
        ("fitted", "fitted (selected iteration)"),
        ("init_no_optimisation", "initialisation, no optimisation"),
        ("mean_training_colour", "mean training colour"),
    ):
        s = ps[key]
        print(f"{label}: train {s['train']:.2f} val {s['val']:.2f} test {s['test']:.2f}")
    print("== Opacity pruning (test PSNR vs Gaussian count, CPU render time for one view) ==")
    for row in report["pruning"]:
        print(
            f"keep {row['keep_fraction']:.2f}: {row['gaussians']} gaussians "
            f"(min opacity {row['min_opacity_kept']:.3f}) val {row['val_psnr']:.2f} "
            f"test {row['test_psnr']:.2f} dB render p50 {row['render_p50_us']:.0f} us "
            f"p95 {row['render_p95_us']:.0f} us ({row['timing_repeats']} repeats)"
        )
    print(
        "Note: one seeded synthetic scene on CPU; figures describe this scene, "
        "these cameras and this renderer only."
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Differentiable Gaussian splatting on a synthetic scene")
    parser.add_argument("--quick", action="store_true", help="small CPU-friendly run")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--image-size", type=int, default=None)
    parser.add_argument("--views", type=int, default=None, help="cameras on the ring (>= 4)")
    parser.add_argument("--gt-gaussians", type=int, default=None)
    parser.add_argument("--gaussians", type=int, default=None, help="Gaussians to fit")
    parser.add_argument("--iterations", type=int, default=None)
    parser.add_argument("--eval-every", type=int, default=None)
    parser.add_argument("--json", type=Path, default=None, help="also write the report as JSON")
    parser.add_argument("--quiet", action="store_true", help="do not print per-evaluation lines")
    args = parser.parse_args(argv)

    if torch is None:
        print(
            "error: PyTorch is not installed; run "
            "'.venv/bin/pip install -r requirements-learned.txt'",
            file=sys.stderr,
        )
        return 3
    try:
        report = run_splat_experiment(
            seed=args.seed,
            quick=bool(args.quick),
            image_size=args.image_size,
            n_views=args.views,
            n_gt=args.gt_gaussians,
            n_gaussians=args.gaussians,
            iterations=args.iterations,
            eval_every=args.eval_every,
            log=None if args.quiet else print,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print_splat_report(report)
    if args.json is not None:
        args.json.write_text(json.dumps(report, indent=2, default=float) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
