#!/usr/bin/env python3
"""
V5 Anti-Banding 38-Band (380-750 nm) Published-Datasheet Spectral Film Engine
& Direct-Out Original Negative Suite (CC BY-NC-SA 4.0 + EXCEPTIONS.md).

Upgrades over V4:
  1. Smooth C-infinity Linear Wide-Gamut Soft Compression & Positive Floor:
       Eliminates the Kodak 2383 out-of-gamut `max(lin, 0)^(1/1.8) -> sRGB (~x^0.26)`
       derivative singularity that caused 9-13 ADU float64 jumps and 19-28 ADU NV16
       contour banding on skies, sunsets, and saturated neon gradients.
  2. Smooth C-infinity Negative DIR Softplus + Smooth Gamut Roll-Off:
       Keeps 33^3 .cube local Jacobian strictly smooth (<= 3.5 ADU/step across all ramps).
  3. Complete 17-Preset Suite Including 5 Direct-Out Original Negative Presets:
       - presets/ (9 main presets: 5 Kodak 2383 cinema prints + 4 C-41 stills)
       - presets-direct-negative/ (5 original-negative neutral LED-scan presets:
         CS800T Night/Day DirectNeg, Vision3 500T Night/Day DirectNeg, Vision3 250D DirectNeg)
       - presets-cinema/ (3 cinema-shoulder 2383 variants)
"""

from __future__ import annotations

import math
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares

import datasheet_curves as dc

_CALIBRATOR_DIR = str(Path(__file__).resolve().parents[2] / "calibrator")
if _CALIBRATOR_DIR not in sys.path:
    sys.path.insert(0, _CALIBRATOR_DIR)

from color_math import (  # noqa: E402
    _oklch_gamut_map_srgb,
    evaluate_subdomain_delta_e,
    linear_to_srgb,
    srgb_to_linear,
    srgb_to_oklab,
    tetrahedral_interpolate_lut,
)
from np3_format import (  # noqa: E402
    COLOR_BLENDER_NAMES,
    ColorBlenderChannel,
    ColorGradingWheel,
    NP3Profile,
    apply_np3_preview,
    build_monotonic_raw_257,
    sanitize_np3_name,
    serialize_np3,
    validate_np3,
    _eval_np3_forward,
)

# ---------------------------------------------------------------------------
# 1. 38-Band (380-750 nm) Colorimetry & Jakob-Hanika Spectral Upsampling
# ---------------------------------------------------------------------------

WAVELENGTHS_NM = dc.WAVELENGTHS_NM  # (38,) 380..750 nm step 10 nm
DLAM = 10.0

M_XYZ_TO_SRGB = np.array(
    [
        [3.2404542, -1.5371385, -0.4985314],
        [-0.9692660, 1.8760108, 0.0415560],
        [0.0556434, -0.2040259, 1.0572252],
    ],
    dtype=np.float64,
)
D65_WHITE_XYZ = np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)


def _asym_gauss(lam: np.ndarray, mu: float, tau1: float, tau2: float) -> np.ndarray:
    t = np.where(lam < mu, (lam - mu) * tau1, (lam - mu) * tau2)
    return np.exp(-0.5 * t * t)


