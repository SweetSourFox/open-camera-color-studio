#!/usr/bin/env python3
"""
Core math, 17^3 / 33^3 / 65^3 .cube validation, A1/A2/A3 algorithmic guarantees,
and camera-agnostic CLI end-to-end test suite for Open Camera Color Studio.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

CALIB_DIR = Path(__file__).resolve().parent.parent
if str(CALIB_DIR) not in sys.path:
    sys.path.insert(0, str(CALIB_DIR))

from calibrate_lut import (
    calibrate_single_pair,
    extract_grid729_samples,
    fit_3d_lut_with_cv,
    fit_pchip_gray_axis,
)
from color_math import (
    apply_monochrome_projection,
    apply_oklch_color_chrome,
    blend_cube_files,
    ciede2000,
    delta_e2000_srgb,
    oklab_to_srgb,
    project_function_to_lut_quadrature,
    srgb_to_oklab,
    tetrahedral_interpolate_lut,
    validate_and_load_cube,
    write_cube_file,
)
from generate_chart import generate_rgb_grid_chart


def _film_look(rgb: np.ndarray) -> np.ndarray:
    x = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    t = x - 0.5
    s = np.clip(0.5 + t * (1.18 - 0.34 * (t * t) * 4.0) * 0.95, 0.0, 1.0)
    r, g, b = s[..., 0], s[..., 1], s[..., 2]
    luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
    w_sh, w_hi = (1.0 - luma) ** 2.0, luma ** 2.0
    return np.clip(
        np.stack(
            [
                r - 0.04 * w_sh + 0.04 * w_hi,
                g + 0.01 * w_sh - 0.01 * w_hi,
                b + 0.04 * w_sh - 0.02 * w_hi,
            ],
            axis=-1,
        ),
        0.0,
        1.0,
    )


def test_ciede2000_sharma_reference_and_oklab_roundtrip():
    # Sharma, Wu & Dalal (2005) Table 1 pair #1: (50, 2.6772, -79.7751) vs (50, 0, -82.7485) -> 2.0425
    de = ciede2000(
        np.array([[50.0, 2.6772, -79.7751]]),
        np.array([[50.0, 0.0, -82.7485]]),
    )[0]
    assert abs(float(de) - 2.0425) < 1e-3

    rng = np.random.default_rng(7)
    pts = rng.uniform(0.0, 1.0, size=(500, 3))
    rt = oklab_to_srgb(srgb_to_oklab(pts))
    assert float(np.max(np.abs(rt - pts))) < 1e-12


def test_monochrome_lock_and_oklch_color_chrome_invariants():
    rng = np.random.default_rng(11)
    pts = rng.uniform(0.0, 1.0, size=(500, 3))
    mono = apply_monochrome_projection(pts, warm=0.0, green=0.0)
    assert float(np.max(np.max(mono, axis=1) - np.min(mono, axis=1))) == 0.0

    # Color Chrome must leave neutral grays untouched (< 1e-12) and darken high-chroma red/blue
    gray = np.stack([np.linspace(0, 1, 21)] * 3, axis=-1)
    cc_gray = apply_oklch_color_chrome(gray, color_chrome="strong", color_chrome_blue="strong")
    assert float(np.max(np.abs(cc_gray - gray))) < 1e-12

    vivid = np.array([[0.95, 0.12, 0.12], [0.10, 0.25, 0.95]], dtype=np.float64)
    cc_vivid = apply_oklch_color_chrome(vivid, color_chrome="strong", color_chrome_blue="strong")
    l_before = srgb_to_oklab(vivid)[:, 0]
    l_after = srgb_to_oklab(cc_vivid)[:, 0]
    assert np.all(l_after < l_before - 0.04)


def test_pchip_pava_monotonicity_under_dark_inversions():
    gx = np.stack([np.linspace(0.0, 1.0, 21)] * 3, axis=-1)
    gy = gx.copy()
    # Inject artificial non-monotonic noise in deep shadows
    gy[1] = [0.10, 0.10, 0.10]
    gy[2] = [0.06, 0.06, 0.06]
    gy[3] = [0.08, 0.08, 0.08]
    eval_gray = fit_pchip_gray_axis(gx, gy)
    t = np.linspace(0.0, 1.0, 33)
    out = eval_gray(t)
    luma = 0.2126 * out[:, 0] + 0.7152 * out[:, 1] + 0.0722 * out[:, 2]
    assert float(np.min(np.diff(luma))) >= -1e-6


def test_cube_writer_17_33_65_and_blending():
    with tempfile.TemporaryDirectory() as td:
        for n, exp_embedded in ((17, True), (33, True), (65, False)):
            ax = np.linspace(0.0, 1.0, n)
            bb, gg, rr = np.meshgrid(ax, ax, ax, indexing="ij")
            lut = _film_look(np.stack([rr, gg, bb], axis=-1))
            p = os.path.join(td, f"test_{n}.cube")
            rep = write_cube_file(p, lut, title=f"Test_{n}")
            assert rep.valid is True
            assert rep.grid_size == n
            assert rep.embedded_cube_c_compatible is exp_embedded

            loaded, rep2 = validate_and_load_cube(p, strict_embedded=exp_embedded)
            assert rep2.valid is True and loaded is not None and loaded.shape == (n, n, n, 3)

        # Test 50/50 unbiased blending
        p_a = os.path.join(td, "test_17.cube")
        ax17 = np.linspace(0.0, 1.0, 17)
        bb, gg, rr = np.meshgrid(ax17, ax17, ax17, indexing="ij")
        id_lut = np.stack([rr, gg, bb], axis=-1)
        p_b = os.path.join(td, "id_17.cube")
        write_cube_file(p_b, id_lut, title="Identity17")
        p_out = os.path.join(td, "blend_17.cube")
        brep = blend_cube_files(p_a, p_b, p_out, weight_b=0.5, title="Blend50")
        assert brep.valid is True and brep.embedded_cube_c_compatible is True


def test_quadrature_projection_improves_chord_error():
    n = 17
    ax = np.linspace(0.0, 1.0, n)
    bb, gg, rr = np.meshgrid(ax, ax, ax, indexing="ij")
    grid_pts = np.stack([rr, gg, bb], axis=-1)

    lut_direct = _film_look(grid_pts)
    lut_quad = project_function_to_lut_quadrature(_film_look, grid_size=n)

    rng = np.random.default_rng(123)
    probe = rng.uniform(0.0, 1.0, size=(2000, 3))
    truth = _film_look(probe)
    de_direct = float(np.mean(delta_e2000_srgb(tetrahedral_interpolate_lut(lut_direct, probe), truth)))
    de_quad = float(np.mean(delta_e2000_srgb(tetrahedral_interpolate_lut(lut_quad, probe), truth)))
    assert de_quad < de_direct, f"Expected quadrature ({de_quad:.4f}) < direct ({de_direct:.4f})"


def test_end_to_end_cli_camera_agnostic_preset_and_cube_to_np3():
    with tempfile.TemporaryDirectory() as td:
        chart_png = os.path.join(td, "chart.png")
        layout_json = os.path.join(td, "layout.json")
        generate_rgb_grid_chart(chart_png, layout_json, width=1920, height=1080, order="shuffled")

        # Simulate Target Camera (neutral) and Reference Look (film curve)
        with Image.open(chart_png) as im:
            base = np.asarray(im.convert("RGB"), dtype=np.float64) / 255.0
        target_p = os.path.join(td, "target_cam.png")
        source_p = os.path.join(td, "reference_look.png")
        Image.fromarray(np.round(base * 255).astype(np.uint8)).save(target_p)
        Image.fromarray(np.round(_film_look(base) * 255).astype(np.uint8)).save(source_p)

        out_dir = os.path.join(td, "out")
        cli = str(CALIB_DIR / "calibrate_lut.py")
        r = subprocess.run(
            [
                sys.executable, cli,
                "--preset", "nikon-expeed7-np3",
                "--mode", "grid729",
                "--target", target_p,
                "--source", source_p,
                "--layout", layout_json,
                "--name", "ClassicWarm",
                "--np3-name", "ClassicWarm0310",
                "--output-dir", out_dir,
                "--no-plots",
            ],
            capture_output=True, text=True, check=True,
        )
        assert "[OK] ClassicWarm" in r.stdout
        cube_out = os.path.join(out_dir, "cubes", "ClassicWarm_33.cube")
        np3_out = os.path.join(out_dir, "np3", "ClassicWarm.NP3")
        assert os.path.isfile(cube_out)
        assert os.path.isfile(np3_out)

        rep_json = json.loads(Path(out_dir, "calibration_report.json").read_text(encoding="utf-8"))
        rec = rep_json["simulations"][0]
        assert rec["holdout_cv_stats"]["median"] < 0.5
        assert rec["cube_validation"]["valid"] is True
        assert rec["np3"]["validation"]["valid"] is True

        # Standalone --cube-to-np3 CLI mode
        np3_conv = os.path.join(td, "converted.NP3")
        r2 = subprocess.run(
            [sys.executable, cli, "--cube-to-np3", cube_out, "--out-np3", np3_conv, "--np3-name", "FromCube"],
            capture_output=True, text=True, check=True,
        )
        assert "[OK] Converted" in r2.stdout
        assert os.path.isfile(np3_conv)
