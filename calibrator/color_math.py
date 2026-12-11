#!/usr/bin/env python3
"""
Core open-source colorimetry, OKLCh Color Chrome filter, monochrome projection,
tetrahedral Gauss-quadrature least-squares 3D LUT projector, Adobe .cube
validation/interpolation/blending (YCX81/fenestra-z8 cube.c parity),
and camera-agnostic 17^3 / 33^3 / 65^3 3D LUT tooling.
(Nikon Flexible Color .NP3 0310 engine lives in dedicated np3_format.py.)

Strictly clean-room open-source mathematics:
  - IEC 61966-2-1 sRGB, CIE 1976 L*a*b*, Sharma/Wu/Dalal (2005) CIEDE2000
  - Bjorn Ottosson (2020) OKLab / OKLCh perceptual color space
  - Symmetric 4-point degree-2 tetrahedral Gauss quadrature + Dirichlet FEM projection
  - Adobe .cube 3D LUT format verified against YCX81/fenestra-z8 work/lut_core/cube.c
  - MIT nikon-flexible-color-picture-control (0310) binary template
Contains zero proprietary vendor tables, firmware bytes, or keys.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import LinearOperator, cg


# ---------------------------------------------------------------------------
# 1. Colorimetry: sRGB <-> Linear <-> XYZ (D65) <-> CIE Lab & CIEDE2000
# ---------------------------------------------------------------------------

SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float64,
)

D65_WHITE = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)


def srgb_to_linear(rgb: np.ndarray) -> np.ndarray:
    """Convert gamma-encoded sRGB in [0, 1] to linear-light RGB."""
    arr = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    return np.where(arr <= 0.04045, arr / 12.92, ((arr + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(lin: np.ndarray) -> np.ndarray:
    """Convert linear-light RGB in [0, 1] to gamma-encoded sRGB."""
    arr = np.clip(np.asarray(lin, dtype=np.float64), 0.0, 1.0)
    return np.where(
        arr <= 0.0031308,
        arr * 12.92,
        1.055 * (np.maximum(arr, 1e-12) ** (1.0 / 2.4)) - 0.055,
    )


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB in [0, 1] (shape (..., 3)) to CIE 1976 L*a*b* (D65)."""
    lin = srgb_to_linear(rgb)
    xyz = lin @ SRGB_TO_XYZ.T
    scaled = xyz / D65_WHITE
    eps = 216.0 / 24389.0
    kappa = 24389.0 / 27.0
    f = np.where(scaled > eps, np.cbrt(np.maximum(scaled, 0.0)), (kappa * scaled + 16.0) / 116.0)
    L = 116.0 * f[..., 1] - 16.0
    a = 500.0 * (f[..., 0] - f[..., 1])
    b = 200.0 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def ciede2000(
    lab1: np.ndarray,
    lab2: np.ndarray,
    kL: float = 1.0,
    kC: float = 1.0,
    kH: float = 1.0,
) -> np.ndarray:
    """Exact vectorized CIEDE2000 color difference (Sharma, Wu & Dalal 2005)."""
    lab1 = np.asarray(lab1, dtype=np.float64)
    lab2 = np.asarray(lab2, dtype=np.float64)

    L1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    L2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]

    C1 = np.hypot(a1, b1)
    C2 = np.hypot(a2, b2)
    C_bar = 0.5 * (C1 + C2)
    C_bar7 = C_bar ** 7
    G = 0.5 * (1.0 - np.sqrt(C_bar7 / (C_bar7 + 25.0 ** 7)))

    a1_p = (1.0 + G) * a1
    a2_p = (1.0 + G) * a2
    C1_p = np.hypot(a1_p, b1)
    C2_p = np.hypot(a2_p, b2)

    h1_p = np.degrees(np.arctan2(b1, a1_p)) % 360.0
    h2_p = np.degrees(np.arctan2(b2, a2_p)) % 360.0
    h1_p = np.where((C1_p == 0.0), 0.0, h1_p)
    h2_p = np.where((C2_p == 0.0), 0.0, h2_p)

    dL_p = L2 - L1
    dC_p = C2_p - C1_p

    C_prod = C1_p * C2_p
    dh_raw = h2_p - h1_p
    dh_p = np.where(
        C_prod == 0.0,
        0.0,
        np.where(
            np.abs(dh_raw) <= 180.0,
            dh_raw,
            np.where(dh_raw > 180.0, dh_raw - 360.0, dh_raw + 360.0),
        ),
    )
    dH_p = 2.0 * np.sqrt(C_prod) * np.sin(np.radians(0.5 * dh_p))

    L_bar_p = 0.5 * (L1 + L2)
    C_bar_p = 0.5 * (C1_p + C2_p)

    h_sum = h1_p + h2_p
    h_diff = np.abs(h1_p - h2_p)
    h_bar_p = np.where(
        C_prod == 0.0,
        h_sum,
        np.where(
            h_diff <= 180.0,
            0.5 * h_sum,
            np.where(h_sum < 360.0, 0.5 * (h_sum + 360.0), 0.5 * (h_sum - 360.0)),
        ),
    )

    T = (
        1.0
        - 0.17 * np.cos(np.radians(h_bar_p - 30.0))
        + 0.24 * np.cos(np.radians(2.0 * h_bar_p))
        + 0.32 * np.cos(np.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * np.cos(np.radians(4.0 * h_bar_p - 63.0))
    )

    d_theta = 30.0 * np.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    C_bar_p7 = C_bar_p ** 7
    R_C = 2.0 * np.sqrt(C_bar_p7 / (C_bar_p7 + 25.0 ** 7))

    L_term = (L_bar_p - 50.0) ** 2
    S_L = 1.0 + (0.015 * L_term) / np.sqrt(20.0 + L_term)
    S_C = 1.0 + 0.045 * C_bar_p
    S_H = 1.0 + 0.015 * C_bar_p * T
    R_T = -np.sin(np.radians(2.0 * d_theta)) * R_C

    tL = dL_p / (kL * S_L)
    tC = dC_p / (kC * S_C)
    tH = dH_p / (kH * S_H)
    return np.sqrt(np.maximum(0.0, tL * tL + tC * tC + tH * tH + R_T * tC * tH))


def delta_e2000_srgb(rgb1: np.ndarray, rgb2: np.ndarray) -> np.ndarray:
    """Compute CIEDE2000 between two sRGB arrays in [0, 1]."""
    return ciede2000(srgb_to_lab(rgb1), srgb_to_lab(rgb2))


def summarize_delta_e(de: np.ndarray) -> Dict[str, float]:
    """Return standard summary statistics for a ΔE00 vector."""
    arr = np.asarray(de, dtype=np.float64).ravel()
    if arr.size == 0:
        return {"count": 0, "mean": 0.0, "median": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0}
    return {
        "count": int(arr.size),
        "mean": float(np.mean(arr)),
        "median": float(np.median(arr)),
        "p95": float(np.percentile(arr, 95)),
        "p99": float(np.percentile(arr, 99)),
        "max": float(np.max(arr)),
    }


def detect_skin_tone_mask(rgb: np.ndarray) -> np.ndarray:
    """Identify samples inside the CIE L*a*b* human skin-tone perceptual sector."""
    lab = srgb_to_lab(rgb)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    h = np.degrees(np.arctan2(b, a)) % 360.0
    return (L >= 25.0) & (L <= 85.0) & (a >= 4.0) & (a <= 28.0) & (b >= 6.0) & (b <= 36.0) & (h >= 15.0) & (h <= 68.0)


def evaluate_subdomain_delta_e(
    ref_rgb: np.ndarray,
    pred_rgb: np.ndarray,
    target_rgb: np.ndarray,
    explicit_skin_mask: Optional[np.ndarray] = None,
    explicit_gray_mask: Optional[np.ndarray] = None,
) -> Dict[str, Dict[str, float]]:
    """
    Decompose ΔE00 accuracy into 4 perceptual sub-domains:
      - all      : full color set
      - skin     : human skin-tone sector (CIE Lab + explicit CC24 #1/#2)
      - gray     : near-neutral grays (C*ab < 8.0 or explicit gray patches)
      - high_sat : high-chroma gamut colors (C*ab >= 45.0)
    """
    de = delta_e2000_srgb(pred_rgb, target_rgb)
    lab_ref = srgb_to_lab(ref_rgb)
    chroma_ref = np.hypot(lab_ref[..., 1], lab_ref[..., 2])

    skin_mask = detect_skin_tone_mask(ref_rgb)
    if explicit_skin_mask is not None:
        skin_mask = skin_mask | np.asarray(explicit_skin_mask, dtype=bool)

    gray_mask = chroma_ref < 8.0
    if explicit_gray_mask is not None:
        gray_mask = gray_mask | np.asarray(explicit_gray_mask, dtype=bool)

    high_sat_mask = chroma_ref >= 45.0

    return {
        "all": summarize_delta_e(de),
        "skin": summarize_delta_e(de[skin_mask]),
        "gray": summarize_delta_e(de[gray_mask]),
        "high_sat": summarize_delta_e(de[high_sat_mask]),
    }


def isotonic_non_decreasing(y: np.ndarray, weights: Optional[np.ndarray] = None) -> np.ndarray:
    """
    Exact Pool Adjacent Violators Algorithm (PAVA) for 1D non-decreasing isotonic regression.
    Guarantees monotonic luminance without introducing discontinuities.
    """
    vals = np.asarray(y, dtype=np.float64).ravel()
    n = vals.size
    if n <= 1:
        return vals.copy()
    w = np.ones(n, dtype=np.float64) if weights is None else np.asarray(weights, dtype=np.float64).ravel()

    # Blocks represented as lists of (weighted_sum, total_weight, start_idx, end_idx)
    blocks: List[List[float]] = []
    for i in range(n):
        blocks.append([float(vals[i] * w[i]), float(w[i]), float(i), float(i)])
        while len(blocks) >= 2 and (blocks[-2][0] / blocks[-2][1]) > (blocks[-1][0] / blocks[-1][1]):
            b2 = blocks.pop()
            b1 = blocks[-1]
            b1[0] += b2[0]
            b1[1] += b2[1]
            b1[3] = b2[3]

    out = np.empty(n, dtype=np.float64)
    for wsum, wt, s, e in blocks:
        out[int(s) : int(e) + 1] = wsum / wt
    return out


# ---------------------------------------------------------------------------
# 2. OKLab / OKLCh Color Space, Clean-Room Color Chrome & Monochrome Projection
# ---------------------------------------------------------------------------

_SRGB_LIN_TO_LMS = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ],
    dtype=np.float64,
)

