#!/usr/bin/env python3
"""
Standalone Clean-Room Pytest Suite for V3 36-Band Spectral Film Suite (CC BY-NC-SA 4.0 + EXCEPTIONS.md).
Verifies optical/sensitometry physics, all 15 .cube 3D LUTs, and all 15 .NP3 (0310) profiles
self-contained inside presets/spectral-film-v3/.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

V3_DIR = Path(__file__).resolve().parent
CALIBRATOR_DIR = V3_DIR.parents[1] / "calibrator"
for p in (V3_DIR, CALIBRATOR_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from color_math import delta_e2000_srgb, summarize_delta_e, validate_and_load_cube  # noqa: E402
from np3_format import parse_np3, validate_np3  # noqa: E402
import spectral_film_engine_v3 as se  # noqa: E402


def test_jakob_hanika_carey_lea_and_headroom() -> None:
    rng = np.random.default_rng(909)
    pts = rng.uniform(0.0, 1.0, size=(400, 3))
    rec = se.spectrum_to_srgb_d65(se.upsample_srgb_to_spectrum(pts))
    s = summarize_delta_e(delta_e2000_srgb(pts, rec))
    assert s["median"] < 0.005, s

    # Carey Lea silver yellow filter blocks 440 nm blue light (<2% on Kodak/ORWO, 6% leak on Phoenix II)
    t_kodak = se.yellow_filter_transmission(np.array([440.0, 560.0]), leak=0.005)
    t_phx = se.yellow_filter_transmission(np.array([440.0, 560.0]), leak=0.06)
    assert t_kodak[0] < 0.02 and t_kodak[1] > 0.99
    assert t_phx[0] > 0.05

    # Inverse-display highlight headroom expansion anchors 0.18 -> 0.18 and lifts white > 1.45
    assert abs(float(se._expand_scene_headroom(np.array([0.18]))[0]) - 0.18) < 1e-12
    assert float(se._expand_scene_headroom(np.array([1.0]))[0]) > 1.45


def test_hanson_exposure_dependent_colored_masking() -> None:
    lam = se.WAVELENGTHS_NM
    d_base, a_mc, a_mm, consume_or = se.hanson_mask_components(lam, mode="orange")
    assert consume_or > 0.7
    idx_440 = int(np.argmin(np.abs(lam - 440.0)))
    mask_unexposed = float(d_base[idx_440] + a_mc[idx_440] + a_mm[idx_440])
    mask_exposed = float(d_base[idx_440] + (1.0 - consume_or) * (a_mc[idx_440] + a_mm[idx_440]))
    assert mask_unexposed - mask_exposed > 0.45

    _, _, _, consume_phx = se.hanson_mask_components(lam, mode="phoenix_pale_purple")
    assert consume_phx == 0.0


def test_all_15_v3_cubes_and_oklab_np3_profiles() -> None:
    manifests = [
        V3_DIR / "presets/v3_spectral_presets.json",
        V3_DIR / "presets-cinema/v3_spectral_cinema_presets.json",
        V3_DIR / "presets-scanner/v3_spectral_scanner_presets.json",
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
