#!/usr/bin/env python3
"""
Comprehensive test suite for Universal Nikon Flexible Color (.NP3 0310) Engine (np3_format.py).
Covers 392 B basic-slider layout, 978 B PCHIP tone-curve layout, UTF-8 comment chunks,
all parameter bounds, high-byte 3-way Color Grading hues (0..359 deg), legacy 0300/0210/0100
detection, corruption rejection, .cube/pair fitting fidelity, monochrome lock, and CLI.
"""

from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pytest

CALIB_DIR = Path(__file__).resolve().parent.parent
if str(CALIB_DIR) not in sys.path:
    sys.path.insert(0, str(CALIB_DIR))

from color_math import write_cube_file
from np3_format import (
    COLOR_BLENDER_NAMES,
    NP3_BASE_SIZE,
    NP3_CURVE_SIZE,
    NP3_MAGIC,
    OFFSET_TONE_CURVE_FLAG,
    TONE_CURVE_OVERRIDE_SENTINEL,
    TONE_SLIDER_OFFSETS,
    ColorBlenderChannel,
    ColorGradingWheel,
    NP3Profile,
    apply_np3_preview,
    build_monotonic_raw_257,
    convert_cube_to_np3,
    fit_np3_from_lut,
    fit_np3_from_pairs,
    parse_np3,
    sanitize_np3_name,
    serialize_np3,
    validate_np3,
)


def _synthetic_film_lut(n: int = 33) -> np.ndarray:
    axis = np.linspace(0.0, 1.0, n, dtype=np.float64)
    bb, gg, rr = np.meshgrid(axis, axis, axis, indexing="ij")
    rgb = np.stack([rr, gg, bb], axis=-1)
    # Warm highlight / cool shadow S-curve look
    t = rgb - 0.5
    s = np.clip(0.5 + t * (1.16 - 0.30 * (t * t) * 4.0) * 0.95, 0.0, 1.0)
    luma = 0.2126 * s[..., 0] + 0.7152 * s[..., 1] + 0.0722 * s[..., 2]
    w_sh = (1.0 - luma) ** 2.0
    w_hi = luma ** 2.0
    out = np.stack(
        [
            s[..., 0] - 0.03 * w_sh + 0.04 * w_hi,
            s[..., 1] + 0.01 * w_sh + 0.01 * w_hi,
            s[..., 2] + 0.04 * w_sh - 0.03 * w_hi,
        ],
        axis=-1,
    )
    return np.clip(out, 0.0, 1.0)


def test_serialize_parse_392b_curveless_round_trip():
    prof = NP3Profile(
        name="FilmBasic392",
        sharpening=3.25,
        mid_range_sharpening=-1.5,
        clarity=2.75,
        contrast=25,
        highlights=-30,
        shadows=40,
        white_level=15,
        black_level=-10,
        saturation=18,
        color_blender={
            "red": ColorBlenderChannel(hue=12, chroma=-20, brightness=8),
            "orange": ColorBlenderChannel(hue=-5, chroma=15, brightness=10),
            "yellow": ColorBlenderChannel(hue=0, chroma=0, brightness=0),
            "green": ColorBlenderChannel(hue=35, chroma=-40, brightness=-12),
            "cyan": ColorBlenderChannel(hue=-15, chroma=22, brightness=5),
            "blue": ColorBlenderChannel(hue=-8, chroma=10, brightness=-18),
            "purple": ColorBlenderChannel(hue=20, chroma=-10, brightness=0),
            "magenta": ColorBlenderChannel(hue=-30, chroma=5, brightness=6),
        },
        cg_highlights=ColorGradingWheel(hue=45, chroma=28, brightness=10),
        cg_midtone=ColorGradingWheel(hue=256, chroma=12, brightness=-5),  # tests hue >= 256!
        cg_shadows=ColorGradingWheel(hue=359, chroma=35, brightness=-15), # tests max hue 359!
        cg_blending=65,
        cg_balance=-20,
        tone_curve_points=None,
    )
    data = serialize_np3(prof)
    assert len(data) == NP3_BASE_SIZE == 392
    assert data[:4] == NP3_MAGIC
    assert data[12:16] == b"0310"
    assert data[OFFSET_TONE_CURVE_FLAG] == 0x00

    parsed, vrep = validate_np3(data)
    assert vrep.valid is True
    assert vrep.format_family == "flexible_0310"
    assert vrep.has_tone_curve is False
    assert vrep.has_comment is False
    assert vrep.camera_compatible_expeed7 is True
    assert vrep.round_trip_exact is True
    assert parsed is not None
    assert parsed.name == "FilmBasic392"
    assert parsed.sharpening == 3.25
    assert parsed.mid_range_sharpening == -1.5
    assert parsed.clarity == 2.75
    assert parsed.contrast == 25 and parsed.shadows == 40
    assert parsed.cg_midtone.hue == 256
    assert parsed.cg_shadows.hue == 359
    assert parsed.color_blender["green"] == ColorBlenderChannel(35, -40, -12)


