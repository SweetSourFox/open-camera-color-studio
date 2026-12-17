#!/usr/bin/env python3
"""Clean-room verification tests for Halation V6 dual CS800T profiles, NEON+SMP, and z8-qemu telemetry."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
HAL_V6_DIR = REPO_ROOT / "z8-firmware" / "halation-v6"
DOCS_IMG_DIR = REPO_ROOT / "docs" / "images"


def test_halation_v6_verification_json() -> None:
    vf = json.loads((HAL_V6_DIR / "halation_v6_verification.json").read_text(encoding="utf-8"))
    assert vf["physical_camera_verified"] is True

    spd = vf["liveview_1024x682_qemu_tcg_s"]
    assert spd["v6_strict_neon"] < spd["v61_strict_neon"] < spd["v52_baseline"]
    assert spd["v6_aura_neon"] < spd["v61_aura_neon"] < spd["v52_baseline"]
    assert spd["v52_baseline"] / spd["v6_strict_neon"] >= 5.0
    assert spd["v6_strict_inproc_ms"] <= 35.0
    assert spd["v6_aura_inproc_ms"] <= 40.0

    evf_spd = vf["liveview_1280x856_evf_qemu_tcg_s"]
    assert evf_spd["v6_strict_neon"] < evf_spd["v61_strict_neon"]
    assert evf_spd["v6_aura_neon"] < evf_spd["v61_aura_neon"]
    assert evf_spd["v6_strict_inproc_ms"] <= 55.0
    assert evf_spd["v6_aura_inproc_ms"] <= 62.0

    fid = vf["liveview_v62_vs_v61_fidelity"]
    for res_key in ("1024x682_strict", "1024x682_aura", "1280x856_strict", "1280x856_aura"):
        assert fid[res_key]["mean_abs_dY"] <= 0.35
        assert fid[res_key]["mean_abs_dUV"] <= 0.35

    band = vf["smooth_gray_banding"]
    assert band["shadow_inversions"] == 0
    assert band["max_step_adu"] <= 1
    assert band["flat_180_mean_abs_shift"] == [0.0, 0.0, 0.0]

    spec = vf["spectral_6bar_selectivity"]
    for blue_key in ("pure_blue", "cyan"):
        assert spec[blue_key]["ring_dR_strict"] <= 0.1
        assert spec[blue_key]["ring_dR_aura"] <= 0.1
    assert spec["cobalt_tainan"]["ring_dR_strict"] <= 1.0
    assert spec["cobalt_tainan"]["ring_dR_aura"] <= 1.0
    assert spec["white_6000k"]["ring_dR_strict"] >= 80.0
    assert spec["tungsten"]["ring_dR_strict"] >= 70.0

    for prof_k in ("v6_strict", "v6_aura"):
        rc_dark = vf["radial_continuity_dark_night"][prof_k]
        assert rc_dark["max_step_dR"] <= 4.5
        assert rc_dark["max_step_dG"] <= 2.5
        assert rc_dark["max_step_dB"] <= 2.5
        rc_blue = vf["radial_continuity_blue_wall"][prof_k]
        assert rc_blue["max_step_dR"] <= 4.5
        assert rc_blue["max_step_dG"] <= 2.5
        assert rc_blue["max_step_dB"] <= 3.5

    psf = vf["psf_and_wall_selectivity"]
    assert psf["flat_wall_interior_dR"]["v6_strict"] == 0.0
    assert psf["flat_wall_interior_dR"]["v6_aura"] == 0.0
    assert psf["v6_aura_bulb"]["r10_pctW"] > psf["v6_strict_bulb"]["r10_pctW"]
    assert psf["v6_aura_bulb"]["r06_pctW"] > psf["v6_strict_bulb"]["r06_pctW"]

    assert vf["tainan_cobalt_sign"]["v6_strict_blue_mean_dR"] < vf["tainan_cobalt_sign"]["v52_blue_mean_dR"]
    assert vf["tainan_streetlamp"]["v6_strict_r70_mean_R_minus_B"] >= 8.0
    assert vf["tainan_streetlamp"]["v6_aura_r70_mean_R_minus_B"] >= 8.0


def test_halation_v6_z8_qemu_live_telemetry() -> None:
    telem = json.loads((HAL_V6_DIR / "z8_qemu_v6_live_telemetry.json").read_text(encoding="utf-8"))
    assert telem["physical_camera_verified"] is True
    expected = {
        "veggie_v63_hal_off": (0, 0),
        "veggie_v63_hal_v6_strict": (2, 3),
        "veggie_v63_hal_v6_aura": (2, 4),
        "tainan_v63_hal_v6_strict": (2, 3),
        "veggie_v63_2383_hal_v6_strict": (2, 3),
    }
    assert set(telem["sessions"].keys()) == set(expected.keys())
    for tag, (exp_lvl, exp_sty) in expected.items():
        s = telem["sessions"][tag]
        assert s["booted"] is True
        assert s["ready"] is True
        assert s["lut_active"] is True
        assert s["panics"] == 0
        assert s["z8_unknown_io_count"] == 0
        assert s["err_nz"] is False
        assert s["layer0_grades"] >= 8
        assert s["hdf_level"] == exp_lvl
        assert s["hdf_style"] == exp_sty
    assert telem["v61_baseline_grades_range"] == "3-4"

    d_strict = telem["live_v6_strict_vs_off_delta"]
    d_aura = telem["live_v6_aura_vs_off_delta"]
    d_diff = telem["live_v6_aura_vs_strict_delta"]
    assert d_strict["max_dR_adu"] >= 25.0
    assert d_aura["max_dR_adu"] >= 25.0
    assert d_aura["skirt_ge5_pct"] > d_strict["skirt_ge5_pct"]
    assert d_diff["mean_abs_dR_adu"] > 0.0


def test_halation_v6_cleanroom_c_and_no_leaks(tmp_path: Path) -> None:
    cc = shutil.which("clang-21") or shutil.which("clang") or shutil.which("gcc")
    assert cc is not None
    exe = tmp_path / "z8_halation_v6_host"
    subprocess.run(
        [cc, "-O2", "-Wall", "-Wextra", "-Werror", "-DHZ6_CLI_HOST=1", str(HAL_V6_DIR / "z8_halation_v6.c"), "-o", str(exe)],
        check=True,
    )
    assert exe.exists()

    # Check both Strict (profile=0) and Aura (profile=2) on synthetic bright warm spot & flat patch
    w, h = 160, 120
    y = bytearray([180] * (w * h))
    uv = bytearray([128] * (w * h))
    iy, iuv = tmp_path / "flat.y", tmp_path / "flat.uv"
    iy.write_bytes(y)
    iuv.write_bytes(uv)
    for prof in (0, 2):
        oy, ouv = tmp_path / f"flat_p{prof}.y", tmp_path / f"flat_p{prof}.uv"
        subprocess.run([str(exe), str(iy), str(iuv), str(oy), str(ouv), str(w), str(h), str(prof), "2", "0"], check=True)
        assert oy.read_bytes() == bytes(y), f"Flat sRGB 180 luma altered for profile={prof}"
        assert ouv.read_bytes() == bytes(uv), f"Flat sRGB 180 chroma altered for profile={prof}"

    # Inject a bright point source and verify profile=0 vs profile=2 differ
    for yy in range(56, 64):
        for xx in range(76, 84):
            y[yy * w + xx] = 255
    sp_y, sp_uv = tmp_path / "spot.y", tmp_path / "spot.uv"
    sp_y.write_bytes(y)
    sp_uv.write_bytes(uv)
    outs = {}
    for prof in (0, 2):
        oy, ouv = tmp_path / f"spot_p{prof}.y", tmp_path / f"spot_p{prof}.uv"
        subprocess.run([str(exe), str(sp_y), str(sp_uv), str(oy), str(ouv), str(w), str(h), str(prof), "2", "0"], check=True)
        outs[prof] = (oy.read_bytes(), ouv.read_bytes())
    assert outs[0] != outs[2], "Strict (profile=0) and Aura (profile=2) must produce distinct outputs"

    # Also verify LiveView NV12 path (is_nv12=1): flat 180 invariant + warm glow on bright spot without inversion
    nv_uv_len = w * (h // 2)
    nv_iy, nv_iuv = tmp_path / "nv12_flat.y", tmp_path / "nv12_flat.uv"
    nv_iy.write_bytes(bytearray([180] * (w * h)))
    nv_iuv.write_bytes(bytearray([128] * nv_uv_len))
    for prof in (0, 2):
        noy, nouv = tmp_path / f"nv12_flat_p{prof}.y", tmp_path / f"nv12_flat_p{prof}.uv"
        subprocess.run([str(exe), str(nv_iy), str(nv_iuv), str(noy), str(nouv), str(w), str(h), str(prof), "2", "1"], check=True)
        assert noy.read_bytes() == nv_iy.read_bytes()
        assert nouv.read_bytes() == nv_iuv.read_bytes()

    nv_sy = bytearray([10] * (w * h))
    for yy in range(52, 68):
        for xx in range(72, 88):
            if (xx - 80) ** 2 + (yy - 60) ** 2 <= 64:
                nv_sy[yy * w + xx] = 255
    nv_spy, nv_spuv = tmp_path / "nv12_spot.y", tmp_path / "nv12_spot.uv"
    nv_spy.write_bytes(nv_sy)
    nv_spuv.write_bytes(bytearray([128] * nv_uv_len))
    for prof in (0, 2):
        noy, nouv = tmp_path / f"nv12_spot_p{prof}.y", tmp_path / f"nv12_spot_p{prof}.uv"
        subprocess.run([str(exe), str(nv_spy), str(nv_spuv), str(noy), str(nouv), str(w), str(h), str(prof), "3", "1"], check=True)
        y_out = noy.read_bytes()
        assert min(y_out) >= 10, f"Shadow inversion in NV12 path for profile={prof}"
        assert y_out[60 * w + 92] > 20, f"Expected radial glow at r=12 in NV12 path for profile={prof}"

    # Verify strict monotonic 4-level ordering (L0 < L1 < L2 < L3) on bright spot (NV16 & NV12)
    dark_sy = bytearray([10] * (w * h))
    for yy in range(52, 68):
        for xx in range(72, 88):
            if (xx - 80) ** 2 + (yy - 60) ** 2 <= 64:
                dark_sy[yy * w + xx] = 255
    d_iy, d_iuv = tmp_path / "mono_spot.y", tmp_path / "mono_spot.uv"
    d_iy.write_bytes(dark_sy)
    d_iuv.write_bytes(bytearray([128] * (w * h)))
    for prof in (0, 2):
        ring_vals = []
        for lvl in (0, 1, 2, 3):
            oy, ouv = tmp_path / f"mono_p{prof}_l{lvl}.y", tmp_path / f"mono_p{prof}_l{lvl}.uv"
            subprocess.run([str(exe), str(d_iy), str(d_iuv), str(oy), str(ouv), str(w), str(h), str(prof), str(lvl), "0"], check=True)
            yb, uvb = oy.read_bytes(), ouv.read_bytes()
            # Measure halo luminance + red chroma (Cr) at r=12px from spot center
            idx = 60 * w + 92
            cr_idx = 60 * w + (92 & ~1) + 1
            ring_vals.append((yb[idx], uvb[cr_idx]))
        assert ring_vals[0] == (10, 128), f"L0 must be no-op for profile={prof}"
        assert ring_vals[0][0] < ring_vals[1][0] < ring_vals[2][0] < ring_vals[3][0], (
            f"Non-monotonic Y across L0..L3 for profile={prof}: {ring_vals}"
        )
        assert ring_vals[0][1] < ring_vals[1][1] < ring_vals[2][1] < ring_vals[3][1], (
            f"Non-monotonic Cr across L0..L3 for profile={prof}: {ring_vals}"
        )

    # Clean-room source invariants: zero floating-point types, dual profiles, NEON+SMP, zero private leaks
    for fname in ("z8_halation_v6.h", "z8_halation_v6_kernels.h", "z8_halation_v6.c"):
        txt = (HAL_V6_DIR / fname).read_text(encoding="utf-8")
        # Strip C comments before checking C keywords/types
        code_only = re.sub(r"/\*.*?\*/", "", txt, flags=re.S)
        assert not re.search(r"\b(float|double|float32x4_t|float64x2_t)\b", code_only), f"FP type found in {fname}"

    h_txt = (HAL_V6_DIR / "z8_halation_v6.h").read_text(encoding="utf-8")
    assert "HZ6_HAVE_SMP" in h_txt
    assert "CS800T Strict Photoreal" in h_txt
    assert "CS800T Cinematic Aura" in h_txt

    forbidden_c = re.compile(r"(xinjiangfilm|/mnt/f/|\.NEF|Z_8_031|DSC_|DSCF\d+|main\.main)", re.I)
    forbidden_all = re.compile(r"(xinjiangfilm|/mnt/f/|Z_8_031|DSC_|DSCF\d+)", re.I)
    for f in HAL_V6_DIR.iterdir():
        if f.is_file():
            content = f.read_text(encoding="utf-8", errors="ignore")
            assert not forbidden_all.search(content), f"Private/restricted token in {f.name}"
            if f.name in ("z8_halation_v6.h", "z8_halation_v6_kernels.h", "z8_halation_v6.c"):
                assert not forbidden_c.search(content), f"Forbidden token in {f.name}"

    for img_name in (
        "v7-halation-v6-strict-vs-aura-vs-v52-45mp.jpg",
        "v7-z8-qemu-live-v6-compare.jpg",
        "v7-p0-hdr-oracle-reference.jpg",
    ):
        assert (DOCS_IMG_DIR / img_name).exists(), f"Missing doc preview {img_name}"