def cie_1931_cmfs(lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    xb = (
        1.056 * _asym_gauss(lam, 599.8, 0.0264, 0.0323)
        + 0.362 * _asym_gauss(lam, 442.0, 0.0624, 0.0374)
        - 0.065 * _asym_gauss(lam, 501.1, 0.0490, 0.0382)
    )
    yb = 0.821 * _asym_gauss(lam, 568.8, 0.0213, 0.0247) + 0.286 * _asym_gauss(lam, 530.9, 0.0613, 0.0322)
    zb = 1.217 * _asym_gauss(lam, 437.0, 0.0845, 0.0278) + 0.681 * _asym_gauss(lam, 459.0, 0.0385, 0.0725)
    return np.stack([np.maximum(xb, 0.0), np.maximum(yb, 0.0), np.maximum(zb, 0.0)], axis=-1)


def planck_spd(temp_k: float, lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    c2 = 1.4388e7
    s = (560.0 / lam) ** 5 * (np.exp(c2 / (560.0 * temp_k)) - 1.0) / (np.exp(c2 / (lam * temp_k)) - 1.0)
    return s / max(float(np.mean(s)), 1e-9)


def cie_d_illuminant_spd(temp_k: float, lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    d65_tab = np.array(
        [
            49.98, 54.65, 82.75, 91.49, 93.43, 86.68, 104.86, 117.01, 117.81, 114.86,
            115.92, 108.81, 109.35, 107.80, 104.79, 107.69, 104.41, 104.05, 100.00, 96.33,
            95.79, 88.69, 90.01, 89.60, 87.70, 83.29, 83.70, 80.03, 80.21, 82.28,
            78.28, 69.72, 71.61, 74.35, 61.60, 69.89, 75.09, 63.59,
        ],
        dtype=np.float64,
    )
    if abs(temp_k - 6504.0) < 10.0:
        return d65_tab / np.mean(d65_tab)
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

_RAW_W_D65 = CMFS * SPD_D65[:, None]
_D65_SCALE = D65_WHITE_XYZ / np.sum(_RAW_W_D65, axis=0)
W_SPEC_TO_XYZ_D65 = _RAW_W_D65 * _D65_SCALE[None, :]
W_SPEC_TO_LINRGB_D65 = W_SPEC_TO_XYZ_D65 @ M_XYZ_TO_SRGB.T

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


W_PROJ_TO_XYZ_RAW = _RAW_W_PROJ / np.sum(_RAW_W_PROJ[:, 1])
M_BRADFORD_PROJ_TO_D65 = _bradford_matrix(_PROJ_WHITE_XYZ, D65_WHITE_XYZ)

_U_NORM = (WAVELENGTHS_NM - 565.0) / 185.0
_U_BASIS = np.stack([_U_NORM * _U_NORM, _U_NORM, np.ones_like(_U_NORM)], axis=-1)


def _eval_jakob_reflectance(coeffs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    p = coeffs @ _U_BASIS.T
    inv_sqrt = 1.0 / np.sqrt(1.0 + p * p)
    R = 0.5 + 0.5 * p * inv_sqrt
    dR_dp = 0.5 * (inv_sqrt ** 3)
    return R, dR_dp


_UPSAMPLE_CACHE: Dict[Tuple[int, int, float], Tuple[np.ndarray, np.ndarray]] = {}
T_LENS_UV = 1.0 / (1.0 + np.exp(-(WAVELENGTHS_NM - 415.0) / 4.5))


def upsample_srgb_to_spectrum(rgb_srgb: np.ndarray, n_iters: int = 30) -> np.ndarray:
    arr = np.clip(np.asarray(rgb_srgb, dtype=np.float64).reshape(-1, 3), 0.0, 1.0)
    if arr.shape[0] >= 1000 and n_iters == 30:
        key = (arr.shape[0], hash(arr.tobytes()[:256]), round(float(arr.sum()), 4))
        cached = _UPSAMPLE_CACHE.get(key)
        if cached is not None and np.array_equal(cached[0], arr):
            return cached[1]
    lin_raw = srgb_to_linear(arr)
    lin_fit = np.clip(np.sqrt(lin_raw * lin_raw + (2e-4) ** 2), 1e-5, 0.9999)

    y_init = np.clip(0.2126 * lin_fit[:, 0] + 0.7152 * lin_fit[:, 1] + 0.0722 * lin_fit[:, 2], 1e-4, 0.9996)
    c2_init = (2.0 * y_init - 1.0) / np.sqrt(np.maximum(4.0 * y_init * (1.0 - y_init), 1e-4))
    coeffs = np.zeros((arr.shape[0], 3), dtype=np.float64)
    coeffs[:, 2] = c2_init
    coeffs[:, 1] = np.clip((lin_fit[:, 0] - lin_fit[:, 2]) * 1.4, -2.5, 2.5)
    coeffs[:, 0] = np.clip((lin_fit[:, 0] + lin_fit[:, 2] - 2.0 * lin_fit[:, 1]) * 1.6, -2.5, 2.5)

    eye3 = np.eye(3, dtype=np.float64)[None, :, :]
    # Adaptive shadow Tikhonov regularization prevents Jakob-Hanika IR metamer flips
    # on deep saturated primaries (e.g. dark red neon R~0.07, G=B=0) without altering midtones.
    reg_vec = 2e-6 * np.exp(-y_init / 0.025) + 1e-8
    reg_mat = reg_vec[:, None, None] * eye3
    for it in range(n_iters):
        R, dR_dp = _eval_jakob_reflectance(coeffs)
        res = R @ W_SPEC_TO_LINRGB_D65 - lin_fit
        J = np.einsum("nl,lk,lm->nkm", dR_dp, W_SPEC_TO_LINRGB_D65, _U_BASIS)
        JT = np.swapaxes(J, 1, 2)
        H = JT @ J + reg_mat
        g = np.einsum("nkm,nm->nk", JT, res) + reg_vec[:, None] * coeffs
        step = np.linalg.solve(H, g[..., None])[..., 0]
        sn = np.linalg.norm(step, axis=1, keepdims=True)
        step = np.where(sn > 2.5, step * (2.5 / np.maximum(sn, 1e-9)), step)
        coeffs = np.clip(coeffs - step, -100.0, 100.0)

    R_final, _ = _eval_jakob_reflectance(coeffs)
    if arr.shape[0] >= 1000 and n_iters == 30 and len(_UPSAMPLE_CACHE) < 12:
        key = (arr.shape[0], hash(arr.tobytes()[:256]), round(float(arr.sum()), 4))
        _UPSAMPLE_CACHE[key] = (arr.copy(), R_final)
    return R_final


def spectrum_to_srgb_d65(R: np.ndarray) -> np.ndarray:
    lin = np.clip(R @ W_SPEC_TO_LINRGB_D65, 0.0, 1.0)
    return linear_to_srgb(lin)


# ---------------------------------------------------------------------------
# 2. Anti-Banding C-infinity Smooth Helpers & Physical Filters
# ---------------------------------------------------------------------------

def _softplus(x: np.ndarray, eps: float) -> np.ndarray:
    """Smooth C-infinity strictly positive replacement for max(x, 0) without upper clipping."""
    e = max(float(eps), 1e-12)
    z = np.asarray(x, dtype=np.float64) / e
    return e * np.where(z > 20.0, z, np.log1p(np.exp(np.clip(z, -40.0, 20.0))))


def _soft_compress_linear_gamut(
    lin: np.ndarray,
    margin: float = 0.014,
    soft_floor: float = 0.0045,
) -> np.ndarray:
    """
    Smooth C-infinity luminance-preserving linear gamut soft-compressor applied BEFORE
    surround gamma and sRGB OETF (lin^(1/1.8) -> x^0.454), eliminating the x^0.26
    infinite-derivative singularity where wide-gamut Kodak 2383 dyes cross sRGB = 0.
    """
    arr = np.atleast_2d(np.asarray(lin, dtype=np.float64))
    y_lum = _softplus(0.2126 * arr[:, 0] + 0.7152 * arr[:, 1] + 0.0722 * arr[:, 2], 0.004)
    # Numerically exact log-sum-exp smooth min across channels for arbitrarily large arr
    beta = 0.012
    m = np.min(arr, axis=1)
    min_c = m - beta * np.log(np.sum(np.exp(np.clip(-(arr - m[:, None]) / beta, -40.0, 0.0)), axis=1))
    deficit = _softplus(margin - min_c, 0.014)
    scale = y_lum / (y_lum + deficit + 1e-9)
    pulled = y_lum[:, None] + scale[:, None] * (arr - y_lum[:, None])
    return _softplus(pulled - soft_floor, soft_floor * 0.65) + soft_floor * 0.35


def _cmy_dye_basis_38(
    cyan_peak: float = 682.0,
    mag_peak: float = 542.0,
    yel_peak: float = 446.0,
    cyan_sec: float = 0.09,
    mag_sec: float = 0.14,
    yel_sec: float = 0.06,
) -> np.ndarray:
    lam = WAVELENGTHS_NM
    a_c = np.exp(-0.5 * ((lam - cyan_peak) / 44.0) ** 2) + cyan_sec * np.exp(-0.5 * ((lam - 455.0) / 55.0) ** 2)
    a_m = np.exp(-0.5 * ((lam - mag_peak) / 34.0) ** 2) + mag_sec * np.exp(-0.5 * ((lam - 438.0) / 36.0) ** 2)
    a_y = np.exp(-0.5 * ((lam - yel_peak) / 36.0) ** 2) + yel_sec * np.exp(-0.5 * ((lam - 515.0) / 28.0) ** 2)
    A = np.stack([a_c, a_m, a_y], axis=-1)
    return A / np.maximum(np.max(A, axis=0, keepdims=True), 1e-9)


def _led_scanner_filters_38(lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    sigma = 20.0 / 2.3548
    f_r = np.exp(-0.5 * ((lam - 630.0) / sigma) ** 2)
    f_g = np.exp(-0.5 * ((lam - 525.0) / sigma) ** 2)
    f_b = np.exp(-0.5 * ((lam - 455.0) / sigma) ** 2)
    F = np.stack([f_r, f_g, f_b], axis=-1)
    return F / np.sum(F, axis=0, keepdims=True)


def _status_m_filters_38(lam: np.ndarray = WAVELENGTHS_NM) -> np.ndarray:
    f_r = np.exp(-0.5 * ((lam - 645.0) / 14.0) ** 2)
    f_g = np.exp(-0.5 * ((lam - 540.0) / 15.0) ** 2)
    f_b = np.exp(-0.5 * ((lam - 445.0) / 16.0) ** 2)
    F = np.stack([f_r, f_g, f_b], axis=-1)
    return F / np.sum(F, axis=0, keepdims=True)


LED_SCANNER_FILTERS = _led_scanner_filters_38()
STATUS_M_FILTERS = _status_m_filters_38()

DYE_ORWO_NC500 = _cmy_dye_basis_38(cyan_peak=678.0, mag_peak=545.0, yel_peak=448.0, cyan_sec=0.14, mag_sec=0.18, yel_sec=0.07)
DYE_HARMAN_PHOENIX_II = _cmy_dye_basis_38(cyan_peak=672.0, mag_peak=544.0, yel_peak=446.0, cyan_sec=0.10, mag_sec=0.14, yel_sec=0.04)


def _build_hd_interpolators(x: np.ndarray, d_mat: np.ndarray) -> List[PchipInterpolator]:
    return [PchipInterpolator(x, d_mat[:, ch], extrapolate=False) for ch in range(3)]


def _eval_tabulated_hd(
    interps: List[PchipInterpolator],
    x_tbl: np.ndarray,
    log_h: np.ndarray,
) -> np.ndarray:
    arr = np.atleast_2d(np.asarray(log_h, dtype=np.float64))
    out = np.empty_like(arr)
    x0, x1 = float(x_tbl[0]), float(x_tbl[-1])
    for ch in range(3):
        xc = np.clip(arr[:, ch], x0, x1)
        out[:, ch] = interps[ch](xc)
    return out


_HD_INTERPS: Dict[str, Tuple[np.ndarray, np.ndarray, List[PchipInterpolator], float]] = {
    "kodak_5219": (dc.HD_X_5219, dc.HD_D_5219, _build_hd_interpolators(dc.HD_X_5219, dc.HD_D_5219), -1.52),
    "cinestill_800t": (dc.HD_X_CS800T, dc.HD_D_CS800T, _build_hd_interpolators(dc.HD_X_CS800T, dc.HD_D_CS800T), -1.52),
    "kodak_5207": (dc.HD_X_5207, dc.HD_D_5207, _build_hd_interpolators(dc.HD_X_5207, dc.HD_D_5207), 0.00),
    "kodak_gold_200": (dc.HD_X_GOLD_200, dc.HD_D_GOLD_200, _build_hd_interpolators(dc.HD_X_GOLD_200, dc.HD_D_GOLD_200), -0.94),
    "kodak_portra_400": (dc.HD_X_PORTRA_400, dc.HD_D_PORTRA_400, _build_hd_interpolators(dc.HD_X_PORTRA_400, dc.HD_D_PORTRA_400), -1.41),
    "orwo_nc500": (dc.HD_X_ORWO_NC500, dc.HD_D_ORWO_NC500, _build_hd_interpolators(dc.HD_X_ORWO_NC500, dc.HD_D_ORWO_NC500), -1.95),
    "harman_phoenix_ii": (dc.HD_X_HARMAN_PHOENIX_II, dc.HD_D_HARMAN_PHOENIX_II, _build_hd_interpolators(dc.HD_X_HARMAN_PHOENIX_II, dc.HD_D_HARMAN_PHOENIX_II), -1.35),
}

_SENS_MAP = {
    "kodak_5219": dc.SENS_KODAK_5219,
    "cinestill_800t": dc.SENS_KODAK_5219,
    "kodak_5207": dc.SENS_KODAK_5207,
    "kodak_gold_200": dc.SENS_KODAK_GOLD_200,
    "kodak_portra_400": dc.SENS_KODAK_PORTRA_400,
    "orwo_nc500": dc.SENS_ORWO_NC500,
    "harman_phoenix_ii": dc.SENS_HARMAN_PHOENIX_II,
}

_DYE_MAP = {
    "kodak_5219": (dc.DYE_KODAK_5219, dc.DMIN_SD_5219, True),
    "cinestill_800t": (dc.DYE_KODAK_5219, dc.DMIN_SD_5219, True),
    "kodak_5207": (dc.DYE_KODAK_5207, dc.DMIN_SD_5207, True),
    "kodak_gold_200": (dc.DYE_GOLD_200, dc.DMIN_SD_GOLD_200, True),
    "kodak_portra_400": (dc.DYE_PORTRA_400, dc.DMIN_SD_PORTRA_400, True),
    "orwo_nc500": (DYE_ORWO_NC500, dc.DMIN_SD_ORWO_NC500, False),
    "harman_phoenix_ii": (DYE_HARMAN_PHOENIX_II, dc.DMIN_SD_HARMAN_PHOENIX_II, False),
}

_HD_2383_INTERP = _build_hd_interpolators(dc.HD_X_2383, dc.HD_D_2383)
_HD_2383_DMIN = dc.HD_D_2383[0].copy()
KODAK_2383_PRINT_AIM = dc.KODAK_2383_LAD.copy()


def _solve_2383_neutral_lad_factors() -> Tuple[np.ndarray, np.ndarray]:
    d_lad = KODAK_2383_PRINT_AIM - _HD_2383_DMIN
    eta = np.full(3, 0.88, dtype=np.float64)
    for _ in range(30):
        D_spec = dc.DMIN_SD_2383 + (d_lad * eta) @ dc.DYE_KODAK_2383.T
        T = 10.0 ** (-D_spec)
        xyz = T @ W_PROJ_TO_XYZ_RAW
        lin = (xyz @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T
        ratio = lin / max(float(np.mean(lin)), 1e-9)
        eta += 0.35 * np.log10(np.maximum(ratio, 1e-4))
        eta = eta * (0.88 / max(float(np.mean(eta)), 1e-6))
    return KODAK_2383_PRINT_AIM.copy(), eta


KODAK_2383_LAD, _2383_DYE_ETA = _solve_2383_neutral_lad_factors()


def _expand_scene_headroom(E: np.ndarray, beta_hi: float = 0.55) -> np.ndarray:
    return E * (1.0 + beta_hi * E * E) / (1.0 + beta_hi * 0.18 * 0.18)


def _get_illuminant_spd(name: str) -> np.ndarray:
    if name == "3200K":
        return SPD_3200K
    if name == "D55":
        return SPD_D55
    if name == "D65":
        return SPD_D65
    raise ValueError(f"Unknown illuminant: {name}")


# ---------------------------------------------------------------------------
# 3. V5 Specifications (9 Main + 5 Direct-Out Original Negative)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class V5SpectralSpec:
    preset_id: str
    datasheet_stock_key: str
    stock_family: str
    display_name: str
    np3_name: str
    cube_filename: str
    np3_filename: str
    description: str
    source_rolls_observed: Tuple[str, ...]
    datasheet_citation: str

    scene_illuminant: str
    film_balance_illuminant: str
    wb_lab_compensation: float
    flare_floor: float
    exposure_bias_ev: float

    dir_matrix: Tuple[Tuple[float, float, float], ...]
    dye_density_scale: float

    # Readout: "2383_print" | "rgb_led_scanner" | "direct_negative"
    readout_mode: str
    print_exposure_scale: float
    print_lad_offset_rgb: Tuple[float, float, float]
    surround_gamma_comp: float
    scanner_gamma_rgb: Tuple[float, float, float]
    scanner_crossover_matrix: Tuple[Tuple[float, float, float], ...]
    scanner_split_shadow_rgb: Tuple[float, float, float]
    scanner_split_mid_rgb: Tuple[float, float, float]
    scanner_split_hi_rgb: Tuple[float, float, float]
    chroma_finish_scale: float

    np3_sharpening: float
    np3_mid_sharpening: float
    np3_clarity: float
    recommended_settings: Dict[str, Any]


V5_PRESETS: Dict[str, V5SpectralSpec] = {
    "cs800t_night": V5SpectralSpec(
        preset_id="cs800t_night",
        datasheet_stock_key="cinestill_800t",
        stock_family="CineStill 800T",
        display_name="CineStill 800T Night V5 (Anti-Banding 2383 Print)",
        np3_name="CS800T Night V5",
        cube_filename="CS800T_Night_V5_33.cube",
        np3_filename="CS800T_Night_V5.NP3",
        description="V5 anti-banding 38-band CineStill 800T Night: Kodak 5219 C-41 + smooth wide-gamut 2383 print + V4 continuous Halation ready.",
        source_rolls_observed=("HK CS800", "Tur cs800"),
        datasheet_citation="Kodak H-1-5219t + C-41 (CD-4) + Kodak H-1-2383t",
        scene_illuminant="3200K",
        film_balance_illuminant="3200K",
        wb_lab_compensation=1.0,
        flare_floor=0.0085,
        exposure_bias_ev=0.02,
        dir_matrix=((1.22, -0.12, -0.10), (-0.10, 1.20, -0.10), (-0.08, -0.10, 1.18)),
        dye_density_scale=1.08,
        readout_mode="2383_print",
        print_exposure_scale=0.58,
        print_lad_offset_rgb=(-0.014, 0.000, -0.010),
        surround_gamma_comp=1.00,
        scanner_gamma_rgb=(1.22, 1.18, 1.18),
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.014, 0.004, 0.022),
        scanner_split_mid_rgb=(0.0, 0.0, 0.0),
        scanner_split_hi_rgb=(0.016, 0.004, -0.022),
        chroma_finish_scale=1.18,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "3200K-3800K manual",
            "z8_halation_v4": {"enabled": True, "profile": 0, "profile_name": "CS800T Continuous Non-Clipped Crimson", "level": 2},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 4, "size": 2},
        },
    ),
    "cs800t_day": V5SpectralSpec(
        preset_id="cs800t_day",
        datasheet_stock_key="cinestill_800t",
        stock_family="CineStill 800T",
        display_name="CineStill 800T Day V5 (Anti-Banding 2383 Print)",
        np3_name="CS800T Day V5",
        cube_filename="CS800T_Day_V5_33.cube",
        np3_filename="CS800T_Day_V5.NP3",
        description="V5 anti-banding 38-band CineStill 800T Daylight (D55 on 3200K, 72% lab balanced) + 2383 print + V4 continuous Halation ready.",
        source_rolls_observed=("Tur cs800", "HK CS800"),
        datasheet_citation="Kodak H-1-5219t + C-41 (CD-4) + Kodak H-1-2383t",
        scene_illuminant="D55",
        film_balance_illuminant="3200K",
        wb_lab_compensation=0.72,
        flare_floor=0.010,
        exposure_bias_ev=0.04,
        dir_matrix=((1.18, -0.10, -0.08), (-0.08, 1.18, -0.10), (-0.07, -0.09, 1.16)),
        dye_density_scale=1.08,
        readout_mode="2383_print",
        print_exposure_scale=0.56,
        print_lad_offset_rgb=(0.022, 0.000, -0.024),
        surround_gamma_comp=1.00,
        scanner_gamma_rgb=(1.18, 1.14, 1.14),
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.012, 0.005, 0.020),
        scanner_split_mid_rgb=(-0.005, 0.002, 0.006),
        scanner_split_hi_rgb=(0.012, 0.003, -0.014),
        chroma_finish_scale=1.16,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v4": {"enabled": True, "profile": 0, "profile_name": "CS800T Continuous Non-Clipped Crimson", "level": 2},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_500t_night": V5SpectralSpec(
        preset_id="vision3_500t_night",
        datasheet_stock_key="kodak_5219",
        stock_family="Kodak Vision3 500T (5219)",
        display_name="Kodak Vision3 500T 5219 Night V5 (Anti-Banding 2383 Print)",
        np3_name="V3 500T Night V5",
        cube_filename="Vision3_500T_Night_V5_33.cube",
        np3_filename="Vision3_500T_Night_V5.NP3",
        description="V5 anti-banding 38-band Kodak Vision3 500T 5219 Night (ECN-2 + smooth wide-gamut 2383 print).",
        source_rolls_observed=("US 5219", "Xinjiang 5219"),
        datasheet_citation="Kodak Vision3 500T 5219 (H-1-5219t) + Kodak 2383 (H-1-2383t)",
        scene_illuminant="3200K",
        film_balance_illuminant="3200K",
        wb_lab_compensation=1.0,
        flare_floor=0.007,
        exposure_bias_ev=0.03,
        dir_matrix=((1.14, -0.08, -0.06), (-0.06, 1.14, -0.08), (-0.06, -0.07, 1.13)),
        dye_density_scale=1.08,
        readout_mode="2383_print",
        print_exposure_scale=0.68,
        print_lad_offset_rgb=(-0.010, 0.000, -0.008),
        surround_gamma_comp=1.00,
        scanner_gamma_rgb=(1.10, 1.08, 1.08),
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.010, 0.004, 0.014),
        scanner_split_mid_rgb=(-0.004, 0.003, 0.001),
        scanner_split_hi_rgb=(0.005, 0.002, -0.007),
        chroma_finish_scale=1.16,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "3200K-3600K manual",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_500t_day": V5SpectralSpec(
        preset_id="vision3_500t_day",
        datasheet_stock_key="kodak_5219",
        stock_family="Kodak Vision3 500T (5219)",
        display_name="Kodak Vision3 500T 5219 Day V5 (Anti-Banding 2383 Print)",
        np3_name="V3 500T Day V5",
        cube_filename="Vision3_500T_Day_V5_33.cube",
        np3_filename="Vision3_500T_Day_V5.NP3",
        description="V5 anti-banding 38-band Kodak 5219 Daylight (D55-on-3200K + smooth wide-gamut 2383 print).",
        source_rolls_observed=("Xinjiang 5219", "US 5219"),
        datasheet_citation="Kodak Vision3 500T 5219 (H-1-5219t) + Kodak 2383 (H-1-2383t)",
        scene_illuminant="D55",
        film_balance_illuminant="3200K",
        wb_lab_compensation=0.68,
        flare_floor=0.008,
        exposure_bias_ev=0.04,
        dir_matrix=((1.14, -0.08, -0.06), (-0.06, 1.14, -0.08), (-0.06, -0.07, 1.13)),
        dye_density_scale=1.08,
        readout_mode="2383_print",
        print_exposure_scale=0.66,
        print_lad_offset_rgb=(0.018, 0.000, -0.022),
        surround_gamma_comp=1.00,
        scanner_gamma_rgb=(1.08, 1.06, 1.06),
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.010, 0.006, 0.016),
        scanner_split_mid_rgb=(-0.006, 0.005, 0.003),
        scanner_split_hi_rgb=(0.003, 0.001, -0.005),
        chroma_finish_scale=1.14,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_250d": V5SpectralSpec(
        preset_id="vision3_250d",
        datasheet_stock_key="kodak_5207",
        stock_family="Kodak Vision3 250D (5207)",
        display_name="Kodak Vision3 250D 5207 V5 (Anti-Banding 2383 Print)",
        np3_name="V3 250D 5207 V5",
        cube_filename="Vision3_250D_5207_V5_33.cube",
        np3_filename="Vision3_250D_5207_V5.NP3",
        description="V5 anti-banding 38-band Kodak Vision3 250D 5207 (H-1-5207t + smooth wide-gamut 2383 print).",
        source_rolls_observed=("HK 5207",),
        datasheet_citation="Kodak Vision3 250D 5207 (H-1-5207t) + Kodak 2383 (H-1-2383t)",
        scene_illuminant="D55",
        film_balance_illuminant="D55",
        wb_lab_compensation=1.0,
        flare_floor=0.0065,
        exposure_bias_ev=0.03,
        dir_matrix=((1.14, -0.07, -0.07), (-0.07, 1.14, -0.07), (-0.07, -0.07, 1.14)),
        dye_density_scale=1.08,
        readout_mode="2383_print",
        print_exposure_scale=0.68,
        print_lad_offset_rgb=(0.004, 0.000, -0.008),
        surround_gamma_comp=1.00,
        scanner_gamma_rgb=(1.10, 1.08, 1.08),
        scanner_crossover_matrix=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
        scanner_split_shadow_rgb=(-0.002, 0.002, -0.004),
        scanner_split_mid_rgb=(0.010, 0.004, -0.015),
        scanner_split_hi_rgb=(0.008, 0.003, -0.010),
        chroma_finish_scale=1.16,
        np3_sharpening=2.0,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.25,
        recommended_settings={
            "in_camera_white_balance": "5200K-5500K Daylight",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_FINE_T.BIN", "strength": 2, "size": 1},
        },
    ),
    "kodak_gold_200": V5SpectralSpec(
        preset_id="kodak_gold_200",
        datasheet_stock_key="kodak_gold_200",
        stock_family="Kodak Gold 200 (GB200)",
        display_name="Kodak Gold 200 GB200 V5 (Anti-Banding E-7022 + LED Scan)",
        np3_name="Kodak Gold 200 V5",
        cube_filename="Kodak_Gold_200_V5_33.cube",
        np3_filename="Kodak_Gold_200_V5.NP3",
        description="V5 anti-banding 38-band Kodak Gold 200 E-7022 (FWHM 32.1/30.6 nm + C-41 dye basis + Z8 LED scan).",
        source_rolls_observed=("Jinan GB200", "Tur GB200", "Xinjiang GB200"),
        datasheet_citation="Kodak Gold 200 (E-7022) Status M, log_sensitivity, d_min_sd & d_ref_sd",
        scene_illuminant="D65",
        film_balance_illuminant="D55",
        wb_lab_compensation=0.88,
        flare_floor=0.0075,
        exposure_bias_ev=0.04,
        dir_matrix=((1.14, -0.08, -0.06), (-0.06, 1.12, -0.06), (-0.04, -0.06, 1.10)),
        dye_density_scale=1.10,
        readout_mode="rgb_led_scanner",
        print_exposure_scale=1.00,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.26, 1.24, 1.24),
        scanner_crossover_matrix=((1.12, -0.07, -0.05), (-0.05, 1.09, -0.04), (-0.05, -0.05, 1.11)),
        scanner_split_shadow_rgb=(0.010, -0.002, -0.010),
        scanner_split_mid_rgb=(0.016, 0.006, -0.024),
        scanner_split_hi_rgb=(0.010, 0.004, -0.015),
        chroma_finish_scale=1.06,
        np3_sharpening=2.0,
        np3_mid_sharpening=0.75,
        np3_clarity=0.0,
        recommended_settings={
            "in_camera_white_balance": "5500K-6000K Daylight",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_COARSE_C41.BIN", "strength": 2, "size": 1},
        },
    ),
    "kodak_portra_400": V5SpectralSpec(
        preset_id="kodak_portra_400",
        datasheet_stock_key="kodak_portra_400",
        stock_family="Kodak Portra 400",
        display_name="Kodak Portra 400 V5 (Anti-Banding E-4050 + LED Scan)",
        np3_name="Kodak Portra 400 V5",
        cube_filename="Kodak_Portra_400_V5_33.cube",
        np3_filename="Kodak_Portra_400_V5.NP3",
        description="V5 anti-banding 38-band Kodak Portra 400 E-4050 + Z8 LED scan.",
        source_rolls_observed=("Xinjiang HK P400",),
        datasheet_citation="Kodak Portra 400 (E-4050) Status M, log_sensitivity, d_min_sd & d_ref_sd",
        scene_illuminant="D65",
        film_balance_illuminant="D65",
        wb_lab_compensation=1.0,
        flare_floor=0.0080,
        exposure_bias_ev=0.05,
        dir_matrix=((1.12, -0.06, -0.06), (-0.05, 1.10, -0.05), (-0.04, -0.05, 1.09)),
        dye_density_scale=1.08,
        readout_mode="rgb_led_scanner",
        print_exposure_scale=0.96,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.10, 1.09, 1.09),
        scanner_crossover_matrix=((1.09, -0.05, -0.04), (-0.04, 1.07, -0.04), (-0.04, -0.04, 1.08)),
        scanner_split_shadow_rgb=(-0.002, 0.003, -0.003),
        scanner_split_mid_rgb=(0.005, 0.003, -0.007),
        scanner_split_hi_rgb=(-0.002, 0.000, 0.005),
        chroma_finish_scale=1.02,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.0,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "Auto WB (Natural Light) or 5200K-5600K",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_FINE_T.BIN", "strength": 2, "size": 1},
        },
    ),
    "orwo_nc500": V5SpectralSpec(
        preset_id="orwo_nc500",
        datasheet_stock_key="orwo_nc500",
        stock_family="ORWO Wolfen NC500",
        display_name="ORWO Wolfen NC500 V5 (InovisCoat PDF + LED Scan)",
        np3_name="ORWO NC500 V5",
        cube_filename="ORWO_NC500_V5_33.cube",
        np3_filename="ORWO_NC500_V5.NP3",
        description="V5 anti-banding 38-band ORWO Wolfen NC500 (digitized InovisCoat Status M C-41 PDF).",
        source_rolls_observed=("Tur NC500-1", "Tur NC500-2"),
        datasheet_citation="InovisCoat GmbH Data_sheet_Wolfen_NC500.pdf (ISO 400/27deg, C-41 Status M)",
        scene_illuminant="D65",
        film_balance_illuminant="D65",
        wb_lab_compensation=1.0,
        flare_floor=0.014,
        exposure_bias_ev=-0.01,
        dir_matrix=((1.02, -0.01, -0.01), (-0.01, 1.02, -0.01), (-0.01, -0.01, 1.02)),
        dye_density_scale=1.04,
        readout_mode="rgb_led_scanner",
        print_exposure_scale=1.02,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.48, 1.46, 1.48),
        scanner_crossover_matrix=((1.06, 0.02, -0.02), (0.04, 1.03, 0.02), (-0.02, 0.05, 1.00)),
        scanner_split_shadow_rgb=(-0.004, 0.007, -0.002),
        scanner_split_mid_rgb=(-0.015, 0.009, -0.004),
        scanner_split_hi_rgb=(0.002, 0.002, -0.004),
        chroma_finish_scale=1.14,
        np3_sharpening=1.0,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "5200K-5800K Daylight/Cloudy",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_COARSE_C41.BIN", "strength": 4, "size": 3},
        },
    ),
    "harman_phoenix_ii": V5SpectralSpec(
        preset_id="harman_phoenix_ii",
        datasheet_stock_key="harman_phoenix_ii",
        stock_family="Harman Phoenix II 200",
        display_name="Harman Phoenix II 200 V5 (Tech Sheet + Halation V4 Amber)",
        np3_name="Harman Phoenix V5",
        cube_filename="Harman_Phoenix_II_V5_33.cube",
        np3_filename="Harman_Phoenix_II_V5.NP3",
        description="V5 anti-banding 38-band Harman Phoenix II 200 + continuous Warm-Amber Halation V4 Profile 1.",
        source_rolls_observed=("CA phoenix 2-1", "CA phoenix 2-2"),
        datasheet_citation="HARMAN Phoenix II Technical Information (ISO 200/24deg C-41) + CA phoenix 2-1/2-2",
        scene_illuminant="D65",
        film_balance_illuminant="D65",
        wb_lab_compensation=1.0,
        flare_floor=0.0065,
        exposure_bias_ev=0.02,
        dir_matrix=((1.14, -0.08, -0.06), (-0.07, 1.12, -0.05), (-0.05, -0.07, 1.12)),
        dye_density_scale=1.14,
        readout_mode="rgb_led_scanner",
        print_exposure_scale=1.04,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.24, 1.22, 1.24),
        scanner_crossover_matrix=((1.04, 0.02, -0.03), (0.11, 1.03, -0.05), (-0.06, -0.04, 1.14)),
        scanner_split_shadow_rgb=(-0.006, 0.002, 0.010),
        scanner_split_mid_rgb=(0.005, -0.002, -0.006),
        scanner_split_hi_rgb=(0.008, 0.002, -0.011),
        chroma_finish_scale=1.10,
        np3_sharpening=2.25,
        np3_mid_sharpening=1.0,
        np3_clarity=0.25,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v4": {"enabled": True, "profile": 1, "profile_name": "Phoenix II Continuous Warm-Amber", "level": 2},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_COARSE_C41.BIN", "strength": 3, "size": 2},
        },
    ),
}

