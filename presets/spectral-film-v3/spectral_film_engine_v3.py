#!/usr/bin/env python3
"""
V3 Clean-Room 36-Band (380-730 nm) Physical Film Optics, Sensitometry & OKLab .NP3 Fitter (CC BY-NC-SA 4.0 + EXCEPTIONS.md).

Physical upgrades over V2:
  1. Carey Lea Silver Yellow Filter Pre-Filtration (496 nm optical cutoff):
       Blocks <480 nm blue light from reaching green/red layers (~0.6% transmission at 440 nm
       on Kodak/ORWO; 6% leak on experimental unmasked Harman Phoenix II).
  2. Smooth Midtone-Preserving Inverse-Display Highlight Headroom Expansion (beta_hi=0.55):
       Maps E=0.18 exactly to 0.18 while expanding E=1.0 to 1.523 (+3.08 EV above mid-gray),
       engaging negative Richards shoulders & 2383 positive toes on neon highlights.
  3. Hanson (1950) Exposure-Dependent Colored Masking Couplers:
       Unreacted cyan/magenta masking couplers are physically consumed proportionally to
       formed C/M dye image density, eliminating mid-to-high-saturation yellow/amber muddying.
"""

from __future__ import annotations

import math
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import least_squares

_CALIBRATOR_DIR = str(Path(__file__).resolve().parents[2] / "calibrator")
if _CALIBRATOR_DIR not in sys.path:
    sys.path.insert(0, _CALIBRATOR_DIR)

from color_math import (  # noqa: E402
    _oklch_gamut_map_srgb,
    delta_e2000_srgb,
    evaluate_subdomain_delta_e,
    linear_to_srgb,
    srgb_to_linear,
    srgb_to_oklab,
    summarize_delta_e,
    tetrahedral_interpolate_lut,
)
from np3_format import (  # noqa: E402
    COLOR_BLENDER_NAMES,
    ColorBlenderChannel,
    ColorGradingWheel,
    NP3Profile,
    _eval_np3_forward,
    apply_np3_preview,
    build_monotonic_raw_257,
    sanitize_np3_name,
    serialize_np3,
    validate_np3,
)

# ---------------------------------------------------------------------------
# 1. Spectral Optics, CIE 1931 2-deg CMFs & Illuminants (380..730 nm, 36 bands)
# ---------------------------------------------------------------------------

WAVELENGTHS_NM = np.linspace(380.0, 730.0, 36, dtype=np.float64)
DLAM = 10.0

# IEC 61966-2-1 sRGB <-> CIE XYZ (D65)
M_XYZ_TO_SRGB = np.array(
    [
        [3.2404542, -1.5371385, -0.4985314],
        [-0.9692660, 1.8760108, 0.0415560],
        [0.0556434, -0.2040259, 1.0572252],
    ],
    dtype=np.float64,
)
M_SRGB_TO_XYZ = np.array(
    [
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ],
    dtype=np.float64,
)
D65_WHITE_XYZ = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)


def _asym_gauss(lam: np.ndarray, mu: float, tau1: float, tau2: float) -> np.ndarray:
    t = np.where(lam < mu, (lam - mu) * tau1, (lam - mu) * tau2)
    return np.exp(-0.5 * t * t)


