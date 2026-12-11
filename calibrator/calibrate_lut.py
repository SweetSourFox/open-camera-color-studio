#!/usr/bin/env python3
"""
Open-source camera-agnostic Reference (Source) Look -> Target Camera
3D LUT (.cube: 17^3, 33^3, or 65^3; strict embedded cube.c validation for <= 33^3)
and Universal Nikon Flexible Color (.NP3 0310) calibration pipeline.

Clean-Room Upgrades Integrated (A1 / A2 / A3):
  - A1 Fitting Precision & Robustness:
      * Monochrome zero-chroma constraint (--monochrome auto|on|off, auto-detecting
        ACROS / Monochrome / B&W by name or chroma, exact R=G=B with 0.0000 drift,
        optional clean-room --mono-warm / --mono-green toning)
      * Neutral gray axis PCHIP shape-preserving spline anchoring + PAVA monotonic
        luminance protection (eliminates dark/highlight inversions & cast)
      * Sparse 8-corner adaptive distance shrinkage toward global 3x3 linear matrix
        (eliminates corner affine ringing on sparse colorchecker24 extrapolations)
      * Skin-tone perceptual weighting (--skin-weight) on CC24 #1/#2 & CIE Lab skin
        sector + 4-subdomain ΔE00 reporting (All / Skin / Neutral Gray / High-Sat)
  - A2 Color Chrome / FX Blue & Blending:
      * Pure open-source OKLCh high-chroma lightness deepening filter
        (--color-chrome off|weak|strong, --color-chrome-blue off|weak|strong)
      * Unbiased 50/50 & weighted .cube grid blending (--blend-cubes A.cube B.cube)
  - A3 Tetrahedral Gauss-Quadrature Sparse Least-Squares LUT Projector:
      * --projector direct|quadrature & --grid-size 33|17 (fixes 8 vertices + neutral
        gray diagonal via Dirichlet FEM elimination, minimizing continuous tetrahedral
        chord error for both 33^3 cube.c and compact 17^3 XM6 IDM targets)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageOps
from scipy import ndimage
from scipy.interpolate import PchipInterpolator, RBFInterpolator

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from np3_format import convert_cube_to_np3, fit_np3_from_lut
from color_math import (  # noqa: E402
    CubeValidationReport,
    apply_monochrome_projection,
    apply_oklch_color_chrome,
    blend_cube_files,
    delta_e2000_srgb,
    detect_skin_tone_mask,
    evaluate_subdomain_delta_e,
    fit_and_write_np3_from_lut,
    isotonic_non_decreasing,
    linear_to_srgb,
    project_function_to_lut_quadrature,
    srgb_to_lab,
    srgb_to_linear,
    summarize_delta_e,
    tetrahedral_interpolate_lut,
    write_cube_file,
)


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
_MONO_NAME_RE = re.compile(r"(acros|monochrome|mono|b&w|b_w|\bbw\b|noir|tri[-_]?x|hp5|tmax|delta|double[-_]?x)", re.I)


# ---------------------------------------------------------------------------
# 1. Image I/O (8-bit JPG/PNG and 16-bit TIFF/PNG, EXIF-aware)
# ---------------------------------------------------------------------------

def load_image_rgb_with_meta(path: str) -> Tuple[np.ndarray, int]:
    """
    Load an RGB image as float64 in [0.0, 1.0] along with its source bit depth (8, 16, or 32).
    Uses tifffile automatically for 16-bit/float multi-channel TIFFs when available,
    preserving full 16-bit precision for high-resolution camera TIFF/PNG exports.
    """
    ext = Path(path).suffix.lower()
    if ext in (".tif", ".tiff"):
        try:
            import tifffile  # type: ignore

            arr = tifffile.imread(path)
            if arr.ndim == 2:
                arr = np.stack([arr, arr, arr], axis=-1)
            elif arr.ndim == 3 and arr.shape[0] in (3, 4) and arr.shape[-1] not in (3, 4):
                arr = np.transpose(arr, (1, 2, 0))
            if arr.shape[-1] >= 4:
                arr = arr[..., :3]
            if arr.dtype == np.uint16:
                return arr.astype(np.float64) / 65535.0, 16
            if arr.dtype == np.uint8:
                return arr.astype(np.float64) / 255.0, 8
            if np.issubdtype(arr.dtype, np.floating):
                return np.clip(arr.astype(np.float64), 0.0, 1.0), 32
        except Exception:
            pass

    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        arr = np.asarray(im)
        if arr.ndim == 2:
            arr = np.stack([arr, arr, arr], axis=-1)
        elif arr.shape[-1] == 4:
            arr = arr[..., :3]

        if arr.dtype == np.uint8:
            return arr.astype(np.float64) / 255.0, 8
        if arr.dtype == np.uint16:
            return arr.astype(np.float64) / 65535.0, 16
        if np.issubdtype(arr.dtype, np.floating):
            return np.clip(arr.astype(np.float64), 0.0, 1.0), 32
        rgb = im.convert("RGB")
        return np.asarray(rgb, dtype=np.float64) / 255.0, 8


def load_image_rgb_float(path: str) -> np.ndarray:
    """Load an RGB image as float64 in [0.0, 1.0], handling EXIF orientation & 16-bit TIFF/PNG."""
    arr, _ = load_image_rgb_with_meta(path)
    return arr


# ---------------------------------------------------------------------------
# 2. Pure-NumPy/SciPy Projective Homography & Corner Fiducial Detector
# ---------------------------------------------------------------------------

def order_quad_corners(pts: np.ndarray) -> np.ndarray:
    """Order 4 2D points clockwise starting at top-left: [TL, TR, BR, BL]."""
    p = np.asarray(pts, dtype=np.float64).reshape(4, 2)
    s = p[:, 0] + p[:, 1]
    d = p[:, 0] - p[:, 1]
    return np.stack([p[np.argmin(s)], p[np.argmax(d)], p[np.argmax(s)], p[np.argmin(d)]], axis=0)


def compute_homography(src_pts: np.ndarray, dst_pts: np.ndarray) -> np.ndarray:
    """Compute 3x3 projective homography H such that dst ~ H @ src via normalized DLT."""
    src = np.asarray(src_pts, dtype=np.float64).reshape(-1, 2)
    dst = np.asarray(dst_pts, dtype=np.float64).reshape(-1, 2)
    assert src.shape[0] >= 4 and src.shape == dst.shape

    def _norm(pts: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        mean = np.mean(pts, axis=0)
        shifted = pts - mean
        dist = np.mean(np.hypot(shifted[:, 0], shifted[:, 1]))
        scale = math.sqrt(2.0) / max(dist, 1e-12)
        T = np.array(
            [[scale, 0.0, -scale * mean[0]], [0.0, scale, -scale * mean[1]], [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )
        pts_h = np.concatenate([pts, np.ones((pts.shape[0], 1))], axis=1)
        return (T @ pts_h.T).T[:, :2], T

    sn, Ts = _norm(src)
    dn, Td = _norm(dst)
    rows = []
    for (x, y), (u, v) in zip(sn, dn):
        rows.append([-x, -y, -1.0, 0.0, 0.0, 0.0, u * x, u * y, u])
        rows.append([0.0, 0.0, 0.0, -x, -y, -1.0, v * x, v * y, v])
    _, _, vt = np.linalg.svd(np.asarray(rows, dtype=np.float64))
    H = np.linalg.inv(Td) @ vt[-1].reshape(3, 3) @ Ts
    return H / H[2, 2]


def apply_homography(H: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Apply 3x3 homography H to an array of 2D points of shape (..., 2)."""
    arr = np.asarray(pts, dtype=np.float64)
    orig = arr.shape
    p2 = arr.reshape(-1, 2)
    ph = np.concatenate([p2, np.ones((p2.shape[0], 1), dtype=np.float64)], axis=1)
    q = ph @ H.T
    out = q[:, :2] / np.where(np.abs(q[:, 2:3]) > 1e-12, q[:, 2:3], 1e-12)
    return out.reshape(orig)


def _find_11311_runs_1d(
    binary_1d: np.ndarray,
    min_total: float = 10.0,
    max_total: float = 400.0,
) -> List[Tuple[float, float]]:
    """Scan 1D boolean array (True=white) for W:B(1):W(1):B(3):W(1):B(1):W finder runs."""
    n = binary_1d.size
    if n < 14:
        return []
    changes = np.flatnonzero(binary_1d[1:] != binary_1d[:-1]) + 1
    starts = np.concatenate([[0], changes])
    ends = np.concatenate([changes, [n]])
    lengths = ends - starts
    vals = binary_1d[starts]

    matches: List[Tuple[float, float]] = []
    for i in range(lengths.size - 6):
        if vals[i] and (not vals[i + 1]):
            w_out1, b1, w1, b_core, w2, b2, w_out2 = [float(lengths[i + k]) for k in range(7)]
            tot = b1 + w1 + b_core + w2 + b2
            if tot < min_total or tot > max_total:
                continue
            u = tot / 7.0
            if w_out1 < 0.30 * u or w_out2 < 0.30 * u:
                continue
            if (
                0.42 * u <= b1 <= 1.80 * u
                and 0.42 * u <= w1 <= 1.80 * u
                and 0.42 * u <= w2 <= 1.80 * u
                and 0.42 * u <= b2 <= 1.80 * u
                and 1.85 * u <= b_core <= 4.35 * u
            ):
                matches.append((float(starts[i + 3] + 0.5 * b_core), u))
    return matches


def _refine_fiducial_center(luma: np.ndarray, cx: float, cy: float, unit_px: float) -> Tuple[float, float]:
    """Sub-pixel refinement of the 3u x 3u central black core centroid."""
    h, w = luma.shape
    rad = int(max(8, round(2.2 * unit_px)))
    x0, x1 = max(0, int(round(cx)) - rad), min(w, int(round(cx)) + rad + 1)
    y0, y1 = max(0, int(round(cy)) - rad), min(h, int(round(cy)) + rad + 1)
    patch = luma[y0:y1, x0:x1]
    if patch.size == 0:
        return cx, cy

    lo, hi = float(np.percentile(patch, 5)), float(np.percentile(patch, 95))
    thresh = 0.5 * (lo + hi)
    labeled, n_comp = ndimage.label(patch < thresh)
    if n_comp == 0:
        return cx, cy

    ry = min(max(0, int(round(cy)) - y0), patch.shape[0] - 1)
    rx = min(max(0, int(round(cx)) - x0), patch.shape[1] - 1)
    lbl = int(labeled[ry, rx])
    if lbl == 0:
        best_lbl, best_d = 0, 1e18
        for k in range(1, n_comp + 1):
            ys, xs = np.nonzero(labeled == k)
            if ys.size < 4:
                continue
            d = (float(np.mean(xs)) - rx) ** 2 + (float(np.mean(ys)) - ry) ** 2
            if d < best_d:
                best_d, best_lbl = d, k
        lbl = best_lbl
    if lbl == 0:
        return cx, cy

    ys, xs = np.nonzero(labeled == lbl)
    weights = np.clip(thresh - patch[ys, xs], 1e-4, 1.0)
    return float(np.sum(xs * weights) / np.sum(weights)) + x0, float(np.sum(ys * weights) / np.sum(weights)) + y0