# 5 Direct-Out Original Negative Cinema Presets (bypasses 2383 print crush & dye crossover;
# uses neutral narrow-band 455/525/630 nm negative inversion preserving true ECN-2 / C-41 latitude)
DIRECT_NEGATIVE_PRESETS: Dict[str, V5SpectralSpec] = {
    "cs800t_night_directneg": V5SpectralSpec(
        preset_id="cs800t_night_directneg",
        datasheet_stock_key="cinestill_800t",
        stock_family="CineStill 800T (Direct Negative)",
        display_name="CineStill 800T Night Direct-Negative V5 (Original Stock + Halation V4)",
        np3_name="CS800T Neg Night V5",
        cube_filename="CS800T_Night_DirectNeg_V5_33.cube",
        np3_filename="CS800T_Night_DirectNeg_V5.NP3",
        description="Direct-out original negative CineStill 800T Night: bypasses Kodak 2383 print contrast/green cast; pure H-1-5219t + C-41 CD-4 emulsion + neutral LED inversion + V4 Halation.",
        source_rolls_observed=("HK CS800", "Tur cs800"),
        datasheet_citation="Kodak H-1-5219t + C-41 (CD-4) direct negative inversion (HK CS800 / Tur cs800)",
        scene_illuminant="3200K",
        film_balance_illuminant="3200K",
        wb_lab_compensation=1.0,
        flare_floor=0.0085,
        exposure_bias_ev=0.02,
        dir_matrix=((1.18, -0.10, -0.08), (-0.08, 1.16, -0.08), (-0.06, -0.08, 1.14)),
        dye_density_scale=1.12,
        readout_mode="direct_negative",
        print_exposure_scale=0.96,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.16, 1.14, 1.16),
        scanner_crossover_matrix=((1.08, -0.05, -0.03), (-0.04, 1.07, -0.03), (-0.04, -0.03, 1.08)),
        scanner_split_shadow_rgb=(-0.005, 0.002, 0.008),
        scanner_split_mid_rgb=(0.002, 0.000, -0.002),
        scanner_split_hi_rgb=(0.006, 0.002, -0.008),
        chroma_finish_scale=1.10,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "3200K-3800K manual",
            "z8_halation_v4": {"enabled": True, "profile": 0, "profile_name": "CS800T Continuous Non-Clipped Crimson", "level": 2},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 4, "size": 2},
        },
    ),
    "cs800t_day_directneg": V5SpectralSpec(
        preset_id="cs800t_day_directneg",
        datasheet_stock_key="cinestill_800t",
        stock_family="CineStill 800T (Direct Negative)",
        display_name="CineStill 800T Day Direct-Negative V5 (Original Stock + Halation V4)",
        np3_name="CS800T Neg Day V5",
        cube_filename="CS800T_Day_DirectNeg_V5_33.cube",
        np3_filename="CS800T_Day_DirectNeg_V5.NP3",
        description="Direct-out original negative CineStill 800T Daylight: pure 3200K emulsion daylight metamerism (72% balanced) without 2383 print green/black crush.",
        source_rolls_observed=("Tur cs800", "HK CS800"),
        datasheet_citation="Kodak H-1-5219t + C-41 (CD-4) direct negative inversion",
        scene_illuminant="D55",
        film_balance_illuminant="3200K",
        wb_lab_compensation=0.72,
        flare_floor=0.010,
        exposure_bias_ev=0.03,
        dir_matrix=((1.16, -0.09, -0.07), (-0.07, 1.15, -0.08), (-0.05, -0.07, 1.13)),
        dye_density_scale=1.10,
        readout_mode="direct_negative",
        print_exposure_scale=0.95,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.14, 1.12, 1.14),
        scanner_crossover_matrix=((1.07, -0.04, -0.03), (-0.04, 1.06, -0.03), (-0.03, -0.03, 1.07)),
        scanner_split_shadow_rgb=(-0.006, 0.003, 0.008),
        scanner_split_mid_rgb=(-0.002, 0.001, 0.004),
        scanner_split_hi_rgb=(0.005, 0.002, -0.006),
        chroma_finish_scale=1.08,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v4": {"enabled": True, "profile": 0, "profile_name": "CS800T Continuous Non-Clipped Crimson", "level": 2},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_500t_night_directneg": V5SpectralSpec(
        preset_id="vision3_500t_night_directneg",
        datasheet_stock_key="kodak_5219",
        stock_family="Kodak Vision3 500T 5219 (Direct Negative)",
        display_name="Vision3 500T 5219 Night Direct-Negative V5 (Wide ECN-2 Latitude)",
        np3_name="V3 500T Neg Night",
        cube_filename="Vision3_500T_Night_DirectNeg_V5_33.cube",
        np3_filename="Vision3_500T_Night_DirectNeg_V5.NP3",
        description="Direct-out original ECN-2 negative Kodak 5219 Night: full 14+ stop soft shadow/highlight roll-off without 2383 theatrical contrast.",
        source_rolls_observed=("US 5219", "Xinjiang 5219"),
        datasheet_citation="Kodak Vision3 500T 5219 (H-1-5219t) direct ECN-2 negative inversion",
        scene_illuminant="3200K",
        film_balance_illuminant="3200K",
        wb_lab_compensation=1.0,
        flare_floor=0.007,
        exposure_bias_ev=0.03,
        dir_matrix=((1.12, -0.06, -0.06), (-0.05, 1.12, -0.06), (-0.05, -0.06, 1.11)),
        dye_density_scale=1.08,
        readout_mode="direct_negative",
        print_exposure_scale=0.94,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.18, 1.16, 1.16),
        scanner_crossover_matrix=((1.06, -0.03, -0.03), (-0.03, 1.05, -0.03), (-0.03, -0.03, 1.06)),
        scanner_split_shadow_rgb=(-0.003, 0.002, 0.004),
        scanner_split_mid_rgb=(-0.001, 0.001, 0.000),
        scanner_split_hi_rgb=(0.003, 0.001, -0.004),
        chroma_finish_scale=1.06,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.0,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "3200K-3600K manual",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_500t_day_directneg": V5SpectralSpec(
        preset_id="vision3_500t_day_directneg",
        datasheet_stock_key="kodak_5219",
        stock_family="Kodak Vision3 500T 5219 (Direct Negative)",
        display_name="Vision3 500T 5219 Day Direct-Negative V5 (Wide ECN-2 Latitude)",
        np3_name="V3 500T Neg Day",
        cube_filename="Vision3_500T_Day_DirectNeg_V5_33.cube",
        np3_filename="Vision3_500T_Day_DirectNeg_V5.NP3",
        description="Direct-out original ECN-2 negative Kodak 5219 Daylight matching Xinjiang 5219 / US 5219 natural daylight scan scans.",
        source_rolls_observed=("Xinjiang 5219", "US 5219"),
        datasheet_citation="Kodak Vision3 500T 5219 (H-1-5219t) direct ECN-2 negative inversion",
        scene_illuminant="D55",
        film_balance_illuminant="3200K",
        wb_lab_compensation=0.68,
        flare_floor=0.008,
        exposure_bias_ev=0.04,
        dir_matrix=((1.12, -0.06, -0.06), (-0.05, 1.12, -0.06), (-0.05, -0.06, 1.11)),
        dye_density_scale=1.08,
        readout_mode="direct_negative",
        print_exposure_scale=0.93,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.16, 1.14, 1.14),
        scanner_crossover_matrix=((1.06, -0.03, -0.03), (-0.03, 1.05, -0.03), (-0.03, -0.03, 1.06)),
        scanner_split_shadow_rgb=(-0.003, 0.002, 0.004),
        scanner_split_mid_rgb=(-0.002, 0.002, 0.001),
        scanner_split_hi_rgb=(0.002, 0.001, -0.003),
        chroma_finish_scale=1.05,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.0,
        np3_clarity=-0.75,
        recommended_settings={
            "in_camera_white_balance": "5000K-5500K Daylight",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_CINEMA_500T.BIN", "strength": 3, "size": 2},
        },
    ),
    "vision3_250d_directneg": V5SpectralSpec(
        preset_id="vision3_250d_directneg",
        datasheet_stock_key="kodak_5207",
        stock_family="Kodak Vision3 250D 5207 (Direct Negative)",
        display_name="Vision3 250D 5207 Direct-Negative V5 (Original Daylight ECN-2 Scan)",
        np3_name="V3 250D Neg V5",
        cube_filename="Vision3_250D_5207_DirectNeg_V5_33.cube",
        np3_filename="Vision3_250D_5207_DirectNeg_V5.NP3",
        description="Direct-out original ECN-2 negative Kodak 250D 5207: clean open shadows, luminous warm skin, zero 2383 green/crush crossover.",
        source_rolls_observed=("HK 5207",),
        datasheet_citation="Kodak Vision3 250D 5207 (H-1-5207t) direct ECN-2 negative inversion",
        scene_illuminant="D55",
        film_balance_illuminant="D55",
        wb_lab_compensation=1.0,
        flare_floor=0.0065,
        exposure_bias_ev=0.03,
        dir_matrix=((1.12, -0.06, -0.06), (-0.06, 1.12, -0.06), (-0.06, -0.06, 1.12)),
        dye_density_scale=1.08,
        readout_mode="direct_negative",
        print_exposure_scale=0.95,
        print_lad_offset_rgb=(0.0, 0.0, 0.0),
        surround_gamma_comp=1.0,
        scanner_gamma_rgb=(1.18, 1.16, 1.16),
        scanner_crossover_matrix=((1.06, -0.03, -0.03), (-0.03, 1.05, -0.03), (-0.03, -0.03, 1.06)),
        scanner_split_shadow_rgb=(-0.001, 0.001, -0.002),
        scanner_split_mid_rgb=(0.005, 0.002, -0.007),
        scanner_split_hi_rgb=(0.004, 0.001, -0.005),
        chroma_finish_scale=1.06,
        np3_sharpening=2.0,
        np3_mid_sharpening=0.25,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "5200K-5500K Daylight",
            "z8_halation_v4": {"enabled": False, "profile": 0, "profile_name": "OFF (Remjet Intact)", "level": 0},
            "z8_zfg1_grain": {"enabled": True, "bin": "ZF_GRAIN_FINE_T.BIN", "strength": 2, "size": 1},
        },
    ),
}

