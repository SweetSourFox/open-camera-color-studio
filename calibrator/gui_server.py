#!/usr/bin/env python3
"""
Self-contained camera-agnostic local Web GUI server for Open Camera Color Studio
(Reference Look -> Target Camera 3D LUT + Universal Nikon Flexible Color .NP3 0310).

Uses Python's standard library http.server.ThreadingHTTPServer (zero extra web
framework dependencies, 100% offline, zero external CDN requests) and imports directly from color_math.py, np3_format.py, generate_chart.py, and calibrate_lut.py.

Usage:
  python3 gui_server.py --open
  python3 gui_server.py --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import mimetypes
import os
import re
import socket
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
import webbrowser
from dataclasses import asdict
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(SCRIPT_DIR, "web")
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from color_math import (  # noqa: E402
    CUBE_MAX_BYTES,
    apply_oklch_color_chrome,
    blend_cube_luts,
    delta_e2000_srgb,
    detect_skin_tone_mask,
    evaluate_subdomain_delta_e,
    fit_and_write_np3_from_lut,
    linear_to_srgb,
    srgb_to_lab,
    srgb_to_linear,
    summarize_delta_e,
    tetrahedral_interpolate_lut,
    validate_and_load_cube,
    write_cube_file,
)
from calibrate_lut import (  # noqa: E402
    WORKFLOW_PRESETS,
    _bilinear_sample_rgb,
    _sample_patch_trimmed_mean,
    align_exposure_and_whitepoint,
    apply_homography,
    apply_vignetting_correction,
    compute_homography,
    detect_colorchecker24_corners_auto,
    detect_fiducial_corners,
    filter_clipped_bracket_pairs,
    fit_3d_lut_with_cv,
    fit_vignetting_field,
    is_monochrome_simulation,
    load_image_rgb_with_meta,
    order_quad_corners,
)
from generate_chart import generate_rgb_grid_chart  # noqa: E402
from np3_format import (  # noqa: E402
    apply_np3_preview,
    fit_np3_from_lut,
    parse_np3,
    sanitize_np3_name,
    validate_np3,
)


ALLOWED_IMAGE_EXTS = {".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp", ".webp"}
ALLOWED_CUBE_EXTS = {".cube", ".cub"}
ALLOWED_NP3_EXTS = {".np3"}
FORBIDDEN_SAVE_EXTS = {".bin", ".dat", ".wlm", ".main", ".exe", ".dll", ".so", ".sh", ".bat", ".py", ".zplugin"}


# ---------------------------------------------------------------------------
# 1. Synthetic Demo Generators (Clearly Flagged as Synthetic Demo Data)
# ---------------------------------------------------------------------------

_DEMO_CC24_SRGB = np.array(
    [
        [115, 82, 68], [194, 150, 130], [98, 122, 157], [87, 108, 67], [133, 128, 177], [103, 189, 170],
        [214, 126, 44], [80, 91, 166], [193, 90, 99], [94, 60, 108], [157, 188, 64], [224, 163, 46],
        [56, 61, 150], [70, 148, 73], [175, 54, 60], [231, 199, 31], [187, 86, 149], [8, 133, 161],
        [243, 243, 242], [200, 200, 200], [160, 160, 160], [122, 122, 121], [85, 85, 85], [52, 52, 52],
    ],
    dtype=np.float64,
) / 255.0

CC24_PATCH_NAMES = [
    "Dark Skin", "Light Skin", "Blue Sky", "Foliage", "Blue Flower", "Bluish Green",
    "Orange", "Purplish Blue", "Moderate Red", "Purple", "Yellow Green", "Orange Yellow",
    "Blue", "Green", "Red", "Yellow", "Magenta", "Cyan",
    "White 9.5", "Neutral 8", "Neutral 6.5", "Neutral 5", "Neutral 3.5", "Black 2",
]


def _demo_fuji_classic_neg_look(rgb: np.ndarray) -> np.ndarray:
    """Synthetic nonlinear film look for interactive demo (not any proprietary vendor LUT)."""
    x = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    t = x - 0.5
    s_curve = np.clip(0.5 + t * (1.20 - 0.36 * (t * t) * 4.0) * 0.94 + 0.015 * np.sin(math.pi * x), 0.0, 1.0)
    r, g, b = s_curve[..., 0], s_curve[..., 1], s_curve[..., 2]
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    w_sh, w_hi = (1.0 - luma) ** 2.1, luma ** 2.0
    r2 = r - 0.048 * w_sh + 0.045 * w_hi
    g2 = g + 0.018 * w_sh - 0.010 * w_hi
    b2 = b + 0.042 * w_sh + 0.012 * w_hi
    green_ex = np.maximum(0.0, g - np.maximum(r, b))
    red_ex = np.maximum(0.0, r - np.maximum(g, b))
    return np.clip(
        np.stack(
            [
                r2 - 0.065 * green_ex + 0.032 * red_ex * (1.0 - r),
                g2 - 0.095 * green_ex + 0.040 * red_ex * luma,
                b2 + 0.055 * green_ex - 0.042 * red_ex,
            ],
            axis=-1,
        ),
        0.0,
        1.0,
    )


def _demo_cinestill_look(rgb: np.ndarray) -> np.ndarray:
    """Second synthetic nonlinear tungsten-split look for blending demos."""
    x = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    toe = 0.028 + 0.958 * (x ** 0.96)
    r, g, b = toe[..., 0], toe[..., 1], toe[..., 2]
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    w_sh = np.clip(1.0 - luma / 0.65, 0.0, 1.0) ** 1.8
    w_hi = np.clip((luma - 0.30) / 0.70, 0.0, 1.0) ** 1.6
    r2 = r - 0.072 * w_sh + 0.080 * w_hi
    g2 = g + 0.015 * w_sh + 0.024 * w_hi
    b2 = b + 0.082 * w_sh - 0.064 * w_hi
    return np.clip(np.stack([r2, g2, b2], axis=-1), 0.0, 1.0)


def generate_synthetic_test_scene(width: int = 960, height: int = 600) -> np.ndarray:
    """
    Generate a rich, colorimetrically diverse synthetic photography evaluation scene
    (sky gradient, sunlit warm clouds, foliage hills, illuminated portrait skin-tone spheres,
    vivid red/amber/blue neon highlights on dark backdrop, and a neutral grayscale wedge).
    Purely procedural synthetic data for instant Before/After LUT comparison.
    """
    xs = np.linspace(0.0, 1.0, width, dtype=np.float64)
    ys = np.linspace(0.0, 1.0, height, dtype=np.float64)
    xx, yy = np.meshgrid(xs, ys)

    img = np.zeros((height, width, 3), dtype=np.float64)

    # 1. Sky gradient (top 48%): deep cobalt zenith to warm horizon haze
    sky_t = np.clip(yy / 0.48, 0.0, 1.0)
    sky_r = 0.16 + 0.66 * (sky_t ** 1.8) + 0.12 * np.exp(-((xx - 0.78) ** 2) / 0.04) * (sky_t ** 0.6)
    sky_g = 0.34 + 0.48 * (sky_t ** 1.4) + 0.08 * np.exp(-((xx - 0.78) ** 2) / 0.05) * (sky_t ** 0.7)
    sky_b = 0.78 - 0.14 * (sky_t ** 1.6) - 0.15 * np.exp(-((xx - 0.78) ** 2) / 0.06) * sky_t
    img[:, :, 0] = sky_r
    img[:, :, 1] = sky_g
    img[:, :, 2] = sky_b

    # Soft sunlit clouds
    cloud = (
        0.5
        + 0.25 * np.sin(xx * 9.0 + 0.6) * np.cos(yy * 14.0)
        + 0.25 * np.sin(xx * 19.0 - yy * 8.0)
    )
    cloud_mask = np.clip((cloud - 0.58) * 2.5, 0.0, 1.0) * np.exp(-((yy - 0.22) ** 2) / 0.018)
    img = img * (1.0 - 0.55 * cloud_mask[..., None]) + np.array([0.97, 0.94, 0.90]) * (0.55 * cloud_mask[..., None])

    # 2. Layered foliage landscape hills (middle band y = 0.42..0.72)
    hill1_y = 0.46 + 0.045 * np.sin(xx * 5.2 + 0.4) + 0.018 * np.cos(xx * 13.0)
    hill2_y = 0.54 + 0.040 * np.cos(xx * 4.1 - 0.8) + 0.014 * np.sin(xx * 16.0)
    m_h1 = yy >= hill1_y
    m_h2 = yy >= hill2_y

    foliage_far = np.stack(
        [0.18 + 0.08 * xx, 0.36 + 0.10 * (1.0 - sky_t), 0.26 + 0.06 * (1.0 - xx)],
        axis=-1,
    )
    foliage_near = np.stack(
        [
            0.14 + 0.18 * np.clip(0.5 + 0.5 * np.sin(xx * 32.0 + yy * 24.0), 0.0, 1.0) * 0.4,
            0.40 + 0.20 * np.clip(1.0 - (yy - 0.54) / 0.25, 0.0, 1.0),
            0.13 + 0.07 * np.cos(xx * 18.0) * 0.5,
        ],
        axis=-1,
    )
    img[m_h1] = foliage_far[m_h1]
    img[m_h2] = foliage_near[m_h2]

    # 3. Urban night-shadow / studio foreground shelf (y >= 0.70)
    m_fg = yy >= 0.70
    fg_grad = np.clip((yy - 0.70) / 0.30, 0.0, 1.0)
    img[m_fg] = np.stack(
        [0.08 + 0.09 * (1.0 - fg_grad), 0.09 + 0.09 * (1.0 - fg_grad), 0.11 + 0.10 * (1.0 - fg_grad)],
        axis=-1,
    )[m_fg]

    # 4. 3D-shaded realistic portrait skin-tone spheres & vivid ceramic/neon color spheres
    spheres = [
        (0.20, 0.52, 0.115, np.array([0.84, 0.64, 0.53])),  # Light portrait skin
        (0.37, 0.54, 0.105, np.array([0.52, 0.36, 0.29])),  # Dark portrait skin
        (0.54, 0.54, 0.095, np.array([0.86, 0.18, 0.16])),  # Vivid red (Color Chrome test)
        (0.69, 0.54, 0.095, np.array([0.92, 0.68, 0.12])),  # Warm amber/gold
        (0.84, 0.54, 0.095, np.array([0.12, 0.34, 0.88])),  # Deep cobalt blue (FX Blue test)
    ]
    aspect = width / float(height)
    lx, ly, lz = -0.42, -0.52, 0.74
    for cx, cy, rad, albedo in spheres:
        dx = (xx - cx) * aspect
        dy = yy - cy
        r2 = (dx * dx + dy * dy) / (rad * rad)
        mask = r2 <= 1.0
        nz = np.sqrt(np.maximum(0.0, 1.0 - r2))
        nx = dx / rad
        ny = dy / rad
        ndotl = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
        # Specular + soft ambient bounce
        hx, hy, hz = lx, ly, lz + 1.0
        hn = math.sqrt(hx * hx + hy * hy + hz * hz)
        spec = np.clip((nx * hx + ny * hy + nz * hz) / hn, 0.0, 1.0) ** 28.0
        shade = (0.18 + 0.88 * ndotl)[..., None] * albedo + 0.35 * spec[..., None]
        # Soft anti-aliased edge
        edge = np.clip((1.0 - r2) * 18.0, 0.0, 1.0)
        img[mask] = img[mask] * (1.0 - edge[mask, None]) + np.clip(shade[mask], 0.0, 1.0) * edge[mask, None]

    # 5. Glowing warm streetlight / tungsten highlight & cyan neon accent in dark foreground
    for ox, oy, rad, col in [
        (0.16, 0.79, 0.045, np.array([1.00, 0.88, 0.68])),
        (0.84, 0.79, 0.045, np.array([0.45, 0.90, 1.00])),
    ]:
        dist = np.hypot((xx - ox) * aspect, yy - oy)
        glow = np.exp(-((dist / rad) ** 2))
        img = np.clip(img + 0.75 * glow[..., None] * col, 0.0, 1.0)

    # 6. Crisp 16-step neutral grayscale reference bar along the bottom edge (y = 0.88..0.96)
    y0, y1 = int(height * 0.88), int(height * 0.96)
    x0, x1 = int(width * 0.10), int(width * 0.90)
    n_steps = 16
    sw = (x1 - x0) / n_steps
    img[y0 - 3 : y1 + 3, x0 - 3 : x1 + 3, :] = 0.08
    for i in range(n_steps):
        val = i / (n_steps - 1)
        sx0 = int(round(x0 + i * sw + 2))
        sx1 = int(round(x0 + (i + 1) * sw - 2))
        img[y0:y1, sx0:sx1, :] = val

    return np.clip(img, 0.0, 1.0).astype(np.float32)


def _simulate_demo_grid_capture(
    chart_rgb: np.ndarray,
    layout: Dict[str, Any],
    out_w: int = 1600,
    out_h: int = 1066,
    vignette_strength: float = 0.13,
    noise_sigma: float = 0.003,
    seed: int = 2026,
    film_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    keystone: Tuple[float, float, float, float] = (0.038, -0.020, -0.025, 0.018),
) -> Tuple[np.ndarray, List[List[float]]]:
    """Generate a realistic perspective-warped synthetic camera capture of the 9x9x9 chart."""
    ch, cw, _ = chart_rgb.shape
    src_c = np.array([[0.0, 0.0], [cw - 1.0, 0.0], [cw - 1.0, ch - 1.0], [0.0, ch - 1.0]], dtype=np.float64)
    kx1, ky1, kx2, ky2 = keystone
    dst_c = np.array(
        [
            [out_w * (0.09 + kx1), out_h * (0.11 + ky1)],
            [out_w * (0.90 - kx1 * 0.7), out_h * (0.09 - ky1)],
            [out_w * (0.92 + kx2), out_h * (0.88 + ky2)],
            [out_w * (0.07 - kx2 * 0.8), out_h * (0.91 - ky2)],
        ],
        dtype=np.float64,
    )
    H_c2cam = compute_homography(src_c, dst_c)
    H_cam2c = np.linalg.inv(H_c2cam)
    fids = layout["fiducials"]
    true_fid_cam = apply_homography(
        H_c2cam,
        np.array([[fids[k]["cx"], fids[k]["cy"]] for k in ("TL", "TR", "BR", "BL")], dtype=np.float64),
    )

    xs, ys = np.meshgrid(np.arange(out_w, dtype=np.float64), np.arange(out_h, dtype=np.float64))
    c_pts = apply_homography(H_cam2c, np.stack([xs.ravel(), ys.ravel()], axis=-1))
    cx_p, cy_p = c_pts[:, 0].reshape(out_h, out_w), c_pts[:, 1].reshape(out_h, out_w)
    inside = (cx_p >= 0.0) & (cx_p <= cw - 1.0) & (cy_p >= 0.0) & (cy_p <= ch - 1.0)

    captured = np.full((out_h, out_w, 3), 0.045, dtype=np.float64)
    captured[inside] = _bilinear_sample_rgb(chart_rgb, cx_p[inside], cy_p[inside])

    if vignette_strength > 0.0:
        ux = (xs / (out_w - 1.0)) * 2.0 - 1.0
        uy = (ys / (out_h - 1.0)) * 2.0 - 1.0
        vig = np.clip(1.0 - vignette_strength * 0.5 * (ux * ux + uy * uy), 0.65, 1.0)
        captured = linear_to_srgb(srgb_to_linear(captured) * vig[..., None])

    if film_fn is not None:
        captured = film_fn(captured)

    rng = np.random.default_rng(seed)
    captured = np.clip(captured + rng.normal(0.0, noise_sigma, size=captured.shape), 0.0, 1.0)
    corners_norm = [[round(float(x / out_w), 6), round(float(y / out_h), 6)] for x, y in true_fid_cam]
    return captured.astype(np.float32), corners_norm


def _simulate_demo_cc24_capture(
    ev_shift: float,
    film_fn: Optional[Callable[[np.ndarray], np.ndarray]] = None,
    seed: int = 500,
) -> Tuple[np.ndarray, List[List[float]]]:
    """Generate a synthetic ColorChecker 24 capture at a given EV shift."""
    w, h = 960, 680
    img = np.full((h, w, 3), 0.36, dtype=np.float64)
    img[76:604, 88:872, :] = 0.035
    srgb_patches = linear_to_srgb(np.clip(srgb_to_linear(_DEMO_CC24_SRGB) * (2.0 ** ev_shift), 0.0, 1.0))
    gx0, gy0, gx1, gy1 = 112, 100, 848, 580
    cw, ch = (gx1 - gx0) / 6.0, (gy1 - gy0) / 4.0
    for r in range(4):
        for c in range(6):
            img[
                int(round(gy0 + r * ch + 7)) : int(round(gy0 + (r + 1) * ch - 7)),
                int(round(gx0 + c * cw + 7)) : int(round(gx0 + (c + 1) * cw - 7)),
            ] = srgb_patches[r * 6 + c]
    if film_fn is not None:
        img = film_fn(img)
    rng = np.random.default_rng(seed)
    img = np.clip(img + rng.normal(0.0, 0.0025, size=img.shape), 0.0, 1.0)
    corners_norm = [
        [round(gx0 / w, 6), round(gy0 / h, 6)],
        [round(gx1 / w, 6), round(gy0 / h, 6)],
        [round(gx1 / w, 6), round(gy1 / h, 6)],
        [round(gx0 / w, 6), round(gy1 / h, 6)],
    ]
    return img.astype(np.float32), corners_norm


# ---------------------------------------------------------------------------
# 2. Image Preview & Session Store
# ---------------------------------------------------------------------------

def _encode_preview_png(rgb_float: np.ndarray, max_dim: int = 1400) -> bytes:
    """Encode float RGB [0,1] into a crisp fast PNG preview capped at max_dim px."""
    h, w, _ = rgb_float.shape
    u8 = np.round(np.clip(rgb_float, 0.0, 1.0) * 255.0).astype(np.uint8)
    pil = Image.fromarray(u8, mode="RGB")
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        pil = pil.resize((max(1, int(round(w * scale))), max(1, int(round(h * scale)))), Image.LANCZOS)
    buf = io.BytesIO()
    pil.save(buf, format="PNG", compress_level=4)
    return buf.getvalue()


def _sanitize_filename(name: str, default: str = "export.cube") -> str:
    base = os.path.basename(name or "").strip()
    base = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return base or default


def _load_default_layout() -> Dict[str, Any]:
    default_json = os.path.join(SCRIPT_DIR, "rgb_grid_layout.json")
    if os.path.isfile(default_json):
        with open(default_json, "r", encoding="utf-8") as f:
            return json.load(f)
    with tempfile.TemporaryDirectory() as td:
        return generate_rgb_grid_chart(os.path.join(td, "c.png"), os.path.join(td, "c.json"), 3840, 2160)


class SessionStore:
    """Thread-safe in-memory session storage for images, charts, fitted LUTs, and downloads."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.images: Dict[str, Dict[str, Any]] = {}
        self.charts: Dict[str, Dict[str, Any]] = {}
        self.luts: Dict[str, Dict[str, Any]] = {}
        self.downloads: Dict[str, Tuple[bytes, str, str]] = {}
        self.default_layout: Dict[str, Any] = _load_default_layout()
        self.default_test_scene_id: Optional[str] = None
        self._ensure_default_test_scene()

    def _ensure_default_test_scene(self) -> None:
        scene = generate_synthetic_test_scene(960, 600)
        self.default_test_scene_id = self.add_image(
            scene,
            filename="synthetic_test_scene.png",
            bit_depth=16,
            is_synthetic=True,
            max_preview_dim=960,
        )["image_id"]

    def add_download(self, data: bytes, filename: str, content_type: str) -> str:
        token = uuid.uuid4().hex
        safe = _sanitize_filename(filename)
        with self.lock:
            self.downloads[token] = (data, safe, content_type)
        return token

    def get_download(self, token: str) -> Optional[Tuple[bytes, str, str]]:
        with self.lock:
            return self.downloads.get(token)

    def add_image(
        self,
        rgb_float: np.ndarray,
        filename: str,
        bit_depth: int = 8,
        is_synthetic: bool = False,
        source_path: Optional[str] = None,
        max_preview_dim: int = 1400,
    ) -> Dict[str, Any]:
        arr = np.clip(np.asarray(rgb_float, dtype=np.float32), 0.0, 1.0)
        h, w, _ = arr.shape
        preview_png = _encode_preview_png(arr, max_dim=max_preview_dim)
        image_id = "img_" + uuid.uuid4().hex[:12]
        rec = {
            "image_id": image_id,
            "filename": os.path.basename(filename) or f"{image_id}.png",
            "width": int(w),
            "height": int(h),
            "bit_depth": int(bit_depth),
            "is_synthetic": bool(is_synthetic),
            "source_path": source_path,
            "rgb": arr,
            "preview_png": preview_png,
            "created_at": time.time(),
        }
        with self.lock:
            self.images[image_id] = rec
        return {
            "image_id": image_id,
            "filename": rec["filename"],
            "width": rec["width"],
            "height": rec["height"],
            "bit_depth": rec["bit_depth"],
            "is_synthetic": rec["is_synthetic"],
            "preview_url": f"/api/image/{image_id}/preview.png",
        }

    def get_image(self, image_id: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            return self.images.get(image_id)

    def add_chart(self, png_bytes: bytes, layout: Dict[str, Any], png_name: str, json_name: str) -> Dict[str, Any]:
        chart_id = "chart_" + uuid.uuid4().hex[:10]
        json_bytes = json.dumps(layout, indent=2).encode("utf-8")
        png_tok = self.add_download(png_bytes, png_name, "image/png")
        json_tok = self.add_download(json_bytes, json_name, "application/json")
        # Preview copy
        with Image.open(io.BytesIO(png_bytes)) as im:
            rgb = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
        preview_png = _encode_preview_png(rgb, max_dim=1600)
        rec = {
            "chart_id": chart_id,
            "png_bytes": png_bytes,
            "preview_png": preview_png,
            "layout": layout,
            "png_download_token": png_tok,
            "json_download_token": json_tok,
        }
        with self.lock:
            self.charts[chart_id] = rec
        return {
            "chart_id": chart_id,
            "width": layout["resolution"]["width"],
            "height": layout["resolution"]["height"],
            "order": layout["order"],
            "patch_count": len(layout["patches_729"]),
            "grayscale_count": len(layout["grayscale_21"]),
            "uniformity_count": len(layout["uniformity_anchors_16"]),
            "png_bytes_len": len(png_bytes),
            "preview_url": f"/api/chart/{chart_id}/preview.png",
            "full_url": f"/api/download/{png_tok}",
            "png_download_token": png_tok,
            "json_download_token": json_tok,
            "layout_bboxes": {
                "patches_729": [p["bbox_fid_norm"] for p in layout["patches_729"]],
                "grayscale_21": [g["bbox_fid_norm"] for g in layout["grayscale_21"]],
                "uniformity_anchors_16": [u["bbox_fid_norm"] for u in layout["uniformity_anchors_16"]],
            },
        }

    def get_chart(self, chart_id: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            return self.charts.get(chart_id)

    def add_lut(
        self,
        lut_3d: np.ndarray,
        cube_bytes: bytes,
        validation_dict: Dict[str, Any],
        title: str,
        filename: str,
        diagnostics: Dict[str, Any],
        np3_bytes: Optional[bytes] = None,
        np3_filename: Optional[str] = None,
    ) -> Dict[str, Any]:
        lut_id = "lut_" + uuid.uuid4().hex[:10]
        safe_fn = _sanitize_filename(filename, "Custom_33.cube")
        if not safe_fn.lower().endswith(".cube"):
            safe_fn += ".cube"
        cube_tok = self.add_download(cube_bytes, safe_fn, "text/plain; charset=ascii")
        report_json = json.dumps(diagnostics, indent=2, ensure_ascii=False).encode("utf-8")
        rep_tok = self.add_download(report_json, Path(safe_fn).stem + "_report.json", "application/json")
        np3_tok = None
        if np3_bytes and np3_filename:
            np3_tok = self.add_download(np3_bytes, _sanitize_filename(np3_filename), "application/octet-stream")

        # Compact quantized uint8 B-slices for fast interactive 3D LUT inspector in browser
        u8_lut = np.round(np.clip(lut_3d, 0.0, 1.0) * 255.0).astype(np.uint8)
        b_slices_b64 = base64.b64encode(u8_lut.tobytes()).decode("ascii")

        rec = {
            "lut_id": lut_id,
            "title": title,
            "filename": safe_fn,
            "grid_size": int(lut_3d.shape[0]),
            "lut_3d": np.asarray(lut_3d, dtype=np.float64),
            "cube_bytes": cube_bytes,
            "np3_bytes": np3_bytes,
            "np3_filename": np3_filename,
            "cube_validation": validation_dict,
            "diagnostics": diagnostics,
            "cube_download_token": cube_tok,
            "report_download_token": rep_tok,
            "np3_download_token": np3_tok,
            "lut_u8_b64": b_slices_b64,
            "created_at": time.time(),
        }
        with self.lock:
            self.luts[lut_id] = rec
        return {
            "lut_id": lut_id,
            "title": title,
            "filename": safe_fn,
            "grid_size": rec["grid_size"],
            "cube_validation": validation_dict,
            "cube_download_token": cube_tok,
            "report_download_token": rep_tok,
            "np3_download_token": np3_tok,
            "lut_u8_b64": b_slices_b64,
        }

    def get_lut(self, lut_id: str) -> Optional[Dict[str, Any]]:
        with self.lock:
            return self.luts.get(lut_id)

    def list_luts(self) -> List[Dict[str, Any]]:
        with self.lock:
            return [
                {
                    "lut_id": r["lut_id"],
                    "title": r["title"],
                    "filename": r["filename"],
                    "grid_size": r["grid_size"],
                    "valid": r["cube_validation"]["valid"],
                    "byte_size": r["cube_validation"]["byte_size"],
                    "cube_download_token": r["cube_download_token"],
                }
                for r in sorted(self.luts.values(), key=lambda x: x["created_at"], reverse=True)
            ]


# ---------------------------------------------------------------------------
# 3. Core Calibration & Sampling Helpers for API Endpoints
# ---------------------------------------------------------------------------

def _corners_norm_to_px(corners_norm: Sequence[Sequence[float]], w: int, h: int) -> np.ndarray:
    pts = np.asarray(corners_norm, dtype=np.float64).reshape(4, 2)
    px = np.stack([pts[:, 0] * w, pts[:, 1] * h], axis=-1)
    return order_quad_corners(px)


def _sample_rgb9_from_image(
    rgb: np.ndarray,
    layout: Dict[str, Any],
    corners_norm: Sequence[Sequence[float]],
    inner_crop: float = 0.50,
    correct_vignetting: bool = True,
) -> Dict[str, Any]:
    h, w, _ = rgb.shape
    corners_px = _corners_norm_to_px(corners_norm, w, h)
    H_c2i = compute_homography(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]), corners_px)
    rgb64 = rgb.astype(np.float64)

    anchors = layout.get("uniformity_anchors_16", [])
    anchor_rgb, anchor_centers = [], []
    for a in anchors:
        b = a["bbox_fid_norm"]
        anchor_rgb.append(_sample_patch_trimmed_mean(rgb64, H_c2i, b, inner_crop=max(0.35, inner_crop), grid_n=10))
        anchor_centers.append([0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])])

    patches_meta = layout["patches_729"]
    rgb_729 = np.empty((len(patches_meta), 3), dtype=np.float64)
    centers_729 = np.empty((len(patches_meta), 2), dtype=np.float64)
    for i, p in enumerate(patches_meta):
        b = p["bbox_fid_norm"]
        rgb_729[i] = _sample_patch_trimmed_mean(rgb64, H_c2i, b, inner_crop=inner_crop, grid_n=10)
        centers_729[i] = [0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])]

    gray_meta = layout["grayscale_21"]
    rgb_gray = np.empty((len(gray_meta), 3), dtype=np.float64)
    centers_gray = np.empty((len(gray_meta), 2), dtype=np.float64)
    for i, g in enumerate(gray_meta):
        b = g["bbox_fid_norm"]
        rgb_gray[i] = _sample_patch_trimmed_mean(rgb64, H_c2i, b, inner_crop=inner_crop, grid_n=10)
        centers_gray[i] = [0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])]

    vig_pct = 0.0
    vig_applied = False
    if correct_vignetting and len(anchor_rgb) >= 8:
        v_coeffs, vig_pct = fit_vignetting_field(np.asarray(anchor_centers), np.asarray(anchor_rgb))
        if vig_pct > 1.0 or abs(v_coeffs[1]) > 0.015 or abs(v_coeffs[2]) > 0.015:
            rgb_729 = apply_vignetting_correction(rgb_729, centers_729, v_coeffs)
            rgb_gray = apply_vignetting_correction(rgb_gray, centers_gray, v_coeffs)
            vig_applied = True

    # Only count unexpected clipping on interior patches whose nominal sRGB is strictly < 0.96
    nom_729 = np.asarray([p["srgb_norm"] for p in patches_meta], dtype=np.float64)
    interior_hi_mask = np.all(nom_729 < 0.96, axis=1)
    interior_lo_mask = np.any(nom_729 > 0.05, axis=1)
    return {
        "rgb_729": rgb_729,
        "rgb_gray21": rgb_gray,
        "vignetting_pct": round(float(vig_pct), 2),
        "vignetting_applied": vig_applied,
        "clipped_high": int(np.sum(np.any(rgb_729[interior_hi_mask] >= 0.992, axis=1))),
        "crushed_low": int(np.sum(np.all(rgb_729[interior_lo_mask] <= 0.004, axis=1))),
    }