_LMS_TO_OKLAB = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ],
    dtype=np.float64,
)

_OKLAB_TO_LMS = np.linalg.inv(_LMS_TO_OKLAB)
_LMS_TO_SRGB_LIN = np.linalg.inv(_SRGB_LIN_TO_LMS)


def srgb_to_oklab(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB in [0, 1] to OKLab (L in [0, 1], a, b)."""
    lin = srgb_to_linear(rgb)
    lms = np.maximum(lin @ _SRGB_LIN_TO_LMS.T, 0.0)
    lms_c = np.cbrt(lms)
    return lms_c @ _LMS_TO_OKLAB.T


def oklab_to_linear_srgb(lab: np.ndarray) -> np.ndarray:
    """Convert OKLab to unclamped linear sRGB."""
    lms_c = np.asarray(lab, dtype=np.float64) @ _OKLAB_TO_LMS.T
    lms = lms_c ** 3
    return lms @ _LMS_TO_SRGB_LIN.T


def oklab_to_srgb(lab: np.ndarray) -> np.ndarray:
    """Convert OKLab to clamped sRGB in [0, 1]."""
    return linear_to_srgb(np.clip(oklab_to_linear_srgb(lab), 0.0, 1.0))


def srgb_to_oklch(rgb: np.ndarray) -> np.ndarray:
    """Convert sRGB in [0, 1] to OKLCh (L in [0,1], C >= 0, h_deg in [0, 360))."""
    lab = srgb_to_oklab(rgb)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    C = np.hypot(a, b)
    h = np.degrees(np.arctan2(b, a)) % 360.0
    return np.stack([L, C, h], axis=-1)


def _oklch_gamut_map_srgb(L: np.ndarray, C: np.ndarray, h_deg: np.ndarray) -> np.ndarray:
    """
    Convert (L, C, h_deg) back to in-gamut sRGB [0, 1] while strictly preserving
    OKLCh lightness L and hue h_deg via vectorized binary-search chroma reduction
    only for points that slightly exit the linear sRGB cube.
    """
    h_rad = np.radians(h_deg)
    cos_h = np.cos(h_rad)
    sin_h = np.sin(h_rad)

    def _to_lin(c_val: np.ndarray) -> np.ndarray:
        lab = np.stack([L, c_val * cos_h, c_val * sin_h], axis=-1)
        return oklab_to_linear_srgb(lab)

    lin = _to_lin(C)
    oob = np.any((lin < -1e-6) | (lin > 1.0 + 1e-6), axis=-1)
    if np.any(oob):
        lo = np.zeros_like(C[oob])
        hi = C[oob].copy()
        L_sub = L[oob]
        ch_sub = cos_h[oob]
        sh_sub = sin_h[oob]
        for _ in range(14):
            mid = 0.5 * (lo + hi)
            lab_m = np.stack([L_sub, mid * ch_sub, mid * sh_sub], axis=-1)
            lin_m = oklab_to_linear_srgb(lab_m)
            in_gamut = np.all((lin_m >= 0.0) & (lin_m <= 1.0), axis=-1)
            lo = np.where(in_gamut, mid, lo)
            hi = np.where(in_gamut, hi, mid)
        C_fixed = C.copy()
        C_fixed[oob] = lo
        lin = _to_lin(C_fixed)

    return linear_to_srgb(np.clip(lin, 0.0, 1.0))


def _angular_sector_weight(h_deg: np.ndarray, center_deg: float, half_width_deg: float, softness_deg: float) -> np.ndarray:
    """Smooth C^1 flat-top angular window centered at center_deg with smooth cosine taper."""
    d = np.abs(((h_deg - center_deg + 180.0) % 360.0) - 180.0)
    t = np.clip((d - half_width_deg) / max(softness_deg, 1e-6), 0.0, 1.0)
    return 0.5 * (1.0 + np.cos(math.pi * t))


def apply_oklch_color_chrome(
    rgb: np.ndarray,
    color_chrome: object = "off",
    color_chrome_blue: object = "off",
) -> np.ndarray:
    """
    Pure open-source clean-room OKLCh high-chroma lightness deepening filter:
      - color_chrome      : 'off'|'weak'|'strong' OR continuous float in [0.0, 1.0] —
                            deepens vivid reds, oranges, yellows & greens while preserving
                            exact OKLCh hue h and leaving neutral grays/pastels untouched.
      - color_chrome_blue : 'off'|'weak'|'strong' OR continuous float in [0.0, 1.0] —
                            deepens vivid blue/indigo regions with zero hue drift.
    Works on any (..., 3) sRGB array or (N, N, N, 3) 3D LUT.
    """
    def _parse_strength(val: object, name: str, weak_alpha: float, weak_c0: float, strong_alpha: float, strong_c0: float) -> Tuple[float, float]:
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            s = float(np.clip(val, 0.0, 1.0))
            if s <= 1e-6:
                return 0.0, 0.14
            if s <= 0.5:
                t = s / 0.5
                return weak_alpha * t, 0.135 + (weak_c0 - 0.135) * t
            t = (s - 0.5) / 0.5
            return weak_alpha + (strong_alpha - weak_alpha) * t, weak_c0 + (strong_c0 - weak_c0) * t
        s_str = str(val).lower().strip()
        if s_str == "off":
            return 0.0, 0.14
        if s_str == "weak":
            return weak_alpha, weak_c0
        if s_str == "strong":
            return strong_alpha, strong_c0
        try:
            return _parse_strength(float(s_str), name, weak_alpha, weak_c0, strong_alpha, strong_c0)
        except ValueError as exc:
            raise ValueError(f"Invalid {name} '{val}'; choose off|weak|strong or float 0.0..1.0") from exc

    alpha_cc, c0_cc = _parse_strength(color_chrome, "color_chrome", 0.13, 0.115, 0.25, 0.095)
    alpha_b, c0_b = _parse_strength(color_chrome_blue, "color_chrome_blue", 0.17, 0.105, 0.31, 0.085)
    if alpha_cc <= 0.0 and alpha_b <= 0.0:
        return np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)

    arr = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    orig_shape = arr.shape
    pts = arr.reshape(-1, 3)

    lch = srgb_to_oklch(pts)
    L, C, h = lch[:, 0], lch[:, 1], lch[:, 2]

    darken = np.zeros_like(L)

    if alpha_cc > 0.0:
        w_h_cc = _angular_sector_weight(h, center_deg=68.0, half_width_deg=62.0, softness_deg=32.0)
        c_norm = np.clip((C - c0_cc) / (0.26 - c0_cc), 0.0, 1.0)
        s_cc = (c_norm * c_norm * (3.0 - 2.0 * c_norm)) ** 1.15
        l_gate = np.clip((L - 0.18) / 0.30, 0.0, 1.0)
        darken += alpha_cc * s_cc * w_h_cc * l_gate

    if alpha_b > 0.0:
        w_h_b = _angular_sector_weight(h, center_deg=255.0, half_width_deg=32.0, softness_deg=26.0)
        c_norm_b = np.clip((C - c0_b) / (0.26 - c0_b), 0.0, 1.0)
        s_b = (c_norm_b * c_norm_b * (3.0 - 2.0 * c_norm_b)) ** 1.10
        l_gate_b = np.clip((L - 0.16) / 0.28, 0.0, 1.0)
        darken += alpha_b * s_b * w_h_b * l_gate_b

    L_new = np.clip(L * (1.0 - np.clip(darken, 0.0, 0.45)), 0.0, 1.0)
    out = _oklch_gamut_map_srgb(L_new, C, h)
    return out.reshape(orig_shape)


def apply_monochrome_projection(
    rgb: np.ndarray,
    warm: float = 0.0,
    green: float = 0.0,
) -> np.ndarray:
    """
    Enforce exact R = G = B monochrome luminance projection (0.0000 chromaticity drift),
    with optional clean-room midtone-peaked warm/cool & green/magenta toning:
      - warm  in [-1.0, +1.0]: positive = warm sepia/amber, negative = cool selenium/cyan-blue
      - green in [-1.0, +1.0]: positive = subtle green tint, negative = subtle magenta tint
    """
    arr = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    # Linear-light Rec.709 luminance mapped back to sRGB ensures perceptual accuracy & exact R=G=B
    lin = srgb_to_linear(arr)
    y_lin = 0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2]
    y_srgb = linear_to_srgb(np.clip(y_lin, 0.0, 1.0))

    if abs(warm) < 1e-9 and abs(green) < 1e-9:
        return np.stack([y_srgb, y_srgb, y_srgb], axis=-1)

    w_clamped = float(np.clip(warm, -1.0, 1.0))
    g_clamped = float(np.clip(green, -1.0, 1.0))
    # Midtone bell envelope vanishes at exact 0 (black) and 1 (white)
    env = 4.0 * y_srgb * (1.0 - y_srgb)
    r = np.clip(y_srgb + env * (0.090 * w_clamped - 0.035 * g_clamped), 0.0, 1.0)
    g = np.clip(y_srgb + env * (0.015 * w_clamped + 0.055 * g_clamped), 0.0, 1.0)
    b = np.clip(y_srgb + env * (-0.095 * w_clamped - 0.020 * g_clamped), 0.0, 1.0)
    return np.stack([r, g, b], axis=-1)


# ---------------------------------------------------------------------------
# 3. 3D LUT Tetrahedral Interpolation, Quadrature Projection & cube.c Parity
# ---------------------------------------------------------------------------

CUBE_MAX_GRID = 33
CUBE_MAX_GRID_POST = 65
CUBE_MAX_BYTES_POST = 16 * 1024 * 1024
CUBE_LINE_MAX = 384
CUBE_MAX_BYTES = 2 * 1024 * 1024  # 2 MiB hard limit in cube.h
CUBE_UNIT = 1_000_000


def tetrahedral_interpolate_lut(
    lut_3d: np.ndarray,
    rgb: np.ndarray,
    domain_min: Sequence[float] = (0.0, 0.0, 0.0),
    domain_max: Sequence[float] = (1.0, 1.0, 1.0),
) -> np.ndarray:
    """
    Vectorized tetrahedral interpolation on a 3D LUT stored with shape (N, N, N, 3)
    indexed as lut_3d[b, g, r, c] (matching .cube file order: R fastest, G middle, B slowest).
    """
    lut = np.asarray(lut_3d, dtype=np.float64)
    n = lut.shape[0]
    assert lut.shape == (n, n, n, 3), f"Expected (N,N,N,3), got {lut.shape}"

    pts = np.asarray(rgb, dtype=np.float64)
    orig_shape = pts.shape
    pts2 = pts.reshape(-1, 3)

    dmin = np.asarray(domain_min, dtype=np.float64)
    dmax = np.asarray(domain_max, dtype=np.float64)
    norm = np.clip((pts2 - dmin) / np.maximum(dmax - dmin, 1e-12), 0.0, 1.0)
    scaled = norm * (n - 1)

    idx0 = np.floor(scaled).astype(np.int64)
    idx0 = np.minimum(idx0, n - 2)
    f = scaled - idx0

    r0, g0, b0 = idx0[:, 0], idx0[:, 1], idx0[:, 2]
    fr, fg, fb = f[:, 0], f[:, 1], f[:, 2]

    c000 = lut[b0, g0, r0]
    c100 = lut[b0, g0, r0 + 1]
    c010 = lut[b0, g0 + 1, r0]
    c001 = lut[b0 + 1, g0, r0]
    c110 = lut[b0, g0 + 1, r0 + 1]
    c101 = lut[b0 + 1, g0, r0 + 1]
    c011 = lut[b0 + 1, g0 + 1, r0]
    c111 = lut[b0 + 1, g0 + 1, r0 + 1]

    out = np.empty((pts2.shape[0], 3), dtype=np.float64)

    m1 = (fr >= fg) & (fg >= fb)
    m2 = (~m1) & (fr >= fb) & (fb >= fg)
    m3 = (~m1) & (~m2) & (fb >= fr) & (fr >= fg)
    m4 = (~m1) & (~m2) & (~m3) & (fg >= fr) & (fr >= fb)
    m5 = (~m1) & (~m2) & (~m3) & (~m4) & (fg >= fb) & (fb >= fr)
    m6 = ~(m1 | m2 | m3 | m4 | m5)

    for mask, p1, p2, a, d, e in [
        (m1, c100, c110, fr, fg, fb),
        (m2, c100, c101, fr, fb, fg),
        (m3, c001, c101, fb, fr, fg),
        (m4, c010, c110, fg, fr, fb),
        (m5, c010, c011, fg, fb, fr),
        (m6, c001, c011, fb, fg, fr),
    ]:
        if np.any(mask):
            w0 = (1.0 - a[mask])[:, None]
            w1 = (a[mask] - d[mask])[:, None]
            w2 = (d[mask] - e[mask])[:, None]
            w3 = e[mask][:, None]
            out[mask] = w0 * c000[mask] + w1 * p1[mask] + w2 * p2[mask] + w3 * c111[mask]

    return np.clip(out, 0.0, 1.0).reshape(orig_shape)


def _build_3d_graph_laplacian(n: int) -> sparse.csr_matrix:
    """Build standard 6-neighbor 3D grid graph Laplacian L (shape N^3 x N^3, SPD semi-definite)."""
    m = n ** 3
    idx = np.arange(m, dtype=np.int64).reshape(n, n, n)
    rows: List[np.ndarray] = []
    cols: List[np.ndarray] = []
    vals: List[np.ndarray] = []

    for axis in range(3):
        sl_a = [slice(None)] * 3
        sl_b = [slice(None)] * 3
        sl_a[axis] = slice(0, n - 1)
        sl_b[axis] = slice(1, n)
        u = idx[tuple(sl_a)].ravel()
        v = idx[tuple(sl_b)].ravel()
        ones = np.ones(u.size, dtype=np.float64)
        rows.extend([u, v, u, v])
        cols.extend([u, v, v, u])
        vals.extend([ones, ones, -ones, -ones])

    return sparse.coo_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
        shape=(m, m),
        dtype=np.float64,
    ).tocsr()


def project_function_to_lut_quadrature(
    eval_fn: Callable[[np.ndarray], np.ndarray],
    grid_size: int = 33,
    fixed_gray_diag: Optional[np.ndarray] = None,
    fixed_corners: Optional[Dict[Tuple[int, int, int], np.ndarray]] = None,
    laplacian_reg: float = 1e-5,
    chunk_size: int = 32768,
) -> np.ndarray:
    """
    A3 Tetrahedral Gauss-Quadrature Sparse Regularized Least-Squares LUT Projector:
      Minimizes the continuous L^2 error over [0, 1]^3 under exact tetrahedral interpolation:
          min_C  integral_{[0,1]^3} || I_N(C)(x) - eval_fn(x) ||_2^2 dx + lambda * || grad C ||^2
      subject to hard Dirichlet boundary constraints pinning:
        1. All 8 cube vertices {0, N-1}^3
        2. The entire neutral gray diagonal {(i, i, i) | i = 0..N-1}

    Uses the exact degree-2 symmetric 4-point Keast/Hammer-Stroud tetrahedral quadrature rule
    inside every one of the 6*(N-1)^3 Kuhn tetrahedra matching cube.c's exact subdivision,
    and solves the resulting sparse SPD system via Jacobi-preconditioned Conjugate Gradient.
    Works for any 2 <= N <= 33 (notably N=33 for cube.c and compact N=17 for XM6 IDM).
    """
    n = int(grid_size)
    if n < 2 or n > CUBE_MAX_GRID:
        raise ValueError(f"grid_size must be in [2, {CUBE_MAX_GRID}], got {n}")

    m = n ** 3
    h = 1.0 / (n - 1)

    # Exact degree-2 symmetric 4-point tetrahedral quadrature barycentric weights
    alpha = (5.0 + 3.0 * math.sqrt(5.0)) / 20.0
    beta = (5.0 - math.sqrt(5.0)) / 20.0
    bary = np.array(
        [
            [alpha, beta, beta, beta],
            [beta, alpha, beta, beta],
            [beta, beta, alpha, beta],
            [beta, beta, beta, alpha],
        ],
        dtype=np.float64,
    )  # (4, 4)

    # 6 Kuhn tetrahedra per unit cell matching cube.c tetrahedral subdivision:
    # Local vertex offsets (dr, dg, db) in {0, 1}^3
    tet_local_offsets = [
        ((0, 0, 0), (1, 0, 0), (1, 1, 0), (1, 1, 1)),  # fr >= fg >= fb
        ((0, 0, 0), (1, 0, 0), (1, 0, 1), (1, 1, 1)),  # fr >= fb >= fg
        ((0, 0, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1)),  # fb >= fr >= fg
        ((0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 1, 1)),  # fg >= fr >= fb
        ((0, 0, 0), (0, 1, 0), (0, 1, 1), (1, 1, 1)),  # fg >= fb >= fr
        ((0, 0, 0), (0, 0, 1), (0, 1, 1), (1, 1, 1)),  # fb >= fg >= fr
    ]

    # Cell origins (b0, g0, r0) in {0..n-2}^3
    c_rng = np.arange(n - 1, dtype=np.int64)
    bb0, gg0, rr0 = np.meshgrid(c_rng, c_rng, c_rng, indexing="ij")
    b0 = bb0.ravel()
    g0 = gg0.ravel()
    r0 = rr0.ravel()
    n_cells = b0.size

    # Linear node index for (b, g, r) matching lut[b, g, r] -> b*n^2 + g*n + r
    def _node_idx(b_i: np.ndarray, g_i: np.ndarray, r_i: np.ndarray) -> np.ndarray:
        return b_i * (n * n) + g_i * n + r_i

    # Assemble exact sparse mass matrix G (scaled by 20 per tetrahedron so entries are O(1))
    # and right-hand side B (shape m x 3)
    # On each tetrahedron, integral(lam_i * lam_j) = (1 + delta_ij)/20 * Vol(T).
    # Multiplying both sides by 20 / Vol(T) gives exact local mass matrix M_loc = I_4 + 1*1^T,
    # and RHS contribution sum_{q=0..3} (20/4) * bary[q, k] * f(x_q) = 5 * sum_q bary[q, k] * f(x_q).
    g_rows: List[np.ndarray] = []
    g_cols: List[np.ndarray] = []
    g_vals: List[np.ndarray] = []
    B = np.zeros((m, 3), dtype=np.float64)

    for v_offs in tet_local_offsets:
        v_ids = [
            _node_idx(b0 + db, g0 + dg, r0 + dr)
            for (dr, dg, db) in v_offs
        ]
        # Exact mass matrix accumulation for this tetrahedron orientation
        for i_loc in range(4):
            ui = v_ids[i_loc]
            for j_loc in range(4):
                vj = v_ids[j_loc]
                val = 2.0 if i_loc == j_loc else 1.0
                g_rows.append(ui)
                g_cols.append(vj)
                g_vals.append(np.full(n_cells, val, dtype=np.float64))

        # Accumulate RHS over the 4 symmetric quadrature points (chunked for low peak RAM)
        v_coords = [
            np.stack([(r0 + dr) * h, (g0 + dg) * h, (b0 + db) * h], axis=-1)
            for (dr, dg, db) in v_offs
        ]
        for q_idx in range(4):
            bw = bary[q_idx]
            xq = (
                bw[0] * v_coords[0]
                + bw[1] * v_coords[1]
                + bw[2] * v_coords[2]
                + bw[3] * v_coords[3]
            )
            # Chunked evaluation of continuous model eval_fn(xq)
            fq = np.empty((n_cells, 3), dtype=np.float64)
            for start in range(0, n_cells, chunk_size):
                end = min(n_cells, start + chunk_size)
                fq[start:end] = eval_fn(xq[start:end])

            for k_loc in range(4):
                w_k = 5.0 * bw[k_loc]
                np.add.at(B, v_ids[k_loc], w_k * fq)

    G = sparse.coo_matrix(
        (np.concatenate(g_vals), (np.concatenate(g_rows), np.concatenate(g_cols))),
        shape=(m, m),
        dtype=np.float64,
    ).tocsr()

    # Optional tiny smoothness regularization scaled consistently with G's diagonal
    if laplacian_reg > 0.0:
        L = _build_3d_graph_laplacian(n)
        scale_g = float(np.mean(G.diagonal()))
        G = (G + (laplacian_reg * scale_g) * L).tocsr()

    # Build hard Dirichlet boundary map: 8 cube corners + entire neutral gray diagonal (i,i,i)
    fixed_map: Dict[int, np.ndarray] = {}
    axis_vals = np.linspace(0.0, 1.0, n, dtype=np.float64)

    # Neutral gray diagonal
    if fixed_gray_diag is not None:
        gray_arr = np.asarray(fixed_gray_diag, dtype=np.float64).reshape(n, 3)
    else:
        gray_pts = np.stack([axis_vals, axis_vals, axis_vals], axis=-1)
        gray_arr = np.clip(eval_fn(gray_pts), 0.0, 1.0)
    for i in range(n):
        nid = i * (n * n) + i * n + i
        fixed_map[nid] = np.clip(gray_arr[i], 0.0, 1.0)

    # All 8 cube vertices (b_i, g_i, r_i) in {0, n-1}^3
    for bi in (0, n - 1):
        for gi in (0, n - 1):
            for ri in (0, n - 1):
                nid = bi * (n * n) + gi * n + ri
                key = (ri, gi, bi)
                if fixed_corners is not None and key in fixed_corners:
                    fixed_map[nid] = np.clip(np.asarray(fixed_corners[key], dtype=np.float64), 0.0, 1.0)
                elif nid not in fixed_map:
                    pt = np.array([[ri * h, gi * h, bi * h]], dtype=np.float64)
                    fixed_map[nid] = np.clip(eval_fn(pt)[0], 0.0, 1.0)

    fixed_idx = np.array(sorted(fixed_map.keys()), dtype=np.int64)
    is_fixed = np.zeros(m, dtype=bool)
    is_fixed[fixed_idx] = True
    free_idx = np.flatnonzero(~is_fixed)

    C_fixed = np.stack([fixed_map[int(i)] for i in fixed_idx], axis=0)  # (n_fix, 3)

    # Dirichlet elimination: G_ff * C_free = B_f - G_fb * C_fixed
    G_ff = G[free_idx, :][:, free_idx].tocsr()
    G_fb = G[free_idx, :][:, fixed_idx].tocsr()
    rhs_free = B[free_idx] - G_fb @ C_fixed

    # Warm-start from direct point evaluation so Jacobi-CG converges in ~10-15 iterations!
    bb, gg, rr = np.meshgrid(axis_vals, axis_vals, axis_vals, indexing="ij")
    grid_pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
    x0_all = np.empty((m, 3), dtype=np.float64)
    for start in range(0, m, chunk_size):
        end = min(m, start + chunk_size)
        x0_all[start:end] = np.clip(eval_fn(grid_pts[start:end]), 0.0, 1.0)
    x0_free = x0_all[free_idx]

    inv_diag = 1.0 / np.maximum(G_ff.diagonal(), 1e-12)
    M_precond = LinearOperator(G_ff.shape, matvec=lambda v: inv_diag * v, dtype=np.float64)

    C_free = np.empty((free_idx.size, 3), dtype=np.float64)
    for ch in range(3):
        import inspect as _inspect
        _cg_tol_kw = "rtol" if "rtol" in _inspect.signature(cg).parameters else "tol"
        sol, _info = cg(G_ff, rhs_free[:, ch], x0=x0_free[:, ch], M=M_precond, atol=1e-9, maxiter=200, **{_cg_tol_kw: 1e-7})
        C_free[:, ch] = sol

    C_full = np.empty((m, 3), dtype=np.float64)
    C_full[fixed_idx] = C_fixed
    C_full[free_idx] = np.clip(C_free, 0.0, 1.0)
    return C_full.reshape(n, n, n, 3)


@dataclass
class CubeValidationReport:
    valid: bool
    grid_size: int
    entry_count: int
    byte_size: int
    max_line_len: int
    domain_min: Tuple[float, float, float]
    domain_max: Tuple[float, float, float]
    has_nan_or_inf: bool
    min_value: float
    max_value: float
    gray_axis_max_second_diff: float
    gray_axis_monotonic_luma: bool
    gray_axis_min_luma_step: float
    gray_axis_max_chroma_rgb_spread: float
    grid_monotonic_inversion_ratio: float
    errors: List[str]
    embedded_cube_c_compatible: bool = True


def _parse_cube_c_number(token: str) -> Optional[int]:
    """Exact Python mirror of parse_number() in YCX81/fenestra-z8 cube.c."""
    s = token.strip()
    if not s:
        return None
    i = 0
    neg = False
    if s[i] in "+-":
        neg = s[i] == "-"
        i += 1
    mantissa = 0
    fraction = 0
    digits = 0
    n = len(s)
    while i < n and s[i].isdigit():
        digits += 1
        if digits > 12:
            return None
        mantissa = mantissa * 10 + (ord(s[i]) - 48)
        i += 1
    if i < n and s[i] == ".":
        i += 1
        while i < n and s[i].isdigit():
            digits += 1
            if digits > 12:
                return None
            mantissa = mantissa * 10 + (ord(s[i]) - 48)
            fraction += 1
            i += 1
    if digits == 0:
        return None
    power = 6 - fraction
    if i < n and s[i] in "eE":
        i += 1
        minus = False
        if i < n and s[i] in "+-":
            minus = s[i] == "-"
            i += 1
        if i >= n or not s[i].isdigit():
            return None
        exp = 0
        while i < n and s[i].isdigit():
            exp = exp * 10 + (ord(s[i]) - 48)
            if exp > 20:
                return None
            i += 1
        power += -exp if minus else exp
    if i != n:
        return None
    while power < 0:
        mantissa //= 10
        power += 1
    while power > 0:
        if mantissa > 10_000_000:
            return None
        mantissa *= 10
        power -= 1
    if mantissa > 100_000_000:
        return None
    return -mantissa if neg else mantissa


def validate_and_load_cube(
    path: str,
    strict_embedded: bool = True,
) -> Tuple[Optional[np.ndarray], CubeValidationReport]:
    """
    Validate and load an Adobe .cube 3D LUT file.

    When `strict_embedded=True` (default), strictly enforces YCX81/fenestra-z8
    cube.c limits (grid <= 33, byte_size <= 2 MiB).
    When `strict_embedded=False`, permits post-production / cinema LUTs up to
    65^3 (<= 16 MiB) while still reporting `embedded_cube_c_compatible`.
    """
    errors: List[str] = []
    byte_size = os.path.getsize(path)
    max_grid = CUBE_MAX_GRID if strict_embedded else CUBE_MAX_GRID_POST
    max_bytes = CUBE_MAX_BYTES if strict_embedded else CUBE_MAX_BYTES_POST

    if byte_size > max_bytes:
        errors.append(f"File size {byte_size} bytes exceeds max limit ({max_bytes})")

    grid = 0
    count = 0
    flags = 0
    low = [0, 0, 0]
    high = [CUBE_UNIT, CUBE_UNIT, CUBE_UNIT]
    entries: List[Tuple[float, float, float]] = []
    max_line_len = 0

    with open(path, "r", encoding="ascii", errors="strict") as f:
        for lineno, raw_line in enumerate(f, start=1):
            line = raw_line.rstrip("\r\n")
            if len(line) >= CUBE_LINE_MAX:
                errors.append(f"Line {lineno} length {len(line)} >= CUBE_LINE ({CUBE_LINE_MAX})")
            max_line_len = max(max_line_len, len(line))

            stripped = line.lstrip(" \t")
            if stripped.startswith("#LUMIXPHOTOSTYLE"):
                parts = stripped.split("#")[1].split()
                if (flags & 8) or len(parts) != 2 or parts[1] != "STD":
                    errors.append(f"Line {lineno}: invalid #LUMIXPHOTOSTYLE directive")
                flags |= 8
                continue

            code = stripped.split("#", 1)[0].strip(" \t")
            if not code:
                continue

            parts = code.split()
            kw = parts[0]

            if count == 0 and kw == "TITLE":
                continue
            if count == 0 and kw == "LUT_3D_SIZE":
                if grid != 0 or len(parts) != 2 or not parts[1].isdigit():
                    errors.append(f"Line {lineno}: invalid LUT_3D_SIZE")
                    continue
                g = int(parts[1])
                if g < 2 or g > max_grid:
                    errors.append(f"Line {lineno}: LUT_3D_SIZE {g} outside [2, {max_grid}]")
                    continue
                grid = g
                continue
            if count == 0 and kw == "DOMAIN_MIN":
                if (flags & (1 | 4)) or len(parts) != 4:
                    errors.append(f"Line {lineno}: invalid DOMAIN_MIN")
                    continue
                vals = [_parse_cube_c_number(x) for x in parts[1:]]
                if any(v is None for v in vals):
                    errors.append(f"Line {lineno}: unparseable DOMAIN_MIN")
                    continue
                low = [int(v) for v in vals]  # type: ignore[arg-type]
                flags |= 1
                continue
            if count == 0 and kw == "DOMAIN_MAX":
                if (flags & (2 | 4)) or len(parts) != 4:
                    errors.append(f"Line {lineno}: invalid DOMAIN_MAX")
                    continue
                vals = [_parse_cube_c_number(x) for x in parts[1:]]
                if any(v is None for v in vals):
                    errors.append(f"Line {lineno}: unparseable DOMAIN_MAX")
                    continue
                high = [int(v) for v in vals]  # type: ignore[arg-type]
                flags |= 2
                continue
            if count == 0 and kw == "LUT_3D_INPUT_RANGE":
                if (flags & (1 | 2 | 4)) or len(parts) != 3:
                    errors.append(f"Line {lineno}: invalid LUT_3D_INPUT_RANGE")
                    continue
                vals = [_parse_cube_c_number(x) for x in parts[1:]]
                if any(v is None for v in vals):
                    errors.append(f"Line {lineno}: unparseable LUT_3D_INPUT_RANGE")
                    continue
                low = [int(vals[0])] * 3  # type: ignore[arg-type]
                high = [int(vals[1])] * 3  # type: ignore[arg-type]
                flags |= 4
                continue

            if grid == 0:
                errors.append(f"Line {lineno}: RGB triplet appeared before LUT_3D_SIZE")
                break
            if len(parts) != 3:
                errors.append(f"Line {lineno}: expected 3 floats, got '{code[:40]}'")
                continue
            vals = [_parse_cube_c_number(x) for x in parts]
            if any(v is None for v in vals):
                errors.append(f"Line {lineno}: cube.c parse_number rejected '{code}'")
                continue
            entries.append((vals[0] / CUBE_UNIT, vals[1] / CUBE_UNIT, vals[2] / CUBE_UNIT))  # type: ignore[operator]
            count += 1

    expected = grid ** 3 if grid else 0
    if grid < 2 or grid > max_grid:
        errors.append(f"Missing or out-of-range LUT_3D_SIZE ({grid})")
    if count != expected:
        errors.append(f"Entry count {count} != LUT_3D_SIZE^3 ({expected})")
    for c in range(3):
        if high[c] <= low[c]:
            errors.append(f"DOMAIN_MAX[{c}] <= DOMAIN_MIN[{c}]")

    if not entries or count != expected or grid == 0:
        report = CubeValidationReport(
            valid=False,
            grid_size=grid,
            entry_count=count,
            byte_size=byte_size,
            max_line_len=max_line_len,
            domain_min=(low[0] / CUBE_UNIT, low[1] / CUBE_UNIT, low[2] / CUBE_UNIT),
            domain_max=(high[0] / CUBE_UNIT, high[1] / CUBE_UNIT, high[2] / CUBE_UNIT),
            has_nan_or_inf=True,
            min_value=float("nan"),
            max_value=float("nan"),
            gray_axis_max_second_diff=float("nan"),
            gray_axis_monotonic_luma=False,
            gray_axis_min_luma_step=float("nan"),
            gray_axis_max_chroma_rgb_spread=float("nan"),
            grid_monotonic_inversion_ratio=1.0,
            errors=errors,
            embedded_cube_c_compatible=False,
        )
        return None, report

    lut = np.asarray(entries, dtype=np.float64).reshape(grid, grid, grid, 3)
    has_nan_inf = bool(not np.all(np.isfinite(lut)))
    min_val = float(np.min(lut))
    max_val = float(np.max(lut))
    if has_nan_inf:
        errors.append("LUT contains NaN or Inf values")
    if min_val < 0.0 or max_val > 1.0:
        errors.append(f"LUT values outside [0, 1]: [{min_val:.6f}, {max_val:.6f}]")

    idx = np.arange(grid)
    gray = lut[idx, idx, idx, :]
    gray_luma = 0.2126 * gray[:, 0] + 0.7152 * gray[:, 1] + 0.0722 * gray[:, 2]
    gray_diffs = np.diff(gray_luma)
    min_luma_step = float(np.min(gray_diffs))
    gray_mono = bool(min_luma_step >= -1e-4)
    gray_second_diff = 0.0 if grid < 3 else float(np.max(np.abs(np.diff(gray, n=2, axis=0))))
    gray_rgb_spread = float(np.max(np.max(gray, axis=1) - np.min(gray, axis=1)))

    dr_r = np.diff(lut[:, :, :, 0], axis=2)
    dg_g = np.diff(lut[:, :, :, 1], axis=1)
    db_b = np.diff(lut[:, :, :, 2], axis=0)
    inversions = int(np.sum(dr_r < -0.02) + np.sum(dg_g < -0.02) + np.sum(db_b < -0.02))
    total_steps = dr_r.size + dg_g.size + db_b.size
    inv_ratio = float(inversions / max(total_steps, 1))

    is_valid = len(errors) == 0
    embedded_ok = bool(is_valid and grid <= CUBE_MAX_GRID and byte_size <= CUBE_MAX_BYTES)

    report = CubeValidationReport(
        valid=is_valid,
        grid_size=grid,
        entry_count=count,
        byte_size=byte_size,
        max_line_len=max_line_len,
        domain_min=(low[0] / CUBE_UNIT, low[1] / CUBE_UNIT, low[2] / CUBE_UNIT),
        domain_max=(high[0] / CUBE_UNIT, high[1] / CUBE_UNIT, high[2] / CUBE_UNIT),
        has_nan_or_inf=has_nan_inf,
        min_value=min_val,
        max_value=max_val,
        gray_axis_max_second_diff=gray_second_diff,
        gray_axis_monotonic_luma=gray_mono,
        gray_axis_min_luma_step=min_luma_step,
        gray_axis_max_chroma_rgb_spread=gray_rgb_spread,
        grid_monotonic_inversion_ratio=inv_ratio,
        errors=errors,
        embedded_cube_c_compatible=embedded_ok,
    )
    return lut, report


def write_cube_file(
    path: str,
    lut_3d: np.ndarray,
    title: str,
    comments: Optional[Sequence[str]] = None,
    strict_embedded: Optional[bool] = None,
) -> CubeValidationReport:
    """
    Export an (N, N, N, 3) 3D LUT (indexed [b, g, r, c]) to Adobe .cube format.
    Supports embedded camera sizes (17^3, 33^3 <= 2 MiB) and post-production 65^3.
    """
    lut = np.asarray(lut_3d, dtype=np.float64)
    n = lut.shape[0]
    strict = (n <= CUBE_MAX_GRID) if strict_embedded is None else bool(strict_embedded)
    max_n = CUBE_MAX_GRID if strict else CUBE_MAX_GRID_POST
    if lut.shape != (n, n, n, 3) or n < 2 or n > max_n:
        raise ValueError(f"Invalid LUT shape {lut.shape}; expected (N,N,N,3) with 2<=N<={max_n}")
    if not np.all(np.isfinite(lut)):
        raise ValueError("Refusing to write .cube containing NaN or Inf")

    lut_clamped = np.clip(lut, 0.0, 1.0)
    safe_title = re.sub(r"[^A-Za-z0-9 _().+-]", "_", title).strip()[:64] or "Custom_3D_LUT"

    lines: List[str] = [
        "# Generated by Open Camera Color Studio (camera-agnostic TPS/quadrature calibrator)",
        f"# Adobe .cube 3D LUT ({n}^3 tetrahedral, R fastest)",
    ]
    if comments:
        for c in comments:
            clean = re.sub(r"[^\x20-\x7e]", " ", c).strip()
            if clean and not clean.startswith("LUMIXPHOTOSTYLE"):
                lines.append(f"# {clean[:200]}")

    lines.extend(
        [
            f'TITLE "{safe_title}"',
            f"LUT_3D_SIZE {n}",
            "DOMAIN_MIN 0.000000 0.000000 0.000000",
            "DOMAIN_MAX 1.000000 1.000000 1.000000",
        ]
    )

    flat = lut_clamped.reshape(-1, 3)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
        for r, g, b in flat:
            f.write(f"{r:.6f} {g:.6f} {b:.6f}\n")

    _, report = validate_and_load_cube(path, strict_embedded=strict)
    if not report.valid:
        raise RuntimeError(f"Exported .cube failed validation: {report.errors}")
    return report


def blend_cube_luts(
    lut_a: np.ndarray,
    lut_b: np.ndarray,
    weight_b: float = 0.5,
) -> np.ndarray:
    """
    Blend two equal-sized 3D LUTs smoothly at weight_b in [0, 1]:
      - For exact 50/50 midpoint (weight_b == 0.5), uses unbiased 16-bit integer
        midpoint rounding ((a_q16 + b_q16 + 1) >> 1).
      - For general weight_b, performs smooth linear grid interpolation (1-w)*A + w*B.
    """
    a = np.asarray(lut_a, dtype=np.float64)
    b = np.asarray(lut_b, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError(f"Cannot blend LUTs with different shapes: {a.shape} vs {b.shape}")
    w = float(np.clip(weight_b, 0.0, 1.0))
    if abs(w - 0.5) < 1e-9:
        aq = np.round(np.clip(a, 0.0, 1.0) * 65535.0).astype(np.int64)
        bq = np.round(np.clip(b, 0.0, 1.0) * 65535.0).astype(np.int64)
        mid = (aq + bq + 1) >> 1
        return np.clip(mid.astype(np.float64) / 65535.0, 0.0, 1.0)
    return np.clip((1.0 - w) * a + w * b, 0.0, 1.0)


def blend_cube_files(
    cube_a_path: str,
    cube_b_path: str,
    output_path: str,
    weight_b: float = 0.5,
    title: Optional[str] = None,
) -> CubeValidationReport:
    """Load two .cube files, validate compatibility, blend them, and export a validated .cube."""
    lut_a, rep_a = validate_and_load_cube(cube_a_path, strict_embedded=False)
    lut_b, rep_b = validate_and_load_cube(cube_b_path, strict_embedded=False)
    if not rep_a.valid or lut_a is None:
        raise ValueError(f"Input LUT A failed validation: {rep_a.errors}")
    if not rep_b.valid or lut_b is None:
        raise ValueError(f"Input LUT B failed validation: {rep_b.errors}")
    if rep_a.grid_size != rep_b.grid_size:
        raise ValueError(f"LUT grid sizes differ ({rep_a.grid_size} vs {rep_b.grid_size})")

    blended = blend_cube_luts(lut_a, lut_b, weight_b=weight_b)
    out_title = title or f"Blend_{int(round((1.0 - weight_b) * 100))}_{int(round(weight_b * 100))}"
    return write_cube_file(
        output_path,
        blended,
        title=out_title,
        comments=[
            f"Blended {1.0 - weight_b:.3f}*{os.path.basename(cube_a_path)} + {weight_b:.3f}*{os.path.basename(cube_b_path)}",
        ],
    )


def fit_and_write_np3_from_lut(
    lut_3d: np.ndarray,
    np3_path: str,
    name: str,
    sharpning: float = 2.0,
    mid_range_sharpning: float = 1.0,
    clarity: float = 0.0,
    include_tone_curve: bool = True,
    camera_baseline: str = "zero_fc",
    description: str = "",
) -> Dict[str, object]:
    """Compatibility wrapper delegating to the dedicated Universal Nikon .NP3 engine (np3_format.py)."""
    from np3_format import fit_np3_from_lut

    _, _, report = fit_np3_from_lut(
        lut_3d=lut_3d,
        np3_path=np3_path,
        name=name,
        sharpening=sharpning,
        mid_range_sharpening=mid_range_sharpning,
        clarity=clarity,
        include_tone_curve=include_tone_curve,
        camera_baseline=camera_baseline,
        description=description,
    )
    return report