ALL_V5_PRESETS: Dict[str, V5SpectralSpec] = {**V5_PRESETS, **DIRECT_NEGATIVE_PRESETS}


# ---------------------------------------------------------------------------
# 4. Core Anti-Banding V5 38-Band Evaluation Pipeline
# ---------------------------------------------------------------------------

def _apply_hanson_legacy_mask(
    d_base_sd: np.ndarray,
    c_dir: np.ndarray,
    dyes: np.ndarray,
    stock_key: str,
    cw0_ref: float = 1.2,
) -> np.ndarray:
    if stock_key == "orwo_nc500":
        lam = WAVELENGTHS_NM
        a_mc = 0.24 * np.exp(-0.5 * ((lam - 515.0) / 55.0) ** 2) + 0.22 * np.exp(-0.5 * ((lam - 430.0) / 55.0) ** 2)
        c2 = np.atleast_2d(c_dir)
        frac_c = np.clip(c2[:, 0] / max(cw0_ref, 1e-6), 0.0, 1.0)
        return d_base_sd[None, :] + (1.0 - 0.48 * frac_c)[:, None] * a_mc[None, :] + c2 @ dyes.T
    c2 = np.atleast_2d(c_dir)
    return d_base_sd[None, :] + c2 @ dyes.T


def eval_spectral_film_v5(
    rgb_srgb: np.ndarray,
    preset_id: str,
    shoulder_mode: str = "full_range",
    readout_override: Optional[str] = None,
) -> np.ndarray:
    """
    Evaluate V5 38-band (380-750 nm) Anti-Banding Spectral Film + Smooth 2383 Print / Direct-Out Original Negative.
    """
    spec = ALL_V5_PRESETS[preset_id]
    stock = spec.datasheet_stock_key
    readout = readout_override or spec.readout_mode
    arr = np.clip(np.asarray(rgb_srgb, dtype=np.float64), 0.0, 1.0)
    orig_shape = arr.shape
    pts = arr.reshape(-1, 3)

    # Stage 1: Jakob-Hanika reflectance R(lam) in (0, 1) + camera optical veiling flare
    R_obj = upsample_srgb_to_spectrum(pts)  # (N, 38)
    flare = spec.flare_floor
    R_flared = R_obj * (1.0 - flare) + flare

    # Stage 2: Official spectral sensitivity S_film(lam) with multi-coated lens UV cut (415 nm)
    S_film_raw = _SENS_MAP[stock] * T_LENS_UV[:, None]
    S_film = S_film_raw / np.maximum(np.sum(S_film_raw, axis=0, keepdims=True), 1e-12)
    spd_scene = _get_illuminant_spd(spec.scene_illuminant)
    spd_bal = _get_illuminant_spd(spec.film_balance_illuminant)

    ref_bal_white = np.sum(spd_bal[:, None] * S_film, axis=0)
    ref_scene_white = np.sum(spd_scene[:, None] * S_film, axis=0)
    eff_white = (ref_bal_white ** (1.0 - spec.wb_lab_compensation)) * (ref_scene_white ** spec.wb_lab_compensation)

    E_raw = (R_flared * spd_scene[None, :]) @ S_film
    E_norm = np.maximum(E_raw / eff_white[None, :], 1e-6)

    ev_shift = spec.exposure_bias_ev * math.log10(2.0)
    e_ref_b = np.full((1, 3), 0.00074 * (1.0 - flare) + flare, dtype=np.float64)
    e_ref_m = np.full((1, 3), 0.18 * (1.0 - flare) + flare, dtype=np.float64)
    e_ref_w = np.full((1, 3), 1.0, dtype=np.float64)

    E_exp = _expand_scene_headroom(E_norm, beta_hi=0.55)
    e_exp_b = _expand_scene_headroom(e_ref_b, beta_hi=0.55)
    e_exp_m = _expand_scene_headroom(e_ref_m, beta_hi=0.55)
    e_exp_w = _expand_scene_headroom(e_ref_w, beta_hi=0.55)

    hd_x, hd_d, hd_interps, hd_mid_x = _HD_INTERPS[stock]
    log_h_neg = hd_mid_x + np.log10(np.maximum(E_exp, 1e-6) / 0.18) + ev_shift
    lh_b = hd_mid_x + np.log10(np.maximum(e_exp_b, 1e-6) / 0.18) + ev_shift
    lh_m = hd_mid_x + np.log10(np.maximum(e_exp_m, 1e-6) / 0.18) + ev_shift
    lh_w = hd_mid_x + np.log10(np.maximum(e_exp_w, 1e-6) / 0.18) + ev_shift

    # Stage 3: Tabulated Status M H&D curve + C-infinity softplus DIR chemical interlayer matrix
    dmin_hd = hd_d[0:1, :]
    d_neg = _eval_tabulated_hd(hd_interps, hd_x, log_h_neg)
    d_m = _eval_tabulated_hd(hd_interps, hd_x, lh_m)[0]
    d_b = _eval_tabulated_hd(hd_interps, hd_x, lh_b)[0]
    d_w = _eval_tabulated_hd(hd_interps, hd_x, lh_w)[0]

    c_raw = np.maximum(d_neg - dmin_hd, 0.0)
    c_m = np.maximum(d_m - dmin_hd[0], 0.0)
    c_b = np.maximum(d_b - dmin_hd[0], 0.0)
    c_w = np.maximum(d_w - dmin_hd[0], 0.0)

    m_dir = np.asarray(spec.dir_matrix, dtype=np.float64)
    # Smooth C-infinity softplus instead of hard max(..., 0) to prevent slope creases on pure primaries
    c_dir = _softplus((c_raw - c_m[None, :]) @ m_dir.T + c_m[None, :], 0.015)
    c_dir_b = _softplus((c_b - c_m) @ m_dir.T + c_m, 0.015)
    c_dir_w = _softplus((c_w - c_m) @ m_dir.T + c_m, 0.015)

    # Stage 4: Physical CMY dye + mask spectrum D_spec(lam)
    dyes, dmin_sd, uses_diff = _DYE_MAP[stock]
    M_sm = STATUS_M_FILTERS.T @ dyes
    eta_neut = np.linalg.solve(M_sm + 0.06 * np.eye(3), np.ones(3))
    eta_vec = eta_neut / max(float(np.mean(eta_neut)), 1e-6) * spec.dye_density_scale
    if uses_diff:
        def _neg_spec(c_mat: np.ndarray) -> np.ndarray:
            c2 = np.atleast_2d(c_mat)
            return _softplus(dmin_sd[None, :] + (c2 * eta_vec[None, :]) @ dyes.T, 0.01)
    else:
        cw0_ref = max(float(c_dir_w[0] * eta_vec[0]), 1.2)
        def _neg_spec(c_mat: np.ndarray) -> np.ndarray:
            return _softplus(_apply_hanson_legacy_mask(dmin_sd, np.atleast_2d(c_mat) * eta_vec[None, :], dyes, stock, cw0_ref=cw0_ref), 0.01)

    D_spec_neg = _neg_spec(c_dir)
    D_spec_m = _neg_spec(c_m)[0]
    D_spec_b = _neg_spec(c_dir_b)[0]
    D_spec_w = _neg_spec(c_dir_w)[0]

    T_neg = 10.0 ** (-np.clip(D_spec_neg, 0.0, 5.0))
    T_neg_m = 10.0 ** (-D_spec_m)
    T_neg_b = 10.0 ** (-D_spec_b)
    T_neg_w = 10.0 ** (-D_spec_w)

    if readout == "2383_print":
        # Path A: Official Kodak 2383 positive print + smooth C-infinity linear gamut soft compression
        E_p = np.maximum(T_neg @ dc.SENS_KODAK_2383, 1e-9)
        E_pm = np.maximum(T_neg_m @ dc.SENS_KODAK_2383, 1e-9)
        E_pb = np.maximum(T_neg_b @ dc.SENS_KODAK_2383, 1e-9)
        E_pw = np.maximum(T_neg_w @ dc.SENS_KODAK_2383, 1e-9)

        lad_t = KODAK_2383_LAD + np.asarray(spec.print_lad_offset_rgb, dtype=np.float64)
        lad_x = np.array(
            [float(np.interp(lad_t[ch], dc.HD_D_2383[:, ch], dc.HD_X_2383)) for ch in range(3)],
            dtype=np.float64,
        )
        raw_lhp = np.log10(E_p / E_pm[None, :])
        raw_lhp_b = np.log10(E_pb / E_pm)
        raw_lhp_w = np.log10(E_pw / E_pm)

        span_ch = np.maximum(raw_lhp_b - raw_lhp_w, 1e-6)
        scale_ch = spec.print_exposure_scale * (float(np.mean(span_ch)) / span_ch)

        lhp = lad_x[None, :] + raw_lhp * scale_ch[None, :]
        lhp_b = lad_x + raw_lhp_b * scale_ch
        lhp_w = lad_x + raw_lhp_w * scale_ch

        dp = _eval_tabulated_hd(_HD_2383_INTERP, dc.HD_X_2383, lhp)
        dp_b = _eval_tabulated_hd(_HD_2383_INTERP, dc.HD_X_2383, lhp_b)[0]
        dp_w = _eval_tabulated_hd(_HD_2383_INTERP, dc.HD_X_2383, lhp_w)[0]

        net_2383 = np.maximum(dp - _HD_2383_DMIN[None, :], 0.0) * _2383_DYE_ETA[None, :]
        net_b = np.maximum(dp_b - _HD_2383_DMIN, 0.0) * _2383_DYE_ETA
        net_w = np.maximum(dp_w - _HD_2383_DMIN, 0.0) * _2383_DYE_ETA

        proj_flare = 0.0035
        T_2383 = 10.0 ** (-np.clip(dc.DMIN_SD_2383[None, :] + net_2383 @ dc.DYE_KODAK_2383.T, 0.0, 5.5)) * (1.0 - proj_flare) + proj_flare
        T_2383_b = 10.0 ** (-np.clip(dc.DMIN_SD_2383 + net_b @ dc.DYE_KODAK_2383.T, 0.0, 5.5)) * (1.0 - proj_flare) + proj_flare
        T_2383_w = 10.0 ** (-np.clip(dc.DMIN_SD_2383 + net_w @ dc.DYE_KODAK_2383.T, 0.0, 5.5)) * (1.0 - proj_flare) + proj_flare

        lin_raw = ((T_2383 @ W_PROJ_TO_XYZ_RAW) @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T
        lin_b = ((T_2383_b @ W_PROJ_TO_XYZ_RAW) @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T
        lin_w = ((T_2383_w @ W_PROJ_TO_XYZ_RAW) @ M_BRADFORD_PROJ_TO_D65.T) @ M_XYZ_TO_SRGB.T

        # ANTI-BANDING CORE FIX: smooth luminance-preserving linear gamut soft-compression
        # + positive C-infinity floor BEFORE 1/surround_gamma and sRGB power curves!
        lin_safe = _soft_compress_linear_gamut(lin_raw, margin=0.016, soft_floor=0.0020)
        lin_b_safe = _soft_compress_linear_gamut(lin_b, margin=0.016, soft_floor=0.0020)[0]
        lin_w_safe = _soft_compress_linear_gamut(lin_w, margin=0.016, soft_floor=0.0020)[0]

        surr_exp = 1.0 / spec.surround_gamma_comp
        t_surr = np.power(lin_safe, surr_exp)
        t_b_vec = np.power(lin_b_safe, surr_exp)
        t_w_vec = np.power(lin_w_safe, surr_exp)
        t_view = _softplus((t_surr - t_b_vec[None, :]) / np.maximum(t_w_vec - t_b_vec, 1e-6)[None, :], 0.0012)
    else:
        # Path B: Virtual 455/525/630 nm Narrow-Band RGB LED Scanner ("rgb_led_scanner" or "direct_negative")
        E_scan = np.maximum(T_neg @ LED_SCANNER_FILTERS, 1e-9)
        E_mask_ref = np.maximum((10.0 ** (-dmin_sd)) @ LED_SCANNER_FILTERS, 1e-9)
        E_scan_m = np.maximum(T_neg_m @ LED_SCANNER_FILTERS, 1e-9)
        E_scan_b = np.maximum(T_neg_b @ LED_SCANNER_FILTERS, 1e-9)
        E_scan_w = np.maximum(T_neg_w @ LED_SCANNER_FILTERS, 1e-9)

        D_scan = -np.log10(E_scan / E_mask_ref[None, :])
        D_scan_m = -np.log10(E_scan_m / E_mask_ref)
        D_scan_b = -np.log10(E_scan_b / E_mask_ref)
        D_scan_w = -np.log10(E_scan_w / E_mask_ref)

        M_scan = np.asarray(spec.scanner_crossover_matrix, dtype=np.float64)
        p_gam = np.asarray(spec.scanner_gamma_rgb, dtype=np.float64)
        D_pos = (D_scan - D_scan_m[None, :]) @ M_scan.T
        D_pos_b = (D_scan_b - D_scan_m) @ M_scan.T
        D_pos_w = (D_scan_w - D_scan_m) @ M_scan.T

        ch_span = np.maximum(D_pos_w - D_pos_b, 1e-6)
        norm_ch = (float(np.mean(ch_span)) / ch_span) ** 0.72
        gain_scan = spec.print_exposure_scale * p_gam * 0.95

        # Direct negative has even softer shadow/highlight toe-shoulder rolloff (0.28 linear center)
        def _soft_scan(d_v: np.ndarray) -> np.ndarray:
            v = 0.26 * (10.0 ** np.clip(d_v, -2.5, 2.2))
            return v / (1.0 + 0.35 * v)

        t_s = _soft_scan(D_pos * norm_ch[None, :] * gain_scan[None, :])
        tb_vec = _soft_scan(D_pos_b * norm_ch * gain_scan)
        tw_vec = _soft_scan(D_pos_w * norm_ch * gain_scan)
        t_view_raw = (t_s - tb_vec[None, :]) / np.maximum(tw_vec - tb_vec, 1e-6)[None, :]
        t_view = _soft_compress_linear_gamut(t_view_raw, margin=0.014, soft_floor=0.0055)

    # Smooth highlight shoulder compression (eliminates sharp clip at t_view=1.0)
    t_view_c = t_view / (1.0 + 0.04 * np.maximum(t_view - 0.85, 0.0) ** 1.5)
    t_view_c = np.clip(t_view_c, 0.0, 1.0)

    if shoulder_mode == "full_range":
        t_shaped = t_view_c / (1.0 + 0.07 * np.maximum(t_view_c - 0.56, 0.0) ** 1.6)
        t_max_sc = 1.0 / (1.0 + 0.07 * (0.44 ** 1.6))
        t_lin = np.clip(t_shaped / t_max_sc, 0.0, 1.0)
        srgb_base = 0.010 + 0.976 * linear_to_srgb(t_lin)
    else:
        t_shaped = t_view_c / (1.0 + 0.30 * np.maximum(t_view_c - 0.35, 0.0) ** 1.45)
        t_max_sc = 1.0 / (1.0 + 0.30 * (0.65 ** 1.45))
        t_lin = np.clip(t_shaped / t_max_sc, 0.0, 1.0)
        srgb_base = 0.032 + 0.876 * linear_to_srgb(t_lin)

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

    oklab = srgb_to_oklab(srgb_split)
    L = oklab[:, 0]
    a = oklab[:, 1] * spec.chroma_finish_scale
    b = oklab[:, 2] * spec.chroma_finish_scale
    C = np.hypot(a, b)
    C_smooth = 0.36 * np.tanh(C / 0.36)
    h = np.degrees(np.arctan2(b, a)) % 360.0
    out = _oklch_gamut_map_srgb(L, C_smooth, h)
    return out.reshape(orig_shape)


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

    ok_src = srgb_to_oklab(src)
    c_src = np.hypot(ok_src[:, 1], ok_src[:, 2])
    h_src = np.degrees(np.arctan2(ok_src[:, 2], ok_src[:, 1])) % 360.0
    is_skin_or_gray = (c_src < 0.035) | (
        (ok_src[:, 0] > 0.30) & (ok_src[:, 0] < 0.88) & (c_src < 0.14) & (h_src >= 25.0) & (h_src <= 75.0)
    )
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
        raise RuntimeError(f"Generated V5 .NP3 failed validation: {val_rep.errors}")

    if np3_path:
        os.makedirs(os.path.dirname(os.path.abspath(np3_path)), exist_ok=True)
        with open(np3_path, "wb") as f:
            f.write(np.array(bytearray(np3_bytes), dtype=np.uint8).tobytes())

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
