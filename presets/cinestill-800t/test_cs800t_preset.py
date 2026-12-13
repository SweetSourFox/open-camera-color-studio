# -*- coding: utf-8 -*-
"""
Automated verification test suite for the clean-room CineStill 800T preset generator.

Verifies:
1. Determinism (byte-identical .cube and .NP3 outputs across repeated builds).
2. Strict .cube validation (33^3 grid, <= 2 MiB, embedded_cube_c_compatible=True,
   monotonic neutral ramp, smooth 3D tetrahedral interpolation, zero NaN/Inf/out-of-range,
   sub-0.15 median dE00 vs continuous analytic film model).
3. Universal Nikon Flexible Color .NP3 (0310) binary round-trip via parse_np3 + validate_np3.
4. Physical CineStill 800T (Kodak Vision3 500T 5219 + 2383 print) color signatures:
   - Deep cyan-teal shadow cast (B > G > R, Lab a* < 0, b* < -2.0)
   - Warm tungsten-amber Night highlights (R > G > B, Lab b* > +3.0)
   - Uncorrected cool cyan-blue Day cast relative to Night while preserving healthy warm skin
   - Crimson-red retention without hue collapse
   - Clean white-point separation between --full-range and --cinema-shoulder modes
5. Four-region CIEDE2000 fidelity bounds for .NP3 (0310) approximation vs 33^3 .cube.
6. Structured JSON manifest completeness (camera WB, EV, ADL, Z8 Red Halation & ZFG1 grain).

License: CC BY-NC-SA 4.0 + EXCEPTIONS.md
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

PRESET_DIR = Path(__file__).resolve().parent
PRESETS_OUT = PRESET_DIR / "presets"
CALIBRATOR_DIR = Path(__file__).resolve().parents[2] / "calibrator"

if str(PRESET_DIR) not in sys.path:
    sys.path.insert(0, str(PRESET_DIR))
if str(CALIBRATOR_DIR) not in sys.path:
    sys.path.insert(0, str(CALIBRATOR_DIR))

from color_math import (  # noqa: E402
    srgb_to_lab,
    tetrahedral_interpolate_lut,
    validate_and_load_cube,
)
from np3_format import apply_np3_preview, parse_np3, validate_np3  # noqa: E402

import build_cinestill_800t_preset as cs800t  # noqa: E402


EXPECTED_PRESET_FILES = [
    "CS800T_Night_33.cube",
    "CS800T_Day_33.cube",
    "CS800T_Night.NP3",
    "CS800T_Day.NP3",
    "cs800t_presets.json",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_prebuilt_assets_exist():
    for fname in EXPECTED_PRESET_FILES:
        fpath = PRESETS_OUT / fname
        assert fpath.is_file(), f"Missing expected generated artifact: {fpath}"
        assert fpath.stat().st_size > 0, f"Empty generated artifact: {fpath}"


@pytest.mark.parametrize(
    "variant,cube_name",
    [
        ("night", "CS800T_Night_33.cube"),
        ("day", "CS800T_Day_33.cube"),
    ],
)
def test_cube_strict_validation_and_smoothness(variant: str, cube_name: str):
    cube_path = PRESETS_OUT / cube_name
    lut, report = validate_and_load_cube(cube_path)

    assert report.valid is True, f"Cube validation errors: {report.errors}"
    assert report.grid_size == 33
    assert report.entry_count == 33 ** 3
    assert report.byte_size <= 2 * 1024 * 1024
    assert report.embedded_cube_c_compatible is True
    assert report.has_nan_or_inf is False
    assert report.min_value >= 0.0 and report.max_value <= 1.0
    assert report.gray_axis_monotonic_luma is True
    assert lut.shape == (33, 33, 33, 3)

    # Verify smooth 3D tetrahedral interpolation with zero harsh jumps or NaN
    ramp = np.linspace(0.0, 1.0, 129, dtype=np.float64)
    neutral_in = np.stack([ramp, ramp, ramp], axis=-1)
    neutral_out = tetrahedral_interpolate_lut(lut, neutral_in)
    assert np.all(np.isfinite(neutral_out))
    assert np.all((neutral_out >= 0.0) & (neutral_out <= 1.0))

    luma = 0.2126 * neutral_out[:, 0] + 0.7152 * neutral_out[:, 1] + 0.0722 * neutral_out[:, 2]
    diffs = np.diff(luma)
    assert float(np.min(diffs)) > 0.0, f"{variant} neutral ramp not strictly monotonic"
    assert float(np.max(diffs)) < 0.035, f"{variant} neutral ramp has excessive jump: {np.max(diffs)}"

    # Verify 3D diagonal smoothness across a hue ring at mid-lightness
    angles = np.linspace(0.0, 2.0 * np.pi, 73, endpoint=True)
    ring = np.stack(
        [
            0.50 + 0.30 * np.cos(angles),
            0.50 + 0.30 * np.cos(angles - 2.0 * np.pi / 3.0),
            0.50 + 0.30 * np.cos(angles + 2.0 * np.pi / 3.0),
        ],
        axis=-1,
    )
    ring_out = tetrahedral_interpolate_lut(lut, np.clip(ring, 0.0, 1.0))
    step_rgb = np.linalg.norm(np.diff(ring_out, axis=0), axis=-1)
    assert float(np.max(step_rgb)) < 0.08, f"{variant} hue ring discontinuity: {np.max(step_rgb)}"


@pytest.mark.parametrize(
    "variant,np3_name",
    [
        ("night", "CS800T_Night.NP3"),
        ("day", "CS800T_Day.NP3"),
    ],
)
def test_np3_0310_binary_roundtrip_and_preview(variant: str, np3_name: str):
    np3_path = PRESETS_OUT / np3_name
    raw = np3_path.read_bytes()
    parsed = parse_np3(raw)
    validated_profile, report = validate_np3(raw)

    assert report.valid is True, f"NP3 validation errors: {report.errors}"
    assert report.version == "0310"
    assert report.format_family == "flexible_0310"
    assert report.camera_compatible_expeed7 is True
    assert report.round_trip_exact is True
    assert report.tone_curve_monotonic is True
    assert validated_profile is not None
    assert parsed.version == "0310"
    assert parsed.tone_curve_raw_257 is not None and len(parsed.tone_curve_raw_257) == 257
    assert np.all(np.diff(parsed.tone_curve_raw_257) >= 0), "NP3 257-entry tone curve must be monotonic"
    assert len(parsed.name) <= 19
    assert parsed.name.isascii()

    # Confirm preview evaluation works cleanly over full sRGB cube
    grid = np.linspace(0.0, 1.0, 9, dtype=np.float64)
    rr, gg, bb = np.meshgrid(grid, grid, grid, indexing="ij")
    pts = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
    preview = apply_np3_preview(pts, parsed)
    assert preview.shape == pts.shape
    assert np.all(np.isfinite(preview))
    assert np.all((preview >= 0.0) & (preview <= 1.0))


def test_cinestill_800t_physical_color_signatures():
    night_lut, _ = validate_and_load_cube(PRESETS_OUT / "CS800T_Night_33.cube")
    day_lut, _ = validate_and_load_cube(PRESETS_OUT / "CS800T_Day_33.cube")

    probes = np.array(
        [
            [0.0, 0.0, 0.0],          # 0: black
            [0.1875, 0.1875, 0.1875], # 1: shadow gray
            [0.50, 0.50, 0.50],       # 2: midtone gray
            [0.875, 0.875, 0.875],    # 3: highlight gray
            [1.0, 1.0, 1.0],          # 4: peak white
            [0.82, 0.14, 0.16],       # 5: crimson red
            [0.76, 0.58, 0.49],       # 6: light skin
        ],
        dtype=np.float64,
    )
    night_out = tetrahedral_interpolate_lut(night_lut, probes)
    day_out = tetrahedral_interpolate_lut(day_lut, probes)

    # 1. Both variants keep deep non-crushed filmic black toe and open full-range highlight
    assert np.all(night_out[0] > 0.002)
    assert np.all(day_out[0] > 0.002)
    night_peak_y = 0.2126 * night_out[4, 0] + 0.7152 * night_out[4, 1] + 0.0722 * night_out[4, 2]
    day_peak_y = 0.2126 * day_out[4, 0] + 0.7152 * day_out[4, 1] + 0.0722 * day_out[4, 2]
    assert night_peak_y >= 0.95, f"Full-range Night peak white too dim: {night_peak_y}"
    assert day_peak_y >= 0.95, f"Full-range Day peak white too dim: {day_peak_y}"

    # 2. Cyan-teal shadow cast on both Night and Day (B > G > R, Lab a* < 0, b* < -2.0)
    for label, out in [("night", night_out), ("day", day_out)]:
        sh_rgb = out[1]
        assert sh_rgb[2] > sh_rgb[1] > sh_rgb[0], f"{label} shadow lacks cyan-teal ordering: {sh_rgb}"
        sh_lab = srgb_to_lab(sh_rgb[None, :])[0]
        assert sh_lab[2] < -2.0, f"{label} shadow Lab b* not cool enough: {sh_lab}"
        assert sh_lab[1] < 0.0, f"{label} shadow Lab a* not teal-green enough: {sh_lab}"

    # 3. Night variant produces warm tungsten-amber highlights (R > G > B, Lab b* > +3.0)
    hi_night = night_out[3]
    assert hi_night[0] > hi_night[1] > hi_night[2], f"Night highlight not warm tungsten: {hi_night}"
    hi_night_lab = srgb_to_lab(hi_night[None, :])[0]
    assert hi_night_lab[2] > 3.0, f"Night highlight Lab b* not amber enough: {hi_night_lab}"

    # 4. Day variant is distinctly cooler in midtones than Night (uncorrected 3200K in daylight)
    mid_night_lab = srgb_to_lab(night_out[2:3])[0]
    mid_day_lab = srgb_to_lab(day_out[2:3])[0]
    assert mid_day_lab[2] < mid_night_lab[2] - 2.0, (
        f"Day midtone should be cooler than Night: day b*={mid_day_lab[2]:.2f}, "
        f"night b*={mid_night_lab[2]:.2f}"
    )

    # 5. Warm skin tone remains warm (Lab a* > 4, b* > 8) even under Day cool cast
    for label, out in [("night", night_out), ("day", day_out)]:
        skin_lab = srgb_to_lab(out[6:7])[0]
        assert skin_lab[1] > 4.0 and skin_lab[2] > 8.0, f"{label} skin tone washed/green: {skin_lab}"

    # 6. Crimson red retains strong red dominance & high chroma
    for label, out in [("night", night_out), ("day", day_out)]:
        red_rgb = out[5]
        assert red_rgb[0] > 0.80 and red_rgb[0] - max(red_rgb[1], red_rgb[2]) > 0.70, (
            f"{label} crimson red lost saturation: {red_rgb}"
        )


def test_determinism_and_cinema_shoulder_option(tmp_path: Path):
    # Rebuild full_range into tmp_path and verify byte-for-byte determinism vs prebuilt assets
    rebuilt_full = tmp_path / "full"
    cs800t.build_all_presets(str(rebuilt_full), shoulder_mode="full_range")

    for fname in ["CS800T_Night_33.cube", "CS800T_Day_33.cube", "CS800T_Night.NP3", "CS800T_Day.NP3"]:
        assert _sha256(rebuilt_full / fname) == _sha256(PRESETS_OUT / fname), (
            f"Non-deterministic build detected for {fname}"
        )

    # Build cinema_shoulder mode and confirm rolled-off white (~0.88-0.93) and lifted matte toe
    rebuilt_cinema = tmp_path / "cinema"
    rebuilt_cinema.mkdir(parents=True, exist_ok=True)
    night_cinema = cs800t.build_variant_assets(
        variant_key="night",
        out_dir=str(rebuilt_cinema),
        shoulder_mode="cinema_shoulder",
    )
    sig = night_cinema["physical_signatures"]
    assert 0.87 <= sig["peak_white_luma"] <= 0.93, f"Unexpected cinema shoulder white: {sig['peak_white_luma']}"
    assert sig["black_point_rgb"][1] > 0.03, f"Cinema shoulder toe not matte-lifted: {sig['black_point_rgb']}"
    assert night_cinema["cube_validation"]["valid"] is True
    assert night_cinema["np3_validation"]["valid"] is True


def test_manifest_and_np3_fidelity_bounds():
    manifest_path = PRESETS_OUT / "cs800t_presets.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["license"] == "CC-BY-NC-SA-4.0 + EXCEPTIONS.md"
    assert "zero camera-to-camera conversion" in manifest["provenance"]
    assert len(manifest["sensitometry_sources"]) >= 3
    assert set(manifest["presets"].keys()) == {"night", "day"}

    for variant in ("night", "day"):
        entry = manifest["presets"][variant]
        assert entry["cube_validation"]["valid"] is True
        assert entry["cube_validation"]["embedded_cube_c_compatible"] is True
        assert entry["np3_validation"]["valid"] is True
        assert entry["np3_validation"]["round_trip_exact"] is True
        assert entry["lut_vs_analytic_deltaE00"]["median"] < 0.05

        # Check all 4 CIEDE2000 fidelity regions exist and stay within tight Flexible Color 0310 bounds
        fid = entry["np3_vs_cube_deltaE00_random_2000"]
        for region in ("all", "skin", "gray", "high_sat"):
            assert region in fid
            assert fid[region]["median"] > 0.0
        assert fid["all"]["median"] < 3.0, f"{variant} overall NP3 median dE00 too high: {fid['all']}"
        assert fid["skin"]["median"] < 3.5, f"{variant} skin NP3 median dE00 too high: {fid['skin']}"
        assert fid["high_sat"]["median"] < 3.0, f"{variant} high_sat NP3 median dE00 too high: {fid['high_sat']}"

        # Verify companion camera & Z8 firmware settings are present
        rec = entry["recommended_settings"]
        assert "in_camera_white_balance" in rec
        assert "exposure_compensation_ev" in rec
        assert "active_d_lighting" in rec
        assert rec["z8_red_halation"]["hdf_style"] == 3
        assert rec["z8_zfg1_grain"]["enabled"] is True