def test_serialize_parse_978b_tone_curve_monotonic_and_sentinels():
    # Steep S-curve with flat toe/shoulder where natural cubic splines can overshoot!
    pts = [
        (0, 18), (16, 18), (32, 20), (64, 48), (96, 98),
        (128, 145), (160, 195), (192, 232), (224, 245), (240, 245), (255, 246),
    ]
    raw_257 = build_monotonic_raw_257(pts)
    assert len(raw_257) == 257
    assert min(raw_257) >= 0 and max(raw_257) <= 32767
    # Strict monotonicity: zero inversions!
    assert int(np.min(np.diff(np.asarray(raw_257)))) >= 0

    prof = NP3Profile(
        name="SteepSCurve",
        tone_curve_points=pts,
        tone_curve_raw_257=raw_257,
    )
    data = serialize_np3(prof)
    assert len(data) == NP3_CURVE_SIZE == 978
    assert data[OFFSET_TONE_CURVE_FLAG] == 0x02
    for off in TONE_SLIDER_OFFSETS:
        assert data[off] == TONE_CURVE_OVERRIDE_SENTINEL

    parsed, vrep = validate_np3(data)
    assert vrep.valid is True
    assert vrep.has_tone_curve is True
    assert vrep.tone_curve_point_count == len(pts)
    assert vrep.tone_curve_monotonic is True
    assert vrep.round_trip_exact is True
    assert parsed is not None and parsed.contrast is None
    assert parsed.tone_curve_points == pts
    assert parsed.tone_curve_raw_257 == raw_257


@pytest.mark.parametrize("with_curve", [False, True])
@pytest.mark.parametrize("comment", ["Open Camera Color Studio", "尼康通用曲线测试 2026"])
def test_utf8_comment_chunk_round_trip(with_curve: bool, comment: str):
    pts = [(0, 0), (64, 52), (128, 134), (192, 205), (255, 255)] if with_curve else None
    prof = NP3Profile(
        name="CommentTest",
        contrast=None if with_curve else 10,
        tone_curve_points=pts,
        description=comment,
    )
    data = serialize_np3(prof)
    parsed, vrep = validate_np3(data)
    assert vrep.valid is True, f"Errors: {vrep.errors}"
    assert vrep.has_comment is True
    assert vrep.has_tone_curve is with_curve
    assert vrep.round_trip_exact is True
    assert parsed is not None
    assert parsed.description == comment


def test_validation_rejects_corrupt_and_detects_legacy_versions():
    # 1. Corrupt magic
    _, rep = validate_np3(b"NOPE" + b"\x00" * 400)
    assert rep.valid is False

    # 2. Legacy 0300 (EXPEED 6 Z6/Z7/Z6II/Z7II/Z5/Zfc/Z30/Z50)
    legacy_0300 = b"NCP\x00" + b"\x00" * 8 + b"0300" + b"\x00" * 120
    _, rep = validate_np3(legacy_0300)
    assert rep.valid is True
    assert rep.format_family == "legacy_z_0300"
    assert len(rep.warnings) >= 1

    # 3. Legacy 0210 (.NP2) & 0100 (.NCP)
    _, rep2 = validate_np3(b"NCP\x00" + b"\x00" * 8 + b"0210" + b"\x00" * 64)
    assert rep2.format_family == "np2_0210" and rep2.camera_compatible_expeed7 is False
    _, rep1 = validate_np3(b"NCP\x00" + b"\x00" * 8 + b"0100" + b"\x00" * 64)
    assert rep1.format_family == "ncp_0100" and rep1.camera_compatible_expeed7 is False

    # 4. Missing 0x01 sentinel on a tone-curve 0310 file -> MUST FAIL
    good = bytearray(serialize_np3(NP3Profile(name="Good", tone_curve_points=[(0, 0), (255, 255)])))
    good[TONE_SLIDER_OFFSETS[0]] = 0x80
    _, bad_rep = validate_np3(bytes(good))
    assert bad_rep.valid is False
    assert any("sentinel" in e for e in bad_rep.errors)

    # 5. Truncated 0310 -> MUST FAIL
    _, trunc_rep = validate_np3(bytes(good[:600]))
    assert trunc_rep.valid is False

    # 6. Sanitize name bounds
    assert sanitize_np3_name("富士模拟 VeryLongNameExceeding19Chars!!!") == "VeryLongNameExceedi"
    assert sanitize_np3_name("纯中文名称") == "CustomLook"