def _sample_cc24_from_image(
    rgb: np.ndarray,
    corners_norm: Sequence[Sequence[float]],
    inner_crop: float = 0.40,
) -> Dict[str, Any]:
    h, w, _ = rgb.shape
    corners_px = _corners_norm_to_px(corners_norm, w, h)
    H = compute_homography(np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]), corners_px)
    rgb64 = rgb.astype(np.float64)
    rgb_24 = np.empty((24, 3), dtype=np.float64)
    for row in range(4):
        for col in range(6):
            bbox = [col / 6.0, row / 4.0, (col + 1) / 6.0, (row + 1) / 4.0]
            rgb_24[row * 6 + col] = _sample_patch_trimmed_mean(rgb64, H, bbox, inner_crop=inner_crop, grid_n=10)
    return {
        "rgb_24": rgb_24,
        "gray_6": rgb_24[18:24],
        "clipped_high": int(np.sum(np.any(rgb_24 >= 0.992, axis=1))),
        "crushed_low": int(np.sum(np.all(rgb_24 <= 0.004, axis=1))),
    }


def _decode_uploaded_image_bytes(raw_bytes: bytes, filename: str) -> Tuple[np.ndarray, int]:
    """Decode uploaded PNG/JPG/TIFF bytes preserving 16-bit precision for TIFFs."""
    ext = Path(filename).suffix.lower() or ".png"
    with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
        tf.write(raw_bytes)
        tmp_path = tf.name
    try:
        arr, bit_depth = load_image_rgb_with_meta(tmp_path)
        return arr.astype(np.float32), bit_depth
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# 4. HTTP Request Handler
# ---------------------------------------------------------------------------