def detect_fiducial_corners(img_rgb: np.ndarray) -> np.ndarray:
    """Automatically detect 4 corner 1:1:3:1:1 fiducial markers -> ordered [TL, TR, BR, BL]."""
    h, w, _ = img_rgb.shape
    luma_full = 0.2126 * img_rgb[..., 0] + 0.7152 * img_rgb[..., 1] + 0.0722 * img_rgb[..., 2]

    target_w = min(w, 1280)
    scale = target_w / float(w)
    target_h = max(64, int(round(h * scale)))
    if scale < 0.99:
        luma_pil = Image.fromarray(np.clip(luma_full * 255.0, 0, 255).astype(np.uint8), mode="L")
        luma_small = np.asarray(luma_pil.resize((target_w, target_h), Image.BILINEAR), dtype=np.float64) / 255.0
    else:
        luma_small = luma_full
        scale = 1.0

    win = max(21, int(round(target_w * 0.065)) | 1)
    local_max = ndimage.maximum_filter(luma_small, size=win)
    local_min = ndimage.minimum_filter(luma_small, size=win)
    local_contrast = local_max - local_min
    binary = luma_small > 0.5 * (local_max + local_min)

    min_tot = max(8.0, target_w * 0.010)
    max_tot = target_w * 0.18

    hits: List[Tuple[float, float, float, float]] = []
    step = max(1, target_h // 400)
    for y in range(2, target_h - 2, step):
        for cx, u_h in _find_11311_runs_1d(binary[y, :], min_total=min_tot, max_total=max_tot):
            ix = int(round(cx))
            if ix < 2 or ix >= target_w - 2 or local_contrast[y, ix] < 0.16:
                continue
            for cy, u_v in _find_11311_runs_1d(binary[:, ix], min_total=min_tot, max_total=max_tot):
                if abs(cy - y) <= max(3.0, 1.35 * u_h) and 0.55 <= (u_v / max(u_h, 1e-6)) <= 1.85:
                    iy = int(round(cy))
                    if 0 <= iy < target_h and (not binary[iy, ix]):
                        hits.append((cx, cy, 0.5 * (u_h + u_v), float(local_contrast[iy, ix])))
                    break

    if len(hits) < 4:
        raise RuntimeError(f"Auto fiducial detection found only {len(hits)} raw hits (< 4). Pass --src-corners/--dst-corners.")

    clusters: List[List[Tuple[float, float, float, float]]] = []
    for h_item in hits:
        hx, hy, hu, _ = h_item
        placed = False
        for cl in clusters:
            mx = float(np.mean([p[0] for p in cl]))
            my = float(np.mean([p[1] for p in cl]))
            mu = float(np.mean([p[2] for p in cl]))
            if math.hypot(hx - mx, hy - my) <= max(14.0, 2.5 * max(hu, mu)):
                cl.append(h_item)
                placed = True
                break
        if not placed:
            clusters.append([h_item])

    scored = [
        (
            len(cl) * float(np.mean([p[3] for p in cl])),
            len(cl),
            float(np.mean([p[0] for p in cl])),
            float(np.mean([p[1] for p in cl])),
            float(np.mean([p[2] for p in cl])),
        )
        for cl in clusters
    ]
    scored.sort(key=lambda t: t[0], reverse=True)
    if len(scored) < 4:
        raise RuntimeError(f"Auto fiducial detection found only {len(scored)} clusters (expected 4).")

    from itertools import combinations

    top_k = scored[: min(8, len(scored))]
    best_quad = None
    best_obj = -1.0
    for comb in combinations(range(len(top_k)), 4):
        pts4 = np.array([[top_k[i][2], top_k[i][3]] for i in comb], dtype=np.float64)
        ordered = order_quad_corners(pts4)
        x_c, y_c = ordered[:, 0], ordered[:, 1]
        area = 0.5 * abs(float(np.dot(x_c, np.roll(y_c, -1)) - np.dot(y_c, np.roll(x_c, -1))))
        if area < 0.08 * target_w * target_h:
            continue
        v = np.roll(ordered, -1, axis=0) - ordered
        cross = v[:, 0] * np.roll(v[:, 1], -1) - v[:, 1] * np.roll(v[:, 0], -1)
        if not (np.all(cross > 0) or np.all(cross < 0)):
            continue
        obj = sum(top_k[i][0] for i in comb) * math.sqrt(area)
        if obj > best_obj:
            best_obj = obj
            best_quad = [(top_k[i][2], top_k[i][3], top_k[i][4]) for i in comb]

    if best_quad is None:
        raise RuntimeError("Detected fiducial candidates did not form a valid convex quadrilateral.")

    refined = [list(_refine_fiducial_center(luma_full, cx / scale, cy / scale, u / scale)) for cx, cy, u in best_quad]
    return order_quad_corners(np.asarray(refined, dtype=np.float64))


def parse_corners_arg(spec: str) -> np.ndarray:
    """Parse manual 4-corner string 'x1,y1,x2,y2,x3,y3,x4,y4' into ordered [TL, TR, BR, BL]."""
    nums = [float(x.strip()) for x in re.split(r"[,;\s]+", spec.strip()) if x.strip()]
    if len(nums) != 8:
        raise ValueError(f"Expected 8 numbers (4 x,y pairs) for corners, got {len(nums)}")
    return order_quad_corners(np.asarray(nums, dtype=np.float64).reshape(4, 2))


# ---------------------------------------------------------------------------
# 3. Direct Inverse-Homography Anti-Glare Patch Sampling & Vignetting Removal
# ---------------------------------------------------------------------------

def _bilinear_sample_rgb(img: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    h, w, _ = img.shape
    x = np.clip(xs, 0.0, w - 1.0001)
    y = np.clip(ys, 0.0, h - 1.0001)
    x0, y0 = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    x1, y1 = np.minimum(x0 + 1, w - 1), np.minimum(y0 + 1, h - 1)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return (
        (1.0 - fx) * (1.0 - fy) * img[y0, x0]
        + fx * (1.0 - fy) * img[y0, x1]
        + (1.0 - fx) * fy * img[y1, x0]
        + fx * fy * img[y1, x1]
    )


def _sample_patch_trimmed_mean(
    img: np.ndarray,
    H_canon_to_img: np.ndarray,
    bbox_norm: Sequence[float],
    inner_crop: float = 0.50,
    grid_n: int = 12,
    trim_frac: float = 0.20,
) -> np.ndarray:
    x0, y0, x1, y1 = [float(v) for v in bbox_norm]
    mx = 0.5 * (1.0 - inner_crop) * (x1 - x0)
    my = 0.5 * (1.0 - inner_crop) * (y1 - y0)
    gx, gy = np.meshgrid(np.linspace(x0 + mx, x1 - mx, grid_n), np.linspace(y0 + my, y1 - my, grid_n))
    img_pts = apply_homography(H_canon_to_img, np.stack([gx.ravel(), gy.ravel()], axis=-1))
    samples = _bilinear_sample_rgb(img, img_pts[:, 0], img_pts[:, 1])
    luma = 0.2126 * samples[:, 0] + 0.7152 * samples[:, 1] + 0.0722 * samples[:, 2]
    order = np.argsort(luma)
    k = int(round(samples.shape[0] * trim_frac))
    trimmed = samples[order[k : samples.shape[0] - k]] if k > 0 and 2 * k < samples.shape[0] else samples
    return np.mean(trimmed, axis=0)


def fit_vignetting_field(anchor_centers_norm: np.ndarray, anchor_rgb: np.ndarray) -> Tuple[np.ndarray, float]:
    uv = anchor_centers_norm * 2.0 - 1.0
    u, v = uv[:, 0], uv[:, 1]
    lin = srgb_to_linear(anchor_rgb)
    y_lin = 0.2126 * lin[:, 0] + 0.7152 * lin[:, 1] + 0.0722 * lin[:, 2]
    A = np.stack([np.ones_like(u), u, v, u * u + v * v], axis=-1)
    coeffs = np.linalg.solve(A.T @ A + np.diag([0.0, 1e-3, 1e-3, 1e-3]), A.T @ y_lin)
    norm_coeffs = coeffs / max(float(coeffs[0]), 1e-4)
    falloff_pct = max(0.0, (1.0 - float(norm_coeffs[0] + norm_coeffs[3] * 2.0)) * 100.0)
    return norm_coeffs, falloff_pct


def apply_vignetting_correction(rgb: np.ndarray, centers_norm: np.ndarray, v_coeffs: np.ndarray) -> np.ndarray:
    uv = centers_norm * 2.0 - 1.0
    u, v = uv[:, 0], uv[:, 1]
    gain_field = np.clip(v_coeffs[0] + v_coeffs[1] * u + v_coeffs[2] * v + v_coeffs[3] * (u * u + v * v), 0.55, 1.35)
    return linear_to_srgb(np.clip(srgb_to_linear(rgb) / gain_field[:, None], 0.0, 1.0))


def extract_grid729_samples(
    img_rgb: np.ndarray,
    layout: Dict[str, object],
    corners_px: Optional[np.ndarray] = None,
    correct_vignetting: bool = True,
) -> Dict[str, object]:
    """Detect/rectify grid729 chart, remove vignetting, and extract 729 RGB + 21 gray patches."""
    corners = detect_fiducial_corners(img_rgb) if corners_px is None else order_quad_corners(corners_px)
    detection_mode = "auto_fiducial" if corners_px is None else "manual_corners"
    H_c2i = compute_homography(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]), corners)

    anchors = layout.get("uniformity_anchors_16", [])
    anchor_rgb, anchor_centers = [], []
    for a in anchors:
        b = a["bbox_fid_norm"]
        anchor_rgb.append(_sample_patch_trimmed_mean(img_rgb, H_c2i, b, inner_crop=0.55, grid_n=10))
        anchor_centers.append([0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])])
    anchor_rgb_arr = np.asarray(anchor_rgb, dtype=np.float64) if anchor_rgb else np.zeros((0, 3))
    anchor_centers_arr = np.asarray(anchor_centers, dtype=np.float64) if anchor_centers else np.zeros((0, 2))

    patches_meta = layout["patches_729"]
    rgb_729 = np.empty((len(patches_meta), 3), dtype=np.float64)
    centers_729 = np.empty((len(patches_meta), 2), dtype=np.float64)
    nominal_729 = np.empty((len(patches_meta), 3), dtype=np.float64)
    for i, p in enumerate(patches_meta):
        b = p["bbox_fid_norm"]
        rgb_729[i] = _sample_patch_trimmed_mean(img_rgb, H_c2i, b, inner_crop=0.50, grid_n=12)
        centers_729[i] = [0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])]
        nominal_729[i] = p["srgb_norm"]

    gray_meta = layout["grayscale_21"]
    rgb_gray = np.empty((len(gray_meta), 3), dtype=np.float64)
    centers_gray = np.empty((len(gray_meta), 2), dtype=np.float64)
    nominal_gray = np.empty((len(gray_meta), 3), dtype=np.float64)
    for i, g in enumerate(gray_meta):
        b = g["bbox_fid_norm"]
        rgb_gray[i] = _sample_patch_trimmed_mean(img_rgb, H_c2i, b, inner_crop=0.50, grid_n=12)
        centers_gray[i] = [0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])]
        nominal_gray[i] = g["srgb_norm"]

    v_coeffs = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float64)
    vignetting_pct = 0.0
    vignetting_applied = False
    if correct_vignetting and anchor_rgb_arr.shape[0] >= 8:
        v_coeffs, vignetting_pct = fit_vignetting_field(anchor_centers_arr, anchor_rgb_arr)
        if vignetting_pct > 1.0 or abs(v_coeffs[1]) > 0.015 or abs(v_coeffs[2]) > 0.015:
            rgb_729 = apply_vignetting_correction(rgb_729, centers_729, v_coeffs)
            rgb_gray = apply_vignetting_correction(rgb_gray, centers_gray, v_coeffs)
            vignetting_applied = True

    return {
        "corners_px": corners,
        "detection_mode": detection_mode,
        "H_canon_to_img": H_c2i,
        "rgb_729": rgb_729,
        "nominal_729": nominal_729,
        "rgb_gray21": rgb_gray,
        "nominal_gray21": nominal_gray,
        "vignetting_applied": vignetting_applied,
        "vignetting_corner_falloff_pct": round(vignetting_pct, 2),
        "vignetting_coeffs": [round(float(x), 5) for x in v_coeffs],
    }


def warp_rectified_preview(
    img_rgb: np.ndarray, H_canon_to_img: np.ndarray, out_w: int = 1280, out_h: int = 720
) -> np.ndarray:
    gx, gy = np.meshgrid(np.linspace(-0.04, 1.04, out_w), np.linspace(-0.06, 1.06, out_h))
    pts = apply_homography(H_canon_to_img, np.stack([gx.ravel(), gy.ravel()], axis=-1))
    return np.clip(_bilinear_sample_rgb(img_rgb, pts[:, 0], pts[:, 1]).reshape(out_h, out_w, 3), 0.0, 1.0)


# ---------------------------------------------------------------------------
# 4. First-Class Single & Multi-Exposure Bracketed ColorChecker Classic 24
# ---------------------------------------------------------------------------