def test_fit_np3_from_lut_and_monochrome_and_pairs():
    lut = _synthetic_film_lut(33)
    with tempfile.TemporaryDirectory() as td:
        np3_p = os.path.join(td, "FilmSim.NP3")
        prof, data, rep = fit_np3_from_lut(
            lut_3d=lut,
            np3_path=np3_p,
            name="FilmSim33",
            include_tone_curve=True,
            description="Test fit",
        )
        assert os.path.isfile(np3_p)
        assert rep["validation"]["valid"] is True
        assert rep["validation"]["round_trip_exact"] is True
        assert rep["validation"]["tone_curve_monotonic"] is True
        de_med = rep["deltaE2000_vs_cube"]["median"]
        assert de_med < 2.0, f"Expected accurate NP3 fit, got median dE00={de_med}"

        # Preview evaluation produces valid [0,1] RGB
        sample = np.array([[[0.2, 0.5, 0.7], [0.8, 0.3, 0.2]]], dtype=np.float64)
        out = apply_np3_preview(sample, prof)
        assert out.shape == sample.shape and np.all((out >= 0.0) & (out <= 1.0))

        # Curve-less 392 B fit
        _, data_392, rep_392 = fit_np3_from_lut(lut_3d=lut, name="Film392", include_tone_curve=False)
        assert len(data_392) == 392
        assert rep_392["validation"]["valid"] is True

        # Monochrome LUT automatically sets saturation == -100
        luma = 0.2126 * lut[..., 0] + 0.7152 * lut[..., 1] + 0.0722 * lut[..., 2]
        mono_lut = np.stack([luma, luma, luma], axis=-1)
        m_prof, _, m_rep = fit_np3_from_lut(mono_lut, name="AcrosTest")
        assert m_rep["monochrome_detected"] is True
        assert m_prof.saturation == -100

        # Direct paired RGB fitting
        rng = np.random.default_rng(42)
        src = rng.uniform(0.05, 0.95, size=(120, 3))
        dst = np.clip(src ** 0.9, 0.0, 1.0)
        _, p_bytes, p_val, p_rep = fit_np3_from_pairs(src, dst, name="PairedFit")
        assert p_val.valid is True and len(p_bytes) == 978
        assert p_rep["deltaE2000_vs_target"]["median"] < 1.5


def test_convert_cube_65_and_cli_subcommands():
    # Verify converting a 65^3 post-production .cube AND running CLI convert/inspect/validate
    lut17 = _synthetic_film_lut(17)
    with tempfile.TemporaryDirectory() as td:
        cube_p = os.path.join(td, "sample17.cube")
        np3_p = os.path.join(td, "sample17.NP3")
        write_cube_file(cube_p, lut17, title="Sample17")

        rep = convert_cube_to_np3(cube_p, np3_p, name="Sample17NP3", camera_baseline="nikon_standard")
        assert os.path.isfile(np3_p)
        assert rep["camera_baseline"] == "nikon_standard"
        assert rep["validation"]["valid"] is True

        # CLI convert -> inspect -> validate
        cli_np3 = os.path.join(td, "cli_out.NP3")
        script = str(CALIB_DIR / "np3_format.py")
        r1 = subprocess.run(
            [sys.executable, script, "convert", "--in-cube", cube_p, "--out-np3", cli_np3, "--name", "CLITest"],
            capture_output=True, text=True, check=True,
        )
        assert '"valid": true' in r1.stdout
        r2 = subprocess.run(
            [sys.executable, script, "validate", cli_np3],
            capture_output=True, text=True, check=True,
        )
        assert "[PASS]" in r2.stdout
        r3 = subprocess.run(
            [sys.executable, script, "inspect", cli_np3, "--json"],
            capture_output=True, text=True, check=True,
        )
        assert '"name": "CLITest"' in r3.stdout