class CalibratorGUIHandler(BaseHTTPRequestHandler):
    store: SessionStore
    server_host: str = "127.0.0.1"
    server_port: int = 8765

    def log_message(self, format: str, *args: Any) -> None:
        # Concise server log to stderr
        sys.stderr.write(f"[GUI] {self.address_string()} - {format % args}\n")

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self,
        data: bytes,
        content_type: str,
        status: int = HTTPStatus.OK,
        download_filename: Optional[str] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if download_filename:
            safe = _sanitize_filename(download_filename)
            self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > 256 * 1024 * 1024:
            raise ValueError("Request body exceeds 256 MiB limit")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    # ---------- GET routes ----------
    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            if path == "/favicon.ico":
                self.send_response(HTTPStatus.NO_CONTENT)
                self.end_headers()
                return
            if path == "/api/health":
                self._handle_health()
                return
            if path == "/api/luts":
                self._send_json({"luts": self.store.list_luts()})
                return
            if path == "/api/layout/default":
                lay = self.store.default_layout
                self._send_json(
                    {
                        "width": lay["resolution"]["width"],
                        "height": lay["resolution"]["height"],
                        "layout_bboxes": {
                            "patches_729": [p["bbox_fid_norm"] for p in lay["patches_729"]],
                            "grayscale_21": [g["bbox_fid_norm"] for g in lay["grayscale_21"]],
                            "uniformity_anchors_16": [u["bbox_fid_norm"] for u in lay["uniformity_anchors_16"]],
                        },
                    }
                )
                return
            if path.startswith("/api/image/") and path.endswith("/preview.png"):
                img_id = path.split("/")[3]
                rec = self.store.get_image(img_id)
                if not rec:
                    self._send_json({"error": f"Unknown image_id '{img_id}'"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_bytes(rec["preview_png"], "image/png")
                return
            if path.startswith("/api/chart/") and path.endswith("/preview.png"):
                chart_id = path.split("/")[3]
                rec = self.store.get_chart(chart_id)
                if not rec:
                    self._send_json({"error": f"Unknown chart_id '{chart_id}'"}, HTTPStatus.NOT_FOUND)
                    return
                self._send_bytes(rec["preview_png"], "image/png")
                return
            if path.startswith("/api/download/"):
                token = path.split("/")[3]
                dl = self.store.get_download(token)
                if not dl:
                    self._send_json({"error": "Invalid or expired download token"}, HTTPStatus.NOT_FOUND)
                    return
                data, fname, ctype = dl
                self._send_bytes(data, ctype, download_filename=fname)
                return

            # Serve static frontend from web/
            self._serve_static(path)
        except Exception as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _serve_static(self, req_path: str) -> None:
        rel = "index.html" if req_path in ("/", "") else req_path.lstrip("/")
        target = os.path.realpath(os.path.join(WEB_DIR, rel))
        web_root = os.path.realpath(WEB_DIR)
        if not (target == web_root or target.startswith(web_root + os.sep)):
            self._send_json({"error": "Forbidden"}, HTTPStatus.FORBIDDEN)
            return
        if not os.path.isfile(target):
            self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            return
        ctype, _ = mimetypes.guess_type(target)
        if target.endswith(".js"):
            ctype = "application/javascript; charset=utf-8"
        elif target.endswith(".css"):
            ctype = "text/css; charset=utf-8"
        elif target.endswith(".html"):
            ctype = "text/html; charset=utf-8"
        with open(target, "rb") as f:
            data = f.read()
        self._send_bytes(data, ctype or "application/octet-stream")

    def _handle_health(self) -> None:
        import PIL
        import scipy

        tiff_ver = None
        try:
            import tifffile  # type: ignore

            tiff_ver = getattr(tifffile, "__version__", "installed")
        except ImportError:
            tiff_ver = None

        self._send_json(
            {
                "status": "ok",
                "host": self.server_host,
                "port": self.server_port,
                "python": sys.version.split()[0],
                "numpy": np.__version__,
                "scipy": scipy.__version__,
                "pillow": PIL.__version__,
                "tifffile": tiff_ver,
                "app": "Open Camera Color Studio",
                "cube_c_validator": "YCX81/fenestra-z8 1:1 parity (<=33^3) + 65^3 post",
                "np3_engine": "Nikon Flexible Color 0310 (PCHIP monotone)",
                "presets": WORKFLOW_PRESETS,
                "default_test_scene_id": self.store.default_test_scene_id,
                "luts_count": len(self.store.list_luts()),
            }
        )

    # ---------- POST routes ----------
    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        try:
            if path == "/api/image/upload":
                self._handle_image_upload()
                return

            body = self._read_json_body()
            if path == "/api/chart/generate":
                self._handle_chart_generate(body)
            elif path == "/api/demo/load":
                self._handle_demo_load(body)
            elif path == "/api/image/load-local":
                self._handle_image_load_local(body)
            elif path == "/api/chart/auto-corners":
                self._handle_auto_corners(body)
            elif path == "/api/chart/preview-patches":
                self._handle_preview_patches(body)
            elif path == "/api/calibrate":
                self._handle_calibrate(body)
            elif path == "/api/preview/apply-lut":
                self._handle_apply_lut(body)
            elif path == "/api/blend":
                self._handle_blend(body)
            elif path == "/api/np3/convert":
                self._handle_np3_convert(body)
            elif path == "/api/np3/inspect":
                self._handle_np3_inspect(body)
            elif path == "/api/export/save-local":
                self._handle_save_local(body)
            else:
                self._send_json({"error": f"Unknown API endpoint '{path}'"}, HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
        except FileNotFoundError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_chart_generate(self, body: Dict[str, Any]) -> None:
        width = int(body.get("width", 3840))
        height = int(body.get("height", 2160))
        order = str(body.get("order", "shuffled")).lower()
        seed = int(body.get("seed", 20261211))
        if width < 1280 or width > 7680 or height < 720 or height > 4320:
            raise ValueError("Resolution must be between 1280x720 and 7680x4320")
        if order not in ("shuffled", "blocks"):
            raise ValueError("order must be 'shuffled' or 'blocks'")

        with tempfile.TemporaryDirectory() as td:
            png_p = os.path.join(td, "chart.png")
            json_p = os.path.join(td, "layout.json")
            manifest = generate_rgb_grid_chart(png_p, json_p, width=width, height=height, order=order, seed=seed)
            with open(png_p, "rb") as f:
                png_bytes = f.read()

        info = self.store.add_chart(
            png_bytes=png_bytes,
            layout=manifest,
            png_name=f"rgb-grid-9x9x9-{width}x{height}.png",
            json_name=f"rgb_grid_layout_{width}x{height}.json",
        )
        self._send_json(info)

    def _handle_demo_load(self, body: Dict[str, Any]) -> None:
        """
        Generate realistic SYNTHETIC demo data (clearly marked as synthetic, never real camera shots):
          - 9x9x9 RGB grid Z8 + GFX100S II synthetic pair (with keystone, vignetting & noise)
          - 5-EV bracketed ColorChecker 24 synthetic pairs (-2, -1, 0, +1, +2 EV)
          - Second reference LUT (CineStill 800T synthetic) ready for Tab 5 blending
          - Synthetic photographic test scene for live Before/After split preview
        """
        with tempfile.TemporaryDirectory() as td:
            png_p = os.path.join(td, "demo_chart.png")
            json_p = os.path.join(td, "demo_layout.json")
            layout = generate_rgb_grid_chart(png_p, json_p, width=2560, height=1440, order="shuffled")
            with open(png_p, "rb") as f:
                chart_png_bytes = f.read()
            with Image.open(png_p) as im:
                chart_rgb = np.asarray(im.convert("RGB"), dtype=np.float64) / 255.0

        chart_info = self.store.add_chart(
            chart_png_bytes, layout, "rgb-grid-9x9x9-2560x1440-demo.png", "rgb_grid_layout_demo.json"
        )

        # Synthetic Z8 Flat capture + GFX100S II Classic Neg. target capture
        z8_grid_rgb, z8_corners = _simulate_demo_grid_capture(
            chart_rgb, layout, out_w=1600, out_h=1066, vignette_strength=0.14, seed=2026, film_fn=None,
            keystone=(0.040, -0.022, -0.026, 0.019),
        )
        fuji_grid_rgb, fuji_corners = _simulate_demo_grid_capture(
            chart_rgb, layout, out_w=1600, out_h=1066, vignette_strength=0.11, seed=3026,
            film_fn=_demo_fuji_classic_neg_look, keystone=(-0.030, 0.018, 0.024, -0.016),
        )
        z8_grid_meta = self.store.add_image(z8_grid_rgb, "DEMO_TargetCam_Neutral_RGB9x9x9.png", bit_depth=16, is_synthetic=True)
        fuji_grid_meta = self.store.add_image(fuji_grid_rgb, "DEMO_ReferenceLook_FilmSim_RGB9x9x9.png", bit_depth=16, is_synthetic=True)

        # 5-EV bracketed synthetic ColorChecker 24 pairs
        cc24_pairs = []
        for idx, ev in enumerate((-2.0, -1.0, 0.0, 1.0, 2.0)):
            z8_cc, z8_cc_c = _simulate_demo_cc24_capture(ev, film_fn=None, seed=500 + idx)
            fj_cc, fj_cc_c = _simulate_demo_cc24_capture(ev, film_fn=_demo_fuji_classic_neg_look, seed=600 + idx)
            z8_m = self.store.add_image(z8_cc, f"DEMO_TargetCam_CC24_EV{ev:+.0f}.png", bit_depth=16, is_synthetic=True)
            fj_m = self.store.add_image(fj_cc, f"DEMO_ReferenceLook_CC24_EV{ev:+.0f}.png", bit_depth=16, is_synthetic=True)
            cc24_pairs.append(
                {
                    "label": f"{ev:+.0f} EV",
                    "z8": z8_m,
                    "fuji": fj_m,
                    "z8_corners_norm": z8_cc_c,
                    "fuji_corners_norm": fj_cc_c,
                }
            )

        # Also pre-populate a clean secondary demo LUT (CineStill 800T synthetic) so Tab 5 blend is ready immediately
        axis17 = np.linspace(0.0, 1.0, 33, dtype=np.float64)
        bb, gg, rr = np.meshgrid(axis17, axis17, axis17, indexing="ij")
        cs_lut = _demo_cinestill_look(np.stack([rr, gg, bb], axis=-1))
        with tempfile.TemporaryDirectory() as td:
            cs_path = os.path.join(td, "DEMO_CineStill800T_33.cube")
            cs_rep = write_cube_file(cs_path, cs_lut, title="DEMO_Synthetic_CineStill800T")
            with open(cs_path, "rb") as f:
                cs_bytes = f.read()
        cs_lut_meta = self.store.add_lut(
            lut_3d=cs_lut,
            cube_bytes=cs_bytes,
            validation_dict=asdict(cs_rep),
            title="DEMO Synthetic Tungsten 800T",
            filename="DEMO_Tungsten800T_33.cube",
            diagnostics={"is_synthetic_demo": True, "name": "DEMO_CineStill800T"},
        )

        self._send_json(
            {
                "is_synthetic_demo": True,
                "notice": "当前为合成演示数据（Synthetic Demo），用于完整验证 Reference -> Target 标定与 .NP3 导出流程，非真实相机实拍。",
                "chart": chart_info,
                "rgb9": {
                    "z8": z8_grid_meta,
                    "fuji": fuji_grid_meta,
                    "z8_corners_norm": z8_corners,
                    "fuji_corners_norm": fuji_corners,
                },
                "cc24_pairs": cc24_pairs,
                "test_scene_image_id": self.store.default_test_scene_id,
                "secondary_demo_lut": cs_lut_meta,
            }
        )

    def _handle_image_upload(self) -> None:
        ctype = self.headers.get("Content-Type", "")
        filename = "upload.png"
        raw_bytes: Optional[bytes] = None
        auto_detect_mode: Optional[str] = None

        if "multipart/form-data" in ctype:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 512 * 1024 * 1024:
                raise ValueError("Invalid multipart upload length")
            raw_multipart = self.rfile.read(length)
            header_bytes = f"Content-Type: {ctype}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
            msg = BytesParser(policy=email_default_policy).parsebytes(header_bytes + raw_multipart)
            for part in msg.iter_parts():
                disp_name = part.get_param("name", header="content-disposition")
                if disp_name == "file":
                    filename = part.get_filename() or "upload.png"
                    raw_bytes = part.get_payload(decode=True)
                elif disp_name == "auto_detect_mode":
                    auto_detect_mode = str(part.get_content() or "").strip()
            if raw_bytes is None:
                raise ValueError("Missing multipart 'file' field")
        else:
            body = self._read_json_body()
            filename = str(body.get("filename", "upload.png"))
            b64 = str(body.get("data_base64", ""))
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            if not b64:
                raise ValueError("Missing 'data_base64' payload")
            raw_bytes = base64.b64decode(b64)
            auto_detect_mode = body.get("auto_detect_mode")

        ext = Path(filename).suffix.lower()
        if ext and ext not in ALLOWED_IMAGE_EXTS:
            raise ValueError(f"Unsupported image extension '{ext}'; allowed: {sorted(ALLOWED_IMAGE_EXTS)}")

        arr, bit_depth = _decode_uploaded_image_bytes(raw_bytes, filename)
        meta = self.store.add_image(arr, filename=filename, bit_depth=bit_depth, is_synthetic=False)

        if auto_detect_mode in ("rgb9", "cc24"):
            meta["auto_corners_norm"] = self._try_auto_corners(arr, auto_detect_mode)
        self._send_json(meta)

    def _handle_image_load_local(self, body: Dict[str, Any]) -> None:
        raw_path = str(body.get("path", "")).strip().strip('"').strip("'")
        if not raw_path:
            raise ValueError("Please provide a non-empty local file path")
        resolved = os.path.abspath(os.path.expanduser(raw_path))
        if not os.path.isfile(resolved):
            raise FileNotFoundError(f"Local file not found: {resolved}")
        ext = Path(resolved).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise ValueError(f"Unsupported file extension '{ext}'; allowed image formats: {sorted(ALLOWED_IMAGE_EXTS)}")

        arr, bit_depth = load_image_rgb_with_meta(resolved)
        meta = self.store.add_image(
            arr.astype(np.float32),
            filename=os.path.basename(resolved),
            bit_depth=bit_depth,
            is_synthetic=False,
            source_path=resolved,
        )
        auto_mode = body.get("auto_detect_mode")
        if auto_mode in ("rgb9", "cc24"):
            meta["auto_corners_norm"] = self._try_auto_corners(arr, auto_mode)
        self._send_json(meta)

    def _try_auto_corners(self, rgb: np.ndarray, mode: str) -> Optional[List[List[float]]]:
        h, w, _ = rgb.shape
        try:
            pts = detect_fiducial_corners(rgb.astype(np.float64)) if mode == "rgb9" else detect_colorchecker24_corners_auto(rgb.astype(np.float64))
            return [[round(float(x / w), 6), round(float(y / h), 6)] for x, y in pts]
        except Exception:
            return None

    def _handle_auto_corners(self, body: Dict[str, Any]) -> None:
        img_id = str(body.get("image_id", ""))
        mode = str(body.get("mode", "rgb9"))
        rec = self.store.get_image(img_id)
        if not rec:
            raise ValueError(f"Unknown image_id '{img_id}'")
        corners = self._try_auto_corners(rec["rgb"], mode)
        if corners is None:
            raise ValueError("自动角点检测未命中全部靶标，请直接在画布上拖动 4 个角点手动对齐。")
        self._send_json({"image_id": img_id, "mode": mode, "corners_norm": corners})

    def _resolve_layout(self, chart_id: Optional[str]) -> Dict[str, Any]:
        if chart_id:
            ch = self.store.get_chart(chart_id)
            if ch:
                return ch["layout"]
        return self.store.default_layout

    def _handle_preview_patches(self, body: Dict[str, Any]) -> None:
        mode = str(body.get("mode", "rgb9")).lower()
        inner_crop = float(np.clip(body.get("inner_margin", 0.50 if mode == "rgb9" else 0.40), 0.20, 0.85))
        z8_rec = self.store.get_image(str(body.get("target_image_id") or body.get("z8_image_id", "")))
        fj_rec = self.store.get_image(str(body.get("source_image_id") or body.get("fuji_image_id", "")))
        if not z8_rec or not fj_rec:
            raise ValueError("Both z8_image_id and fuji_image_id are required")

        z8_c = body.get("target_corners_norm") or body.get("z8_corners_norm") or [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
        fj_c = body.get("source_corners_norm") or body.get("fuji_corners_norm") or [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]

        if mode == "rgb9":
            layout = self._resolve_layout(body.get("chart_id"))
            z8_s = _sample_rgb9_from_image(z8_rec["rgb"], layout, z8_c, inner_crop=inner_crop)
            fj_s = _sample_rgb9_from_image(fj_rec["rgb"], layout, fj_c, inner_crop=inner_crop)
            # Sample compact preview list (every 9th patch = 81 patches + all 21 grayscale) for crisp UI table
            patches = []
            for i in range(0, 729, 9):
                patches.append(
                    {
                        "id": i,
                        "label": f"P{i:03d}",
                        "z8_rgb": [round(float(v), 4) for v in z8_s["rgb_729"][i]],
                        "fuji_rgb": [round(float(v), 4) for v in fj_s["rgb_729"][i]],
                        "clipped": bool(np.any(z8_s["rgb_729"][i] >= 0.992) or np.any(fj_s["rgb_729"][i] >= 0.992)),
                    }
                )
            warnings = []
            if z8_s["clipped_high"] > 15:
                warnings.append(f"目标相机输入图有 {z8_s['clipped_high']} 个色块出现高光削顶 (>=0.992)，建议略降曝光重拍。")
            if fj_s["clipped_high"] > 30:
                warnings.append(f"参考风格图有 {fj_s['clipped_high']} 个色块触顶 (>=0.992)。")
            if z8_s["crushed_low"] > 20:
                warnings.append(f"目标相机输入图有 {z8_s['crushed_low']} 个暗部色块死黑 (<=0.004)。")

            self._send_json(
                {
                    "mode": "rgb9",
                    "total_patches": 729,
                    "grayscale_count": 21,
                    "z8_vignetting_pct": z8_s["vignetting_pct"],
                    "fuji_vignetting_pct": fj_s["vignetting_pct"],
                    "z8_clipped_high": z8_s["clipped_high"],
                    "fuji_clipped_high": fj_s["clipped_high"],
                    "z8_crushed_low": z8_s["crushed_low"],
                    "warnings": warnings,
                    "patches_preview": patches,
                    "grayscale_z8": [[round(float(v), 4) for v in row] for row in z8_s["rgb_gray21"]],
                    "grayscale_fuji": [[round(float(v), 4) for v in row] for row in fj_s["rgb_gray21"]],
                }
            )
        elif mode == "cc24":
            z8_s = _sample_cc24_from_image(z8_rec["rgb"], z8_c, inner_crop=inner_crop)
            fj_s = _sample_cc24_from_image(fj_rec["rgb"], fj_c, inner_crop=inner_crop)
            patches = [
                {
                    "id": i,
                    "label": f"#{i+1:02d} {CC24_PATCH_NAMES[i]}",
                    "z8_rgb": [round(float(v), 4) for v in z8_s["rgb_24"][i]],
                    "fuji_rgb": [round(float(v), 4) for v in fj_s["rgb_24"][i]],
                    "clipped": bool(np.any(z8_s["rgb_24"][i] >= 0.992)),
                }
                for i in range(24)
            ]
            warnings = []
            if z8_s["clipped_high"] > 3:
                warnings.append(f"当前曝光档目标相机输入图有 {z8_s['clipped_high']} 块高光削顶（多档包围模式会自动过滤削顶重复点）。")
            self._send_json(
                {
                    "mode": "cc24",
                    "total_patches": 24,
                    "grayscale_count": 6,
                    "z8_clipped_high": z8_s["clipped_high"],
                    "fuji_clipped_high": fj_s["clipped_high"],
                    "z8_crushed_low": z8_s["crushed_low"],
                    "warnings": warnings,
                    "patches_preview": patches,
                }
            )
        else:
            raise ValueError(f"Unsupported mode '{mode}'; choose rgb9 or cc24")

    def _handle_calibrate(self, body: Dict[str, Any]) -> None:
        mode = str(body.get("mode", "rgb9")).lower()
        lut_size = int(body.get("lut_size", 33))
        if lut_size not in (17, 33, 65):
            raise ValueError("lut_size must be 17, 33, or 65")

        solver_raw = str(body.get("solver", "tetra_quadrature")).lower()
        projector = "quadrature" if solver_raw in ("tetra_quadrature", "quadrature") else "direct"

        mono_req = body.get("monochrome", False)
        mono_warm = float(np.clip(body.get("mono_warm", 0.0), -1.0, 1.0))
        mono_green = float(np.clip(body.get("mono_green", 0.0), -1.0, 1.0))
        pchip_pava = bool(body.get("pchip_pava", True))
        gray_weight = float(np.clip(body.get("gray_weight", 3.5), 0.5, 10.0))
        skin_weight = float(np.clip(body.get("skin_weight", 2.0), 1.0, 6.0))
        color_chrome = body.get("color_chrome", 0.0)
        color_chrome_blue = body.get("color_chrome_blue", 0.0)
        corner_shrinkage = bool(body.get("corner_shrinkage", True))
        corner_damping = float(np.clip(body.get("corner_damping", 0.35), 0.12, 1.0))
        exposure_align = str(body.get("exposure_align", "none")).lower()
        inner_crop = float(np.clip(body.get("inner_crop", 0.50 if mode == "rgb9" else 0.40), 0.25, 0.80))
        export_np3 = bool(body.get("export_np3", True))

        title = str(body.get("title", "GFX100S2_to_Z8_LUT")).strip() or "GFX100S2_to_Z8_LUT"
        filename = str(body.get("filename", f"{re.sub(r'[^A-Za-z0-9_-]+', '_', title)}_Z8_{lut_size}.cube")).strip()

        X_parts: List[np.ndarray] = []
        Y_parts: List[np.ndarray] = []
        W_parts: List[np.ndarray] = []
        skin_parts: List[np.ndarray] = []
        gray_X_parts: List[np.ndarray] = []
        gray_Y_parts: List[np.ndarray] = []
        patch_labels: List[str] = []

        if mode in ("rgb9", "joint"):
            z8_rec = self.store.get_image(str(body.get("target_image_id") or body.get("z8_image_id", "")))
            fj_rec = self.store.get_image(str(body.get("source_image_id") or body.get("fuji_image_id", "")))
            if not z8_rec or not fj_rec:
                raise ValueError("rgb9/joint mode requires z8_image_id and fuji_image_id")
            layout = self._resolve_layout(body.get("chart_id"))
            z8_c = body.get("target_corners_norm") or body.get("z8_corners_norm") or [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
            fj_c = body.get("source_corners_norm") or body.get("fuji_corners_norm") or [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
            z8_s = _sample_rgb9_from_image(z8_rec["rgb"], layout, z8_c, inner_crop=inner_crop)
            fj_s = _sample_rgb9_from_image(fj_rec["rgb"], layout, fj_c, inner_crop=inner_crop)
            X_parts.append(z8_s["rgb_729"])
            Y_parts.append(fj_s["rgb_729"])
            W_parts.append(np.ones(729, dtype=np.float64))
            skin_parts.append(np.zeros(729, dtype=bool))
            gray_X_parts.append(z8_s["rgb_gray21"])
            gray_Y_parts.append(fj_s["rgb_gray21"])
            patch_labels.extend([f"RGB9-{i:03d}" for i in range(729)])

        if mode in ("cc24", "joint"):
            pairs = body.get("cc24_pairs") or []
            if not pairs and body.get("z8_image_id") and body.get("fuji_image_id"):
                pairs = [
                    {
                        "z8_image_id": body["z8_image_id"],
                        "fuji_image_id": body["fuji_image_id"],
                        "z8_corners_norm": body.get("z8_corners_norm"),
                        "fuji_corners_norm": body.get("fuji_corners_norm"),
                        "label": "0 EV",
                    }
                ]
            if not pairs:
                raise ValueError("cc24 mode requires at least one entry in cc24_pairs")

            cc_x_all, cc_y_all, cc_ids_all, cc_lbl_all = [], [], [], []
            cc_gx, cc_gy = [], []
            for p_idx, pair in enumerate(pairs):
                zr = self.store.get_image(str(pair.get("target_image_id") or pair.get("z8_image_id", "")))
                fr = self.store.get_image(str(pair.get("source_image_id") or pair.get("fuji_image_id", "")))
                if not zr or not fr:
                    raise ValueError(f"CC24 pair #{p_idx+1} references unknown image_id")
                zc = pair.get("z8_corners_norm") or body.get("z8_corners_norm") or [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
                fc = pair.get("fuji_corners_norm") or body.get("fuji_corners_norm") or [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
                zs = _sample_cc24_from_image(zr["rgb"], zc, inner_crop=min(inner_crop, 0.45))
                fs = _sample_cc24_from_image(fr["rgb"], fc, inner_crop=min(inner_crop, 0.45))
                cc_x_all.append(zs["rgb_24"])
                cc_y_all.append(fs["rgb_24"])
                cc_ids_all.append(np.arange(24, dtype=np.int64))
                cc_gx.append(zs["gray_6"])
                cc_gy.append(fs["gray_6"])
                pl = str(pair.get("label", f"EV{p_idx}"))
                cc_lbl_all.extend([f"{pl} #{i+1:02d} {CC24_PATCH_NAMES[i]}" for i in range(24)])

            X_cc_raw = np.vstack(cc_x_all)
            Y_cc_raw = np.vstack(cc_y_all)
            ids_raw = np.concatenate(cc_ids_all)
            # Filter clipped highlights while tracking kept labels
            X_cc, Y_cc, ids_clean, _dropped = filter_clipped_bracket_pairs(X_cc_raw, Y_cc_raw, patch_ids=ids_raw)
            w_val = float(body.get("cc24_weight", 2.5)) if mode == "joint" else 1.0
            X_parts.append(X_cc)
            Y_parts.append(Y_cc)
            W_parts.append(np.full(X_cc.shape[0], w_val, dtype=np.float64))
            skin_parts.append((ids_clean == 0) | (ids_clean == 1))
            gx_clean, gy_clean, _, _ = filter_clipped_bracket_pairs(np.vstack(cc_gx), np.vstack(cc_gy))
            gray_X_parts.append(gx_clean)
            gray_Y_parts.append(gy_clean)
            patch_labels.extend([f"CC24-{i:03d}" for i in range(X_cc.shape[0])])

        X_raw = np.vstack(X_parts)
        Y_raw = np.vstack(Y_parts)
        W_raw = np.concatenate(W_parts)
        explicit_skin = np.concatenate(skin_parts)
        gray_X = np.vstack(gray_X_parts) if gray_X_parts else None
        gray_Y = np.vstack(gray_Y_parts) if gray_Y_parts else None

        if isinstance(mono_req, bool):
            mono_active = mono_req
        else:
            mono_active = is_monochrome_simulation(title, Y_raw, mono_mode=str(mono_req))

        X_aligned, Y_aligned, align_diag = align_exposure_and_whitepoint(X_raw, Y_raw, gray_X, gray_Y, mode=exposure_align)
        if gray_X is not None and gray_Y is not None and exposure_align != "none":
            gains = np.array([align_diag["applied_gain_r"], align_diag["applied_gain_g"], align_diag["applied_gain_b"]])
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
            grid_size=lut_size,
            projector=projector,
            monochrome=mono_active,
            mono_warm=mono_warm,
            mono_green=mono_green,
            pchip_pava=pchip_pava,
            gray_weight=gray_weight,
            skin_weight=skin_weight,
            color_chrome=color_chrome,
            color_chrome_blue=color_chrome_blue,
            adaptive_corner_shrink=corner_shrinkage,
            shrink_sigma=corner_damping,
        )

        lut_3d = fit_res["lut_3d"]

        # Write & strictly validate via 1:1 cube.c parser
        with tempfile.TemporaryDirectory() as td:
            cube_p = os.path.join(td, "out.cube")
            cube_rep = write_cube_file(
                cube_p,
                lut_3d,
                title=title,
                comments=[
                    f"Mode: {mode} | Solver: {solver_raw} ({lut_size}^3) | Mono: {mono_active}",
                    f"PCHIP+PAVA: {pchip_pava} | ColorChrome: {color_chrome} | FXBlue: {color_chrome_blue}",
                    f"Holdout dE00 med={fit_res['holdout_cv_stats']['median']:.3f} p95={fit_res['holdout_cv_stats']['p95']:.3f}",
                ],
            )
            with open(cube_p, "rb") as f:
                cube_bytes = f.read()

            np3_bytes = None
            np3_info = None
            np3_fn = None
            if export_np3:
                np3_prof_name = sanitize_np3_name(str(body.get("np3_name") or Path(_sanitize_filename(filename)).stem))
                np3_fn = re.sub(r"[^A-Za-z0-9_-]+", "_", np3_prof_name)[:19] + ".NP3"
                np3_p = os.path.join(td, np3_fn)
                _, np3_bytes, np3_info = fit_np3_from_lut(
                    lut_3d=lut_3d,
                    np3_path=np3_p,
                    name=np3_prof_name,
                    sharpening=float(body.get("np3_sharpening", 2.0)),
                    mid_range_sharpening=float(body.get("np3_mid_sharpening", 1.0)),
                    clarity=float(body.get("np3_clarity", 0.0)),
                    include_tone_curve=bool(body.get("np3_include_tone_curve", True)),
                    camera_baseline=str(body.get("np3_baseline", "zero_fc")),
                    description=str(body.get("np3_description", "")),
                )

        # Full sample evaluation for interactive Patch Matrix & Histogram
        Y_eval_target = Y_aligned
        if mono_active:
            from color_math import apply_monochrome_projection

            Y_eval_target = apply_monochrome_projection(Y_eval_target, warm=mono_warm, green=mono_green)
        if color_chrome not in ("off", 0, 0.0, "0") or color_chrome_blue not in ("off", 0, 0.0, "0"):
            Y_eval_target = apply_oklch_color_chrome(Y_eval_target, color_chrome=color_chrome, color_chrome_blue=color_chrome_blue)

        pred_all = tetrahedral_interpolate_lut(lut_3d, X_aligned)
        de_all = delta_e2000_srgb(pred_all, Y_eval_target)
        # Histogram over holdout validation ΔE00 (realistic out-of-sample error distribution!)
        de_hist_src = np.asarray(fit_res["holdout_de"], dtype=np.float64)
        hist_hi = max(float(np.percentile(de_hist_src, 99.5)) * 1.08, 0.25)
        hist_counts, hist_edges = np.histogram(np.clip(de_hist_src, 0.0, hist_hi), bins=20, range=(0.0, hist_hi))

        # Build Neutral Gray 21-step curve for canvas plotting
        gray_curve = []
        if gray_X_aligned is not None and gray_Y is not None and gray_X_aligned.shape[0] > 0:
            g_luma = 0.2126 * gray_X_aligned[:, 0] + 0.7152 * gray_X_aligned[:, 1] + 0.0722 * gray_X_aligned[:, 2]
            g_ord = np.argsort(g_luma)
            gx_s = gray_X_aligned[g_ord]
            gy_s = gray_Y[g_ord]
            if mono_active:
                from color_math import apply_monochrome_projection

                gy_s = apply_monochrome_projection(gy_s, warm=mono_warm, green=mono_green)
            gp_s = tetrahedral_interpolate_lut(lut_3d, gx_s)
            g_de = delta_e2000_srgb(gp_s, gy_s)
            for idx_g in range(gx_s.shape[0]):
                gray_curve.append(
                    {
                        "step": idx_g,
                        "input_luma": round(float(g_luma[g_ord[idx_g]]), 4),
                        "target_rgb": [round(float(v), 4) for v in gy_s[idx_g]],
                        "lut_rgb": [round(float(v), 4) for v in gp_s[idx_g]],
                        "de00": round(float(g_de[idx_g]), 4),
                    }
                )
        else:
            # Fallback to LUT neutral diagonal
            diag_t = np.linspace(0.0, 1.0, 21)
            diag_in = np.stack([diag_t, diag_t, diag_t], axis=-1)
            diag_out = tetrahedral_interpolate_lut(lut_3d, diag_in)
            for idx_g in range(21):
                gray_curve.append(
                    {
                        "step": idx_g,
                        "input_luma": round(float(diag_t[idx_g]), 4),
                        "target_rgb": [round(float(v), 4) for v in diag_out[idx_g]],
                        "lut_rgb": [round(float(v), 4) for v in diag_out[idx_g]],
                        "de00": 0.0,
                    }
                )

        # Interactive patch comparison table (up to 144 representative patches across the full set)
        n_tot = X_aligned.shape[0]
        if n_tot <= 144:
            pick_idx = np.arange(n_tot)
        else:
            # Include worst 24 + 120 evenly spaced patches across the cube
            worst = np.argsort(de_all)[-24:]
            even = np.linspace(0, n_tot - 1, 120, dtype=int)
            pick_idx = np.unique(np.concatenate([even, worst]))

        lab_ref = srgb_to_lab(X_aligned[pick_idx])
        chroma_ref = np.hypot(lab_ref[:, 1], lab_ref[:, 2])
        skin_pick = detect_skin_tone_mask(X_aligned[pick_idx]) | explicit_skin[pick_idx]
        patch_table = []
        for k_loc, orig_i in enumerate(pick_idx):
            dom = "skin" if skin_pick[k_loc] else ("gray" if chroma_ref[k_loc] < 8.0 else ("high_sat" if chroma_ref[k_loc] >= 45.0 else "mid"))
            patch_table.append(
                {
                    "id": int(orig_i),
                    "label": patch_labels[orig_i] if orig_i < len(patch_labels) else f"P{orig_i:03d}",
                    "domain": dom,
                    "z8_rgb": [round(float(v), 4) for v in X_aligned[orig_i]],
                    "target_rgb": [round(float(v), 4) for v in Y_eval_target[orig_i]],
                    "fitted_rgb": [round(float(v), 4) for v in pred_all[orig_i]],
                    "de00": round(float(de_all[orig_i]), 4),
                }
            )

        cv_stats = fit_res["holdout_cv_stats"]
        gray_max_de = float(max([g["de00"] for g in gray_curve], default=0.0))
        val_dict = asdict(cube_rep)

        diagnostics = {
            "title": title,
            "filename": filename,
            "mode": mode,
            "grid_size": lut_size,
            "solver": solver_raw,
            "projector": projector,
            "monochrome": mono_active,
            "pchip_pava": pchip_pava,
            "color_chrome": color_chrome,
            "color_chrome_blue": color_chrome_blue,
            "skin_weight": skin_weight,
            "corner_shrinkage": corner_shrinkage,
            "corner_damping": corner_damping,
            "best_smoothing": fit_res["best_smoothing"],
            "sample_count": fit_res["sample_count"],
            "mean_de00": round(cv_stats["mean"], 4),
            "median_de00": round(cv_stats["median"], 4),
            "p95_de00": round(cv_stats["p95"], 4),
            "max_de00": round(cv_stats["max"], 4),
            "gray_max_de00": round(gray_max_de, 4),
            "subdomains": fit_res["holdout_subdomains"],
            "alignment": align_diag,
            "cube_validation": val_dict,
            "np3_summary": {k: v for k, v in np3_info.items() if k != "np3_path"} if np3_info else None,
        }

        stored = self.store.add_lut(
            lut_3d=lut_3d,
            cube_bytes=cube_bytes,
            validation_dict=val_dict,
            title=title,
            filename=filename,
            diagnostics=diagnostics,
            np3_bytes=np3_bytes,
            np3_filename=np3_fn,
        )

        self._send_json(
            {
                **stored,
                **diagnostics,
                "neutral_gray_curve": gray_curve,
                "patch_comparison": patch_table,
                "de_histogram": {
                    "edges": [round(float(x), 4) for x in hist_edges],
                    "counts": [int(c) for c in hist_counts],
                },
            }
        )

    def _handle_apply_lut(self, body: Dict[str, Any]) -> None:
        lut_id = str(body.get("lut_id", ""))
        lut_rec = self.store.get_lut(lut_id)
        if not lut_rec:
            raise ValueError(f"Unknown lut_id '{lut_id}'")

        test_img_id = str(body.get("test_image_id") or self.store.default_test_scene_id or "")
        img_rec = self.store.get_image(test_img_id)
        if not img_rec:
            raise ValueError(f"Unknown test_image_id '{test_img_id}'")

        # Downscale huge camera test photos cleanly to max 1100px for crisp <120ms tetrahedral preview
        rgb = img_rec["rgb"]
        h, w, _ = rgb.shape
        if max(w, h) > 1100:
            scale = 1100.0 / float(max(w, h))
            nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
            u8 = np.round(rgb * 255.0).astype(np.uint8)
            rgb_work = np.asarray(Image.fromarray(u8).resize((nw, nh), Image.LANCZOS), dtype=np.float64) / 255.0
        else:
            rgb_work = rgb.astype(np.float64)

        graded = tetrahedral_interpolate_lut(lut_rec["lut_3d"], rgb_work)
        after_meta = self.store.add_image(
            graded.astype(np.float32),
            filename=f"preview_{lut_id}.png",
            bit_depth=8,
            is_synthetic=img_rec["is_synthetic"],
            max_preview_dim=1100,
        )

        self._send_json(
            {
                "lut_id": lut_id,
                "test_image_id": test_img_id,
                "is_synthetic_scene": img_rec["is_synthetic"],
                "width": rgb_work.shape[1],
                "height": rgb_work.shape[0],
                "before_url": f"/api/image/{test_img_id}/preview.png",
                "after_url": after_meta["preview_url"],
                "after_image_id": after_meta["image_id"],
            }
        )

    def _load_cube_from_text(self, cube_text: str) -> Tuple[np.ndarray, Dict[str, Any]]:
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "in.cube")
            with open(p, "w", encoding="ascii", errors="strict") as f:
                f.write(cube_text)
            lut, rep = validate_and_load_cube(p, strict_embedded=False)
            if not rep.valid or lut is None:
                raise ValueError(f"Invalid .cube input: {rep.errors}")
            return lut, asdict(rep)

    def _handle_blend(self, body: Dict[str, Any]) -> None:
        weight = float(np.clip(body.get("weight", 0.5), 0.0, 1.0))

        if body.get("lut_a_id"):
            rec_a = self.store.get_lut(str(body["lut_a_id"]))
            if not rec_a:
                raise ValueError(f"Unknown lut_a_id '{body['lut_a_id']}'")
            lut_a, name_a = rec_a["lut_3d"], rec_a["title"]
        elif body.get("cube_a_text"):
            lut_a, _ = self._load_cube_from_text(str(body["cube_a_text"]))
            name_a = str(body.get("name_a", "UploadA"))
        else:
            raise ValueError("Provide lut_a_id or cube_a_text")

        if body.get("lut_b_id"):
            rec_b = self.store.get_lut(str(body["lut_b_id"]))
            if not rec_b:
                raise ValueError(f"Unknown lut_b_id '{body['lut_b_id']}'")
            lut_b, name_b = rec_b["lut_3d"], rec_b["title"]
        elif body.get("cube_b_text"):
            lut_b, _ = self._load_cube_from_text(str(body["cube_b_text"]))
            name_b = str(body.get("name_b", "UploadB"))
        else:
            raise ValueError("Provide lut_b_id or cube_b_text")

        if lut_a.shape != lut_b.shape:
            raise ValueError(f"LUT grid sizes must match for blending: {lut_a.shape[0]}^3 vs {lut_b.shape[0]}^3")

        blended = blend_cube_luts(lut_a, lut_b, weight_b=weight)
        title = str(body.get("title", f"Blend_{int(round((1-weight)*100))}_{int(round(weight*100))}")).strip()
        filename = str(body.get("filename", f"{re.sub(r'[^A-Za-z0-9_-]+', '_', title)}_{blended.shape[0]}.cube")).strip()

        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "blend.cube")
            rep = write_cube_file(
                p,
                blended,
                title=title,
                comments=[f"Blended {1.0-weight:.2f}*{name_a} + {weight:.2f}*{name_b}"],
            )
            with open(p, "rb") as f:
                cube_bytes = f.read()

        val_dict = asdict(rep)
        stored = self.store.add_lut(
            lut_3d=blended,
            cube_bytes=cube_bytes,
            validation_dict=val_dict,
            title=title,
            filename=filename,
            diagnostics={"blended": True, "source_a": name_a, "source_b": name_b, "weight_b": weight, "cube_validation": val_dict},
        )
        self._send_json({**stored, "weight": weight, "source_a": name_a, "source_b": name_b})

    def _handle_np3_convert(self, body: Dict[str, Any]) -> None:
        """Convert any session LUT or uploaded .cube text into a universal Nikon .NP3 (0310) with fidelity report."""
        lut_3d: Optional[np.ndarray] = None
        source_label = "Uploaded_LUT"
        if body.get("lut_id"):
            rec = self.store.get_lut(str(body["lut_id"]))
            if not rec:
                raise ValueError(f"Unknown lut_id '{body['lut_id']}'")
            lut_3d = rec["lut_3d"]
            source_label = rec["title"]
        elif body.get("cube_text"):
            lut_3d, _ = self._load_cube_from_text(str(body["cube_text"]))
            source_label = str(body.get("source_name") or "Uploaded_LUT")
        else:
            raise ValueError("Provide lut_id or cube_text")

        prof_name = sanitize_np3_name(str(body.get("name") or source_label))
        sharpening = float(np.clip(body.get("sharpening", 2.0), -3.0, 9.0))
        mid_sharpening = float(np.clip(body.get("mid_range_sharpening", 1.0), -5.0, 5.0))
        clarity = float(np.clip(body.get("clarity", 0.0), -5.0, 5.0))
        include_tone_curve = bool(body.get("include_tone_curve", True))
        camera_baseline = str(body.get("camera_baseline", "zero_fc"))
        if camera_baseline not in ("zero_fc", "nikon_standard"):
            raise ValueError("camera_baseline must be 'zero_fc' or 'nikon_standard'")
        description = str(body.get("description", ""))

        profile, np3_bytes, report = fit_np3_from_lut(
            lut_3d=lut_3d,
            np3_path=None,
            name=prof_name,
            sharpening=sharpening,
            mid_range_sharpening=mid_sharpening,
            clarity=clarity,
            include_tone_curve=include_tone_curve,
            camera_baseline=camera_baseline,
            description=description,
        )

        np3_fn = (re.sub(r"[^A-Za-z0-9_-]+", "_", prof_name).strip("_") or "CustomLook")[:19] + ".NP3"
        np3_tok = self.store.add_download(np3_bytes, np3_fn, "application/octet-stream")

        # Also store in session LUT if lut_id was provided, or create a lightweight preview on default test scene
        preview_info = None
        test_img_id = str(body.get("test_image_id") or self.store.default_test_scene_id or "")
        img_rec = self.store.get_image(test_img_id) if test_img_id else None
        if img_rec:
            rgb = img_rec["rgb"]
            h, w, _ = rgb.shape
            if max(w, h) > 900:
                scale = 900.0 / float(max(w, h))
                nw, nh = max(1, int(round(w * scale))), max(1, int(round(h * scale)))
                u8 = np.round(rgb * 255.0).astype(np.uint8)
                rgb_work = np.asarray(Image.fromarray(u8).resize((nw, nh), Image.LANCZOS), dtype=np.float64) / 255.0
            else:
                rgb_work = rgb.astype(np.float64)
            graded = apply_np3_preview(rgb_work, profile)
            after_meta = self.store.add_image(
                graded.astype(np.float32),
                filename=f"np3_preview_{np3_fn}.png",
                bit_depth=8,
                is_synthetic=img_rec["is_synthetic"],
                max_preview_dim=900,
            )
            preview_info = {
                "before_url": f"/api/image/{test_img_id}/preview.png",
                "after_url": after_meta["preview_url"],
                "width": rgb_work.shape[1],
                "height": rgb_work.shape[0],
            }

        self._send_json(
            {
                "np3_filename": np3_fn,
                "np3_download_url": f"/api/download/{np3_tok}",
                "np3_token": np3_tok,
                "source_label": source_label,
                "profile": asdict(profile),
                "report": report,
                "preview": preview_info,
            }
        )

    def _handle_np3_inspect(self, body: Dict[str, Any]) -> None:
        """Parse and strictly validate any uploaded .NP3 binary (0310, 0300, 0210, 0100)."""
        raw_bytes: Optional[bytes] = None
        filename = str(body.get("filename", "profile.NP3"))

        if body.get("data_base64"):
            b64 = str(body["data_base64"])
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            raw_bytes = base64.b64decode(b64)
        elif body.get("np3_token"):
            dl = self.store.get_download(str(body["np3_token"]))
            if not dl:
                raise ValueError("Invalid np3_token")
            raw_bytes, filename, _ = dl
        elif body.get("lut_id"):
            rec = self.store.get_lut(str(body["lut_id"]))
            if not rec or not rec.get("np3_bytes"):
                raise ValueError("Selected LUT does not have an exported .NP3")
            raw_bytes = rec["np3_bytes"]
            filename = rec.get("np3_filename") or "profile.NP3"
        else:
            raise ValueError("Provide data_base64, np3_token, or lut_id")

        profile, vrep = validate_np3(raw_bytes)
        self._send_json(
            {
                "filename": filename,
                "validation": asdict(vrep),
                "profile": asdict(profile) if profile is not None else None,
            }
        )

    def _handle_save_local(self, body: Dict[str, Any]) -> None:
        """Safely write an exported .cube or .NP3 to a local folder (strictly blocks .bin/.DAT/.main/traversal)."""
        directory = str(body.get("directory", "")).strip().strip('"').strip("'")
        raw_filename = str(body.get("filename", "")).strip()
        asset_type = str(body.get("asset_type", "cube")).lower()

        if not directory:
            raise ValueError("Destination directory is required")
        dest_dir = os.path.abspath(os.path.expanduser(directory))
        if not os.path.isdir(dest_dir):
            raise FileNotFoundError(f"Destination directory does not exist: {dest_dir}")

        payload_bytes: Optional[bytes] = None
        default_name = "output.cube"

        if body.get("np3_token"):
            dl = self.store.get_download(str(body["np3_token"]))
            if not dl:
                raise ValueError("Unknown np3_token")
            payload_bytes, default_name, _ = dl
            asset_type = "np3"
        else:
            lut_id = str(body.get("lut_id", ""))
            lut_rec = self.store.get_lut(lut_id)
            if not lut_rec:
                raise ValueError(f"Unknown lut_id '{lut_id}'")
            if asset_type == "np3":
                if not lut_rec.get("np3_bytes"):
                    raise ValueError("Selected LUT has no generated .NP3 payload")
                payload_bytes = lut_rec["np3_bytes"]
                default_name = lut_rec.get("np3_filename") or (Path(lut_rec["filename"]).stem[:19] + ".NP3")
            else:
                payload_bytes = lut_rec["cube_bytes"]
                default_name = lut_rec["filename"]

        fname = os.path.basename(raw_filename or default_name).strip()
        ext = Path(fname).suffix.lower()
        allowed = ALLOWED_NP3_EXTS if asset_type == "np3" else ALLOWED_CUBE_EXTS
        if ext in FORBIDDEN_SAVE_EXTS or ext not in allowed:
            allowed_str = "/".join(sorted(allowed))
            raise ValueError(f"Refusing to write disallowed file '{fname}' (only {allowed_str} allowed for {asset_type})")
        safe_fname = re.sub(r"[^A-Za-z0-9._-]", "_", fname)
        if Path(safe_fname).suffix.lower() not in allowed:
            raise ValueError(f"Sanitized filename must have allowed extension: {sorted(allowed)}")

        dest_path = os.path.join(dest_dir, safe_fname)
        if os.path.realpath(os.path.dirname(dest_path)) != os.path.realpath(dest_dir):
            raise ValueError("Path traversal blocked")
        if os.path.exists(dest_path) and os.path.isdir(dest_path):
            raise ValueError("Target path is a directory")

        assert payload_bytes is not None
        with open(dest_path, "wb") as f:
            f.write(payload_bytes)

        self._send_json(
            {
                "saved_path": dest_path,
                "byte_size": len(payload_bytes),
                "filename": safe_fname,
                "asset_type": asset_type,
            }
        )


def create_server(host: str = "127.0.0.1", port: int = 8765) -> Tuple[ThreadingHTTPServer, SessionStore]:
    """Instantiate a ThreadingHTTPServer bound cleanly to host:port with isolated SessionStore."""
    store = SessionStore()

    class _BoundHandler(CalibratorGUIHandler):
        pass

    _BoundHandler.store = store
    _BoundHandler.server_host = host
    _BoundHandler.server_port = port

    class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
        allow_reuse_address = True
        daemon_threads = True

    httpd = _ReusableThreadingHTTPServer((host, port), _BoundHandler)
    actual_port = httpd.server_address[1]
    _BoundHandler.server_port = actual_port
    return httpd, store


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Web GUI server for Open Camera Color Studio (3D LUT + Universal Nikon .NP3).")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8765, help="TCP port (default: 8765; 0 = ephemeral)")
    parser.add_argument("--open", action="store_true", help="Automatically open the GUI in the default browser")
    args = parser.parse_args()

    httpd, _ = create_server(host=args.host, port=args.port)
    actual_port = httpd.server_address[1]
    url = f"http://{args.host}:{actual_port}/"
    print(f"==================================================================")
    print(f"  Open Camera Color Studio — 通用色彩标定与 Nikon .NP3 工作台")
    print(f"  URL : {url}")
    print(f"  按 Ctrl+C 停止服务")
    print(f"==================================================================")
    sys.stdout.flush()

    if args.open:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[GUI] Server stopped.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
