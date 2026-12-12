#!/usr/bin/env python3
"""
Standalone Clean-Room MIT Pytest Suite for Halation V5 & Shadow-Weighted Film Grain V2.
Compiles z8_halation_v5.c and z8_film_grain_v2.c cleanly and asserts verification telemetry.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

GRAIN_V2_DIR = Path(__file__).resolve().parent
HAL_V5_DIR = GRAIN_V2_DIR.parent / "halation-v5"


def test_c_headers_compile_cleanly(tmp_path: Path) -> None:
    cc = shutil.which("clang-21") or shutil.which("clang") or shutil.which("gcc")
    assert cc is not None, "Need C compiler to verify C11 _Static_assert and warnings"
    out_h = tmp_path / "hal_v5_test"
    out_g = tmp_path / "grain_v2_test"
    subprocess.run([cc, "-O2", "-Wall", "-Wextra", "-Werror", str(HAL_V5_DIR / "z8_halation_v5.c"), "-o", str(out_h)], check=True)
    subprocess.run([cc, "-O2", "-Wall", "-Wextra", "-Werror", str(GRAIN_V2_DIR / "z8_film_grain_v2.c"), "-o", str(out_g)], check=True)
    assert out_h.exists() and out_g.exists()


def test_halation_v5_and_grain_v2_metrics() -> None:
    hv = json.loads((HAL_V5_DIR / "halation_v5_verification.json").read_text(encoding="utf-8"))
    assert hv["bitexact_x86_arm64"]["profile_0"] is True
    assert hv["bitexact_x86_arm64"]["profile_1"] is True
    assert hv["smooth_gray_banding"]["shadow_inversions"] == 0
    assert hv["smooth_gray_banding"]["max_step_adu"] <= 3.0
    assert max(hv["flat_srgb_180_mean_abs_shift"]) <= 0.5
    assert hv["isolated_6bar_spectral"]["pure_blue"] == [0.0, 0.0, 0.0]
    assert hv["isolated_6bar_spectral"]["cyan"][0] <= 0.5
    assert hv["micro_8x8_point_light_4k"]["v5_max_dR"] >= 35.0
    vg = hv["veggie_galaxy_4_circled_lights_v4_vs_v5"]
    assert vg["1_left_streetlamp"]["v5_p999_dark_dR"] >= 55.0
    assert vg["2_topright_fairy"]["v5_p999_dark_dR"] >= 45.0
    assert vg["3_mid_window_sign"]["v5_p999_dark_dR"] >= 90.0
    assert vg["4_right_win_lamp"]["v5_p999_dark_dR"] >= 80.0
    tn = hv["tainan_circled_streetlamp_v51"]
    assert tn["r70_mean_hal_r_minus_b"] >= 18.0
    assert tn["r70_mean_out_r_minus_b"] >= 25.0
    assert tn["r90_mean_out_r_minus_b"] >= 5.0
    assert abs(hv["cobalt_sign_pure_blue_b_shift_adu"]) <= 8.0

    gv = json.loads((GRAIN_V2_DIR / "film_grain_v2_verification.json").read_text(encoding="utf-8"))
    assert gv["bitexact_x86_arm64"] is True
    assert gv["shadow_20_65_mean_std_adu"] >= 4.5
    assert gv["highlight_170_240_mean_std_adu"] <= 1.0
    assert gv["shadow_to_highlight_ratio"] >= 8.0
