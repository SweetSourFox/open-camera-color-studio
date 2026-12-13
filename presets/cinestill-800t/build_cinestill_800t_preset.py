#!/usr/bin/env python3
"""
Clean-Room CineStill 800T Film Simulation Preset Generator (CC BY-NC-SA 4.0 + EXCEPTIONS.md).

Generates standalone, camera-agnostic 33^3 Adobe .cube 3D LUTs and universal
Nikon Flexible Color (.NP3, version 0310) Picture Controls directly from public
Eastman Kodak film sensitometry and clean-room color science — completely
independent of any camera-to-camera (e.g., Fujifilm-to-Nikon) conversion.

Public Sensitometry & Open-Source References:
  1. [Official Datasheet] Eastman Kodak Publication H-1-5219t (Nov 2007 / Mar 2022):
     KODAK VISION3 500T Color Negative Film 5219/7219 — base emulsion of CineStill
     800T (remjet backing removed, cross-processed in C-41).
     Published landmarks: 3200 K tungsten balance, Status M D_min = [0.181, 0.579,
     0.835], ECN-2 straight-line gamma = [0.48, 0.57, 0.54], deep-red spectral
     sensitivity peaks at ~622-655 nm, green peak ~547 nm, blue plateau ~404-465 nm.
  2. [Official Datasheet] Eastman Kodak Publication H-1-2383t (Mar 2005 / 2022) &
     Kodak H-61B: KODAK VISION Color Print Film 2383/3383 — theatrical positive
     print stage paired with 5219.
     Published landmarks: Status A LAD aim = [1.09, 1.06, 1.03], D_min = [0.044,
     0.047, 0.104] (higher blue D_min drives warm D55-D60 golden highlights),
     D_max = [4.11, 4.09, 4.11], steep mid-scale print gamma ~3.2-3.4 with slightly
     steeper red shadow density driving complementary cyan-teal shadows.
  3. [Open-Source MIT Reference] JanLohse/spectral_film_lut (Copyright (c) 2026 Jan
     Lohse, MIT License) — independently cross-confirms digitized H-1-5219t and
     H-1-2383t curve landmarks.
  4. [Color Science Texts] R. W. G. Hunt, "The Reproduction of Color" (6th ed.,
     Ch. 15: masking & DIR interlayer couplers); E. J. Giorgianni & T. E. Madden,
     "Digital Color Management" (2nd ed.); B. Ottosson (2020), OKLab / OKLCh.
  5. [Open-Source MIT Reference] ssssota/nikon-flexible-color-picture-control
     (Copyright (c) 2025 TOMIKAWA Sotaro, MIT License) — .NP3 (0310) binary layout
     reused via Open Camera Color Studio's np3_format.py and color_math.py.

License: CC BY-NC-SA 4.0 + EXCEPTIONS.md (100% clean-room implementation; zero GPL or
proprietary code, firmware tables, or commercial LUTs are copied or embedded).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


def _resolve_calibrator_dir(explicit_dir: Optional[str] = None) -> str:
    """Locate color_math.py and np3_format.py without mutating upstream files."""
    candidates: List[str] = []
    if explicit_dir:
        candidates.append(explicit_dir)
    env_dir = os.environ.get("OCCS_CALIBRATOR_DIR")
    if env_dir:
        candidates.append(env_dir)

    here_path = Path(__file__).resolve().parent
    repo_root = Path(__file__).resolve().parents[2]
    candidates.extend(
        [
            str(repo_root / "calibrator"),
            str(here_path.parent / "calibrator"),
            str(here_path),
        ]
    )
    for path in candidates:
        if os.path.isfile(os.path.join(path, "color_math.py")) and os.path.isfile(
            os.path.join(path, "np3_format.py")
        ):
            return path
    raise FileNotFoundError(
        "Could not locate color_math.py and np3_format.py. "
        "Pass --calibrator-dir or set OCCS_CALIBRATOR_DIR."
    )


_CALIBRATOR_DIR = _resolve_calibrator_dir()
if _CALIBRATOR_DIR not in sys.path:
    sys.path.insert(0, _CALIBRATOR_DIR)

from color_math import (  # noqa: E402
    _oklch_gamut_map_srgb,
    delta_e2000_srgb,
    evaluate_subdomain_delta_e,
    linear_to_srgb,
    project_function_to_lut_quadrature,
    srgb_to_lab,
    srgb_to_linear,
    srgb_to_oklch,
    summarize_delta_e,
    tetrahedral_interpolate_lut,
    validate_and_load_cube,
    write_cube_file,
)
from np3_format import (  # noqa: E402
    apply_np3_preview,
    fit_np3_from_lut,
    parse_np3,
    validate_np3,
)

# Compatibility alias requested by downstream validators
validate_cube_file = validate_and_load_cube


# ---------------------------------------------------------------------------
# 1. Published Kodak 5219 (Vision3 500T) & Kodak 2383 Sensitometry Constants
# ---------------------------------------------------------------------------

# Eastman Kodak Publication H-1-5219t (Status M, ECN-2, 3200 K tungsten)
KODAK_5219_DMIN = np.array([0.181, 0.579, 0.835], dtype=np.float64)
KODAK_5219_DSPAN = np.array([1.720, 2.020, 1.960], dtype=np.float64)
KODAK_5219_GAMMA_ECN2 = np.array([0.485, 0.565, 0.540], dtype=np.float64)

# Eastman Kodak Publication H-1-2383t (Status A, ECP-2D) & Kodak H-61B LAD
KODAK_2383_DMIN = np.array([0.044, 0.047, 0.104], dtype=np.float64)
KODAK_2383_DMAX = np.array([4.114, 4.095, 4.108], dtype=np.float64)
KODAK_2383_LAD = np.array([1.090, 1.060, 1.030], dtype=np.float64)


@dataclass(frozen=True)
class CS800TVariantSpec:
    """Physically grounded parameter specification for one CineStill 800T variant."""

    variant_id: str
    display_name: str
    np3_name: str
    cube_filename: str
    np3_filename: str
    description: str

    # Stage 1: Optical flare + remjet-removed internal base scatter
    flare_floor: float
    exposure_bias_ev: float

    # Stage 2: 5219 spectral sensitivity / tungsten vs daylight crossover gains (linear RGB)
    spectral_gain_rgb: Tuple[float, float, float]
    # 3x3 negative coupler spectral cross-talk matrix (rows sum to 1.0)
    emulsion_matrix: Tuple[Tuple[float, float, float], ...]

    # Stage 3: C-41 cross-processing push over ECN-2 & DIR interlayer strength
    c41_gamma_boost: float
    neg_richards_nu: float
    dir_interlayer_strength: float

    # Stage 4: Kodak 2383 print stage (Status A)
    print_gamma_rgb: Tuple[float, float, float]
    print_lad_offset_rgb: Tuple[float, float, float]
    print_exposure_scale: float
    print_richards_nu: float
    # Subtle shadow cyan-teal & highlight amber split (calibrated to 2383 Dmin/Dmax asymmetry)
    shadow_tint_rgb: Tuple[float, float, float]
    highlight_tint_rgb: Tuple[float, float, float]

    # Stage 5: OKLCh subtractive dye shaping
    global_chroma_scale: float
    subtractive_deepen_red: float
    subtractive_deepen_blue_cyan: float
    red_chroma_boost: float
    red_hue_shift_deg: float
    orange_skin_warm_shift_deg: float
    orange_skin_chroma_boost: float
    green_hue_shift_deg: float
    green_chroma_scale: float
    cyan_chroma_boost: float
    blue_hue_shift_deg: float
    blue_chroma_boost: float

    # Detail settings written into Nikon Flexible Color .NP3 (0310)
    np3_sharpening: float
    np3_mid_sharpening: float
    np3_clarity: float

    # Practical camera & Z8 firmware companion settings
    recommended_settings: Dict[str, Any]


VARIANTS: Dict[str, CS800TVariantSpec] = {
    "night": CS800TVariantSpec(
        variant_id="night",
        display_name="CineStill 800T Night (5219/2383)",
        np3_name="CS800T Night",
        cube_filename="CS800T_Night_33.cube",
        np3_filename="CS800T_Night.NP3",
        description=(
            "Open clean-room CineStill 800T Night (Kodak 5219 C-41 + 2383 print): "
            "deep cyan-teal shadows, neutral-cool mids, warm tungsten-amber highlights, "
            "rich crimson reds."
        ),
        flare_floor=0.0085,
        exposure_bias_ev=0.00,
        # Balanced for 3200K tungsten / mixed neon night scenes (subtle cool mid-shadow lean)
        spectral_gain_rgb=(0.992, 1.002, 1.012),
        # Positive broad-band Kodak 5219 spectral sensitivity overlap (H-1-5219t, rows sum to 1.0)
        emulsion_matrix=(
            (0.880, 0.095, 0.025),
            (0.070, 0.860, 0.070),
            (0.025, 0.085, 0.890),
        ),
        c41_gamma_boost=1.13,
        neg_richards_nu=0.78,
        dir_interlayer_strength=0.035,
        # Kodak 2383 Status A print gammas (H-1-2383t: steeper red into deep shadows -> cyan-teal
        # shadows; higher blue D_min = 0.104 -> warm golden-amber highlights)
        # Printer-light trim (+0.40 D around LAD) places 18% gray cleanly at sRGB ~0.47
        # after dark-cinema-to-sRGB surround adaptation (1 / 1.68) with zero double-contrasting.
        print_gamma_rgb=(3.32, 3.24, 3.18),
        print_lad_offset_rgb=(0.765, 0.780, 0.800),
        print_exposure_scale=1.12,
        print_richards_nu=1.22,
        shadow_tint_rgb=(-0.012, 0.006, 0.020),
        highlight_tint_rgb=(0.018, 0.004, -0.026),
        global_chroma_scale=1.06,
        subtractive_deepen_red=0.11,
        subtractive_deepen_blue_cyan=0.11,
        red_chroma_boost=0.18,
        red_hue_shift_deg=-4.0,       # Deep crimson-ruby red retention
        orange_skin_warm_shift_deg=2.0,
        orange_skin_chroma_boost=0.04,
        green_hue_shift_deg=9.0,      # Urban fluorescent / emerald-teal cinema green
        green_chroma_scale=0.92,
        cyan_chroma_boost=0.14,
        blue_hue_shift_deg=-6.0,      # Deep cyan-cobalt night blues
        blue_chroma_boost=0.09,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "3200K-3800K manual (or Auto WB Keep Warm Lighting Colors OFF)",
            "exposure_compensation_ev": "-0.3 to 0.0 EV (protect neon speculars for halation)",
            "active_d_lighting": "Off or Low (avoid lifting deep cyan shadows)",
            "high_iso_nr": "Low or Off (preserve organic grain texture)",
            "z8_red_halation": {
                "enabled": True,
                "hdf_style": 3,
                "hdf_style_name": "Red Halation (Z8_HDF_STYLE_HALATION_RED)",
                "hdf_level": 2,
                "hdf_level_label": "Medium (use 3 / Strong for dramatic neon street scenes)",
                "pipeline_order": "Pre-LUT (Red Halation -> 3D LUT -> ZFG1 Grain)",
            },
            "z8_zfg1_grain": {
                "enabled": True,
                "asset": "FENESTRA/ZF_GRAIN.BIN (or clean-room ZF_GRAIN_OPENSOURCE.BIN)",
                "strength": 4,
                "size": "Medium (blur=5) or Large (blur=9) for pushed ISO 1600 look",
                "mode": "Sharp (z8_mode_flags=1, preserves 45.4MP optical sharpness)",
            },
        },
    ),
    "day": CS800TVariantSpec(
        variant_id="day",
        display_name="CineStill 800T Day (Uncorrected Cool Tungsten)",
        np3_name="CS800T Day",
        cube_filename="CS800T_Day_33.cube",
        np3_filename="CS800T_Day.NP3",
        description=(
            "Open clean-room CineStill 800T Day (3200K 5219 shot in daylight without "
            "85B filter, lab-balanced skin): cool cyan-blue shadows & mids, warm skin "
            "retention, gentle 2383 shoulder."
        ),
        flare_floor=0.0105,
        exposure_bias_ev=0.04,
        # Partial uncorrected tungsten-in-daylight shift (cool blue/cyan lift, gentler red)
        spectral_gain_rgb=(0.955, 1.004, 1.062),
        emulsion_matrix=(
            (0.885, 0.090, 0.025),
            (0.070, 0.860, 0.070),
            (0.025, 0.085, 0.890),
        ),
        c41_gamma_boost=1.09,
        neg_richards_nu=0.76,
        dir_interlayer_strength=0.030,
        print_gamma_rgb=(3.26, 3.18, 3.12),
        print_lad_offset_rgb=(0.795, 0.768, 0.740),
        print_exposure_scale=1.08,
        print_richards_nu=1.20,
        shadow_tint_rgb=(-0.012, 0.007, 0.024),
        highlight_tint_rgb=(0.014, 0.004, -0.016),
        global_chroma_scale=1.04,
        subtractive_deepen_red=0.08,
        subtractive_deepen_blue_cyan=0.09,
        red_chroma_boost=0.14,
        red_hue_shift_deg=-2.5,
        # Warm skin-tone retention so portraits remain healthy under the cool daylight cast
        orange_skin_warm_shift_deg=3.5,
        orange_skin_chroma_boost=0.10,
        green_hue_shift_deg=5.5,      # Cool cinematic foliage without neon lime
        green_chroma_scale=0.90,
        cyan_chroma_boost=0.14,
        blue_hue_shift_deg=-7.5,      # Signature cool tungsten-in-daylight cyan-blue sky
        blue_chroma_boost=0.11,
        np3_sharpening=1.5,
        np3_mid_sharpening=0.5,
        np3_clarity=-0.5,
        recommended_settings={
            "in_camera_white_balance": "Daylight (5200K) or 4600K-5000K for stronger cool tungsten cast",
            "exposure_compensation_ev": "+0.0 to +0.3 EV (classic C-41 overexposure latitude)",
            "active_d_lighting": "Low or Normal (keeps daylight sky highlights open)",
            "high_iso_nr": "Low or Off",
            "z8_red_halation": {
                "enabled": True,
                "hdf_style": 3,
                "hdf_style_name": "Red Halation (Z8_HDF_STYLE_HALATION_RED)",
                "hdf_level": 1,
                "hdf_level_label": "Weak (subtle backlit rim & chrome highlight halation in daylight)",
                "pipeline_order": "Pre-LUT (Red Halation -> 3D LUT -> ZFG1 Grain)",
            },
            "z8_zfg1_grain": {
                "enabled": True,
                "asset": "FENESTRA/ZF_GRAIN.BIN (or clean-room ZF_GRAIN_OPENSOURCE.BIN)",
                "strength": 3,
                "size": "Small (blur=3) or Medium (blur=5)",
                "mode": "Sharp (z8_mode_flags=1, preserves 45.4MP optical sharpness)",
            },
        },
    ),
}


# ---------------------------------------------------------------------------
# 2. Clean-Room Sensitometric & Subtractive Dye Math
# ---------------------------------------------------------------------------

def _richards_hd_curve(
    log_h: np.ndarray,
    d_min: np.ndarray,
    d_span: np.ndarray,
    gamma: np.ndarray,
    x0: np.ndarray,
    nu: float,
) -> np.ndarray:
    """
    Strictly monotonic C^infty generalized logistic (Richards) H&D characteristic curve.

    At log_h == x0, the exact derivative dD/d(log10 H) equals `gamma`.
      - nu < 1.0: softer highlight shoulder, crisper shadow toe (Vision3 5219 negative)
      - nu > 1.0: softer toe transition, smooth shoulder approach (2383 positive print)
    """
    nu_f = max(0.15, float(nu))
    peak_slope = (1.0 + nu_f) ** (-1.0 / nu_f - 1.0)
    k = gamma / np.maximum(d_span * peak_slope, 1e-9)
    u = np.clip(k * (log_h - x0), -40.0, 40.0)
    sig = (1.0 + nu_f * np.exp(-u)) ** (-1.0 / nu_f)
    return d_min + d_span * sig


def _angular_window(h_deg: np.ndarray, center_deg: float, half_width_deg: float, softness_deg: float) -> np.ndarray:
    """Smooth C^1 flat-top circular hue window in degrees."""
    d = np.abs(((h_deg - center_deg + 180.0) % 360.0) - 180.0)
    t = np.clip((d - half_width_deg) / max(softness_deg, 1e-6), 0.0, 1.0)
    return 0.5 * (1.0 + np.cos(math.pi * t))


def _solve_richards_x0_for_density(
    target_d: np.ndarray,
    d_min: np.ndarray,
    d_span: np.ndarray,
    gamma: np.ndarray,
    nu: float,
    x_at_target: float = 0.0,
) -> np.ndarray:
    """Solve x0 analytically so _richards_hd_curve(x_at_target) == target_d."""
    frac = np.clip((target_d - d_min) / np.maximum(d_span, 1e-9), 1e-4, 1.0 - 1e-4)
    nu_f = max(0.15, float(nu))
    peak_slope = (1.0 + nu_f) ** (-1.0 / nu_f - 1.0)
    k = gamma / np.maximum(d_span * peak_slope, 1e-9)
    u_req = -np.log((frac ** (-nu_f) - 1.0) / nu_f)
    return x_at_target - u_req / np.maximum(k, 1e-9)


def eval_cinestill_800t(
    rgb_srgb: np.ndarray,
    variant: str = "night",
    shoulder_mode: str = "full_range",
) -> np.ndarray:
    """
    Evaluate the clean-room CineStill 800T physical film simulation over sRGB [0, 1].

    Parameters
    ----------
    rgb_srgb : np.ndarray
        Input sRGB array of shape (..., 3) in [0, 1].
    variant : {"night", "day"}
        "night": Tungsten/neon balanced CineStill 800T (3200K native).
        "day"  : Uncorrected daylight-exposed 3200K stock with lab-balanced skin.
    shoulder_mode : {"full_range", "cinema_shoulder"}
        "full_range"     : Luminous filmic highlight shoulder peaking ~0.96-0.985 sRGB
                           (optimal for stock Nikon .NP3, Lightroom/DaVinci, and both
                           Pre-LUT and Post-LUT Z8 halation pipelines).
        "cinema_shoulder": Theatrical 2383 projection matte shoulder peaking ~0.88-0.91
                           with lifted matte toe (~0.032). Works cleanly with Z8's
                           Pre-LUT Red Halation pipeline (Red Halation -> 3D LUT -> Grain).
    """
    if variant not in VARIANTS:
        raise ValueError(f"Unknown variant '{variant}'; choose from {sorted(VARIANTS.keys())}")
    if shoulder_mode not in ("full_range", "cinema_shoulder"):
        raise ValueError(f"Unknown shoulder_mode '{shoulder_mode}'; choose full_range|cinema_shoulder")

    spec = VARIANTS[variant]
    arr = np.clip(np.asarray(rgb_srgb, dtype=np.float64), 0.0, 1.0)
    orig_shape = arr.shape
    pts = arr.reshape(-1, 3)

    # ------------------------------------------------------------------
    # Stage 1: sRGB -> Linear Scene Exposure + Remjet-Removed Base Flare
    # ------------------------------------------------------------------
    lin = srgb_to_linear(pts)
    flare = spec.flare_floor
    lin_flared = lin * (1.0 - flare) + flare

    # ------------------------------------------------------------------
    # Stage 2: Kodak 5219 Spectral Sensitivity & Tungsten/Daylight Gain
    # ------------------------------------------------------------------
    em_mat = np.asarray(spec.emulsion_matrix, dtype=np.float64)
    gains = np.asarray(spec.spectral_gain_rgb, dtype=np.float64)
    lin_em = np.maximum((lin_flared @ em_mat.T) * gains[None, :], 1e-6)

    # Log10 exposure anchored at 18% middle gray (0.18 linear -> 0.0 log10 H)
    ev_shift = spec.exposure_bias_ev * math.log10(2.0)
    log_h_neg = np.log10(lin_em / 0.18) + ev_shift

    # Reference endpoints for exact anchor normalization on the neutral axis
    ref_black_lin = np.array([flare, flare, flare], dtype=np.float64) * gains
    ref_mid_lin = np.array([0.18 * (1.0 - flare) + flare] * 3, dtype=np.float64) * gains
    ref_white_lin = np.array([1.0, 1.0, 1.0], dtype=np.float64) * gains

    log_h_ref_black = np.log10(np.maximum(ref_black_lin, 1e-6) / 0.18) + ev_shift
    log_h_ref_mid = np.log10(np.maximum(ref_mid_lin, 1e-6) / 0.18) + ev_shift
    log_h_ref_white = np.log10(np.maximum(ref_white_lin, 1e-6) / 0.18) + ev_shift

    # ------------------------------------------------------------------
    # Stage 3: Kodak 5219 H&D Negative Density (Status M + C-41 Push)
    # ------------------------------------------------------------------
    gamma_neg = KODAK_5219_GAMMA_ECN2 * spec.c41_gamma_boost
    # Anchor midpoint of negative H&D curve near 18% gray (slight channel offset per H-1-5219t)
    neg_x0 = np.array([-0.15, -0.18, -0.17], dtype=np.float64)

    d_neg = _richards_hd_curve(
        log_h_neg,
        KODAK_5219_DMIN[None, :],
        KODAK_5219_DSPAN[None, :],
        gamma_neg[None, :],
        neg_x0[None, :],
        spec.neg_richards_nu,
    )
    d_neg_mid = _richards_hd_curve(
        log_h_ref_mid,
        KODAK_5219_DMIN,
        KODAK_5219_DSPAN,
        gamma_neg,
        neg_x0,
        spec.neg_richards_nu,
    )
    d_neg_black = _richards_hd_curve(
        log_h_ref_black,
        KODAK_5219_DMIN,
        KODAK_5219_DSPAN,
        gamma_neg,
        neg_x0,
        spec.neg_richards_nu,
    )
    d_neg_white = _richards_hd_curve(
        log_h_ref_white,
        KODAK_5219_DMIN,
        KODAK_5219_DSPAN,
        gamma_neg,
        neg_x0,
        spec.neg_richards_nu,
    )

    # Subtract orange masking coupler base D_min & convert Status M analytical
    # density to narrow-band 2383 printing density (removes Status M filter green slope bias)
    status_m_to_print = float(np.mean(gamma_neg)) / gamma_neg
    d_net = (d_neg - KODAK_5219_DMIN[None, :]) * status_m_to_print[None, :]
    d_net_mid = (d_neg_mid - KODAK_5219_DMIN) * status_m_to_print
    d_net_black = (d_neg_black - KODAK_5219_DMIN) * status_m_to_print
    d_net_white = (d_neg_white - KODAK_5219_DMIN) * status_m_to_print

    s_dir = spec.dir_interlayer_strength
    m_dir = np.array(
        [
            [1.0 + 2.0 * s_dir, -s_dir, -s_dir],
            [-s_dir, 1.0 + 2.0 * s_dir, -s_dir],
            [-s_dir, -s_dir, 1.0 + 2.0 * s_dir],
        ],
        dtype=np.float64,
    )
    # Apply DIR around middle-gray density so neutral mid-gray stays anchored
    d_net_dir = (d_net - d_net_mid[None, :]) @ m_dir.T + d_net_mid[None, :]
    d_net_dir_black = (d_net_black - d_net_mid) @ m_dir.T + d_net_mid
    d_net_dir_white = (d_net_white - d_net_mid) @ m_dir.T + d_net_mid

    # ------------------------------------------------------------------
    # Stage 4: Kodak 2383 Print Film Positive Curve (Status A, LAD Aim)
    # ------------------------------------------------------------------
    print_span = KODAK_2383_DMAX - KODAK_2383_DMIN
    print_gamma = np.asarray(spec.print_gamma_rgb, dtype=np.float64)
    lad_target = KODAK_2383_LAD + np.asarray(spec.print_lad_offset_rgb, dtype=np.float64)
    print_x0 = _solve_richards_x0_for_density(
        lad_target,
        KODAK_2383_DMIN,
        print_span,
        print_gamma,
        spec.print_richards_nu,
        x_at_target=0.0,
    )

    # Printer projection: denser negative -> less light onto positive print -> lower print density
    scale_p = spec.print_exposure_scale
    log_h_print = -scale_p * (d_net_dir - d_net_mid[None, :])
    log_h_print_black = -scale_p * (d_net_dir_black - d_net_mid)
    log_h_print_white = -scale_p * (d_net_dir_white - d_net_mid)

    d_print = _richards_hd_curve(
        log_h_print,
        KODAK_2383_DMIN[None, :],
        print_span[None, :],
        print_gamma[None, :],
        print_x0[None, :],
        spec.print_richards_nu,
    )
    d_print_black = _richards_hd_curve(
        log_h_print_black,
        KODAK_2383_DMIN,
        print_span,
        print_gamma,
        print_x0,
        spec.print_richards_nu,
    )
    d_print_white = _richards_hd_curve(
        log_h_print_white,
        KODAK_2383_DMIN,
        print_span,
        print_gamma,
        print_x0,
        spec.print_richards_nu,
    )

    # Convert Status A theatrical print density to linear transmittance T = 10^(-D).
    # Per Hunt / Bartleson-Breneman (dark cinema theater surround ~1.5x vs sRGB display
    # surround ~1.0x), a theatrical 2383 print (net gamma ~1.7-1.9) must undergo
    # dark-to-sRGB surround adaptation before display-referred sRGB-to-sRGB application,
    # otherwise contrast is double-applied on top of camera OETF.
    t_raw = 10.0 ** (-d_print)
    t_white_ref = float(np.max(10.0 ** (-d_print_white)))
    t_black_ref = float(np.min(10.0 ** (-d_print_black)))
    t_mid_raw = float(np.mean(10.0 ** (-lad_target)))

    # Apply theatrical-to-sRGB surround compensation (Bartleson-Breneman / Hunt:
    # cinema dark-theater surround ~1.65x vs sRGB display surround ~1.0x) directly
    # in transmittance space, preserving 2383 D_min/D_max channel asymmetry and
    # yielding a true filmic net linear system gamma (~1.12-1.18) with zero
    # double-contrasting on top of camera sRGB OETF.
    surround_exp = 1.0 / 1.75
    t_surr = np.power(np.maximum(t_raw, 1e-12), surround_exp)
    t_surr_w = t_white_ref ** surround_exp
    t_surr_b = t_black_ref ** surround_exp
    t_view = np.clip((t_surr - t_surr_b) / max(t_surr_w - t_surr_b, 1e-9), 0.0, 1.0)

    # Apply shoulder / toe endpoint framing based on shoulder_mode
    if shoulder_mode == "full_range":
        # Luminous filmic range: clean deep toe (~0.012 sRGB) & warm open highlight (~0.96-0.985 sRGB)
        t_shaped = t_view / (1.0 + 0.08 * np.maximum(t_view - 0.55, 0.0) ** 1.6)
        t_max_scalar = 1.0 / (1.0 + 0.08 * (0.45 ** 1.6))
        t_lin = np.clip(t_shaped / t_max_scalar, 0.0, 1.0)
        srgb_stage4 = linear_to_srgb(t_lin)
        srgb_stage4 = 0.012 + 0.974 * srgb_stage4
    else:
        # Theatrical 2383 cinema shoulder: matte black toe (~0.032) & rolled-off white (~0.895)
        # Note: pairs cleanly with Z8's Pre-LUT Red Halation (Red Halation -> 3D LUT -> Grain).
        t_shaped = t_view / (1.0 + 0.30 * np.maximum(t_view - 0.35, 0.0) ** 1.45)
        t_max_scalar = 1.0 / (1.0 + 0.30 * (0.65 ** 1.45))
        t_lin = np.clip(t_shaped / t_max_scalar, 0.0, 1.0)
        srgb_stage4 = linear_to_srgb(t_lin)
        srgb_stage4 = 0.032 + 0.876 * srgb_stage4

    # Smooth physical shadow/highlight chromaticity reinforcement (vanishes softly at midtones)
    luma_s4 = (
        0.2126 * srgb_stage4[:, 0]
        + 0.7152 * srgb_stage4[:, 1]
        + 0.0722 * srgb_stage4[:, 2]
    )
    w_sh = (np.clip(1.0 - luma_s4 / 0.52, 0.0, 1.0) ** 1.7) * np.clip(luma_s4 / 0.06, 0.15, 1.0)
    w_hi = np.clip((luma_s4 - 0.48) / 0.52, 0.0, 1.0) ** 1.6

    sh_tint = np.asarray(spec.shadow_tint_rgb, dtype=np.float64)
    hi_tint = np.asarray(spec.highlight_tint_rgb, dtype=np.float64)
    srgb_split = np.clip(
        srgb_stage4 + w_sh[:, None] * sh_tint[None, :] + w_hi[:, None] * hi_tint[None, :],
        0.0,
        1.0,
    )

    # ------------------------------------------------------------------
    # Stage 5: OKLCh Subtractive Dye Shaping & Perceptual Gamut Mapping
    # ------------------------------------------------------------------
    lch = srgb_to_oklch(srgb_split)
    L, C, h = lch[:, 0], lch[:, 1], lch[:, 2]

    # Hue-sector windows in OKLCh degrees:
    #   Red ~ 25°, Orange/Skin ~ 55°, Yellow ~ 95°, Green ~ 140°, Cyan ~ 195°, Blue ~ 255°
    w_red = _angular_window(h, center_deg=24.0, half_width_deg=16.0, softness_deg=20.0)
    w_orange_skin = _angular_window(h, center_deg=56.0, half_width_deg=18.0, softness_deg=20.0)
    w_green = _angular_window(h, center_deg=142.0, half_width_deg=22.0, softness_deg=24.0)
    w_cyan = _angular_window(h, center_deg=198.0, half_width_deg=20.0, softness_deg=22.0)
    w_blue = _angular_window(h, center_deg=254.0, half_width_deg=20.0, softness_deg=24.0)

    # Smooth chroma gate so near-neutral grays do not jump in hue
    c_gate = np.clip((C - 0.012) / 0.045, 0.0, 1.0)
    c_gate = c_gate * c_gate * (3.0 - 2.0 * c_gate)

    # Hue shifts (subtle, physically motivated chromogenic dye placements)
    dh = (
        spec.red_hue_shift_deg * w_red
        + spec.orange_skin_warm_shift_deg * w_orange_skin
        + spec.green_hue_shift_deg * w_green
        + spec.blue_hue_shift_deg * w_blue
    ) * c_gate
    h_new = (h + dh) % 360.0

    # Midtone-peaked subtractive saturation envelope (Kodak 2383 peaks at L ~ 0.28..0.75)
    mid_sat_env = 0.88 + 0.14 * np.sin(math.pi * np.clip(L, 0.0, 1.0))
    # Gentle highlight desaturation on extreme speculars (L > 0.90) to prevent neon clipping
    hi_desat = 1.0 - 0.18 * (np.clip((L - 0.88) / 0.12, 0.0, 1.0) ** 1.5)

    c_mult = (
        spec.global_chroma_scale
        * mid_sat_env
        * hi_desat
        * (
            1.0
            + spec.red_chroma_boost * w_red
            + spec.orange_skin_chroma_boost * w_orange_skin
            + (spec.green_chroma_scale - 1.0) * w_green
            + spec.cyan_chroma_boost * w_cyan
            + spec.blue_chroma_boost * w_blue
        )
    )
    C_new = np.clip(C * c_mult, 0.0, 0.36)

    # Subtractive CMY dye density deepening on vivid reds & cyan-blues (like real film dyes)
    c_high = np.clip((C - 0.095) / 0.165, 0.0, 1.0)
    c_high = (c_high * c_high * (3.0 - 2.0 * c_high)) ** 1.15
    l_gate = np.clip((L - 0.18) / 0.30, 0.0, 1.0) * np.clip((0.96 - L) / 0.16, 0.0, 1.0)
    darken = (
        spec.subtractive_deepen_red * w_red
        + spec.subtractive_deepen_blue_cyan * np.maximum(w_cyan, w_blue)
    ) * c_high * l_gate
    L_new = np.clip(L * (1.0 - np.clip(darken, 0.0, 0.32)), 0.0, 1.0)

    out = _oklch_gamut_map_srgb(L_new, C_new, h_new)
    return out.reshape(orig_shape)


# ---------------------------------------------------------------------------
# 3. Diagnostic Probes & Full Preset Builder
# ---------------------------------------------------------------------------

def measure_physical_signatures(lut_3d: np.ndarray) -> Dict[str, Any]:
    """Measure quantitative CineStill 800T color & tonal signatures from a 3D LUT."""
    gray_x = np.linspace(0.0, 1.0, 33)
    gray_in = np.stack([gray_x, gray_x, gray_x], axis=-1)
    gray_out = tetrahedral_interpolate_lut(lut_3d, gray_in)
    gray_luma = 0.2126 * gray_out[:, 0] + 0.7152 * gray_out[:, 1] + 0.0722 * gray_out[:, 2]
    gray_lab = srgb_to_lab(gray_out)

    # Shadow (~18% sRGB = idx 6), Midtone (50% sRGB = idx 16), Highlight (~91% sRGB = idx 29), Peak White (idx 32)
    idx_sh, idx_mid, idx_hi, idx_w = 6, 16, 29, 32

    # Key color patches: Crimson Red, Warm Tungsten Amber, Skin Tone, Foliage Green, Cyan Neon, Cobalt Blue
    probes = {
        "crimson_red": np.array([[0.82, 0.14, 0.16]]),
        "tungsten_amber": np.array([[0.95, 0.68, 0.28]]),
        "light_skin": np.array([[0.76, 0.58, 0.49]]),
        "dark_skin": np.array([[0.45, 0.32, 0.26]]),
        "foliage_green": np.array([[0.22, 0.52, 0.24]]),
        "neon_cyan": np.array([[0.12, 0.76, 0.80]]),
        "cobalt_blue": np.array([[0.16, 0.32, 0.78]]),
    }
    probe_stats: Dict[str, Dict[str, Any]] = {}
    for pname, pin in probes.items():
        pout = tetrahedral_interpolate_lut(lut_3d, pin)
        lch_in = srgb_to_oklch(pin)[0]
        lch_out = srgb_to_oklch(pout)[0]
        dh = float(((lch_out[2] - lch_in[2] + 180.0) % 360.0) - 180.0)
        probe_stats[pname] = {
            "in_rgb": [round(float(v), 4) for v in pin[0]],
            "out_rgb": [round(float(v), 4) for v in pout[0]],
            "oklch_delta_L": round(float(lch_out[0] - lch_in[0]), 4),
            "oklch_chroma_ratio": round(float(lch_out[1] / max(lch_in[1], 1e-6)), 4),
            "oklch_delta_hue_deg": round(dh, 2),
        }

    return {
        "black_point_rgb": [round(float(v), 4) for v in gray_out[0]],
        "white_point_rgb": [round(float(v), 4) for v in gray_out[idx_w]],
        "peak_white_luma": round(float(gray_luma[idx_w]), 4),
        "shadow_gray_rgb": [round(float(v), 4) for v in gray_out[idx_sh]],
        "shadow_gray_lab": [round(float(v), 2) for v in gray_lab[idx_sh]],
        "shadow_B_minus_R": round(float(gray_out[idx_sh, 2] - gray_out[idx_sh, 0]), 4),
        "shadow_G_minus_R": round(float(gray_out[idx_sh, 1] - gray_out[idx_sh, 0]), 4),
        "midtone_gray_rgb": [round(float(v), 4) for v in gray_out[idx_mid]],
        "midtone_gray_lab": [round(float(v), 2) for v in gray_lab[idx_mid]],
        "highlight_gray_rgb": [round(float(v), 4) for v in gray_out[idx_hi]],
        "highlight_gray_lab": [round(float(v), 2) for v in gray_lab[idx_hi]],
        "highlight_R_minus_B": round(float(gray_out[idx_hi, 0] - gray_out[idx_hi, 2]), 4),
        "gray_min_luma_step": round(float(np.min(np.diff(gray_luma))), 5),
        "gray_strictly_monotonic": bool(float(np.min(np.diff(gray_luma))) > 0.0),
        "color_probes": probe_stats,
    }


def build_variant_assets(
    variant_key: str,
    out_dir: str,
    shoulder_mode: str = "full_range",
    grid_size: int = 33,
    camera_baseline: str = "zero_fc",
    use_quadrature: bool = True,
) -> Dict[str, Any]:
    """
    Build, export, and strictly validate both .cube (33^3) and .NP3 (0310) for one variant.
    """
    spec = VARIANTS[variant_key]
    os.makedirs(out_dir, exist_ok=True)

    eval_fn = lambda pts: eval_cinestill_800t(pts, variant=variant_key, shoulder_mode=shoulder_mode)

    # Pin exact neutral gray diagonal so neutral ramp matches analytical H&D curve cleanly
    axis = np.linspace(0.0, 1.0, grid_size, dtype=np.float64)
    gray_pts = np.stack([axis, axis, axis], axis=-1)
    gray_diag = eval_fn(gray_pts)

    if use_quadrature:
        lut_3d = project_function_to_lut_quadrature(
            eval_fn=eval_fn,
            grid_size=grid_size,
            fixed_gray_diag=gray_diag,
            laplacian_reg=5e-6,
        )
    else:
        bb, gg, rr = np.meshgrid(axis, axis, axis, indexing="ij")
        grid_pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
        lut_3d = eval_fn(grid_pts).reshape(grid_size, grid_size, grid_size, 3)

    # Verify continuous tetrahedral interpolation fidelity of the 33^3 LUT vs analytical model
    rng = np.random.default_rng(20261211 if variant_key == "night" else 20261212)
    test_pts = rng.uniform(0.0, 1.0, size=(2000, 3))
    lut_pred = tetrahedral_interpolate_lut(lut_3d, test_pts)
    analytic_ref = eval_fn(test_pts)
    lut_de = summarize_delta_e(delta_e2000_srgb(lut_pred, analytic_ref))

    suffix = "_Cinema" if shoulder_mode == "cinema_shoulder" else ""
    cube_name = spec.cube_filename.replace("_33.cube", f"{suffix}_33.cube")
    np3_name_file = spec.np3_filename.replace(".NP3", f"{suffix}.NP3")
    profile_name = f"{spec.np3_name}{' Cin' if suffix else ''}"

    cube_path = os.path.join(out_dir, cube_name)
    np3_path = os.path.join(out_dir, np3_name_file)

    cube_rep = write_cube_file(
        path=cube_path,
        lut_3d=lut_3d,
        title=f"{spec.display_name} [{shoulder_mode}]",
        comments=[
            f"Clean-room CineStill 800T ({variant_key}, {shoulder_mode})",
            "Sensitometry: Kodak Vision3 500T 5219 (H-1-5219t) + Kodak 2383 Print (H-1-2383t)",
            "Zero camera-to-camera conversion; zero proprietary vendor LUTs or firmware data",
        ],
        strict_embedded=(grid_size <= 33),
    )
    if not cube_rep.valid or not cube_rep.embedded_cube_c_compatible:
        raise RuntimeError(f"{cube_path} failed strict embedded cube validation: {cube_rep.errors}")

    # Fit universal Nikon Flexible Color .NP3 (0310) directly to the 33^3 LUT
    np3_comment = f"Open CS800T ({variant_key}/{shoulder_mode}) 5219+2383"
    profile, np3_bytes, np3_fit_rep = fit_np3_from_lut(
        lut_3d=lut_3d,
        np3_path=np3_path,
        name=profile_name,
        sharpening=spec.np3_sharpening,
        mid_range_sharpening=spec.np3_mid_sharpening,
        clarity=spec.np3_clarity,
        include_tone_curve=True,
        n_curve_pts=17,
        camera_baseline=camera_baseline,
        description=np3_comment,
    )

    # Explicit independent disk round-trip verification (read -> parse_np3 -> validate_np3)
    with open(np3_path, "rb") as f:
        disk_bytes = f.read()
    reparsed = parse_np3(disk_bytes)
    _, val_rep = validate_np3(disk_bytes)
    if not val_rep.valid or not val_rep.round_trip_exact or asdict(reparsed) != asdict(profile):
        raise RuntimeError(f"{np3_path} failed strict .NP3 0310 round-trip verification: {val_rep.errors}")

    # Compute independent 4-region CIEDE2000 fidelity of .NP3 (0310) vs 33^3 .cube on dense probe set
    np3_test_pred = apply_np3_preview(test_pts, reparsed)
    np3_subdomains_2000 = evaluate_subdomain_delta_e(test_pts, np3_test_pred, lut_pred)

    signatures = measure_physical_signatures(lut_3d)

    return {
        "variant_id": spec.variant_id,
        "display_name": spec.display_name,
        "shoulder_mode": shoulder_mode,
        "camera_baseline": camera_baseline,
        "description": spec.description,
        "files": {
            "cube_33": os.path.basename(cube_path),
            "np3_0310": os.path.basename(np3_path),
        },
        "cube_validation": asdict(cube_rep),
        "lut_vs_analytic_deltaE00": lut_de,
        "np3_validation": asdict(val_rep),
        "np3_profile_summary": {
            "name": reparsed.name,
            "version": reparsed.version,
            "byte_size": len(disk_bytes),
            "sharpening": reparsed.sharpening,
            "mid_range_sharpening": reparsed.mid_range_sharpening,
            "clarity": reparsed.clarity,
            "saturation": reparsed.saturation,
            "tone_curve_points": reparsed.tone_curve_points,
            "color_blender": {k: asdict(v) for k, v in reparsed.color_blender.items()},
            "cg_shadows": asdict(reparsed.cg_shadows),
            "cg_midtone": asdict(reparsed.cg_midtone),
            "cg_highlights": asdict(reparsed.cg_highlights),
            "cg_blending": reparsed.cg_blending,
            "cg_balance": reparsed.cg_balance,
            "description": reparsed.description,
        },
        "np3_vs_cube_deltaE00_fit_grid": np3_fit_rep["subdomains_vs_target"],
        "np3_vs_cube_deltaE00_random_2000": np3_subdomains_2000,
        "physical_signatures": signatures,
        "recommended_settings": spec.recommended_settings,
    }


def build_all_presets(
    out_dir: str,
    shoulder_mode: str = "full_range",
    grid_size: int = 33,
    camera_baseline: str = "zero_fc",
    use_quadrature: bool = True,
) -> Dict[str, Any]:
    """Generate both CS800T_Night and CS800T_Day assets and write cs800t_presets.json."""
    os.makedirs(out_dir, exist_ok=True)
    results: Dict[str, Any] = {}
    for key in ("night", "day"):
        results[key] = build_variant_assets(
            variant_key=key,
            out_dir=out_dir,
            shoulder_mode=shoulder_mode,
            grid_size=grid_size,
            camera_baseline=camera_baseline,
            use_quadrature=use_quadrature,
        )

    manifest = {
        "schema_version": "1.0.0",
        "generator": "build_cinestill_800t_preset.py",
        "license": "CC-BY-NC-SA-4.0 + EXCEPTIONS.md",
        "provenance": "100% clean-room open film science (zero vendor LUTs, zero camera-to-camera conversion)",
        "sensitometry_sources": [
            {
                "tag": "[官方数据表]",
                "name": "Eastman Kodak Publication H-1-5219t (Nov 2007 / Mar 2022)",
                "subject": "KODAK VISION3 500T Color Negative Film 5219/7219 (3200K, Status M)",
            },
            {
                "tag": "[官方数据表]",
                "name": "Eastman Kodak Publication H-1-2383t (Mar 2005 / 2022) & H-61B",
                "subject": "KODAK VISION Color Print Film 2383/3383 (Status A, LAD 1.09/1.06/1.03)",
            },
            {
                "tag": "[开源项目实证]",
                "name": "JanLohse/spectral_film_lut (MIT License)",
                "url": "https://github.com/JanLohse/spectral_film_lut",
                "subject": "Cross-verification of digitized H-1-5219t and H-1-2383t landmarks",
            },
            {
                "tag": "[开源项目实证]",
                "name": "ssssota/nikon-flexible-color-picture-control (MIT License)",
                "url": "https://github.com/ssssota/nikon-flexible-color-picture-control",
                "subject": "Nikon Flexible Color .NP3 (0310) binary serializer/parser layout",
            },
        ],
        "shoulder_mode": shoulder_mode,
        "z8_pre_lut_halation_note": (
            "In our patched Z8 C 3.11 pipeline, Red Halation (hdf_style=3) runs Pre-LUT "
            "(Red Halation -> 3D LUT -> ZFG1 Grain), so BOTH --full-range and --cinema-shoulder "
            "preserve full specular red halation without threshold starvation. "
            "Default --full-range additionally preserves open highlight brightness on stock "
            "Nikon bodies (.NP3), Lightroom/DaVinci, and unpatched Post-LUT pipelines."
        ),
        "presets": results,
    }

    json_path = os.path.join(out_dir, "cs800t_presets.json")
    with open(json_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write("\n")
    manifest["manifest_path"] = os.path.abspath(json_path)
    return manifest


def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build clean-room CineStill 800T 33^3 .cube LUTs and Nikon Flexible Color .NP3 (0310) presets."
    )
    default_out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "presets")
    parser.add_argument("--out-dir", default=default_out, help="Output directory for .cube, .NP3, and JSON")
    parser.add_argument(
        "--variant",
        choices=["all", "night", "day"],
        default="all",
        help="Which CineStill 800T variant(s) to generate (default: all)",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--full-range",
        dest="shoulder_mode",
        action="store_const",
        const="full_range",
        help="Luminous filmic shoulder peaking ~0.96-0.985 sRGB (default)",
    )
    mode_group.add_argument(
        "--cinema-shoulder",
        dest="shoulder_mode",
        action="store_const",
        const="cinema_shoulder",
        help="Theatrical 2383 matte shoulder peaking ~0.88-0.91 sRGB (pairs cleanly with Z8 Pre-LUT Red Halation)",
    )
    parser.set_defaults(shoulder_mode="full_range")
    parser.add_argument(
        "--grid-size",
        type=int,
        default=33,
        help="3D LUT grid size per axis (default: 33 for embedded cube.c parity)",
    )
    parser.add_argument(
        "--baseline",
        choices=["zero_fc", "nikon_standard"],
        default="zero_fc",
        help="Nikon .NP3 fitting camera baseline (default: zero_fc for 1:1 sRGB parity)",
    )
    parser.add_argument(
        "--no-quadrature",
        action="store_true",
        help="Skip A3 tetrahedral Gauss-quadrature projection and sample LUT grid directly",
    )
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    if args.variant == "all":
        manifest = build_all_presets(
            out_dir=args.out_dir,
            shoulder_mode=args.shoulder_mode,
            grid_size=args.grid_size,
            camera_baseline=args.baseline,
            use_quadrature=not args.no_quadrature,
        )
        for key, item in manifest["presets"].items():
            sig = item["physical_signatures"]
            de_all = item["np3_vs_cube_deltaE00_fit_grid"]["all"]
            de_skin = item["np3_vs_cube_deltaE00_fit_grid"]["skin"]
            de_gray = item["np3_vs_cube_deltaE00_fit_grid"]["gray"]
            de_sat = item["np3_vs_cube_deltaE00_fit_grid"]["high_sat"]
            print(
                f"[{key.upper():5s}] {item['display_name']} ({args.shoulder_mode})\n"
                f"  .cube : {item['files']['cube_33']} "
                f"({item['cube_validation']['byte_size']} B, valid={item['cube_validation']['valid']}, "
                f"cube.c={item['cube_validation']['embedded_cube_c_compatible']})\n"
                f"  .NP3  : {item['files']['np3_0310']} "
                f"({item['np3_validation']['byte_size']} B, ver={item['np3_validation']['version']}, "
                f"roundtrip={item['np3_validation']['round_trip_exact']})\n"
                f"  Tonal : black={sig['black_point_rgb']}, white={sig['white_point_rgb']} "
                f"(peak_Y={sig['peak_white_luma']}), mono={sig['gray_strictly_monotonic']}\n"
                f"  Split : shadow(B-R)={sig['shadow_B_minus_R']:+.4f}, "
                f"highlight(R-B)={sig['highlight_R_minus_B']:+.4f}\n"
                f"  dE00  : NP3 vs .cube (median/mean/p95) — "
                f"all={de_all['median']:.2f}/{de_all['mean']:.2f}/{de_all['p95']:.2f}, "
                f"skin={de_skin['median']:.2f}, gray={de_gray['median']:.2f}, "
                f"high_sat={de_sat['median']:.2f}"
            )
        print(f"Manifest written to: {manifest['manifest_path']}")
    else:
        item = build_variant_assets(
            variant_key=args.variant,
            out_dir=args.out_dir,
            shoulder_mode=args.shoulder_mode,
            grid_size=args.grid_size,
            camera_baseline=args.baseline,
            use_quadrature=not args.no_quadrature,
        )
        print(json.dumps(item, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