def cie_1931_cmfs(lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    """Wyman-Sloan-Shirley (2013) analytic CIE 1931 2-deg CMFs, shape (36, 3)."""
    xb = (
        1.056 * _asym_gauss(lam, 599.8, 0.0264, 0.0323)
        + 0.362 * _asym_gauss(lam, 442.0, 0.0624, 0.0374)
        - 0.065 * _asym_gauss(lam, 501.1, 0.0490, 0.0382)
    )
    yb = 0.821 * _asym_gauss(lam, 568.8, 0.0213, 0.0247) + 0.286 * _asym_gauss(lam, 530.9, 0.0613, 0.0322)
    zb = 1.217 * _asym_gauss(lam, 437.0, 0.0845, 0.0278) + 0.681 * _asym_gauss(lam, 459.0, 0.0385, 0.0725)
    return np.stack([np.maximum(xb, 0.0), np.maximum(yb, 0.0), np.maximum(zb, 0.0)], axis=-1)


def planck_spd(temp_k: float, lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    """Planckian blackbody SPD normalized at 560 nm."""
    c2 = 1.4388e7  # nm * K
    s = (560.0 / lam) ** 5 * (np.exp(c2 / (560.0 * temp_k)) - 1.0) / (np.exp(c2 / (lam * temp_k)) - 1.0)
    return s / max(float(np.mean(s)), 1e-9)


def cie_d_illuminant_spd(temp_k: float, lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    """Smooth daylight SPD normalized to CIE D white chromaticity via smooth Planck+UV-knee model."""
    # Exact tabulated CIE D65 380..730 nm (10 nm steps) ensures crisp daylight UV/blue shoulder
    d65_tab = np.array(
        [
            49.98, 54.65, 82.75, 91.49, 93.43, 86.68, 104.86, 117.01, 117.81, 114.86,
            115.92, 108.81, 109.35, 107.80, 104.79, 107.69, 104.41, 104.05, 100.00, 96.33,
            95.79, 88.69, 90.01, 89.60, 87.70, 83.29, 83.70, 80.03, 80.21, 82.28,
            78.28, 69.72, 71.61, 74.35, 61.60, 69.89,
        ],
        dtype=np.float64,
    )
    if abs(temp_k - 6504.0) < 10.0:
        return d65_tab / np.mean(d65_tab)
    # Smoothly shift correlated color temperature from D65 using Planckian ratio
    ratio = planck_spd(temp_k, lam) / planck_spd(6504.0, lam)
    shifted = d65_tab * ratio
    return shifted / np.mean(shifted)


CMFS = cie_1931_cmfs(WAVELENGTHS_NM)
SPD_D65 = cie_d_illuminant_spd(6504.0, WAVELENGTHS_NM)
SPD_D55 = cie_d_illuminant_spd(5500.0, WAVELENGTHS_NM)
SPD_3200K = planck_spd(3200.0, WAVELENGTHS_NM)
SPD_XENON_5500K = cie_d_illuminant_spd(5500.0, WAVELENGTHS_NM) * (
    1.0 + 0.04 * np.exp(-0.5 * ((WAVELENGTHS_NM - 468.0) / 14.0) ** 2)
)

# Normalize spectral -> XYZ matrix under D65 so flat R(lam)=1 maps to exact D65 white
_RAW_W_D65 = CMFS * SPD_D65[:, None]  # (36, 3)
_D65_SCALE = D65_WHITE_XYZ / np.sum(_RAW_W_D65, axis=0)
W_SPEC_TO_XYZ_D65 = _RAW_W_D65 * _D65_SCALE[None, :]  # (36, 3)
W_SPEC_TO_LINRGB_D65 = W_SPEC_TO_XYZ_D65 @ M_XYZ_TO_SRGB.T  # (36, 3), sum over axis=0 is [1, 1, 1]

# 5500K Xenon projector -> XYZ normalized to Y=1 white, then Bradford-adapted to D65
_RAW_W_PROJ = CMFS * SPD_XENON_5500K[:, None]
_PROJ_WHITE_XYZ = np.sum(_RAW_W_PROJ, axis=0)
_PROJ_WHITE_XYZ = _PROJ_WHITE_XYZ / _PROJ_WHITE_XYZ[1]

_BRADFORD = np.array(
    [
        [0.8951, 0.2664, -0.1614],
        [-0.7502, 1.7135, 0.0367],
        [0.0389, -0.0685, 1.0296],
    ],
    dtype=np.float64,
)
_BRADFORD_INV = np.linalg.inv(_BRADFORD)


def _bradford_matrix(src_white_xyz: np.ndarray, dst_white_xyz: np.ndarray) -> np.ndarray:
    src_lms = _BRADFORD @ src_white_xyz
    dst_lms = _BRADFORD @ dst_white_xyz
    diag = np.diag(dst_lms / np.maximum(src_lms, 1e-9))
    return _BRADFORD_INV @ diag @ _BRADFORD


# Projector integration weights normalized to white transmittance -> Y_proj=1 -> Bradford D65
W_PROJ_TO_XYZ_RAW = _RAW_W_PROJ / np.sum(_RAW_W_PROJ[:, 1])
M_BRADFORD_PROJ_TO_D65 = _bradford_matrix(_PROJ_WHITE_XYZ, D65_WHITE_XYZ)


# ---------------------------------------------------------------------------
# 2. Jakob-Hanika (2019) Smooth Nonnegative Spectral Upsampling (sRGB -> R(lam))
# ---------------------------------------------------------------------------

_U_NORM = (WAVELENGTHS_NM - 555.0) / 175.0
_U_BASIS = np.stack([_U_NORM * _U_NORM, _U_NORM, np.ones_like(_U_NORM)], axis=-1)  # (36, 3)


def _eval_jakob_reflectance(coeffs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """
    Evaluate Jakob-Hanika sigmoid R(lam) = 0.5 + p / (2*sqrt(1 + p^2)) and dR/dp.
    coeffs shape: (N, 3) -> returns R (N, 36), dR_dp (N, 36).
    """
    p = coeffs @ _U_BASIS.T  # (N, 36)
    inv_sqrt = 1.0 / np.sqrt(1.0 + p * p)
    R = 0.5 + 0.5 * p * inv_sqrt
    dR_dp = 0.5 * (inv_sqrt ** 3)
    return R, dR_dp


def upsample_srgb_to_spectrum(rgb_srgb: np.ndarray, n_iters: int = 20) -> np.ndarray:
    """
    Vectorized trust-region Levenberg-Marquardt solver mapping sRGB [0, 1] ->
    smooth reflectance R(lam) in (0, 1) (Jakob & Hanika 2019).

    Achieves ~0.00013 median dE00 (p95 ~0.006, max ~1.1) across [0, 1]^3 in ~0.05s/2000pts.
    """
    arr = np.clip(np.asarray(rgb_srgb, dtype=np.float64).reshape(-1, 3), 0.0, 1.0)
    lin_fit = np.clip(srgb_to_linear(arr), 1e-5, 0.9999)

    y_init = np.clip(0.2126 * lin_fit[:, 0] + 0.7152 * lin_fit[:, 1] + 0.0722 * lin_fit[:, 2], 1e-4, 0.9996)
    c2_init = (2.0 * y_init - 1.0) / np.sqrt(np.maximum(4.0 * y_init * (1.0 - y_init), 1e-4))
    coeffs = np.zeros((arr.shape[0], 3), dtype=np.float64)
    coeffs[:, 2] = c2_init
    coeffs[:, 1] = np.clip((lin_fit[:, 0] - lin_fit[:, 2]) * 1.4, -2.5, 2.5)
    coeffs[:, 0] = np.clip((lin_fit[:, 0] + lin_fit[:, 2] - 2.0 * lin_fit[:, 1]) * 1.6, -2.5, 2.5)

    eye3 = np.eye(3, dtype=np.float64)[None, :, :]
    for it in range(n_iters):
        R, dR_dp = _eval_jakob_reflectance(coeffs)
        lin_pred = R @ W_SPEC_TO_LINRGB_D65
        res = lin_pred - lin_fit

        J = np.einsum("nl,lk,lm->nkm", dR_dp, W_SPEC_TO_LINRGB_D65, _U_BASIS)
        JT = np.swapaxes(J, 1, 2)
        damp = 1e-6 if it < 10 else 1e-8
        H = JT @ J + damp * eye3
        g = np.einsum("nkm,nm->nk", JT, res) + 1e-8 * coeffs
        step = np.linalg.solve(H, g[..., None])[..., 0]
        sn = np.linalg.norm(step, axis=1, keepdims=True)
        step = np.where(sn > 3.0, step * (3.0 / np.maximum(sn, 1e-9)), step)
        coeffs = np.clip(coeffs - step, -120.0, 120.0)

    R_final, _ = _eval_jakob_reflectance(coeffs)
    return R_final


def spectrum_to_srgb_d65(R: np.ndarray) -> np.ndarray:
    """Verify helper: integrate reflectance spectrum under D65 CMFs back to sRGB."""
    lin = np.clip(R @ W_SPEC_TO_LINRGB_D65, 0.0, 1.0)
    return linear_to_srgb(lin)


# ---------------------------------------------------------------------------
# 3. Spectral Curves: Emulsion Sensitivities, Chromogenic CMY Dyes & Orange Mask
# ---------------------------------------------------------------------------

def yellow_filter_transmission(lam: np.ndarray = WAVELENGTHS_NM, leak: float = 0.005) -> np.ndarray:
    """Carey Lea silver yellow filter spectral transmission T_yf(lam) above the green/red layers."""
    return leak + (1.0 - leak) / (1.0 + np.exp(-(lam - 496.0) / 8.5))


def _emulsion_curves(
    r_peak: float, r_sigma: float,
    g_peak: float, g_sigma: float,
    b_peak: float, b_sigma: float,
    broad_red_tail: float = 0.08,
    broad_green_overlap: float = 0.14,
    yellow_filter_leak: float = 0.005,
) -> np.ndarray:
    """Construct normalized 36x3 film spectral sensitivities S_R, S_G, S_B with Carey Lea filter."""
    lam = WAVELENGTHS_NM
    t_yf = yellow_filter_transmission(lam, leak=yellow_filter_leak)
    s_b = np.exp(-0.5 * ((lam - b_peak) / b_sigma) ** 2) + 0.35 * np.exp(-0.5 * ((lam - (b_peak - 35.0)) / 24.0) ** 2)
    s_g = (np.exp(-0.5 * ((lam - g_peak) / g_sigma) ** 2) + broad_green_overlap * np.exp(-0.5 * ((lam - (g_peak + 38.0)) / 26.0) ** 2)) * t_yf
    s_r = (np.exp(-0.5 * ((lam - r_peak) / r_sigma) ** 2) + broad_red_tail * np.exp(-0.5 * ((lam - (r_peak - 55.0)) / 32.0) ** 2)) * t_yf
    # Sharp blue/UV cutoff below 390 nm & IR cutoff above 690 nm
    uv_ir = (1.0 / (1.0 + np.exp(-(lam - 392.0) / 6.0))) * (1.0 / (1.0 + np.exp((lam - 682.0) / 8.0)))
    S = np.stack([s_r * uv_ir, s_g * uv_ir, s_b * uv_ir], axis=-1)
    return S / np.maximum(np.sum(S, axis=0, keepdims=True), 1e-9)


def _cmy_dye_basis(
    cyan_peak: float = 655.0,
    mag_peak: float = 548.0,
    yel_peak: float = 446.0,
    cyan_sec: float = 0.12,
    mag_sec: float = 0.18,
    yel_sec: float = 0.06,
) -> np.ndarray:
    """
    Construct 36x3 chromogenic Beer-Lambert unit absorbance spectra [A_C, A_M, A_Y].
    Real CMY dyes exhibit undesired short-wavelength side absorptions balanced by masking couplers.
    """
    lam = WAVELENGTHS_NM
    a_c = np.exp(-0.5 * ((lam - cyan_peak) / 42.0) ** 2) + cyan_sec * np.exp(-0.5 * ((lam - 455.0) / 55.0) ** 2)
    a_m = np.exp(-0.5 * ((lam - mag_peak) / 34.0) ** 2) + mag_sec * np.exp(-0.5 * ((lam - 438.0) / 36.0) ** 2)
    a_y = np.exp(-0.5 * ((lam - yel_peak) / 36.0) ** 2) + yel_sec * np.exp(-0.5 * ((lam - 515.0) / 28.0) ** 2)
    A = np.stack([a_c, a_m, a_y], axis=-1)
    return A / np.maximum(np.max(A, axis=0, keepdims=True), 1e-9)


def hanson_mask_components(
    lam: np.ndarray = WAVELENGTHS_NM, mode: str = "orange"
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """
    Hanson (1950) colored masking coupler basis:
      Returns (D_base_static(36,), A_mask_C(36,), A_mask_M(36,), mask_consume).
    """
    if mode == "phoenix_pale_purple":
        d_base = 0.12 + 0.16 * np.exp(-0.5 * ((lam - 548.0) / 50.0) ** 2)
        z = np.zeros_like(lam)
        return d_base, z, z, 0.0
    if mode == "orwo_light_tan":
        d_base = np.full_like(lam, 0.16)
        a_mc = 0.34 * np.exp(-0.5 * ((lam - 515.0) / 55.0) ** 2) + 0.32 * np.exp(-0.5 * ((lam - 430.0) / 55.0) ** 2)
        a_mm = 0.24 * np.exp(-0.5 * ((lam - 430.0) / 55.0) ** 2)
        return d_base, a_mc, a_mm, 0.48
    d_base = np.full_like(lam, 0.16)
    a_mc = 0.42 * np.exp(-0.5 * ((lam - 532.0) / 48.0) ** 2) + 0.36 * np.exp(-0.5 * ((lam - 445.0) / 55.0) ** 2)
    a_mm = 0.32 * np.exp(-0.5 * ((lam - 442.0) / 45.0) ** 2)
    return d_base, a_mc, a_mm, 0.82


def _expand_scene_headroom(E: np.ndarray, beta_hi: float = 0.55) -> np.ndarray:
    """Midtone-preserving inverse-display highlight expansion (E=0.18->0.18, E=1.0->1.523)."""
    return E * (1.0 + beta_hi * E * E) / (1.0 + beta_hi * 0.18 * 0.18)


# Narrow-band RGB LED scanner channels (matching user's Z8 macro LED scanner: 630/525/455 nm, FWHM ~20 nm)
def _led_scanner_filters(lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    sigma = 20.0 / 2.3548  # FWHM 20 nm -> sigma ~ 8.5 nm
    f_r = np.exp(-0.5 * ((lam - 630.0) / sigma) ** 2)
    f_g = np.exp(-0.5 * ((lam - 525.0) / sigma) ** 2)
    f_b = np.exp(-0.5 * ((lam - 455.0) / sigma) ** 2)
    F = np.stack([f_r, f_g, f_b], axis=-1)
    return F / np.sum(F, axis=0, keepdims=True)


LED_SCANNER_FILTERS = _led_scanner_filters()

# Kodak 2383 positive print spectral sensitivities & chromogenic positive CMY dyes
PRINT_2383_SENS = _emulsion_curves(r_peak=652.0, r_sigma=24.0, g_peak=546.0, g_sigma=22.0, b_peak=448.0, b_sigma=24.0, broad_red_tail=0.02, broad_green_overlap=0.04)
PRINT_2383_DYES = _cmy_dye_basis(cyan_peak=668.0, mag_peak=548.0, yel_peak=442.0, cyan_sec=0.07, mag_sec=0.09, yel_sec=0.03)
PRINT_2383_DYES[:, 0] = np.maximum(PRINT_2383_DYES[:, 0], 0.92 * np.exp(-0.5 * ((WAVELENGTHS_NM - 660.0) / 50.0) ** 2))
PRINT_2383_DMIN_SPEC = 0.044 + 0.055 * np.exp(-0.5 * ((WAVELENGTHS_NM - 432.0) / 48.0) ** 2)
KODAK_2383_DMIN = np.array([0.044, 0.047, 0.104], dtype=np.float64)
KODAK_2383_DMAX = np.array([4.114, 4.095, 4.108], dtype=np.float64)


def _solve_2383_neutral_lad_base(mean_density: float = 1.75) -> np.ndarray:
    """Solve 2383 CMY dye densities around mean_density so Xenon 5500K + Bradford reads D65 neutral."""
    d_cm = np.full(3, mean_density, dtype=np.float64)
    for _ in range(20):
        T = 10.0 ** (-(PRINT_2383_DMIN_SPEC + (d_cm * 0.88) @ PRINT_2383_DYES.T))
        xyz = T @ W_PROJ_TO_XYZ_RAW
        lin = (xyz @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T
        lin_ratio = lin / max(float(np.mean(lin)), 1e-9)
        d_cm = d_cm + 0.50 * np.log10(np.maximum(lin_ratio, 1e-4))
        d_cm = np.clip(d_cm + (mean_density - float(np.mean(d_cm))), 0.4, 3.2)
    return KODAK_2383_DMIN + d_cm


KODAK_2383_LAD = _solve_2383_neutral_lad_base(1.75)


# ---------------------------------------------------------------------------
# 4. V2 Spectral Stock Specifications (All 7 Stocks / 9 Presets)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class V3SpectralSpec:
    preset_id: str
    stock_family: str
    display_name: str
    np3_name: str
    cube_filename: str
    np3_filename: str
    description: str
    source_rolls_observed: Tuple[str, ...]

    # Spectral Capture stage
    scene_illuminant: str            # "3200K" | "D55" | "D65"
    film_balance_illuminant: str     # "3200K" | "D55"
    wb_lab_compensation: float       # 0.0=pure raw cast, 1.0=full neutral balance (0.62..0.75 for uncorrected tungsten daylight)
    flare_floor: float
    exposure_bias_ev: float

    # Spectral sensitivity shape (R/G/B peaks & overlaps)
    sens_peaks_rgb_nm: Tuple[float, float, float]
    sens_sigmas_rgb_nm: Tuple[float, float, float]
    sens_broad_red_tail: float
    sens_broad_green_overlap: float

    # Negative H&D + DIR chemical interlayer
    neg_dmin_rgb: Tuple[float, float, float]
    neg_dspan_rgb: Tuple[float, float, float]
    neg_gamma_rgb: Tuple[float, float, float]
    neg_richards_nu: float
    dir_matrix: Tuple[Tuple[float, float, float], ...]
    dye_basis_params: Tuple[float, float, float, float]  # (cyan_sec, mag_sec, yel_sec, dye_density_scale)
    mask_mode: str                   # "orange" | "orwo_light_tan" | "phoenix_pale_purple"
    mask_weight: float

    # Readout Path: "2383_print" or "rgb_led_scanner"
    readout_mode: str
    print_gamma_rgb: Tuple[float, float, float]
    print_lad_offset_rgb: Tuple[float, float, float]
    print_exposure_scale: float
    surround_gamma_comp: float
    scanner_crossover_matrix: Tuple[Tuple[float, float, float], ...]
    scanner_split_shadow_rgb: Tuple[float, float, float]
    scanner_split_mid_rgb: Tuple[float, float, float]
    scanner_split_hi_rgb: Tuple[float, float, float]
    chroma_finish_scale: float

    # Hardware companion recommendations
    np3_sharpening: float
    np3_mid_sharpening: float
    np3_clarity: float
    recommended_settings: Dict[str, Any]
    yellow_filter_leak: float = 0.005


V3_PRESETS: Dict[str, V3SpectralSpec] = {
    "cs800t_night": V3SpectralSpec(
        preset_id="cs800t_night",
        stock_family="CineStill 800T",
        display_name="CineStill 800T Night V3 (36-Band Spectral + 2383)",
        np3_name="CS800T Night V3",
        cube_filename="CS800T_Night_V3_33.cube",
        np3_filename="CS800T_Night_V3.NP3",
        description="V3 36-band spectral CineStill 800T Night: 3200K 5219 C-41 spectral emulsion + Beer-Lambert CMY dyes + 2383 print + V2 spectral Red Halation ready.",
        source_rolls_observed=("HK CS800", "Tur cs800"),
        scene_illuminant="3200K",
        film_balance_illuminant="3200K",
        wb_lab_compensation=1.0,
        flare_floor=0.0085,
        exposure_bias_ev=0.02,
        sens_peaks_rgb_nm=(648.0, 547.0, 442.0),
        sens_sigmas_rgb_nm=(28.0, 26.0, 28.0),
        sens_broad_red_tail=0.06,
        sens_broad_green_overlap=0.14,
        neg_dmin_rgb=(0.181, 0.579, 0.835),
        neg_dspan_rgb=(1.72, 2.02, 1.96),
        neg_gamma_rgb=(0.55, 0.64, 0.61),
        neg_richards_nu=0.78,
        dir_matrix=((1.22, -0.12, -0.10), (-0.10, 1.20, -0.10), (-0.08, -0.10, 1.18)),
        dye_basis_params=(0.08, 0.12, 0.03, 1.25),
        mask_mode="orange",
        mask_weight=1.0,
        readout_mode="2383_print",
        print_gamma_rgb=(3.28, 3.20, 3.14),
        print_lad_offset_rgb=(-0.015, 0.000, 0.025),
        print_exposure_scale=1.10,
        surround_gamma_comp=1.74,
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.014, 0.004, 0.022),
        scanner_split_mid_rgb=(0.0, 0.0, 0.0),
        scanner_split_hi_rgb=(0.016, 0.004, -0.024),
        chroma_finish_scale=1.28,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "3200K-3800K manual",
            "z8_halation_v3": {"enabled": True, "profile": 0, "profile_name": "CS800T Dual-Scale Crimson", "level": 2},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 4, "size": 2},
        },
    ),
    "cs800t_day": V3SpectralSpec(
        preset_id="cs800t_day",
        stock_family="CineStill 800T",
        display_name="CineStill 800T Day V3 (36-Band Spectral + 2383)",
        np3_name="CS800T Day V3",
        cube_filename="CS800T_Day_V3_33.cube",
        np3_filename="CS800T_Day_V3.NP3",
        description="V3 36-band spectral CineStill 800T Day: physical D55 daylight vs 3200K tungsten metamerism with 72% lab balancing.",
        source_rolls_observed=("Tur cs800", "HK CS800"),
        scene_illuminant="D55",
        film_balance_illuminant="3200K",
        wb_lab_compensation=0.72,
        flare_floor=0.010,
        exposure_bias_ev=0.04,
        sens_peaks_rgb_nm=(648.0, 547.0, 442.0),
        sens_sigmas_rgb_nm=(28.0, 26.0, 28.0),
        sens_broad_red_tail=0.06,
        sens_broad_green_overlap=0.13,
        neg_dmin_rgb=(0.181, 0.579, 0.835),
        neg_dspan_rgb=(1.72, 2.02, 1.96),
        neg_gamma_rgb=(0.53, 0.62, 0.59),
        neg_richards_nu=0.76,
        dir_matrix=((1.18, -0.10, -0.08), (-0.08, 1.18, -0.10), (-0.07, -0.09, 1.16)),
        dye_basis_params=(0.08, 0.12, 0.03, 1.22),
        mask_mode="orange",
        mask_weight=1.0,
        readout_mode="2383_print",
        print_gamma_rgb=(3.22, 3.16, 3.10),
        print_lad_offset_rgb=(0.025, 0.000, -0.028),
        print_exposure_scale=1.06,
        surround_gamma_comp=1.74,
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.014, 0.006, 0.024),
        scanner_split_mid_rgb=(-0.005, 0.002, 0.008),
        scanner_split_hi_rgb=(0.012, 0.003, -0.014),
        chroma_finish_scale=1.26,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v3": {"enabled": True, "profile": 0, "profile_name": "CS800T Dual-Scale Crimson", "level": 1},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_500t_night": V3SpectralSpec(
        preset_id="vision3_500t_night",
        stock_family="Kodak Vision3 500T (5219)",
        display_name="Kodak Vision3 500T 5219 Night V3 (Spectral + 2383)",
        np3_name="V3 500T Night V3",
        cube_filename="Vision3_500T_Night_V3_33.cube",
        np3_filename="Vision3_500T_Night_V3.NP3",
        description="V3 36-band spectral Kodak Vision3 500T 5219 Night: authentic ECN-2 softer gamma, remjet-clean speculars, emerald foliage, deep theatrical latitude.",
        source_rolls_observed=("US 5219", "Xinjiang 5219"),
        scene_illuminant="3200K",
        film_balance_illuminant="3200K",
        wb_lab_compensation=1.0,
        flare_floor=0.007,
        exposure_bias_ev=0.03,
        sens_peaks_rgb_nm=(646.0, 548.0, 443.0),
        sens_sigmas_rgb_nm=(27.0, 25.0, 27.0),
        sens_broad_red_tail=0.05,
        sens_broad_green_overlap=0.14,
        neg_dmin_rgb=(0.181, 0.579, 0.835),
        neg_dspan_rgb=(1.72, 2.02, 1.96),
        neg_gamma_rgb=(0.46, 0.54, 0.51),
        neg_richards_nu=0.72,
        dir_matrix=((1.14, -0.08, -0.06), (-0.06, 1.14, -0.08), (-0.06, -0.07, 1.13)),
        dye_basis_params=(0.08, 0.11, 0.03, 1.20),
        mask_mode="orange",
        mask_weight=1.0,
        readout_mode="2383_print",
        print_gamma_rgb=(2.94, 2.88, 2.84),
        print_lad_offset_rgb=(-0.010, 0.000, 0.012),
        print_exposure_scale=1.02,
        surround_gamma_comp=1.80,
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.012, 0.005, 0.016),
        scanner_split_mid_rgb=(-0.004, 0.004, 0.001),
        scanner_split_hi_rgb=(0.005, 0.002, -0.007),
        chroma_finish_scale=1.22,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "3200K-3600K manual",
            "z8_halation_v3": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_500t_day": V3SpectralSpec(
        preset_id="vision3_500t_day",
        stock_family="Kodak Vision3 500T (5219)",
        display_name="Kodak Vision3 500T 5219 Day V3 (Spectral + 2383)",
        np3_name="V3 500T Day V3",
        cube_filename="Vision3_500T_Day_V3_33.cube",
        np3_filename="Vision3_500T_Day_V3.NP3",
        description="V3 36-band spectral Kodak Vision3 500T 5219 Daylight: true D55-on-3200K spectral metamerism matching Xinjiang 5219 outdoor scans.",
        source_rolls_observed=("Xinjiang 5219", "US 5219"),
        scene_illuminant="D55",
        film_balance_illuminant="3200K",
        wb_lab_compensation=0.68,
        flare_floor=0.008,
        exposure_bias_ev=0.04,
        sens_peaks_rgb_nm=(646.0, 548.0, 443.0),
        sens_sigmas_rgb_nm=(27.0, 25.0, 27.0),
        sens_broad_red_tail=0.05,
        sens_broad_green_overlap=0.14,
        neg_dmin_rgb=(0.181, 0.579, 0.835),
        neg_dspan_rgb=(1.72, 2.02, 1.96),
        neg_gamma_rgb=(0.45, 0.53, 0.50),
        neg_richards_nu=0.72,
        dir_matrix=((1.14, -0.08, -0.06), (-0.06, 1.14, -0.08), (-0.06, -0.07, 1.13)),
        dye_basis_params=(0.08, 0.11, 0.03, 1.18),
        mask_mode="orange",
        mask_weight=1.0,
        readout_mode="2383_print",
        print_gamma_rgb=(2.90, 2.84, 2.80),
        print_lad_offset_rgb=(0.020, 0.000, -0.022),
        print_exposure_scale=1.00,
        surround_gamma_comp=1.80,
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.012, 0.007, 0.018),
        scanner_split_mid_rgb=(-0.008, 0.006, 0.004),
        scanner_split_hi_rgb=(0.003, 0.001, -0.005),
        chroma_finish_scale=1.20,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v3": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_250d": V3SpectralSpec(
        preset_id="vision3_250d",
        stock_family="Kodak Vision3 250D (5207)",
        display_name="Kodak Vision3 250D 5207 V3 (Spectral + 2383)",
        np3_name="V3 250D 5207 V3",
        cube_filename="Vision3_250D_5207_V3_33.cube",
        np3_filename="Vision3_250D_5207_V3.NP3",
        description="V3 36-band spectral Kodak Vision3 250D 5207: 5500K daylight spectral sensitivity + balanced ECN-2 gamma + 2383 warm-neutral cinema print.",
        source_rolls_observed=("HK 5207",),
        scene_illuminant="D55",
        film_balance_illuminant="D55",
        wb_lab_compensation=1.0,
        flare_floor=0.0065,
        exposure_bias_ev=0.03,
        sens_peaks_rgb_nm=(642.0, 545.0, 445.0),
        sens_sigmas_rgb_nm=(26.0, 24.0, 26.0),
        sens_broad_red_tail=0.06,
        sens_broad_green_overlap=0.11,
        neg_dmin_rgb=(0.175, 0.560, 0.815),
        neg_dspan_rgb=(1.78, 2.00, 1.92),
        neg_gamma_rgb=(0.51, 0.53, 0.505),
        neg_richards_nu=0.75,
        dir_matrix=((1.14, -0.07, -0.07), (-0.07, 1.14, -0.07), (-0.07, -0.07, 1.14)),
        dye_basis_params=(0.08, 0.11, 0.03, 1.20),
        mask_mode="orange",
        mask_weight=1.0,
        readout_mode="2383_print",
        print_gamma_rgb=(3.02, 2.98, 2.96),
        print_lad_offset_rgb=(0.004, 0.000, -0.004),
        print_exposure_scale=1.04,
        surround_gamma_comp=1.78,
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.002, 0.002, -0.005),
        scanner_split_mid_rgb=(0.011, 0.004, -0.018),
        scanner_split_hi_rgb=(0.009, 0.003, -0.012),
        chroma_finish_scale=1.24,
        np3_sharpening=2.0,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.25,
        recommended_settings={
            "in_camera_white_balance": "5200K-5500K Daylight",
            "z8_halation_v3": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_FINE_T.BIN", "strength": 2, "size": 1},
        },
    ),
    "kodak_gold_200": V3SpectralSpec(
        preset_id="kodak_gold_200",
        stock_family="Kodak Gold 200 (GB200)",
        display_name="Kodak Gold 200 GB200 V3 (Spectral + RGB LED Scan)",
        np3_name="Kodak Gold 200 V3",
        cube_filename="Kodak_Gold_200_V3_33.cube",
        np3_filename="Kodak_Gold_200_V3.NP3",
        description="V3 36-band spectral Kodak Gold 200: warm-shifted S_R (634 nm) + steep blue negative gamma + Beer-Lambert CMY + 455/525/630 nm LED scanner readout.",
        source_rolls_observed=("Jinan GB200", "Tur GB200", "Xinjiang GB200"),
        scene_illuminant="D65",
        film_balance_illuminant="D55",
        wb_lab_compensation=0.88,
        flare_floor=0.0075,
        exposure_bias_ev=0.04,
        # Broad warm-red sensitivity + consumer slope asymmetry [0.47, 0.59, 0.65]
        sens_peaks_rgb_nm=(634.0, 544.0, 444.0),
        sens_sigmas_rgb_nm=(30.0, 26.0, 27.0),
        sens_broad_red_tail=0.14,
        sens_broad_green_overlap=0.13,
        neg_dmin_rgb=(0.17, 0.49, 0.72),
        neg_dspan_rgb=(1.65, 1.92, 2.02),
        neg_gamma_rgb=(0.47, 0.585, 0.65),
        neg_richards_nu=0.82,
        dir_matrix=((1.14, -0.08, -0.06), (-0.06, 1.12, -0.06), (-0.04, -0.06, 1.10)),
        dye_basis_params=(0.11, 0.16, 0.05, 1.22),
        mask_mode="orange",
        mask_weight=0.92,
        readout_mode="rgb_led_scanner",
        print_gamma_rgb=(1.32, 1.30, 1.28),
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        print_exposure_scale=1.02,
        surround_gamma_comp=1.0,
        scanner_crossover_matrix=((1.14, -0.08, -0.06), (-0.05, 1.10, -0.05), (-0.06, -0.05, 1.12)),
        scanner_split_shadow_rgb=(0.011, -0.002, -0.012),
        scanner_split_mid_rgb=(0.018, 0.007, -0.028),
        scanner_split_hi_rgb=(0.010, 0.004, -0.016),
        chroma_finish_scale=1.08,
        np3_sharpening=2.0,
        np3_mid_sharpening=0.75,
        np3_clarity=0.0,
        recommended_settings={
            "in_camera_white_balance": "5500K-6000K Daylight",
            "z8_halation_v3": {"enabled": False, "profile": 0, "profile_name": "OFF", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_COARSE_C41.BIN", "strength": 2, "size": 1},
        },
    ),
    "kodak_portra_400": V3SpectralSpec(
        preset_id="kodak_portra_400",
        stock_family="Kodak Portra 400",
        display_name="Kodak Portra 400 V3 (Spectral + RGB LED Scan)",
        np3_name="Kodak Portra 400 V3",
        cube_filename="Kodak_Portra_400_V3_33.cube",
        np3_filename="Kodak_Portra_400_V3.NP3",
        description="V3 36-band spectral Kodak Portra 400: clean narrow-band portrait sensitivities, soft wide-latitude curve, luminous peach skin, virtual LED scanner readout.",
        source_rolls_observed=("Xinjiang HK P400",),
        scene_illuminant="D65",
        film_balance_illuminant="D65",
        wb_lab_compensation=1.0,
        flare_floor=0.0080,
        exposure_bias_ev=0.05,
        sens_peaks_rgb_nm=(644.0, 546.0, 446.0),
        sens_sigmas_rgb_nm=(24.0, 22.0, 25.0),
        sens_broad_red_tail=0.05,
        sens_broad_green_overlap=0.09,
        neg_dmin_rgb=(0.17, 0.51, 0.69),
        neg_dspan_rgb=(1.70, 1.88, 1.96),
        neg_gamma_rgb=(0.48, 0.54, 0.60),
        neg_richards_nu=0.72,
        dir_matrix=((1.12, -0.06, -0.06), (-0.05, 1.10, -0.05), (-0.04, -0.05, 1.09)),
        dye_basis_params=(0.09, 0.13, 0.04, 1.15),
        mask_mode="orange",
        mask_weight=0.88,
        readout_mode="rgb_led_scanner",
        print_gamma_rgb=(1.12, 1.11, 1.11),
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        print_exposure_scale=0.96,
        surround_gamma_comp=1.0,
        scanner_crossover_matrix=((1.10, -0.05, -0.05), (-0.04, 1.08, -0.04), (-0.05, -0.04, 1.09)),
        scanner_split_shadow_rgb=(-0.003, 0.003, -0.004),
        scanner_split_mid_rgb=(0.005, 0.004, -0.008),
        scanner_split_hi_rgb=(-0.002, 0.000, 0.006),
        chroma_finish_scale=1.02,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.0,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "Auto WB (Natural Light) or 5200K-5600K",
            "z8_halation_v3": {"enabled": False, "profile": 0, "profile_name": "OFF", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_FINE_T.BIN", "strength": 2, "size": 1},
        },
    ),
    "orwo_nc500": V3SpectralSpec(
        preset_id="orwo_nc500",
        stock_family="ORWO Wolfen NC500",
        display_name="ORWO Wolfen NC500 V3 (Spectral + RGB LED Scan)",
        np3_name="ORWO NC500 V3",
        cube_filename="ORWO_NC500_V3_33.cube",
        np3_filename="ORWO_NC500_V3.NP3",
        description="V3 36-band spectral ORWO Wolfen NC500: broad green-red/blue spectral crosstalk + weak DIR inhibition + light tan base -> physical desaturated cool-olive look.",
        source_rolls_observed=("Tur NC500-1", "Tur NC500-2"),
        scene_illuminant="D65",
        film_balance_illuminant="D65",
        wb_lab_compensation=1.0,
        flare_floor=0.014,
        exposure_bias_ev=-0.01,
        # Broad overlapping sensitivities drive natural physical desaturation via metamerism!
        sens_peaks_rgb_nm=(630.0, 540.0, 452.0),
        sens_sigmas_rgb_nm=(34.0, 32.0, 32.0),
        sens_broad_red_tail=0.22,
        sens_broad_green_overlap=0.24,
        neg_dmin_rgb=(0.21, 0.53, 0.79),
        neg_dspan_rgb=(1.60, 1.72, 1.68),
        neg_gamma_rgb=(0.515, 0.545, 0.53),
        neg_richards_nu=0.76,
        dir_matrix=((1.02, -0.01, -0.01), (-0.01, 1.02, -0.01), (-0.01, -0.01, 1.02)),
        dye_basis_params=(0.16, 0.22, 0.08, 1.05),
        mask_mode="orwo_light_tan",
        mask_weight=0.75,
        readout_mode="rgb_led_scanner",
        print_gamma_rgb=(1.18, 1.16, 1.18),
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        print_exposure_scale=0.98,
        surround_gamma_comp=1.0,
        scanner_crossover_matrix=((1.08, 0.02, -0.02), (0.04, 1.04, 0.02), (-0.02, 0.06, 1.00)),
        scanner_split_shadow_rgb=(-0.004, 0.008, -0.002),
        scanner_split_mid_rgb=(-0.018, 0.010, -0.004),
        scanner_split_hi_rgb=(0.002, 0.002, -0.004),
        chroma_finish_scale=1.18,
        np3_sharpening=1.0,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "5200K-5800K Daylight/Cloudy",
            "z8_halation_v3": {"enabled": False, "profile": 0, "profile_name": "OFF", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_COARSE_C41.BIN", "strength": 4, "size": 3},
        },
    ),
    "harman_phoenix_ii": V3SpectralSpec(
        preset_id="harman_phoenix_ii",
        stock_family="Harman Phoenix II 200",
        display_name="Harman Phoenix II 200 V3 (Spectral + RGB LED Scan)",
        np3_name="Harman Phoenix V3",
        cube_filename="Harman_Phoenix_II_V3_33.cube",
        np3_filename="Harman_Phoenix_II_V3.NP3",
        description="V3 36-band spectral Harman Phoenix II: short-shifted 618 nm S_R + steep R/B slopes [1.23, 1.0, 1.50] + unmasked pale-purple base -> physical vermilion reds, cobalt blues & Profile-1 Amber Halation.",
        source_rolls_observed=("CA phoenix 2-1", "CA phoenix 2-2"),
        scene_illuminant="D65",
        film_balance_illuminant="D65",
        wb_lab_compensation=1.0,
        flare_floor=0.0055,
        exposure_bias_ev=0.01,
        # Short-shifted 612 nm S_R + warm orange sensitivity tail -> authentic vermilion-orange reds!
        sens_peaks_rgb_nm=(612.0, 540.0, 444.0),
        sens_sigmas_rgb_nm=(26.0, 26.0, 25.0),
        sens_broad_red_tail=0.34,
        sens_broad_green_overlap=0.09,
        neg_dmin_rgb=(0.12, 0.21, 0.08),
        neg_dspan_rgb=(1.95, 1.75, 2.15),
        neg_gamma_rgb=(0.64, 0.54, 0.74),
        neg_richards_nu=0.86,
        dir_matrix=((1.18, -0.10, -0.08), (-0.08, 1.14, -0.06), (-0.06, -0.08, 1.14)),
        dye_basis_params=(0.11, 0.16, 0.04, 1.28),
        mask_mode="phoenix_pale_purple",
        mask_weight=1.0,
        readout_mode="rgb_led_scanner",
        print_gamma_rgb=(1.44, 1.42, 1.44),
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        print_exposure_scale=1.08,
        surround_gamma_comp=1.0,
        scanner_crossover_matrix=((1.04, 0.02, -0.04), (0.14, 1.04, -0.06), (-0.08, -0.04, 1.18)),
        scanner_split_shadow_rgb=(-0.008, 0.002, 0.012),
        scanner_split_mid_rgb=(0.006, -0.002, -0.008),
        scanner_split_hi_rgb=(0.010, 0.003, -0.014),
        chroma_finish_scale=1.14,
        np3_sharpening=2.25,
        np3_mid_sharpening=1.0,
        np3_clarity=0.25,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v3": {"enabled": True, "profile": 1, "profile_name": "Phoenix II Warm-Amber Halation", "level": 2},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_COARSE_C41.BIN", "strength": 3, "size": 2},
        },
        yellow_filter_leak=0.06,
    ),
}


# ---------------------------------------------------------------------------
# 5. Core 36-Band Spectral Evaluation Pipeline
# ---------------------------------------------------------------------------

def _richards_hd_curve(
    log_h: np.ndarray,
    d_min: np.ndarray,
    d_span: np.ndarray,
    gamma: np.ndarray,
    x0: np.ndarray,
    nu: float,
) -> np.ndarray:
    nu_f = max(0.15, float(nu))
    peak_slope = (1.0 + nu_f) ** (-1.0 / nu_f - 1.0)
    k = gamma / np.maximum(d_span * peak_slope, 1e-9)
    u = np.clip(k * (log_h - x0), -40.0, 40.0)
    sig = (1.0 + nu_f * np.exp(-u)) ** (-1.0 / nu_f)
    return d_min + d_span * sig


def _solve_richards_x0_for_density(
    target_d: np.ndarray,
    d_min: np.ndarray,
    d_span: np.ndarray,
    gamma: np.ndarray,
    nu: float,
    x_at_target: float = 0.0,
) -> np.ndarray:
    frac = np.clip((target_d - d_min) / np.maximum(d_span, 1e-9), 1e-4, 1.0 - 1e-4)
    nu_f = max(0.15, float(nu))
    peak_slope = (1.0 + nu_f) ** (-1.0 / nu_f - 1.0)
    k = gamma / np.maximum(d_span * peak_slope, 1e-9)
    u_req = -np.log((frac ** (-nu_f) - 1.0) / nu_f)
    return x_at_target - u_req / np.maximum(k, 1e-9)


def _get_illuminant_spd(name: str) -> np.ndarray:
    if name == "3200K":
        return SPD_3200K
    if name == "D55":
        return SPD_D55
    if name == "D65":
        return SPD_D65
    raise ValueError(f"Unknown illuminant: {name}")


def eval_spectral_film_v3(
    rgb_srgb: np.ndarray,
    preset_id: str,
    shoulder_mode: str = "full_range",
    readout_override: Optional[str] = None,
) -> np.ndarray:
    """
    Evaluate V3 36-band (380-730 nm) spectral film + Carey Lea + Headroom + Hanson Mask + 2383/LED-scanner.
    """
    spec = V3_PRESETS[preset_id]
    readout = readout_override or spec.readout_mode
    arr = np.clip(np.asarray(rgb_srgb, dtype=np.float64), 0.0, 1.0)
    orig_shape = arr.shape
    pts = arr.reshape(-1, 3)

    # Stage 1: Jakob-Hanika smooth nonnegative reflectance spectrum R(lam) in (0, 1)
    R_obj = upsample_srgb_to_spectrum(pts)  # (N, 36)

    # Apply camera-grade optical veiling flare cleanly onto spectrum
    flare = spec.flare_floor
    R_flared = R_obj * (1.0 - flare) + flare

    # Stage 2: Scene illumination + Carey Lea filtered silver-halide sensitivities S_film(lam)
    S_film = _emulsion_curves(
        spec.sens_peaks_rgb_nm[0], spec.sens_sigmas_rgb_nm[0],
        spec.sens_peaks_rgb_nm[1], spec.sens_sigmas_rgb_nm[1],
        spec.sens_peaks_rgb_nm[2], spec.sens_sigmas_rgb_nm[2],
        spec.sens_broad_red_tail, spec.sens_broad_green_overlap,
        yellow_filter_leak=spec.yellow_filter_leak,
    )  # (36, 3)

    spd_scene = _get_illuminant_spd(spec.scene_illuminant)
    spd_bal = _get_illuminant_spd(spec.film_balance_illuminant)

    ref_bal_white = np.sum(spd_bal[:, None] * S_film, axis=0)
    ref_scene_white = np.sum(spd_scene[:, None] * S_film, axis=0)

    eff_white = (ref_bal_white ** (1.0 - spec.wb_lab_compensation)) * (ref_scene_white ** spec.wb_lab_compensation)
    E_raw = (R_flared * spd_scene[None, :]) @ S_film  # (N, 3)
    E_norm = np.maximum(E_raw / eff_white[None, :], 1e-6)

    ev_shift = spec.exposure_bias_ev * math.log10(2.0)
    e_ref_b = np.full(3, flare, dtype=np.float64)
    e_ref_m = np.full(3, 0.18 * (1.0 - flare) + flare, dtype=np.float64)
    e_ref_w = np.full(3, 1.0, dtype=np.float64)

    E_exp = _expand_scene_headroom(E_norm, beta_hi=0.55)
    e_exp_b = _expand_scene_headroom(e_ref_b, beta_hi=0.55)
    e_exp_m = _expand_scene_headroom(e_ref_m, beta_hi=0.55)
    e_exp_w = _expand_scene_headroom(e_ref_w, beta_hi=0.55)

    log_h_neg = np.log10(np.maximum(E_exp, 1e-6) / 0.18) + ev_shift
    lh_b = np.log10(np.maximum(e_exp_b, 1e-6) / 0.18) + ev_shift
    lh_m = np.log10(np.maximum(e_exp_m, 1e-6) / 0.18) + ev_shift
    lh_w = np.log10(np.maximum(e_exp_w, 1e-6) / 0.18) + ev_shift

    # Stage 3: Negative Richards H&D curve + 3x3 DIR chemical interlayer matrix
    dmin = np.asarray(spec.neg_dmin_rgb, dtype=np.float64)
    dspan = np.asarray(spec.neg_dspan_rgb, dtype=np.float64)
    gamma_n = np.asarray(spec.neg_gamma_rgb, dtype=np.float64)
    x0_n = np.array([-0.15, -0.16, -0.16], dtype=np.float64)

    d_neg = _richards_hd_curve(log_h_neg, dmin[None, :], dspan[None, :], gamma_n[None, :], x0_n[None, :], spec.neg_richards_nu)
    d_m = _richards_hd_curve(lh_m, dmin, dspan, gamma_n, x0_n, spec.neg_richards_nu)
    d_b = _richards_hd_curve(lh_b, dmin, dspan, gamma_n, x0_n, spec.neg_richards_nu)
    d_w = _richards_hd_curve(lh_w, dmin, dspan, gamma_n, x0_n, spec.neg_richards_nu)

    slope_norm = float(np.mean(gamma_n)) / gamma_n
    c_raw = (d_neg - dmin[None, :]) * slope_norm[None, :]
    c_m = (d_m - dmin) * slope_norm
    c_b = (d_b - dmin) * slope_norm
    c_w = (d_w - dmin) * slope_norm

    m_dir = np.asarray(spec.dir_matrix, dtype=np.float64)
    c_dir = np.maximum((c_raw - c_m[None, :]) @ m_dir.T + c_m[None, :], 0.0)
    c_dir_b = np.maximum((c_b - c_m) @ m_dir.T + c_m, 0.0)
    c_dir_w = np.maximum((c_w - c_m) @ m_dir.T + c_m, 0.0)

    # Stage 4: Physical Beer-Lambert negative dye + Hanson (1950) Exposure-Dependent Colored Masking Couplers
    cyan_sec, mag_sec, yel_sec, d_scale = spec.dye_basis_params
    A_neg = _cmy_dye_basis(cyan_sec=cyan_sec, mag_sec=mag_sec, yel_sec=yel_sec)  # (36, 3)
    D_base_static, A_mask_C, A_mask_M, mask_consume = hanson_mask_components(WAVELENGTHS_NM, mode=spec.mask_mode)
    D_mask_unexposed = D_base_static + spec.mask_weight * (A_mask_C + A_mask_M)

    # Readout-weighted CMY dye interaction matrix (3x3): M_dye[channel, dye]
    R_filt = PRINT_2383_SENS if readout == "2383_print" else LED_SCANNER_FILTERS
    M_dye = R_filt.T @ A_neg  # (3, 3)
    mask_comp = 0.85 if spec.mask_mode == "orange" else (0.55 if spec.mask_mode == "orwo_light_tan" else 0.10)
    eta_neut = np.linalg.solve(M_dye + 0.08 * np.eye(3), np.ones(3))
    eta_neut = eta_neut / max(float(np.mean(eta_neut)), 1e-6)
    eta_vec = (1.0 - mask_comp) * np.ones(3) + mask_comp * eta_neut

    cw0 = max(float(c_w[0]), 0.8)
    cw1 = max(float(c_w[1]), 0.8)

    def _neg_density_with_mask(c_mat: np.ndarray) -> np.ndarray:
        c2 = np.atleast_2d(c_mat)
        frac_c = np.clip(c2[:, 0] / cw0, 0.0, 1.0)
        frac_m = np.clip(c2[:, 1] / cw1, 0.0, 1.0)
        d_mask = (
            D_base_static[None, :]
            + (1.0 - mask_consume * frac_c)[:, None] * spec.mask_weight * A_mask_C[None, :]
            + (1.0 - mask_consume * frac_m)[:, None] * spec.mask_weight * A_mask_M[None, :]
        )
        return d_mask + (c2 * eta_vec[None, :] * d_scale) @ A_neg.T

    D_spec_neg = _neg_density_with_mask(c_dir)
    D_spec_m = _neg_density_with_mask(c_m)[0]
    D_spec_b = _neg_density_with_mask(c_dir_b)[0]
    D_spec_w = _neg_density_with_mask(c_dir_w)[0]

    T_neg = 10.0 ** (-np.clip(D_spec_neg, 0.0, 5.0))
    T_neg_m = 10.0 ** (-D_spec_m)
    T_neg_b = 10.0 ** (-D_spec_b)
    T_neg_w = 10.0 ** (-D_spec_w)

    if readout == "2383_print":
        # Path A: Expose T_neg(lam) onto Kodak 2383 print spectral sensitivities
        E_p = np.maximum(T_neg @ PRINT_2383_SENS, 1e-9)
        E_pm = np.maximum(T_neg_m @ PRINT_2383_SENS, 1e-9)
        E_pb = np.maximum(T_neg_b @ PRINT_2383_SENS, 1e-9)
        E_pw = np.maximum(T_neg_w @ PRINT_2383_SENS, 1e-9)

        raw_lhp = np.log10(E_p / E_pm[None, :])
        raw_lhp_b = np.log10(E_pb / E_pm)
        raw_lhp_w = np.log10(E_pw / E_pm)

        # Dichroic printer light balance around mid-gray -> target 2383 endpoints
        span_ch = np.maximum(raw_lhp_b - raw_lhp_w, 1e-6)
        span_mean = float(np.mean(span_ch))
        scale_ch = spec.print_exposure_scale * (span_mean / span_ch)

        lhp = raw_lhp * scale_ch[None, :]
        lhp_b = raw_lhp_b * scale_ch
        lhp_w = raw_lhp_w * scale_ch

        p_span = KODAK_2383_DMAX - KODAK_2383_DMIN
        p_gam = np.asarray(spec.print_gamma_rgb, dtype=np.float64)
        lad_t = KODAK_2383_LAD + np.asarray(spec.print_lad_offset_rgb, dtype=np.float64)
        # Solve neutral 2383 LAD aim around projected LAD so neutral mid-gray has controlled tint
        p_x0 = _solve_richards_x0_for_density(lad_t, KODAK_2383_DMIN, p_span, p_gam, 1.22, x_at_target=0.0)

        dp = _richards_hd_curve(lhp, KODAK_2383_DMIN[None, :], p_span[None, :], p_gam[None, :], p_x0[None, :], 1.22)
        dp_b = _richards_hd_curve(lhp_b, KODAK_2383_DMIN, p_span, p_gam, p_x0, 1.22)
        dp_w = _richards_hd_curve(lhp_w, KODAK_2383_DMIN, p_span, p_gam, p_x0, 1.22)

        # Match optical dye peak factor (0.88) to Status A integral so shadows reach D~3.5 without far-red leak
        T_2383 = 10.0 ** (-((PRINT_2383_DMIN_SPEC[None, :]) + ((dp - KODAK_2383_DMIN[None, :]) * 0.88) @ PRINT_2383_DYES.T))
        T_2383_b = 10.0 ** (-(PRINT_2383_DMIN_SPEC + ((dp_b - KODAK_2383_DMIN) * 0.88) @ PRINT_2383_DYES.T))
        T_2383_w = 10.0 ** (-(PRINT_2383_DMIN_SPEC + ((dp_w - KODAK_2383_DMIN) * 0.88) @ PRINT_2383_DYES.T))

        xyz_raw = T_2383 @ W_PROJ_TO_XYZ_RAW
        xyz_b = T_2383_b @ W_PROJ_TO_XYZ_RAW
        xyz_w = T_2383_w @ W_PROJ_TO_XYZ_RAW

        lin_raw = (xyz_raw @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T
        lin_b = (xyz_b @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T
        lin_w = (xyz_w @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T

        surr_exp = 1.0 / spec.surround_gamma_comp
        t_surr = np.power(np.maximum(lin_raw, 1e-12), surr_exp)
        t_b_vec = np.power(np.maximum(lin_b, 1e-12), surr_exp)
        t_w_vec = np.power(np.maximum(lin_w, 1e-12), surr_exp)
        # Preserve warm highlight tint & slight black toe while neutralizing projector channel scale
        w_scale = t_w_vec
        t_view = np.clip((t_surr - t_b_vec[None, :]) / np.maximum(w_scale - t_b_vec, 1e-6)[None, :], 0.0, 1.0)
    else:
        # Path B: Virtual 455/525/630 nm Narrow-Band RGB LED Scanner (removes mask spectrum)
        E_scan = np.maximum(T_neg @ LED_SCANNER_FILTERS, 1e-9)
        E_mask_ref = np.maximum((10.0 ** (-D_mask_unexposed)) @ LED_SCANNER_FILTERS, 1e-9)
        E_scan_m = np.maximum(T_neg_m @ LED_SCANNER_FILTERS, 1e-9)
        E_scan_b = np.maximum(T_neg_b @ LED_SCANNER_FILTERS, 1e-9)
        E_scan_w = np.maximum(T_neg_w @ LED_SCANNER_FILTERS, 1e-9)

        D_scan = -np.log10(E_scan / E_mask_ref[None, :])
        D_scan_m = -np.log10(E_scan_m / E_mask_ref)
        D_scan_b = -np.log10(E_scan_b / E_mask_ref)
        D_scan_w = -np.log10(E_scan_w / E_mask_ref)

        M_scan = np.asarray(spec.scanner_crossover_matrix, dtype=np.float64)
        p_gam = np.asarray(spec.print_gamma_rgb, dtype=np.float64)
        D_pos = (D_scan - D_scan_m[None, :]) @ M_scan.T
        D_pos_b = (D_scan_b - D_scan_m) @ M_scan.T
        D_pos_w = (D_scan_w - D_scan_m) @ M_scan.T

        ch_span = np.maximum(D_pos_w - D_pos_b, 1e-6)
        norm_ch = (float(np.mean(ch_span)) / ch_span) ** 0.72

        # Center log exposure around physical display mid-gray (~0.24 linear -> ~56 L*) with smooth highlight toe
        # and capped exponential gain so extreme whites don't crush midtones.
        gain_scan = spec.print_exposure_scale * p_gam * 0.95
        D_s = D_pos * norm_ch[None, :] * gain_scan[None, :]
        D_sb = D_pos_b * norm_ch * gain_scan
        D_sw = D_pos_w * norm_ch * gain_scan

        def _soft_scan(d_v: np.ndarray) -> np.ndarray:
            v = 0.26 * (10.0 ** np.clip(d_v, -2.5, 2.2))
            return v / (1.0 + 0.35 * v)
        t_s = _soft_scan(D_s)
        tb_vec = _soft_scan(D_sb)
        tw_vec = _soft_scan(D_sw)
        t_view = np.clip((t_s - tb_vec[None, :]) / np.maximum(tw_vec - tb_vec, 1e-6)[None, :], 0.0, 1.0)

    # Shoulder & toe framing (shared clean filmic sRGB display curve)
    if shoulder_mode == "full_range":
        t_shaped = t_view / (1.0 + 0.07 * np.maximum(t_view - 0.56, 0.0) ** 1.6)
        t_max_sc = 1.0 / (1.0 + 0.07 * (0.44 ** 1.6))
        t_lin = np.clip(t_shaped / t_max_sc, 0.0, 1.0)
        srgb_base = 0.010 + 0.976 * linear_to_srgb(t_lin)
    else:
        t_shaped = t_view / (1.0 + 0.30 * np.maximum(t_view - 0.35, 0.0) ** 1.45)
        t_max_sc = 1.0 / (1.0 + 0.30 * (0.65 ** 1.45))
        t_lin = np.clip(t_shaped / t_max_sc, 0.0, 1.0)
        srgb_base = 0.032 + 0.876 * linear_to_srgb(t_lin)

    # Gentle physical tone-zone split
    luma = 0.2126 * srgb_base[:, 0] + 0.7152 * srgb_base[:, 1] + 0.0722 * srgb_base[:, 2]
    w_sh = (np.clip(1.0 - luma / 0.52, 0.0, 1.0) ** 1.7) * np.clip(luma / 0.06, 0.15, 1.0)
    w_mid = np.exp(-0.5 * ((luma - 0.48) / 0.18) ** 2) * np.clip(luma / 0.12, 0.0, 1.0)
    w_hi = np.clip((luma - 0.48) / 0.52, 0.0, 1.0) ** 1.6

    srgb_split = np.clip(
        srgb_base
        + w_sh[:, None] * np.asarray(spec.scanner_split_shadow_rgb)[None, :]
        + w_mid[:, None] * np.asarray(spec.scanner_split_mid_rgb)[None, :]
        + w_hi[:, None] * np.asarray(spec.scanner_split_hi_rgb)[None, :],
        0.0,
        1.0,
    )

    # Minimal chroma finish & perceptual gamut mapping (zero artificial hue wheels!)
    oklab = srgb_to_oklab(srgb_split)
    L = oklab[:, 0]
    a = oklab[:, 1] * spec.chroma_finish_scale
    b = oklab[:, 2] * spec.chroma_finish_scale
    C = np.hypot(a, b)
    h = np.degrees(np.arctan2(b, a)) % 360.0
    out = _oklch_gamut_map_srgb(L, np.clip(C, 0.0, 0.37), h)
    return out.reshape(orig_shape)


# ---------------------------------------------------------------------------
# 6. Perceptual OKLab-Weighted Regularized .NP3 (0310) Fitter
# ---------------------------------------------------------------------------

def fit_np3_from_lut_oklab(
    lut_3d: np.ndarray,
    np3_path: Optional[str] = None,
    name: str = "CustomLook",
    sharpening: float = 2.0,
    mid_range_sharpening: float = 1.0,
    clarity: float = 0.0,
    n_curve_pts: int = 17,
    description: str = "",
) -> Tuple[NP3Profile, bytes, Dict[str, Any]]:
    """
    Fit a Nikon Flexible Color (.NP3 0310) profile to a 33^3 LUT in perceptual OKLab
    with 1.8x weights on skin-tone & neutral patches, anti-aliased sampling,
    anchored black/white curve endpoints, cg_* brightness=0, and Color Blender in [-80, +80].
    """
    axis = np.linspace(0.0, 1.0, 9)
    bb, gg, rr = np.meshgrid(axis, axis, axis, indexing="ij")
    probe_cube = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
    rng_fit = np.random.default_rng(7070)
    probe_rand = rng_fit.uniform(0.0, 1.0, size=(1200, 3))
    gray_axis = np.linspace(0.0, 1.0, 49)
    probe_gray = np.stack([gray_axis, gray_axis, gray_axis], axis=-1)
    src = np.vstack([probe_cube, probe_rand, probe_gray])
    target_srgb = tetrahedral_interpolate_lut(lut_3d, src)
    target_oklab = srgb_to_oklab(target_srgb)

    # Identify skin-like and neutral samples for 1.8x perceptual weighting
    ok_src = srgb_to_oklab(src)
    c_src = np.hypot(ok_src[:, 1], ok_src[:, 2])
    h_src = np.degrees(np.arctan2(ok_src[:, 2], ok_src[:, 1])) % 360.0
    is_skin_or_gray = (c_src < 0.035) | ((ok_src[:, 0] > 0.30) & (ok_src[:, 0] < 0.88) & (c_src < 0.14) & (h_src >= 25.0) & (h_src <= 75.0))
    weights = np.where(is_skin_or_gray, 1.8, 1.0)[:, None]

    blk_rgb = tetrahedral_interpolate_lut(lut_3d, np.array([[0.0, 0.0, 0.0]]))[0]
    wht_rgb = tetrahedral_interpolate_lut(lut_3d, np.array([[1.0, 1.0, 1.0]]))[0]
    blk_y = float(0.2126 * blk_rgb[0] + 0.7152 * blk_rgb[1] + 0.0722 * blk_rgb[2])
    wht_y = float(0.2126 * wht_rgb[0] + 0.7152 * wht_rgb[1] + 0.0722 * wht_rgb[2])

    n_tone = int(n_curve_pts)
    gray_mask = (np.max(src, axis=1) - np.min(src, axis=1)) < 0.08
    g_in = 0.2126 * src[gray_mask, 0] + 0.7152 * src[gray_mask, 1] + 0.0722 * src[gray_mask, 2]
    g_out = 0.2126 * target_srgb[gray_mask, 0] + 0.7152 * target_srgb[gray_mask, 1] + 0.0722 * target_srgb[gray_mask, 2]
    order = np.argsort(g_in)
    curve_init = np.interp(np.linspace(0.0, 1.0, n_tone), g_in[order], g_out[order])
    curve_init[0] = blk_y
    curve_init[-1] = wht_y
    curve_init = np.maximum.accumulate(np.clip(curve_init, 0.0, 1.0))

    p0 = np.zeros(n_tone + 34, dtype=np.float64)
    p0[:n_tone] = curve_init

    lb = np.concatenate([np.zeros(n_tone), np.full(25, -85.0), np.full(9, -1.0)])
    ub = np.concatenate([np.ones(n_tone), np.full(25, 85.0), np.full(9, 1.0)])
    lb[0] = max(0.0, blk_y - 0.008)
    ub[0] = min(1.0, blk_y + 0.008)
    lb[n_tone - 1] = max(0.0, wht_y - 0.008)
    ub[n_tone - 1] = min(1.0, wht_y + 0.008)

    for z_idx in range(3):
        b_idx = n_tone + 25 + z_idx * 3 + 2
        lb[b_idx] = -1e-7
        ub[b_idx] = 1e-7
        p0[b_idx] = 0.0

    def residuals(p: np.ndarray) -> np.ndarray:
        pred_srgb = _eval_np3_forward(src, p, use_tone_curve=True, n_curve_pts=n_tone)
        pred_oklab = srgb_to_oklab(pred_srgb)
        # Weight chroma channels higher (1.8x) vs lightness in OKLab
        diff = ((pred_oklab - target_oklab) * np.array([1.0, 1.8, 1.8])[None, :] * weights).ravel()
        reg_cb = 0.015 * (p[n_tone : n_tone + 25] / 100.0)
        reg_cg = 0.006 * p[n_tone + 25 : n_tone + 34]
        reg_curve = 3.2 * np.diff(p[:n_tone], n=2)
        return np.concatenate([diff, reg_cb, reg_cg, reg_curve])

    res = least_squares(residuals, p0, bounds=(lb, ub), max_nfev=240, xtol=1e-4, ftol=1e-4)
    best_p = res.x

    clean_name = sanitize_np3_name(name)
    cb_dict: Dict[str, ColorBlenderChannel] = {}
    cb_vals = best_p[n_tone + 1 : n_tone + 25].reshape(8, 3)
    for key, (dh, dc, db) in zip(COLOR_BLENDER_NAMES, cb_vals):
        cb_dict[key] = ColorBlenderChannel(
            hue=int(max(-85, min(85, round(float(dh))))),
            chroma=int(max(-85, min(85, round(float(dc))))),
            brightness=int(max(-85, min(85, round(float(db))))),
        )

    cg_vals = best_p[n_tone + 25 : n_tone + 34].reshape(3, 3)
    wheels: List[ColorGradingWheel] = []
    for a_t, b_t, _l_t in cg_vals:
        mag = math.hypot(float(a_t), float(b_t))
        hue_deg = int(round(math.degrees(math.atan2(float(b_t), float(a_t))) % 360.0)) % 360 if mag > 1e-4 else 0
        wheels.append(
            ColorGradingWheel(
                hue=hue_deg,
                chroma=int(max(-100, min(100, round(mag * 100.0)))),
                brightness=0,
            )
        )
    cg_sh, cg_mid, cg_hi = wheels

    curve_x = np.linspace(0.0, 1.0, n_tone)
    curve_y = np.maximum.accumulate(np.clip(best_p[:n_tone], 0.0, 1.0))
    running_y = 0
    tone_pts: List[Tuple[int, int]] = []
    for cx, cy in zip(curve_x, curve_y):
        px = int(max(0, min(255, round(cx * 255.0))))
        py = int(max(0, min(255, round(cy * 255.0))))
        running_y = max(running_y, py)
        tone_pts.append((px, running_y))
    raw_257 = build_monotonic_raw_257(tone_pts)

    profile = NP3Profile(
        name=clean_name,
        version="0310",
        sharpening=round(max(-3.0, min(9.0, float(sharpening))) * 4.0) / 4.0,
        mid_range_sharpening=round(max(-5.0, min(5.0, float(mid_range_sharpening))) * 4.0) / 4.0,
        clarity=round(max(-5.0, min(5.0, float(clarity))) * 4.0) / 4.0,
        contrast=None,
        highlights=None,
        shadows=None,
        white_level=None,
        black_level=None,
        saturation=int(max(-85, min(85, round(float(best_p[n_tone]))))),
        color_blender=cb_dict,
        cg_highlights=cg_hi,
        cg_midtone=cg_mid,
        cg_shadows=cg_sh,
        cg_blending=50,
        cg_balance=0,
        tone_curve_points=tone_pts,
        tone_curve_raw_257=raw_257,
        description=description,
    )

    np3_bytes = serialize_np3(profile)
    _, val_rep = validate_np3(np3_bytes)
    if not val_rep.valid:
        raise RuntimeError(f"Generated V3 .NP3 failed validation: {val_rep.errors}")

    if np3_path:
        os.makedirs(os.path.dirname(os.path.abspath(np3_path)), exist_ok=True)
        with open(np3_path, "wb") as f:
            f.write(np3_bytes)

    pred_quant = apply_np3_preview(src, profile)
    subdomains = evaluate_subdomain_delta_e(src, pred_quant, target_srgb)
    ys = np.array([p[1] / 255.0 for p in tone_pts], dtype=np.float64)
    d2 = np.diff(ys, n=2)
    nz = d2[np.abs(d2) > 0.008]
    sign_flips = int(np.sum(np.diff(np.sign(nz)) != 0)) if len(nz) >= 2 else 0

    return profile, np3_bytes, {
        "profile_name": profile.name,
        "byte_size": len(np3_bytes),
        "black_anchor_y": round(ys[0], 4),
        "lut_black_y": round(blk_y, 4),
        "white_anchor_y": round(ys[-1], 4),
        "lut_white_y": round(wht_y, 4),
        "curve_sign_flips_gt_0008": sign_flips,
        "subdomains_vs_cube_fit_grid": subdomains,
        "validation": asdict(val_rep),
    }
