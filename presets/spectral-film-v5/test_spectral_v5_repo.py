#!/usr/bin/env python3
"""
Standalone Clean-Room Pytest Suite for V5 Anti-Banding 38-Band Spectral Film Suite (CC BY-NC-SA 4.0 + EXCEPTIONS.md),
Continuous Optical Halation V4 metrics, and Direct-Out Original Negative Suite.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

V5_DIR = Path(__file__).resolve().parent
CALIBRATOR_DIR = V5_DIR.parents[1] / "calibrator"
for p in (V5_DIR, CALIBRATOR_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from color_math import delta_e2000_srgb, summarize_delta_e, validate_and_load_cube  # noqa: E402
from np3_format import parse_np3, validate_np3  # noqa: E402
import datasheet_curves as dc  # noqa: E402
import spectral_film_engine_v5 as v5  # noqa: E402


def test_v5_anti_banding_ramps_and_direct_negative_shadow_lift() -> None:
    assert len(dc.WAVELENGTHS_NM) == 38
    rng = np.random.default_rng(5252)
    pts = rng.uniform(0.0, 1.0, size=(400, 3))
    rec = v5.spectrum_to_srgb_d65(v5.upsample_srgb_to_spectrum(pts))
    assert summarize_delta_e(delta_e2000_srgb(pts, rec))["median"] < 0.005

    t = np.linspace(0.0, 1.0, 256, dtype=np.float64)
    ramps = {
        "gray": np.stack([t, t, t], axis=-1),
        "pure_red": np.stack([t, np.zeros_like(t), np.zeros_like(t)], axis=-1),
        "pure_blue": np.stack([np.zeros_like(t), np.zeros_like(t), t], axis=-1),
        "blue_to_white_sky": np.stack([t * 0.85, 0.30 + 0.60 * t, np.ones_like(t) * 0.95], axis=-1),
    }
    for pid in ("cs800t_night", "vision3_500t_night", "vision3_250d", "cs800t_night_directneg", "vision3_250d_directneg"):
        for rn, r in ramps.items():
            max_step = float(np.abs(np.diff(v5.eval_spectral_film_v5(r, pid) * 255.0, axis=0)).max())
            assert max_step <= 4.8, f"{pid} {rn} exceeded smooth Float64 bound: {max_step:.2f} ADU"

    # Both 2383 Print (no shadow crush) and Direct-Negative (even more open shadow latitude) at sRGB 0.20
    p20 = np.array([[0.20, 0.20, 0.20]], dtype=np.float64)
    for p2383, pdir in [("cs800t_night", "cs800t_night_directneg"), ("vision3_250d", "vision3_250d_directneg")]:
        o_p = v5.eval_spectral_film_v5(p20, p2383)[0]
        o_d = v5.eval_spectral_film_v5(p20, pdir)[0]
        y_p = float(0.2126 * o_p[0] + 0.7152 * o_p[1] + 0.0722 * o_p[2])
        y_d = float(0.2126 * o_d[0] + 0.7152 * o_d[1] + 0.0722 * o_d[2])
        assert 0.16 <= y_p <= 0.24, f"{p2383} sRGB 0.20 out of range: {y_p}"
        assert y_d / max(y_p, 1e-6) >= 1.30 and y_d >= 0.24


def test_all_17_v5_cubes_and_oklab_np3_profiles() -> None:
    manifests = [
        (V5_DIR / "presets/v5_spectral_presets.json", 9),
        (V5_DIR / "presets-direct-negative/v5_direct_negative_presets.json", 5),
        (V5_DIR / "presets-cinema/v5_spectral_cinema_presets.json", 3),
    ]
    total = 0
    for mp, exp_cnt in manifests:
        assert mp.exists(), f"Missing manifest: {mp}"
        m = json.loads(mp.read_text(encoding="utf-8"))
        assert len(m["presets"]) == exp_cnt
        for pid, item in m["presets"].items():
            total += 1
            cube_p = mp.parent / item["files"]["cube_33"]
            np3_p = mp.parent / item["files"]["np3_0310"]
            assert cube_p.exists() and np3_p.exists()

            lut, rep = validate_and_load_cube(cube_p, strict_embedded=True)
            assert rep.valid and rep.embedded_cube_c_compatible and rep.gray_axis_monotonic_luma, (pid, rep.errors)
            assert lut.shape == (33, 33, 33, 3)

            prof = parse_np3(np3_p.read_bytes())
            _, nrep = validate_np3(np3_p.read_bytes())
            assert nrep.valid and nrep.round_trip_exact, (pid, nrep.errors)
            assert prof.cg_highlights.brightness == 0
            assert prof.cg_midtone.brightness == 0
            assert prof.cg_shadows.brightness == 0

            flips = item["np3_fit_diagnostics"]["curve_sign_flips_gt_0008"]
            de_med = item["np3_vs_cube_deltaE00_random_2000"]["all"]["median"]
            assert flips <= 4, f"{mp.name}/{pid} flips={flips}"
            assert de_med < 4.3, f"{mp.name}/{pid} median dE00={de_med}"
    assert total == 17


def test_v5_benchmark_and_halation_v4_artifacts() -> None:
    bench = json.loads((V5_DIR / "v4_vs_v5_banding_and_directneg_benchmark.json").read_text(encoding="utf-8"))
    assert len(bench["direct_negative_vs_2383_print"]) == 5
    for pid, entry in bench["arm64_nv16_full_pipeline_banding"].items():
        assert entry["gray"]["v5_lut_hal_v4"]["shadow_inversions_lt_m25"] == 0
    hal = json.loads((V5_DIR / "halation_v4_verification.json").read_text(encoding="utf-8"))
    assert hal["bitexact_x86_arm64"]["profile_0"] is True
    assert hal["bitexact_x86_arm64"]["profile_1"] is True
    assert hal["exposure_ladder_v3_vs_v4"]["175"]["white"]["v4"][0] >= 10.0
    assert max(hal["flat_srgb_180_mean_abs_shift"]) <= 0.5
