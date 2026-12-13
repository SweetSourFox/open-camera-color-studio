#!/usr/bin/env python3
"""
Standalone Clean-Room Pytest Suite for V4 Tabulated-Datasheet 38-Band Spectral Film Suite (CC BY-NC-SA 4.0 + EXCEPTIONS.md).
Self-contained inside presets/spectral-film-v4/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

V4_DIR = Path(__file__).resolve().parent
CALIBRATOR_DIR = V4_DIR.parents[1] / "calibrator"
for p in (V4_DIR, CALIBRATOR_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from color_math import delta_e2000_srgb, summarize_delta_e, validate_and_load_cube  # noqa: E402
from np3_format import parse_np3, validate_np3  # noqa: E402
import datasheet_curves as dc  # noqa: E402
import spectral_film_engine_v4 as v4  # noqa: E402


def test_v4_38_band_datasheet_curves_and_uv_lens_cut() -> None:
    assert len(dc.WAVELENGTHS_NM) == 38
    assert float(dc.WAVELENGTHS_NM[0]) == 380.0 and float(dc.WAVELENGTHS_NM[-1]) == 750.0

    # Verify 38-band Jakob-Hanika roundtrip precision
    rng = np.random.default_rng(4242)
    pts = rng.uniform(0.0, 1.0, size=(400, 3))
    rec = v4.spectrum_to_srgb_d65(v4.upsample_srgb_to_spectrum(pts))
    s = summarize_delta_e(delta_e2000_srgb(pts, rec))
    assert s["median"] < 0.005, s

    # Verify T_LENS_UV eliminates 380-405 nm saturated red neon magenta bounce on CS800T V4
    red_neon = np.array([[1.0, 0.10, 0.05], [1.0, 0.0, 0.0]], dtype=np.float64)
    out = v4.eval_spectral_film_v4(red_neon, "cs800t_night")
    assert out[0, 0] > 0.80 and out[0, 2] < 0.05, f"Spurious blue/magenta on CS800T red neon: {out[0]}"
    assert out[1, 0] > 0.80 and out[1, 2] < 0.05, f"Spurious blue/magenta on pure red: {out[1]}"

    # Verify Vision3 250D (5207) stops->log10(H) fix and Kodak 2383 Status A gamma ~ 4.0-4.8
    assert 0.40 <= float(np.max(np.gradient(dc.HD_D_5207[:, 1], dc.HD_X_5207))) <= 0.65
    assert 3.80 <= float(np.max(np.gradient(dc.HD_D_2383[:, 0], dc.HD_X_2383))) <= 5.00


def test_all_15_v4_cubes_and_oklab_np3_profiles() -> None:
    manifests = [
        V4_DIR / "presets/v4_spectral_presets.json",
        V4_DIR / "presets-cinema/v4_spectral_cinema_presets.json",
        V4_DIR / "presets-scanner/v4_spectral_scanner_presets.json",
    ]
    total = 0
    for mp in manifests:
        assert mp.exists(), f"Missing manifest: {mp}"
        m = json.loads(mp.read_text(encoding="utf-8"))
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
            for ch in prof.color_blender.values():
                assert -85 <= ch.hue <= 85 and -85 <= ch.chroma <= 85 and -85 <= ch.brightness <= 85

            flips = item["np3_fit_diagnostics"]["curve_sign_flips_gt_0008"]
            de_med = item["np3_vs_cube_deltaE00_random_2000"]["all"]["median"]
            assert flips <= 4, f"{mp.name}/{pid} flips={flips}"
            assert de_med < 4.3, f"{mp.name}/{pid} median dE00={de_med}"
    assert total == 15


def test_v4_datasheet_audit_present() -> None:
    audit = json.loads((V4_DIR / "datasheet_audit_v3_vs_v4.json").read_text(encoding="utf-8"))
    assert len(audit["stocks"]) == 7
    assert "kodak_2383_print_film_audit" in audit