def detect_colorchecker24_corners_auto(img_rgb: np.ndarray) -> np.ndarray:
    h, w, _ = img_rgb.shape
    luma = 0.2126 * img_rgb[..., 0] + 0.7152 * img_rgb[..., 1] + 0.0722 * img_rgb[..., 2]
    dark = ndimage.binary_closing(luma < np.percentile(luma, 35), structure=np.ones((7, 7)))
    labeled, n = ndimage.label(dark)
    if n == 0:
        raise RuntimeError("Could not auto-detect ColorChecker24 border; pass --cc24-*-corners.")
    best_mask, best_area = None, 0
    for k in range(1, n + 1):
        m = labeled == k
        area = int(np.sum(m))
        if 0.04 * h * w <= area <= 0.90 * h * w and area > best_area:
            best_area, best_mask = area, m
    if best_mask is None:
        raise RuntimeError("ColorChecker24 auto-detection ambiguous; pass --cc24-*-corners.")
    ys, xs = np.nonzero(best_mask)
    pts = np.stack([xs, ys], axis=-1).astype(np.float64)
    return order_quad_corners(
        np.array(
            [
                pts[np.argmin(pts[:, 0] + pts[:, 1])],
                pts[np.argmax(pts[:, 0] - pts[:, 1])],
                pts[np.argmax(pts[:, 0] + pts[:, 1])],
                pts[np.argmin(pts[:, 0] - pts[:, 1])],
            ],
            dtype=np.float64,
        )
    )


def extract_colorchecker24_samples(
    img_rgb: np.ndarray, corners_px: Optional[np.ndarray] = None, border_inset: float = 0.0
) -> Dict[str, object]:
    corners = detect_colorchecker24_corners_auto(img_rgb) if corners_px is None else order_quad_corners(corners_px)
    mode = "auto_border" if corners_px is None else "manual_corners"
    H = compute_homography(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]), corners)
    rgb_24 = np.empty((24, 3), dtype=np.float64)
    span = 1.0 - 2.0 * border_inset
    for row in range(4):
        for col in range(6):
            bbox = [
                border_inset + (col / 6.0) * span,
                border_inset + (row / 4.0) * span,
                border_inset + ((col + 1) / 6.0) * span,
                border_inset + ((row + 1) / 4.0) * span,
            ]
            rgb_24[row * 6 + col] = _sample_patch_trimmed_mean(img_rgb, H, bbox, inner_crop=0.40, grid_n=10)
    return {"corners_px": corners, "detection_mode": mode, "rgb_24": rgb_24, "gray_6": rgb_24[18:24]}


def extract_bracketed_colorchecker24_set(
    image_paths: Sequence[str], corners_px: Optional[np.ndarray] = None, detect_each: bool = False
) -> Dict[str, object]:
    """Extract & merge ColorChecker Classic 24 patches across N aligned exposure brackets."""
    if not image_paths:
        raise ValueError("No ColorChecker24 image paths provided")
    imgs = [load_image_rgb_float(p) for p in image_paths]
    mid_idx = len(imgs) // 2
    base_corners = order_quad_corners(corners_px) if corners_px is not None else detect_colorchecker24_corners_auto(imgs[mid_idx])
    det_mode = "manual_corners" if corners_px is not None else f"auto_border_mid_bracket_{mid_idx}"

    all_rgb24, all_gray6, luma_meds, patch_ids = [], [], [], []
    for im in imgs:
        c_use = None if (detect_each and corners_px is None) else base_corners
        res = extract_colorchecker24_samples(im, corners_px=c_use)
        all_rgb24.append(res["rgb_24"])
        all_gray6.append(res["gray_6"])
        patch_ids.append(np.arange(24, dtype=np.int64))
        luma_meds.append(
            round(float(np.median(0.2126 * res["rgb_24"][:, 0] + 0.7152 * res["rgb_24"][:, 1] + 0.0722 * res["rgb_24"][:, 2])), 4)
        )

    merged_24 = np.vstack(all_rgb24)
    merged_ids = np.concatenate(patch_ids)
    merged_gray = np.vstack(all_gray6)
    g_order = np.argsort(0.2126 * merged_gray[:, 0] + 0.7152 * merged_gray[:, 1] + 0.0722 * merged_gray[:, 2])

    return {
        "bracket_count": len(imgs),
        "paths": [os.path.abspath(p) for p in image_paths],
        "corners_px": base_corners,
        "detection_mode": det_mode,
        "rgb_all": merged_24,
        "patch_ids": merged_ids,  # 0..23 per bracket (0=Dark Skin, 1=Light Skin, 18..23=Gray)
        "gray_all": merged_gray[g_order],
        "bracket_luma_medians": luma_meds,
    }


def filter_clipped_bracket_pairs(
    X_cc: np.ndarray,
    Y_cc: np.ndarray,
    patch_ids: Optional[np.ndarray] = None,
    clip_hi: float = 0.990,
    clip_lo: float = 0.004,
) -> Tuple[np.ndarray, np.ndarray, Optional[np.ndarray], int]:
    """Filter ambiguous saturated/crushed duplicates from multi-EV bracketed CC24 sets."""
    n = X_cc.shape[0]
    if n <= 24:
        return X_cc, Y_cc, patch_ids, 0
    any_hi = np.any(X_cc >= clip_hi, axis=1)
    all_hi = np.all(X_cc >= clip_hi, axis=1)
    all_lo = np.all(X_cc <= clip_lo, axis=1)
    keep = (~any_hi) & (~all_lo)
    if np.any(all_hi):
        keep[np.flatnonzero(all_hi)[0]] = True
    if np.any(all_lo):
        keep[np.flatnonzero(all_lo)[0]] = True
    dropped = int(n - np.sum(keep))
    ids_out = patch_ids[keep] if patch_ids is not None else None
    return X_cc[keep], Y_cc[keep], ids_out, dropped


# ---------------------------------------------------------------------------
# 5. Exposure / White-Point Diagnostic & Optional Alignment
# ---------------------------------------------------------------------------

def align_exposure_and_whitepoint(
    X_src: np.ndarray,
    Y_dst: np.ndarray,
    gray_src: Optional[np.ndarray],
    gray_dst: Optional[np.ndarray],
    mode: str = "none",
) -> Tuple[np.ndarray, np.ndarray, Dict[str, float]]:
    diag: Dict[str, float] = {
        "measured_ev_diff_source_minus_target": 0.0,
        "measured_white_deltaE00": 0.0,
        "applied_gain_r": 1.0,
        "applied_gain_g": 1.0,
        "applied_gain_b": 1.0,
    }
    if gray_src is None or gray_dst is None or gray_src.shape[0] < 3:
        return X_src.copy(), Y_dst.copy(), diag

    l_ord = np.argsort(0.2126 * gray_src[:, 0] + 0.7152 * gray_src[:, 1] + 0.0722 * gray_src[:, 2])
    gs, gd = gray_src[l_ord], gray_dst[l_ord]
    n_g = gs.shape[0]
    mid_slice = slice(max(1, n_g // 3), max(2, (4 * n_g) // 5))
    lin_s, lin_d = srgb_to_linear(gs[mid_slice]), srgb_to_linear(gd[mid_slice])
    lum_s = float(np.median(0.2126 * lin_s[:, 0] + 0.7152 * lin_s[:, 1] + 0.0722 * lin_s[:, 2]))
    lum_d = float(np.median(0.2126 * lin_d[:, 0] + 0.7152 * lin_d[:, 1] + 0.0722 * lin_d[:, 2]))
    ev_diff = math.log2(max(lum_d, 1e-5) / max(lum_s, 1e-5))
    diag["measured_ev_diff_source_minus_target"] = round(ev_diff, 4)
    bright_idx = max(0, n_g - 2)
    diag["measured_white_deltaE00"] = round(float(delta_e2000_srgb(gs[bright_idx : bright_idx + 1], gd[bright_idx : bright_idx + 1])[0]), 3)

    if mode == "none":
        return X_src.copy(), Y_dst.copy(), diag
    if mode == "exposure_only":
        gain = 1.0 if abs(ev_diff) < 0.05 else float(np.clip(lum_d / max(lum_s, 1e-5), 0.5, 2.0))
        diag["applied_gain_r"] = diag["applied_gain_g"] = diag["applied_gain_b"] = round(gain, 5)
        return linear_to_srgb(np.clip(srgb_to_linear(X_src) * gain, 0.0, 1.0)), Y_dst.copy(), diag
    if mode == "white_point":
        med_rgb_s = np.median(lin_s, axis=0)
        gains = np.clip(float(np.mean(med_rgb_s)) / np.maximum(med_rgb_s, 1e-5), 0.7, 1.4)
        diag["applied_gain_r"], diag["applied_gain_g"], diag["applied_gain_b"] = [round(float(g), 5) for g in gains]
        return linear_to_srgb(np.clip(srgb_to_linear(X_src) * gains[None, :], 0.0, 1.0)), Y_dst.copy(), diag
    raise ValueError(f"Unknown exposure alignment mode '{mode}'")


# ---------------------------------------------------------------------------
# 6. A1 PCHIP Neutral Gray Axis + Adaptive Corner Shrinkage + Weighted TPS
#    + A3 Tetrahedral Gauss-Quadrature LUT Projector
# ---------------------------------------------------------------------------

def is_monochrome_simulation(name: str, Y_samples: np.ndarray, mono_mode: str = "auto") -> bool:
    """Determine whether monochrome zero-chroma constraint should be active."""
    m = mono_mode.lower().strip()
    if m == "on":
        return True
    if m == "off":
        return False
    if _MONO_NAME_RE.search(name):
        return True
    lab_y = srgb_to_lab(Y_samples)
    chroma = np.hypot(lab_y[:, 1], lab_y[:, 2])
    return bool(float(np.percentile(chroma, 95)) < 2.5)


def fit_pchip_gray_axis(
    gray_X: Optional[np.ndarray],
    gray_Y: Optional[np.ndarray],
    monochrome: bool = False,
    mono_warm: float = 0.0,
    mono_green: float = 0.0,
) -> Optional[Callable[[np.ndarray], np.ndarray]]:
    """
    A1 Shape-Preserving Neutral Gray Axis Anchoring:
      1. Sort neutral gray samples by source luminance t_i and merge near-duplicate levels.
      2. Enforce strictly non-decreasing target luminance via PAVA isotonic regression
         (preventing highlight/shadow tonal inversions).
      3. Fit scipy.interpolate.PchipInterpolator per channel (guaranteed zero overshoot)
         with physically bounded [0, 1] endpoint extension.
    """
    if gray_X is None or gray_Y is None or gray_X.shape[0] < 4:
        return None

    t_raw = 0.2126 * gray_X[:, 0] + 0.7152 * gray_X[:, 1] + 0.0722 * gray_X[:, 2]
    y_raw = np.clip(gray_Y, 0.0, 1.0)
    if monochrome:
        y_raw = apply_monochrome_projection(y_raw, warm=mono_warm, green=mono_green)

    order = np.argsort(t_raw)
    t_s = t_raw[order]
    y_s = y_raw[order]

    # Merge closely spaced gray observations (within 0.015) so PCHIP knots stay smooth & strictly increasing
    knots_t: List[float] = []
    knots_y: List[np.ndarray] = []
    i = 0
    n = t_s.size
    while i < n:
        j = i + 1
        while j < n and (t_s[j] - t_s[i]) < 0.015:
            j += 1
        knots_t.append(float(np.mean(t_s[i:j])))
        knots_y.append(np.mean(y_s[i:j], axis=0))
        i = j

    if len(knots_t) < 3:
        return None

    kt = np.asarray(knots_t, dtype=np.float64)
    ky = np.asarray(knots_y, dtype=np.float64)

    # PAVA monotonic non-decreasing protection on luminance (preserving per-knot chromatic ratio)
    luma_k = 0.2126 * ky[:, 0] + 0.7152 * ky[:, 1] + 0.0722 * ky[:, 2]
    luma_iso = isotonic_non_decreasing(luma_k)
    delta_l = luma_iso - luma_k
    ky = np.clip(ky + delta_l[:, None], 0.0, 1.0)
    # Also ensure each channel individually respects gentle monotonicity via PAVA when near-achromatic
    for c in range(3):
        ky[:, c] = isotonic_non_decreasing(ky[:, c])

    # Safely pad to exact endpoints 0.0 and 1.0 without steep extrapolation overshoot
    if kt[0] > 0.005:
        slope0 = np.clip((ky[1] - ky[0]) / max(kt[1] - kt[0], 1e-4), 0.0, 1.8)
        y0 = np.clip(ky[0] - slope0 * kt[0], 0.0, ky[0])
        kt = np.concatenate([[0.0], kt])
        ky = np.vstack([y0[None, :], ky])
    else:
        kt[0] = 0.0

    if kt[-1] < 0.995:
        slope1 = np.clip((ky[-1] - ky[-2]) / max(kt[-1] - kt[-2], 1e-4), 0.0, 1.8)
        y1 = np.clip(ky[-1] + slope1 * (1.0 - kt[-1]), ky[-1], 1.0)
        kt = np.concatenate([kt, [1.0]])
        ky = np.vstack([ky, y1[None, :]])
    else:
        kt[-1] = 1.0

    splines = [PchipInterpolator(kt, ky[:, c], extrapolate=True) for c in range(3)]

    def _eval_gray(t_vals: np.ndarray) -> np.ndarray:
        tq = np.clip(np.asarray(t_vals, dtype=np.float64).ravel(), 0.0, 1.0)
        out = np.stack([np.clip(sp(tq), 0.0, 1.0) for sp in splines], axis=-1)
        if monochrome:
            out = apply_monochrome_projection(out, warm=mono_warm, green=mono_green)
        return out

    return _eval_gray


def _fit_global_3x3_affine_residual(X: np.ndarray, Y: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """
    Fit neutral-centered global regularized 3x3 affine residual model:
      dY(x) = (x - 0.5) @ W + b
    Centering at mid-gray ensures ridge regularization shrinks unmeasured chroma slopes
    smoothly toward identity without biasing the global tonal/white-balance offset.
    """
    A = np.concatenate([X - 0.5, np.ones((X.shape[0], 1), dtype=np.float64)], axis=1)
    dY = Y - X
    reg = np.diag([0.15, 0.15, 0.15, 1e-3])
    coef = np.linalg.solve(A.T @ A + reg, A.T @ dY)  # (4, 3)
    return coef[:3, :], coef[3, :]


def _build_corner_anchors(
    X: np.ndarray,
    Y: np.ndarray,
    gray_pchip_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    shrink_sigma: float = 0.35,
    adaptive_shrink: bool = True,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, float]]:
    """
    A1 Sparse-Gamut 8-Corner Adaptive Distance Shrinkage:
      - Neutral black (0,0,0) and white (1,1,1): anchored directly to the PCHIP gray
        curve endpoints (when available) to protect film matte toe & highlight neutrality.
      - Chromatic 6 cube corners: compute local ridge-affine extrapolation dY_local(c)
        AND global 3x3 affine residual dY_global(c), then smoothly shrink by nearest-
        sample distance d_min:
            beta = exp(-(d_min / shrink_sigma)^2)
            dY_anchor(c) = beta * dY_local(c) + (1 - beta) * dY_global(c)
        Dense grid729 keeps local nonlinearity (beta ~ 0.96); sparse ColorChecker24
        smoothly falls back to the stable global 3x3 matrix (beta -> 0), eliminating
        affine extrapolation ringing!
    """
    corners = np.array(
        [[r, g, b] for b in (0.0, 1.0) for g in (0.0, 1.0) for r in (0.0, 1.0)],
        dtype=np.float64,
    )
    W_glob, b_glob = _fit_global_3x3_affine_residual(X, Y)
    dY = Y - X
    k_near = min(16, X.shape[0]) if adaptive_shrink else min(8, X.shape[0])
    local_ridge = np.diag([2e-2, 2e-2, 2e-2, 1e-4]) if adaptive_shrink else np.diag([1e-4, 1e-4, 1e-4, 1e-6])

    anchor_x: List[np.ndarray] = []
    anchor_y: List[np.ndarray] = []
    betas: List[float] = []
    dmins: List[float] = []

    for c in corners:
        dists = np.linalg.norm(X - c[None, :], axis=1)
        d_min = float(np.min(dists))
        if d_min < 0.012:
            continue

        # Neutral black (0,0,0) and white (1,1,1) pinned via PCHIP neutral axis if available
        if gray_pchip_fn is not None and (np.all(c == 0.0) or np.all(c == 1.0)):
            yc = gray_pchip_fn(np.array([float(c[0])]))[0]
            anchor_x.append(c)
            anchor_y.append(np.clip(yc, 0.0, 1.0))
            betas.append(1.0)
            dmins.append(d_min)
            continue

        idx = np.argsort(dists)[:k_near]
        Xk, dYk = X[idx], dY[idx]
        w = 1.0 / (dists[idx] + 0.05)
        A = np.concatenate([Xk, np.ones((k_near, 1))], axis=1)
        Aw = A * w[:, None]
        Yw = dYk * w[:, None]
        coef = np.linalg.solve(Aw.T @ Aw + local_ridge, Aw.T @ Yw)
        dy_local = np.concatenate([c, [1.0]]) @ coef
        dy_global = (c - 0.5) @ W_glob + b_glob

        if adaptive_shrink:
            beta = math.exp(-((d_min / max(shrink_sigma, 1e-4)) ** 2))
            dy_blend = beta * dy_local + (1.0 - beta) * dy_global
        else:
            beta = 1.0
            dy_blend = dy_local

        anchor_x.append(c)
        anchor_y.append(np.clip(c + dy_blend, 0.0, 1.0))
        betas.append(beta)
        dmins.append(d_min)

    diag = {
        "virtual_corners_added": len(anchor_x),
        "mean_corner_dmin": round(float(np.mean(dmins)), 4) if dmins else 0.0,
        "mean_local_beta": round(float(np.mean(betas)), 4) if betas else 1.0,
    }
    if not anchor_x:
        return np.zeros((0, 3), dtype=np.float64), np.zeros((0, 3), dtype=np.float64), diag
    return np.asarray(anchor_x, dtype=np.float64), np.asarray(anchor_y, dtype=np.float64), diag


def _fit_tps_residual(
    X_train: np.ndarray,
    Y_train: np.ndarray,
    smoothing: float,
    sample_weights: Optional[np.ndarray] = None,
    gray_pchip_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    gray_anchor_weight: float = 3.5,
    add_corner_anchors: bool = True,
    adaptive_corner_shrink: bool = True,
    shrink_sigma: float = 0.35,
) -> Tuple[RBFInterpolator, Dict[str, float]]:
    """Fit a weighted regularized Thin-Plate Spline RBF on the color residual (Y - X)."""
    X_list = [X_train]
    Y_list = [Y_train]
    w_list = [
        np.ones(X_train.shape[0], dtype=np.float64)
        if sample_weights is None
        else np.asarray(sample_weights, dtype=np.float64).copy()
    ]

    # Pin 17 smoothly spaced neutral axis anchors from the monotonic PCHIP gray curve
    if gray_pchip_fn is not None and gray_anchor_weight > 0.0:
        t_knots = np.linspace(0.0, 1.0, 17, dtype=np.float64)
        gx_knots = np.stack([t_knots, t_knots, t_knots], axis=-1)
        gy_knots = gray_pchip_fn(t_knots)
        X_list.append(gx_knots)
        Y_list.append(gy_knots)
        w_list.append(np.full(t_knots.size, float(gray_anchor_weight), dtype=np.float64))

    corner_diag: Dict[str, float] = {"virtual_corners_added": 0, "mean_corner_dmin": 0.0, "mean_local_beta": 1.0}
    if add_corner_anchors:
        ax, ay, corner_diag = _build_corner_anchors(
            X_train,
            Y_train,
            gray_pchip_fn=gray_pchip_fn,
            shrink_sigma=shrink_sigma,
            adaptive_shrink=adaptive_corner_shrink,
        )
        if ax.shape[0] > 0:
            X_list.append(ax)
            Y_list.append(ay)
            w_list.append(np.full(ax.shape[0], 1.25 if adaptive_corner_shrink else 0.65, dtype=np.float64))

    X_all = np.vstack(X_list)
    Y_all = np.vstack(Y_list)
    w_all = np.concatenate(w_list)

    # Deduplicate near-identical input points (keep highest-weight observation)
    rounded = np.round(X_all * 5000.0).astype(np.int64)
    order_w = np.argsort(-w_all)
    X_s, Y_s, w_s, r_s = X_all[order_w], Y_all[order_w], w_all[order_w], rounded[order_w]
    _, uniq_idx = np.unique(r_s, axis=0, return_index=True)
    uniq_idx = np.sort(uniq_idx)

    X_u = X_s[uniq_idx]
    dY_u = Y_s[uniq_idx] - X_u
    w_u = np.maximum(w_s[uniq_idx], 0.1)

    s_param: object = 0.0 if smoothing <= 0.0 else float(smoothing) / w_u
    rbf = RBFInterpolator(X_u, dY_u, kernel="thin_plate_spline", degree=1, smoothing=s_param)
    return rbf, corner_diag


def _apply_gray_axis_anchoring_direct(
    lut_3d: np.ndarray,
    gray_pchip_fn: Optional[Callable[[np.ndarray], np.ndarray]],
) -> np.ndarray:
    """
    Smoothly anchor the neutral diagonal lut[i, i, i] to the PCHIP gray curve and enforce
    PAVA monotonic luminance along the neutral axis without introducing step discontinuities.
    """
    out = lut_3d.copy()
    n = out.shape[0]
    idx = np.arange(n)
    axis_vals = np.linspace(0.0, 1.0, n, dtype=np.float64)

    if gray_pchip_fn is not None:
        target_diag = gray_pchip_fn(axis_vals)
        cur_diag = out[idx, idx, idx, :]
        delta_diag = target_diag - cur_diag  # (n, 3)

        # Apply diagonal correction with tight radial Gaussian taper around R=G=B
        # (sigma = 1.2 grid steps) so neutral axis hits target_diag smoothly with C^inf blending
        bb, gg, rr = np.meshgrid(axis_vals, axis_vals, axis_vals, indexing="ij")
        mean_c = (rr + gg + bb) / 3.0
        dist_sq = (rr - mean_c) ** 2 + (gg - mean_c) ** 2 + (bb - mean_c) ** 2
        sigma = 1.2 / max(n - 1, 1)
        radial_w = np.exp(-dist_sq / (2.0 * sigma * sigma))  # 1.0 on diagonal, ~0.04 at 2.5 steps

        # Interpolate delta_diag along mean_c
        pos = np.clip(mean_c * (n - 1), 0.0, n - 1.0001)
        k0 = np.floor(pos).astype(np.int64)
        k1 = np.minimum(k0 + 1, n - 1)
        frac = (pos - k0)[..., None]
        d_interp = (1.0 - frac) * delta_diag[k0] + frac * delta_diag[k1]
        out = np.clip(out + radial_w[..., None] * d_interp, 0.0, 1.0)

    # Final isotonic luminance safety check on the diagonal
    diag = out[idx, idx, idx, :]
    luma = 0.2126 * diag[:, 0] + 0.7152 * diag[:, 1] + 0.0722 * diag[:, 2]
    luma_iso = isotonic_non_decreasing(luma)
    if float(np.max(np.abs(luma_iso - luma))) > 1e-6:
        out[idx, idx, idx, :] = np.clip(diag + (luma_iso - luma)[:, None], 0.0, 1.0)
    return out


def project_rbf_to_lut3d(
    rbf: RBFInterpolator,
    grid_size: int = 33,
    projector: str = "direct",
    gray_pchip_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    monochrome: bool = False,
    mono_warm: float = 0.0,
    mono_green: float = 0.0,
    color_chrome: object = "off",
    color_chrome_blue: object = "off",
) -> np.ndarray:
    """
    Project continuous residual TPS (+ optional OKLCh Color Chrome / monochrome) onto
    an (N, N, N, 3) 3D LUT using either:
      - 'direct'     : Direct vertex sampling + smooth PCHIP gray diagonal anchoring
      - 'quadrature' : A3 Tetrahedral Gauss-Quadrature sparse least-squares FEM projection
                       with hard Dirichlet pinning on all 8 vertices & neutral gray axis
    """
    def _is_cc_active(val: object) -> bool:
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return float(val) > 1e-6
        return str(val).lower().strip() not in ("off", "0", "0.0", "")

    cc_on = _is_cc_active(color_chrome) or _is_cc_active(color_chrome_blue)

    def _eval_continuous(pts: np.ndarray) -> np.ndarray:
        out = np.clip(pts + rbf(pts), 0.0, 1.0)
        if cc_on:
            out = apply_oklch_color_chrome(out, color_chrome=color_chrome, color_chrome_blue=color_chrome_blue)
        if monochrome:
            out = apply_monochrome_projection(out, warm=mono_warm, green=mono_green)
        return out

    axis = np.linspace(0.0, 1.0, grid_size, dtype=np.float64)
    if projector == "direct":
        bb, gg, rr = np.meshgrid(axis, axis, axis, indexing="ij")
        pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
        lut = _eval_continuous(pts).reshape(grid_size, grid_size, grid_size, 3)
        lut = _apply_gray_axis_anchoring_direct(lut, gray_pchip_fn)
    elif projector == "quadrature":
        fixed_gray = gray_pchip_fn(axis) if gray_pchip_fn is not None else None
        if fixed_gray is not None and monochrome:
            fixed_gray = apply_monochrome_projection(fixed_gray, warm=mono_warm, green=mono_green)
        lut = project_function_to_lut_quadrature(
            eval_fn=_eval_continuous,
            grid_size=grid_size,
            fixed_gray_diag=fixed_gray,
            laplacian_reg=1e-5,
        )
    else:
        raise ValueError(f"Unknown projector '{projector}'; choose direct|quadrature")

    if monochrome:
        # Final exact projection guarantees 0.0000 chroma drift across every single LUT node
        lut = apply_monochrome_projection(lut, warm=mono_warm, green=mono_green)
    return np.clip(lut, 0.0, 1.0)


def fit_3d_lut_with_cv(
    X_samples: np.ndarray,
    Y_samples: np.ndarray,
    sample_weights: Optional[np.ndarray] = None,
    explicit_skin_mask: Optional[np.ndarray] = None,
    gray_X: Optional[np.ndarray] = None,
    gray_Y: Optional[np.ndarray] = None,
    grid_size: int = 33,
    projector: str = "direct",
    monochrome: bool = False,
    mono_warm: float = 0.0,
    mono_green: float = 0.0,
    pchip_pava: bool = True,
    gray_weight: float = 3.5,
    skin_weight: float = 2.0,
    color_chrome: object = "off",
    color_chrome_blue: object = "off",
    adaptive_corner_shrink: bool = True,
    shrink_sigma: float = 0.35,
    cv_seed: int = 42,
    smoothing_grid: Optional[Sequence[float]] = None,
) -> Dict[str, object]:
    """
    Holdout 80/20 cross-validation smoothing selection + full-data weighted TPS refit
    with PCHIP gray-axis anchoring, adaptive 8-corner shrinkage, skin-tone perceptual
    weighting, 4-subdomain ΔE00 metrics, optional monochrome & OKLCh Color Chrome, and
    direct or tetrahedral Gauss-quadrature LUT projection.
    """
    n = X_samples.shape[0]
    if n < 12:
        raise ValueError(f"Need at least 12 color pairs to fit 3D LUT, got {n}")

    w_samples = (
        np.ones(n, dtype=np.float64)
        if sample_weights is None
        else np.asarray(sample_weights, dtype=np.float64).copy()
    )

    # Apply A1 skin-tone perceptual weighting (CC24 #1/#2 + CIE Lab skin-tone sector)
    skin_mask = detect_skin_tone_mask(X_samples)
    if explicit_skin_mask is not None:
        skin_mask = skin_mask | np.asarray(explicit_skin_mask, dtype=bool)
    if skin_weight > 1.0 and np.any(skin_mask):
        w_samples[skin_mask] *= float(skin_weight)

    Y_fit_targets = apply_monochrome_projection(Y_samples, warm=mono_warm, green=mono_green) if monochrome else Y_samples
    gray_Y_fit = (
        apply_monochrome_projection(gray_Y, warm=mono_warm, green=mono_green)
        if (monochrome and gray_Y is not None)
        else gray_Y
    )

    # Fit A1 PCHIP shape-preserving monotonic neutral gray curve (when enabled)
    gray_pchip_fn = (
        fit_pchip_gray_axis(gray_X, gray_Y_fit, monochrome=monochrome, mono_warm=mono_warm, mono_green=mono_green)
        if pchip_pava
        else None
    )

    if smoothing_grid is None:
        if n >= 200:
            smoothing_grid = [0.0, 1e-6, 5e-6, 2e-5, 1e-4, 5e-4, 2e-3, 1e-2, 5e-2, 2e-1]
        elif n >= 80:
            smoothing_grid = [1e-5, 5e-5, 2e-4, 1e-3, 5e-3, 2e-2, 1e-1, 3e-1]
        else:
            smoothing_grid = [5e-4, 2e-3, 1e-2, 5e-2, 1e-1, 5e-1]

    corners = np.array(
        [[r, g, b] for b in (0.0, 1.0) for g in (0.0, 1.0) for r in (0.0, 1.0)],
        dtype=np.float64,
    )
    pinned = {int(np.argmin(np.linalg.norm(X_samples - c[None, :], axis=1))) for c in corners}

    rng = np.random.default_rng(cv_seed)
    pool = np.array([i for i in range(n) if i not in pinned], dtype=np.int64)
    rng.shuffle(pool)
    n_val = max(4, int(round(0.20 * n)))
    val_idx = pool[:n_val]
    train_idx = np.concatenate([pool[n_val:], np.array(sorted(pinned), dtype=np.int64)])

    X_tr, Y_tr, w_tr = X_samples[train_idx], Y_fit_targets[train_idx], w_samples[train_idx]
    X_va, Y_va, skin_va = X_samples[val_idx], Y_fit_targets[val_idx], skin_mask[val_idx]

    if gray_X is not None and gray_Y_fit is not None and gray_X.shape[0] > 0:
        X_tr_aug = np.vstack([X_tr, gray_X])
        Y_tr_aug = np.vstack([Y_tr, gray_Y_fit])
        w_tr_aug = np.concatenate([w_tr, np.full(gray_X.shape[0], float(gray_weight), dtype=np.float64)])
    else:
        X_tr_aug, Y_tr_aug, w_tr_aug = X_tr, Y_tr, w_tr

    cv_trace = []
    best_score = float("inf")
    best_s = float(smoothing_grid[0])
    best_val_pred = None
    best_val_de = None

    for s in smoothing_grid:
        try:
            rbf, _ = _fit_tps_residual(
                X_tr_aug,
                Y_tr_aug,
                smoothing=float(s),
                sample_weights=w_tr_aug,
                gray_pchip_fn=gray_pchip_fn,
                gray_anchor_weight=float(gray_weight),
                add_corner_anchors=True,
                adaptive_corner_shrink=adaptive_corner_shrink,
                shrink_sigma=shrink_sigma,
            )
            # Fast direct projection during CV smoothing sweep; final projection uses requested projector
            lut_cv = project_rbf_to_lut3d(
                rbf,
                grid_size=grid_size,
                projector="direct",
                gray_pchip_fn=gray_pchip_fn,
                monochrome=monochrome,
                mono_warm=mono_warm,
                mono_green=mono_green,
            )
            pred_va = tetrahedral_interpolate_lut(lut_cv, X_va)
            de_va = delta_e2000_srgb(pred_va, Y_va)
            stats = summarize_delta_e(de_va)
            obj = 0.5 * stats["median"] + 0.5 * stats["p95"] + 1e-4 * math.log10(float(s) + 1e-7)
            cv_trace.append({"smoothing": float(s), **stats, "objective": round(obj, 5)})
            if obj < best_score:
                best_score = obj
                best_s = float(s)
                best_val_pred = pred_va
                best_val_de = de_va
        except Exception as exc:
            cv_trace.append({"smoothing": float(s), "error": str(exc)})

    if best_val_pred is None or best_val_de is None:
        raise RuntimeError("All TPS smoothing candidates failed during CV")

    # 4-subdomain perceptual holdout evaluation (All / Skin / Gray / High-Sat)
    holdout_subdomains = evaluate_subdomain_delta_e(
        ref_rgb=X_va,
        pred_rgb=best_val_pred,
        target_rgb=Y_va,
        explicit_skin_mask=skin_va,
    )

    if gray_X is not None and gray_Y_fit is not None and gray_X.shape[0] > 0:
        X_full = np.vstack([X_samples, gray_X])
        Y_full = np.vstack([Y_fit_targets, gray_Y_fit])
        w_full = np.concatenate([w_samples, np.full(gray_X.shape[0], float(gray_weight), dtype=np.float64)])
    else:
        X_full, Y_full, w_full = X_samples, Y_fit_targets, w_samples

    rbf_final, corner_diag = _fit_tps_residual(
        X_full,
        Y_full,
        smoothing=best_s,
        sample_weights=w_full,
        gray_pchip_fn=gray_pchip_fn,
        gray_anchor_weight=float(gray_weight),
        add_corner_anchors=True,
        adaptive_corner_shrink=adaptive_corner_shrink,
    )
    lut_final = project_rbf_to_lut3d(
        rbf_final,
        grid_size=grid_size,
        projector=projector,
        gray_pchip_fn=gray_pchip_fn,
        monochrome=monochrome,
        mono_warm=mono_warm,
        mono_green=mono_green,
        color_chrome=color_chrome,
        color_chrome_blue=color_chrome_blue,
    )

    gray_metrics: Dict[str, float] = {}
    if gray_X is not None and gray_Y_fit is not None and gray_X.shape[0] > 0:
        pred_g = tetrahedral_interpolate_lut(lut_final, gray_X)
        de_g = delta_e2000_srgb(pred_g, gray_Y_fit)
        lab_pg = srgb_to_lab(pred_g)
        lab_tg = srgb_to_lab(gray_Y_fit)
        chroma_err = np.hypot(lab_pg[:, 1] - lab_tg[:, 1], lab_pg[:, 2] - lab_tg[:, 2])
        gray_metrics = {
            "gray_point_count": int(gray_X.shape[0]),
            "gray_deltaE00_median": round(float(np.median(de_g)), 4),
            "gray_deltaE00_max": round(float(np.max(de_g)), 4),
            "gray_chroma_ab_max_err": round(float(np.max(chroma_err)), 4),
            "gray_pchip_anchored": bool(gray_pchip_fn is not None),
        }

    return {
        "lut_3d": lut_final,
        "rbf_final": rbf_final,
        "gray_pchip_fn": gray_pchip_fn,
        "best_smoothing": best_s,
        "projector": projector,
        "grid_size": grid_size,
        "monochrome": monochrome,
        "color_chrome": color_chrome,
        "color_chrome_blue": color_chrome_blue,
        "corner_shrink_diag": corner_diag,
        "sample_count": int(X_full.shape[0]),
        "skin_sample_count": int(np.sum(skin_mask)),
        "holdout_cv_stats": summarize_delta_e(best_val_de),
        "holdout_subdomains": holdout_subdomains,
        "holdout_X": X_va,
        "holdout_Y": Y_va,
        "holdout_pred": best_val_pred,
        "holdout_de": best_val_de,
        "gray_metrics": gray_metrics,
        "cv_trace": cv_trace,
    }


# ---------------------------------------------------------------------------
# 7. --lut-to-np3-dir Bridge & Diagnostic Visualization / Reports
# ---------------------------------------------------------------------------

def convert_cube_to_np3_bridge(
    lut_3d: np.ndarray,
    cube_path: str,
    np3_out_path: str,
    sim_name: str,
    lut_to_np3_dir: Optional[str] = None,
) -> Dict[str, object]:
    html_found = None
    if lut_to_np3_dir:
        cand = os.path.join(lut_to_np3_dir, "LUT-to-NP3.html")
        if os.path.isfile(cand):
            html_found = os.path.abspath(cand)
    result = fit_and_write_np3_from_lut(lut_3d=lut_3d, np3_path=np3_out_path, name=sim_name)
    result["cube_source"] = os.path.abspath(cube_path)
    result["lut_to_np3_html"] = html_found
    result["note"] = (
        "YCX81/lut-to-np3 ships as browser-only LUT-to-NP3.html (no CLI binary); "
        "batch CLI produced a valid open-source 0310 .NP3 directly and logged ΔE00. "
        "Optionally drop the .cube into LUT-to-NP3.html in Chrome/Edge for NX-Studio MLP fitting."
    )
    return result


def plot_simulation_diagnostics(
    sim_name: str,
    fit_res: Dict[str, object],
    gray_X: Optional[np.ndarray],
    gray_Y: Optional[np.ndarray],
    out_png: str,
) -> None:
    """Save a 4-panel diagnostic figure including 4-subdomain ΔE00 breakdown."""
    de = np.asarray(fit_res["holdout_de"], dtype=np.float64)
    Y_true = np.asarray(fit_res["holdout_Y"], dtype=np.float64)
    Y_pred = np.asarray(fit_res["holdout_pred"], dtype=np.float64)
    lut = np.asarray(fit_res["lut_3d"], dtype=np.float64)
    stats = fit_res["holdout_cv_stats"]
    sub = fit_res["holdout_subdomains"]

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.6), dpi=140)
    skin_str = f"{sub['skin']['median']:.2f}" if sub["skin"]["count"] > 0 else "-"
    gray_str = f"{sub['gray']['median']:.2f}" if sub["gray"]["count"] > 0 else "-"
    hsat_str = f"{sub['high_sat']['median']:.2f}" if sub["high_sat"]["count"] > 0 else "-"
    fig.suptitle(
        f"{sim_name} [{fit_res['grid_size']}^3 {fit_res['projector']}]  |  "
        f"Holdout ΔE00 Med: All={stats['median']:.3f}, Skin={skin_str}, Gray={gray_str}, HighSat={hsat_str}",
        fontsize=11.5,
        fontweight="bold",
    )

    ax = axes[0, 0]
    ax.hist(de, bins=min(24, max(8, de.size // 3)), color="#3b82f6", alpha=0.82, edgecolor="#1e3a8a")
    ax.axvline(stats["median"], color="#10b981", lw=2, ls="--", label=f"Median ({stats['median']:.2f})")
    ax.axvline(stats["p95"], color="#f59e0b", lw=2, ls="--", label=f"P95 ({stats['p95']:.2f})")
    ax.axvline(1.5, color="#ef4444", lw=1.5, ls=":", label="Pass (<1.5)")
    ax.set_title("Holdout Validation CIEDE2000 Distribution")
    ax.set_xlabel("CIEDE2000 (ΔE00)")
    ax.set_ylabel("Patch Count")
    ax.legend(fontsize=9)
    ax.grid(alpha=0.25)

    ax = axes[0, 1]
    for c, col, lbl in [(0, "#ef4444", "R"), (1, "#22c55e", "G"), (2, "#3b82f6", "B")]:
        ax.scatter(Y_true[:, c], Y_pred[:, c], s=14, alpha=0.55, color=col, label=lbl)
    ax.plot([0, 1], [0, 1], "k--", lw=1.2)
    ax.set_title("Holdout Predicted vs Reference Look sRGB")
    ax.set_xlabel("Reference (Source) Look sRGB")
    ax.set_ylabel(f"Fitted Target {fit_res['grid_size']}^3 LUT Output sRGB")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.legend(fontsize=9)
    ax.grid(alpha=0.25)

    ax = axes[1, 0]
    if gray_X is not None and gray_Y is not None and gray_X.shape[0] > 0:
        luma_x = 0.2126 * gray_X[:, 0] + 0.7152 * gray_X[:, 1] + 0.0722 * gray_X[:, 2]
        order = np.argsort(luma_x)
        pred_g = tetrahedral_interpolate_lut(lut, gray_X[order])
        g_y_s, lx_s = gray_Y[order], luma_x[order]
        for c, col, lbl in [(0, "#ef4444", "R"), (1, "#22c55e", "G"), (2, "#3b82f6", "B")]:
            ax.plot(lx_s, g_y_s[:, c], "-", color=col, lw=1.8, alpha=0.8, label=f"Target {lbl}")
            ax.plot(lx_s, pred_g[:, c], "o", color=col, ms=3.8, alpha=0.9, label=f"LUT {lbl}")
        ax.set_xlabel("Target Camera Neutral Luma")
    else:
        idx = np.arange(lut.shape[0])
        g_axis = lut[idx, idx, idx, :]
        for c, col, lbl in [(0, "#ef4444", "R"), (1, "#22c55e", "G"), (2, "#3b82f6", "B")]:
            ax.plot(idx / (lut.shape[0] - 1), g_axis[:, c], "-", color=col, lw=2, label=lbl)
        ax.set_xlabel("LUT Diagonal Input")
    ax.set_title("Neutral Grayscale Response (PCHIP Anchored & Monotonic)")
    ax.set_ylabel("Output sRGB")
    ax.set_ylim(-0.02, 1.02)
    ax.legend(ncol=3, fontsize=8)
    ax.grid(alpha=0.25)

    ax = axes[1, 1]
    order = np.argsort(de)[::-1]
    n_show = min(36, Y_true.shape[0])
    chosen = order[np.linspace(0, Y_true.shape[0] - 1, n_show, dtype=int)]
    cell = 28
    mosaic = np.full((6 * cell, 6 * cell, 3), 0.12, dtype=np.float64)
    for k, idx in enumerate(chosen):
        r, c = divmod(k, 6)
        y0, x0, sz = r * cell + 2, c * cell + 2, cell - 4
        yy, xx = np.mgrid[0:sz, 0:sz]
        mosaic[y0 : y0 + sz, x0 : x0 + sz] = np.clip(
            np.where((xx + yy < sz)[..., None], Y_true[idx], Y_pred[idx]), 0.0, 1.0
        )
    ax.imshow(mosaic)
    ax.set_title("Holdout Split Patches (Top-Left: Target | Bottom-Right: LUT)")
    ax.axis("off")

    plt.tight_layout(rect=[0, 0, 1, 0.95])
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    fig.savefig(out_png, dpi=140)
    plt.close(fig)


def write_batch_reports(output_dir: str, records: List[Dict[str, object]]) -> Tuple[str, str]:
    """Write machine-readable JSON and 4-subdomain Markdown calibration acceptance reports."""
    json_path = os.path.join(output_dir, "calibration_report.json")
    md_path = os.path.join(output_dir, "calibration_report.md")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump({"simulations": records}, f, indent=2, ensure_ascii=False)

    def _fmt_sub(sub_dict: Dict[str, float]) -> str:
        return f"{sub_dict['median']:.3f}" if sub_dict.get("count", 0) > 0 else "-"

    lines = [
        "# Open Camera Color Studio — 色彩标定与 ΔE00 验收报告",
        "",
        "| 色彩配方 | 模式 / 投影 | 样本 | 全色域中位 / P95 | 肤色中位 | 中性灰中位 | 高饱和中位 | 灰阶最大 ΔE00 | 灰轴单调 | `.cube` 体积 | `cube.c` | `.NP3` 中位 | 验收 |",
        "| :--- | :---: | ---: | :---: | ---: | ---: | ---: | ---: | :---: | ---: | :---: | ---: | :---: |",
    ]
    for r in records:
        cv = r["holdout_cv_stats"]
        sub = r.get("holdout_subdomains", {})
        gm = r.get("gray_metrics", {})
        cr = r["cube_validation"]
        np3 = r.get("np3")
        gray_max = f"{gm['gray_deltaE00_max']:.3f}" if "gray_deltaE00_max" in gm else "-"
        np3_med = f"{np3['deltaE2000_vs_cube']['median']:.2f}" if np3 else "-"
        kb = cr["byte_size"] / 1024.0
        passed = cv["median"] < 1.5 and cr["valid"] and cr["gray_axis_monotonic_luma"]
        mode_tag = f"{r['mode']}/{r.get('grid_size', 33)}^3-{r.get('projector', 'direct')}"
        if r.get("monochrome"):
            mode_tag += "/BW"
        lines.append(
            f"| `{r['name']}` | `{mode_tag}` | {r.get('sample_count', '-')} | "
            f"{cv['median']:.3f} / {cv['p95']:.3f} | {_fmt_sub(sub.get('skin', {}))} | "
            f"{_fmt_sub(sub.get('gray', {}))} | {_fmt_sub(sub.get('high_sat', {}))} | "
            f"{gray_max} | {'YES' if cr['gray_axis_monotonic_luma'] else 'NO'} | "
            f"{kb:.1f} KiB | {'OK' if cr['valid'] else 'FAIL'} | {np3_med} | "
            f"**{'PASS' if passed else 'CHECK'}** |"
        )

    lines.extend(
        [
            "",
            "## 验收门槛说明",
            "- **优秀**：留出全色域 CIEDE2000 中位数 `< 1.0`，P95 `< 2.5`，肤色与中性灰中位数 `< 1.0`，黑白模拟灰轴色偏 `= 0.0000`。",
            "- **合格**：留出全色域 CIEDE2000 中位数 `< 1.5`，P95 `< 3.0`，灰轴单调无反转，`.cube` 通过 `YCX81/fenestra-z8` `cube.c` 严格校验（`<= 2 MiB`、零 NaN/Inf）。",
        ]
    )

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    return json_path, md_path


# ---------------------------------------------------------------------------
# 8. Single & Batch Calibration Entrypoints
# ---------------------------------------------------------------------------

WORKFLOW_PRESETS: Dict[str, Dict[str, object]] = {
    "nikon-expeed7-np3": {
        "label": "Nikon EXPEED 7 Stock (.NP3 0310 + 33^3 .cube)",
        "grid_size": 33,
        "projector": "quadrature",
        "export_np3": True,
        "monochrome": "auto",
    },
    "nikon-z-cube33": {
        "label": "Nikon Z / Embedded 3D LUT (33^3 cube.c <= 2 MiB)",
        "grid_size": 33,
        "projector": "quadrature",
        "export_np3": False,
        "monochrome": "auto",
    },
    "compact-cube17": {
        "label": "Compact Embedded 3D LUT (17^3 ~130 KiB)",
        "grid_size": 17,
        "projector": "quadrature",
        "export_np3": False,
        "monochrome": "auto",
    },
    "post-cube65": {
        "label": "Post-Production / Cinema (65^3 DaVinci / Lightroom)",
        "grid_size": 65,
        "projector": "direct",
        "export_np3": False,
        "monochrome": "auto",
    },
    "monochrome": {
        "label": "Monochrome B&W (Exact R=G=B + .NP3)",
        "grid_size": 33,
        "projector": "quadrature",
        "export_np3": True,
        "monochrome": "on",
    },
}


def calibrate_single_pair(
    name: str,
    mode: str,
    target_grid_data: Optional[Dict[str, object]],
    source_grid_path: Optional[str],
    layout: Optional[Dict[str, object]],
    output_dir: str,
    source_grid_corners: Optional[np.ndarray] = None,
    target_cc24_data: Optional[Dict[str, object]] = None,
    source_cc24_paths: Optional[Sequence[str]] = None,
    source_cc24_corners: Optional[np.ndarray] = None,
    cc24_weight: float = 2.5,
    cc24_detect_each: bool = False,
    exposure_align: str = "none",
    correct_vignetting: bool = True,
    grid_size: int = 33,
    projector: str = "direct",
    monochrome_mode: str = "auto",
    mono_warm: float = 0.0,
    mono_green: float = 0.0,
    gray_weight: float = 3.5,
    skin_weight: float = 2.0,
    color_chrome: str = "off",
    color_chrome_blue: str = "off",
    export_np3: bool = False,
    np3_name: Optional[str] = None,
    np3_no_curve: bool = False,
    np3_baseline: str = "zero_fc",
    np3_comment: str = "",
    out_cube_override: Optional[str] = None,
    out_np3_override: Optional[str] = None,
    write_plot: bool = True,
    # Backward-compatible keyword aliases
    z8_grid_data: Optional[Dict[str, object]] = None,
    fuji_grid_path: Optional[str] = None,
    fuji_grid_corners: Optional[np.ndarray] = None,
    z8_cc24_data: Optional[Dict[str, object]] = None,
    fuji_cc24_paths: Optional[Sequence[str]] = None,
    fuji_cc24_corners: Optional[np.ndarray] = None,
) -> Dict[str, object]:
    """Run full Reference (Source) Look -> Target Camera calibration for one profile."""
    if target_grid_data is None and z8_grid_data is not None:
        target_grid_data = z8_grid_data
    if source_grid_path is None and fuji_grid_path is not None:
        source_grid_path = fuji_grid_path
    if source_grid_corners is None and fuji_grid_corners is not None:
        source_grid_corners = fuji_grid_corners
    if target_cc24_data is None and z8_cc24_data is not None:
        target_cc24_data = z8_cc24_data
    if source_cc24_paths is None and fuji_cc24_paths is not None:
        source_cc24_paths = fuji_cc24_paths
    if source_cc24_corners is None and fuji_cc24_corners is not None:
        source_cc24_corners = fuji_cc24_corners

    X_parts: List[np.ndarray] = []
    Y_parts: List[np.ndarray] = []
    W_parts: List[np.ndarray] = []
    skin_parts: List[np.ndarray] = []
    gray_X_parts: List[np.ndarray] = []
    gray_Y_parts: List[np.ndarray] = []
    source_grid_meta: Optional[Dict[str, object]] = None
    cc24_meta: Optional[Dict[str, object]] = None

    if mode in ("grid729", "joint"):
        if target_grid_data is None or source_grid_path is None or layout is None:
            raise ValueError(f"Mode '{mode}' requires target_grid_data, source_grid_path, and layout")
        src_img = load_image_rgb_float(source_grid_path)
        src_grid = extract_grid729_samples(
            src_img, layout, corners_px=source_grid_corners, correct_vignetting=correct_vignetting
        )
        n_g = target_grid_data["rgb_729"].shape[0]
        X_parts.append(target_grid_data["rgb_729"])
        Y_parts.append(src_grid["rgb_729"])
        W_parts.append(np.ones(n_g, dtype=np.float64))
        skin_parts.append(np.zeros(n_g, dtype=bool))
        gray_X_parts.append(target_grid_data["rgb_gray21"])
        gray_Y_parts.append(src_grid["rgb_gray21"])
        source_grid_meta = {
            "detection_mode": src_grid["detection_mode"],
            "corners_px": src_grid["corners_px"].round(2).tolist(),
            "vignetting_applied": src_grid["vignetting_applied"],
            "vignetting_corner_falloff_pct": round(float(src_grid["vignetting_corner_falloff_pct"]), 2),
        }

    if mode in ("colorchecker24", "joint"):
        if target_cc24_data is None or not source_cc24_paths:
            raise ValueError(f"Mode '{mode}' requires target_cc24_data and source_cc24_paths")
        if len(source_cc24_paths) != target_cc24_data["bracket_count"]:
            raise ValueError(
                f"Bracket count mismatch for '{name}': Target has {target_cc24_data['bracket_count']} "
                f"CC24 frames, Reference has {len(source_cc24_paths)}"
            )
        src_cc = extract_bracketed_colorchecker24_set(
            source_cc24_paths, corners_px=source_cc24_corners, detect_each=cc24_detect_each
        )
        X_cc_raw = target_cc24_data["rgb_all"]
        Y_cc_raw = src_cc["rgb_all"]
        ids_raw = target_cc24_data.get("patch_ids")
        X_cc, Y_cc, ids_clean, dropped = filter_clipped_bracket_pairs(X_cc_raw, Y_cc_raw, patch_ids=ids_raw)

        w_val = float(max(0.5, cc24_weight)) if mode == "joint" else 1.0
        X_parts.append(X_cc)
        Y_parts.append(Y_cc)
        W_parts.append(np.full(X_cc.shape[0], w_val, dtype=np.float64))
        cc_skin = (ids_clean == 0) | (ids_clean == 1) if ids_clean is not None else np.zeros(X_cc.shape[0], dtype=bool)
        skin_parts.append(cc_skin)

        t_g_all = target_cc24_data["rgb_all"].reshape(-1, 24, 3)[:, 18:24, :].reshape(-1, 3)
        s_g_all = src_cc["rgb_all"].reshape(-1, 24, 3)[:, 18:24, :].reshape(-1, 3)
        t_g_clean, s_g_clean, _, _ = filter_clipped_bracket_pairs(t_g_all, s_g_all)
        gray_X_parts.append(t_g_clean)
        gray_Y_parts.append(s_g_clean)

        cc24_meta = {
            "bracket_count": src_cc["bracket_count"],
            "raw_patch_count": int(X_cc_raw.shape[0]),
            "retained_patch_count": int(X_cc.shape[0]),
            "clipped_dropped": dropped,
            "joint_weight": w_val,
            "detection_mode": src_cc["detection_mode"],
            "corners_px": src_cc["corners_px"].round(2).tolist(),
        }

    X_raw = np.vstack(X_parts)
    Y_raw = np.vstack(Y_parts)
    W_raw = np.concatenate(W_parts)
    explicit_skin = np.concatenate(skin_parts)
    gray_X = np.vstack(gray_X_parts) if gray_X_parts else None
    gray_Y = np.vstack(gray_Y_parts) if gray_Y_parts else None

    mono_active = is_monochrome_simulation(name, Y_raw, mono_mode=monochrome_mode)

    X_aligned, Y_aligned, align_diag = align_exposure_and_whitepoint(
        X_raw, Y_raw, gray_X, gray_Y, mode=exposure_align
    )
    if gray_X is not None and gray_Y is not None and exposure_align != "none":
        gains = np.array(
            [align_diag["applied_gain_r"], align_diag["applied_gain_g"], align_diag["applied_gain_b"]],
            dtype=np.float64,
        )
        gray_X_aligned = linear_to_srgb(np.clip(srgb_to_linear(gray_X) * gains[None, :], 0.0, 1.0))
    else:
        gray_X_aligned = gray_X

    fit_res = fit_3d_lut_with_cv(
        X_aligned,
        Y_aligned,
        sample_weights=W_raw,
        explicit_skin_mask=explicit_skin,
        gray_X=gray_X_aligned,
        gray_Y=gray_Y,
        grid_size=grid_size,
        projector=projector,
        monochrome=mono_active,
        mono_warm=mono_warm,
        mono_green=mono_green,
        gray_weight=gray_weight,
        skin_weight=skin_weight,
        color_chrome=color_chrome,
        color_chrome_blue=color_chrome_blue,
        adaptive_corner_shrink=True,
    )

    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", name).strip("_") or "CustomLook"
    cc_suffix = ""
    if color_chrome != "off":
        cc_suffix += f"_CC{color_chrome[0].upper()}"
    if color_chrome_blue != "off":
        cc_suffix += f"_CCB{color_chrome_blue[0].upper()}"

    cube_path = out_cube_override or os.path.join(output_dir, "cubes", f"{safe_stem}{cc_suffix}_{grid_size}.cube")
    cube_report = write_cube_file(
        cube_path,
        fit_res["lut_3d"],
        title=f"{safe_stem}{cc_suffix}_{grid_size}",
        comments=[
            f"Profile: {name} | Mode: {mode} | Grid: {grid_size}^3 | Projector: {projector}",
            f"Mono={mono_active} CC={color_chrome} CCB={color_chrome_blue}",
            f"Holdout CV dE00: med={fit_res['holdout_cv_stats']['median']:.3f} p95={fit_res['holdout_cv_stats']['p95']:.3f}",
        ],
    )

    np3_info: Optional[Dict[str, object]] = None
    if export_np3 or out_np3_override:
        np3_path = out_np3_override or os.path.join(output_dir, "np3", f"{safe_stem}{cc_suffix}.NP3")
        _, _, np3_info = fit_np3_from_lut(
            lut_3d=fit_res["lut_3d"],
            np3_path=np3_path,
            name=np3_name or f"{safe_stem}{cc_suffix}",
            include_tone_curve=not np3_no_curve,
            camera_baseline=np3_baseline,
            description=np3_comment,
        )

    plot_path: Optional[str] = None
    if write_plot:
        plot_path = os.path.join(output_dir, "plots", f"{safe_stem}{cc_suffix}_diagnostics.png")
        plot_simulation_diagnostics(name, fit_res, gray_X_aligned, gray_Y, plot_path)

    return {
        "name": name,
        "mode": mode,
        "grid_size": grid_size,
        "projector": projector,
        "monochrome": mono_active,
        "color_chrome": color_chrome,
        "color_chrome_blue": color_chrome_blue,
        "sample_count": fit_res["sample_count"],
        "skin_sample_count": fit_res["skin_sample_count"],
        "cube_path": os.path.abspath(cube_path),
        "plot_path": os.path.abspath(plot_path) if plot_path else None,
        "best_smoothing": fit_res["best_smoothing"],
        "corner_shrink_diag": fit_res["corner_shrink_diag"],
        "holdout_cv_stats": fit_res["holdout_cv_stats"],
        "holdout_subdomains": fit_res["holdout_subdomains"],
        "gray_metrics": fit_res["gray_metrics"],
        "alignment_diagnostics": align_diag,
        "source_extraction": source_grid_meta,
        "cc24_extraction": cc24_meta,
        "cube_validation": asdict(cube_report),
        "np3": np3_info,
    }


def _list_images_in_dir(directory: str) -> List[str]:
    return [
        os.path.join(directory, e)
        for e in sorted(os.listdir(directory))
        if os.path.isfile(os.path.join(directory, e)) and Path(e).suffix.lower() in IMAGE_EXTS
    ]


def _discover_target_images(source_dir: str) -> List[Tuple[str, str]]:
    return [(Path(p).stem, p) for p in _list_images_in_dir(source_dir)]


def _discover_cc24_target_sets(cc24_source_dir: str) -> List[Tuple[str, List[str]]]:
    sets: List[Tuple[str, List[str]]] = []
    entries = sorted(os.listdir(cc24_source_dir))
    subdirs = [e for e in entries if os.path.isdir(os.path.join(cc24_source_dir, e))]
    if subdirs:
        for d in subdirs:
            imgs = _list_images_in_dir(os.path.join(cc24_source_dir, d))
            if imgs:
                sets.append((d, imgs))
        return sets
    for p in _list_images_in_dir(cc24_source_dir):
        sets.append((Path(p).stem, [p]))
    return sets


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Camera-agnostic Reference (Source) Look -> Target Camera 3D LUT (.cube) "
            "& Universal Nikon Flexible Color (.NP3 0310) calibrator."
        )
    )
    # Standalone utility modes
    parser.add_argument(
        "--blend-cubes",
        nargs=2,
        metavar=("CUBE_A", "CUBE_B"),
        default=None,
        help="Blend two equal-sized .cube LUTs into a smooth intermediate variant",
    )
    parser.add_argument("--blend-weight", type=float, default=0.5, help="Weight of CUBE_B in [0, 1] (default: 0.5)")
    parser.add_argument("--blend-out", default="blended.cube", help="Output .cube path for --blend-cubes")
    parser.add_argument(
        "--cube-to-np3",
        metavar="INPUT_CUBE",
        default=None,
        help="Convert any existing .cube 3D LUT directly to a universal Nikon Flexible Color .NP3 (0310)",
    )

    # Workflow preset
    parser.add_argument(
        "--preset",
        choices=list(WORKFLOW_PRESETS.keys()),
        default=None,
        help="Optional camera workflow preset (sets sensible grid-size, projector, .NP3, monochrome defaults)",
    )

    # Primary calibration mode & camera-agnostic inputs (with backward-compatible aliases)
    parser.add_argument("--mode", choices=["grid729", "colorchecker24", "joint"], default="grid729")
    parser.add_argument(
        "--target", "--target-ref", "--z8-ref",
        dest="target_ref",
        help="Target Camera neutral/flat shot of the 9x9x9 RGB grid (input to the LUT/.NP3)",
    )
    parser.add_argument(
        "--source", "--source-look", "--fuji-target",
        dest="source_look",
        help="Single Reference (Source) Look shot/export of the 9x9x9 RGB grid",
    )
    parser.add_argument(
        "--source-dir", "--reference-dir", "--fuji-dir",
        dest="source_dir",
        help="Batch directory of Reference (Source) Look grid729 shots/exports",
    )
    parser.add_argument("--layout", default="rgb_grid_layout.json", help="Path to rgb_grid_layout.json")
    parser.add_argument("--target-corners", "--src-corners", dest="target_corners", default=None, help="Manual Target Camera grid corners 'x1,y1,...,x4,y4'")
    parser.add_argument("--source-corners", "--dst-corners", dest="source_corners", default=None, help="Manual Reference Look grid corners 'x1,y1,...,x4,y4'")

    # Bracketed ColorChecker 24 arguments
    parser.add_argument("--cc24-target", "--cc24-z8", dest="cc24_target", nargs="+", default=None, help="Exposure-bracketed Target Camera CC24 shots")
    parser.add_argument("--cc24-target-dir", "--cc24-z8-dir", dest="cc24_target_dir", default=None, help="Directory of bracketed Target Camera CC24 shots")
    parser.add_argument("--cc24-source", "--cc24-fuji", dest="cc24_source", nargs="+", default=None, help="Exposure-bracketed Reference Look CC24 shots")
    parser.add_argument("--cc24-source-dir", "--cc24-fuji-dir", dest="cc24_source_dir", default=None, help="Batch directory of Reference Look CC24 exports")
    parser.add_argument("--cc24-target-corners", "--cc24-src-corners", dest="cc24_target_corners", default=None)
    parser.add_argument("--cc24-source-corners", "--cc24-dst-corners", dest="cc24_source_corners", default=None)
    parser.add_argument("--cc24-weight", type=float, default=2.5, help="CC24 anchor weight in joint mode (default: 2.5)")
    parser.add_argument("--cc24-detect-each", action="store_true", help="Re-detect CC24 corners per bracket")

    # Algorithmic controls
    parser.add_argument("--monochrome", choices=["auto", "on", "off"], default=None)
    parser.add_argument("--mono-warm", type=float, default=0.0, help="Monochrome warm/cool tint in [-1, 1]")
    parser.add_argument("--mono-green", type=float, default=0.0, help="Monochrome green/magenta tint in [-1, 1]")
    parser.add_argument("--gray-weight", type=float, default=3.5, help="PCHIP neutral gray-axis anchor weight")
    parser.add_argument("--skin-weight", type=float, default=2.0, help="Perceptual weight multiplier for skin tones")
    parser.add_argument("--color-chrome", choices=["off", "weak", "strong"], default="off")
    parser.add_argument("--color-chrome-blue", choices=["off", "weak", "strong"], default="off")
    parser.add_argument("--projector", choices=["direct", "quadrature"], default=None)
    parser.add_argument("--grid-size", type=int, default=None, help="3D LUT grid size per axis (17, 33, or 65)")

    # Output options
    parser.add_argument("--name", default=None, help="Profile name (single-target mode)")
    parser.add_argument("--output-dir", default="calibration_out", help="Output directory")
    parser.add_argument("--out-cube", default=None, help="Explicit output .cube path (single-target mode)")
    parser.add_argument("--out-np3", default=None, help="Explicit output .NP3 path (single-target or --cube-to-np3)")
    parser.add_argument("--np3-name", default=None, help="In-camera Nikon .NP3 name (1..19 ASCII chars)")
    parser.add_argument("--np3-no-curve", action="store_true", help="Export 392 B basic-slider .NP3 without custom tone curve")
    parser.add_argument("--np3-baseline", choices=["zero_fc", "nikon_standard"], default="zero_fc")
    parser.add_argument("--np3-comment", default="", help="Optional UTF-8 comment embedded in .NP3")
    parser.add_argument("--exposure-align", choices=["none", "exposure_only", "white_point"], default="none")
    parser.add_argument("--no-vignetting-correction", action="store_true")
    parser.add_argument("--export-np3", action="store_true")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    # Standalone --blend-cubes
    if args.blend_cubes:
        rep = blend_cube_files(
            args.blend_cubes[0],
            args.blend_cubes[1],
            args.blend_out,
            weight_b=args.blend_weight,
            title=args.name,
        )
        print(
            f"[OK] Blended {args.blend_cubes[0]} + {args.blend_cubes[1]} (w={args.blend_weight:.2f}) -> "
            f"{os.path.abspath(args.blend_out)} ({rep.byte_size / 1024:.1f} KiB, {rep.grid_size}^3, "
            f"valid={'OK' if rep.valid else 'FAIL'})"
        )
        return

    # Standalone --cube-to-np3
    if args.cube_to_np3:
        stem = Path(args.cube_to_np3).stem
        out_np3 = args.out_np3 or os.path.join(args.output_dir, f"{stem}.NP3")
        rep = convert_cube_to_np3(
            cube_path=args.cube_to_np3,
            np3_path=out_np3,
            name=args.np3_name or args.name or stem,
            include_tone_curve=not args.np3_no_curve,
            camera_baseline=args.np3_baseline,
            description=args.np3_comment,
        )
        de = rep["deltaE2000_vs_cube"]
        print(
            f"[OK] Converted {args.cube_to_np3} -> {rep['np3_path']} ({rep['np3_bytes']} B, "
            f"name='{rep['profile_name']}', dE00 med={de['median']:.3f} p95={de['p95']:.3f})"
        )
        return

    # Resolve preset defaults
    preset_cfg = WORKFLOW_PRESETS.get(args.preset or "", {})
    grid_size = int(args.grid_size if args.grid_size is not None else preset_cfg.get("grid_size", 33))
    projector = str(args.projector if args.projector is not None else preset_cfg.get("projector", "direct"))
    monochrome_mode = str(args.monochrome if args.monochrome is not None else preset_cfg.get("monochrome", "auto"))
    export_np3 = bool(args.export_np3 or args.out_np3 or preset_cfg.get("export_np3", False))

    os.makedirs(args.output_dir, exist_ok=True)
    correct_vig = not args.no_vignetting_correction

    layout, target_grid_data = None, None
    if args.mode in ("grid729", "joint"):
        if not args.target_ref:
            parser.error("--target (target camera shot) is required in grid729 / joint mode")
        with open(args.layout, "r", encoding="utf-8") as f:
            layout = json.load(f)
        t_c = parse_corners_arg(args.target_corners) if args.target_corners else None
        target_grid_data = extract_grid729_samples(
            load_image_rgb_float(args.target_ref), layout, corners_px=t_c, correct_vignetting=correct_vig
        )
        print(
            f"[TARGET GRID] {args.target_ref} | corners={target_grid_data['detection_mode']} | "
            f"vignetting={target_grid_data['vignetting_corner_falloff_pct']:.1f}% (corrected={target_grid_data['vignetting_applied']})"
        )

    target_cc24_data = None
    if args.mode in ("colorchecker24", "joint"):
        t_cc_paths: List[str] = (
            list(args.cc24_target)
            if args.cc24_target
            else (_list_images_in_dir(args.cc24_target_dir) if args.cc24_target_dir else [])
        )
        if not t_cc_paths:
            parser.error("--cc24-target or --cc24-target-dir is required in colorchecker24 / joint mode")
        cc_t_c = parse_corners_arg(args.cc24_target_corners) if args.cc24_target_corners else None
        target_cc24_data = extract_bracketed_colorchecker24_set(
            t_cc_paths, corners_px=cc_t_c, detect_each=args.cc24_detect_each
        )
        print(
            f"[TARGET CC24] {target_cc24_data['bracket_count']} bracket(s) ({target_cc24_data['rgb_all'].shape[0]} patches) | "
            f"corners={target_cc24_data['detection_mode']}"
        )

    s_c = parse_corners_arg(args.source_corners) if args.source_corners else None
    cc_s_c = parse_corners_arg(args.cc24_source_corners) if args.cc24_source_corners else None

    jobs: List[Tuple[str, Optional[str], Optional[List[str]]]] = []
    if args.mode == "grid729":
        if args.source_dir:
            jobs = [(stem, fp, None) for stem, fp in _discover_target_images(args.source_dir)]
        elif args.source_look:
            jobs = [(args.name or Path(args.source_look).stem, args.source_look, None)]
        else:
            parser.error("Provide --source or --source-dir")
    elif args.mode == "colorchecker24":
        if args.cc24_source_dir:
            jobs = [(stem, None, ps) for stem, ps in _discover_cc24_target_sets(args.cc24_source_dir)]
        elif args.cc24_source:
            def_name = Path(args.cc24_source[0]).parent.name if len(args.cc24_source) > 1 else Path(args.cc24_source[0]).stem
            jobs = [(args.name or def_name, None, list(args.cc24_source))]
        else:
            parser.error("Provide --cc24-source or --cc24-source-dir")
    else:
        if args.source_dir and args.cc24_source_dir:
            cc_map = {stem: ps for stem, ps in _discover_cc24_target_sets(args.cc24_source_dir)}
            for stem, fp in _discover_target_images(args.source_dir):
                if stem not in cc_map:
                    raise FileNotFoundError(f"Joint mode: missing CC24 reference matching '{stem}' in {args.cc24_source_dir}")
                jobs.append((stem, fp, cc_map[stem]))
        elif args.source_look and args.cc24_source:
            jobs = [(args.name or Path(args.source_look).stem, args.source_look, list(args.cc24_source))]
        else:
            parser.error("Joint mode requires (--source & --cc24-source) or (--source-dir & --cc24-source-dir)")

    records: List[Dict[str, object]] = []
    for sim_name, g_path, c_paths in jobs:
        rec = calibrate_single_pair(
            name=sim_name,
            mode=args.mode,
            target_grid_data=target_grid_data,
            source_grid_path=g_path,
            layout=layout,
            output_dir=args.output_dir,
            source_grid_corners=s_c,
            target_cc24_data=target_cc24_data,
            source_cc24_paths=c_paths,
            source_cc24_corners=cc_s_c,
            cc24_weight=args.cc24_weight,
            cc24_detect_each=args.cc24_detect_each,
            exposure_align=args.exposure_align,
            correct_vignetting=correct_vig,
            grid_size=grid_size,
            projector=projector,
            monochrome_mode=monochrome_mode,
            mono_warm=args.mono_warm,
            mono_green=args.mono_green,
            gray_weight=args.gray_weight,
            skin_weight=args.skin_weight,
            color_chrome=args.color_chrome,
            color_chrome_blue=args.color_chrome_blue,
            export_np3=export_np3,
            np3_name=args.np3_name,
            np3_no_curve=args.np3_no_curve,
            np3_baseline=args.np3_baseline,
            np3_comment=args.np3_comment,
            out_cube_override=args.out_cube if len(jobs) == 1 else None,
            out_np3_override=args.out_np3 if len(jobs) == 1 else None,
            write_plot=not args.no_plots,
        )
        records.append(rec)
        cv = rec["holdout_cv_stats"]
        sub = rec["holdout_subdomains"]
        cr = rec["cube_validation"]
        skin_m = f"{sub['skin']['median']:.3f}" if sub["skin"]["count"] > 0 else "-"
        np3_tag = ""
        if rec.get("np3"):
            de_n = rec["np3"]["deltaE2000_vs_cube"]
            np3_tag = f" | .NP3={rec['np3']['np3_bytes']}B (dE00 med={de_n['median']:.2f})"
        print(
            f"[OK] {sim_name:20s} ({rec['mode']:14s} {rec['grid_size']}^3/{rec['projector']}) | "
            f"All med={cv['median']:.3f} p95={cv['p95']:.3f} | Skin={skin_m} | "
            f".cube={cr['byte_size'] / 1024:.1f} KiB ({'OK' if cr['valid'] else 'FAIL'}){np3_tag}"
        )

    json_p, md_p = write_batch_reports(args.output_dir, records)
    print(f"\n[REPORT] JSON: {os.path.abspath(json_p)}")
    print(f"[REPORT] MD  : {os.path.abspath(md_p)}")


if __name__ == "__main__":
    main()
