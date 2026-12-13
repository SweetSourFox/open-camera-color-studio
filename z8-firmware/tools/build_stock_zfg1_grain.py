#!/usr/bin/env python3
"""
Clean-Room Empirical-NPS Stock-Class ZFG1 Binary Grain Synthesizer (CC BY-NC-SA 4.0 + EXCEPTIONS.md).

Reads empirical 1D radial Wiener Noise Power Spectra from film_grain_nps_report.json
and builds 3 stock-class 27,588-byte ZFG1 v1 binary maps strictly compatible with
Nikon Z8 C3.11 z8_zf_grain.c:
  1. ZF_GRAIN_FINE_T.BIN     (Fine T-Grain: Kodak Portra 400, Vision3 250D 5207)
  2. ZF_GRAIN_CINEMA_500T.BIN (Cinema 500T/800T: Vision3 500T 5219, CineStill 800T)
  3. ZF_GRAIN_COARSE_C41.BIN (Coarse C-41: Gold 200, ORWO Wolfen NC500, Phoenix II)

Verifies all 3 binaries directly through compiled ARM64 NEON machine code
(z8_zf_grain_validate_bin + z8_zf_grain_apply_group) inside qemu-aarch64.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import subprocess
import zlib
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

MAP_DIM = 83
MAP_ELEMENTS = MAP_DIM * MAP_DIM
PAYLOAD_BYTES = 2 * MAP_ELEMENTS * 2  # 27,556 B
HEADER_BYTES = 32
FILE_BYTES = HEADER_BYTES + PAYLOAD_BYTES  # 27,588 B

OUT_FW = Path.home() / "z8-fuji-work/out_final_halation"
MAIN_BIN = OUT_FW / "main.main"
PAYLOAD_ELF = OUT_FW / "stage1/payload.elf"
QEMU_USER = Path.home() / "z8-fuji-work/z8-qemu-build/build-user/qemu-aarch64"
RUNNER_BIN = Path.home() / "z8-fuji-work/tools/z8_arm64_sooc_runner"


STOCK_CLASSES: List[Dict[str, Any]] = [
    {
        "class_id": "fine_t",
        "filename": "ZF_GRAIN_FINE_T.BIN",
        "stocks": ["kodak_portra_400", "kodak_vision3_250d"],
        "seed0": 0x1040250D,
        "seed1": 0x1040250E,
        "map0_rms": 26.0,
        "map0_max": 105,
        "map1_rms": 42.0,
        "map1_max": 165,
        "kurt_blend": 0.08,
        "high_freq_lift": 1.25,
    },
    {
        "class_id": "cinema_500t",
        "filename": "ZF_GRAIN_CINEMA_500T.BIN",
        "stocks": ["kodak_vision3_500t", "cinestill_800t"],
        "seed0": 0x52198007,
        "seed1": 0x52198008,
        "map0_rms": 34.0,
        "map0_max": 120,
        "map1_rms": 56.0,
        "map1_max": 196,
        "kurt_blend": 0.12,
        "high_freq_lift": 1.00,
    },
    {
        "class_id": "coarse_c41",
        "filename": "ZF_GRAIN_COARSE_C41.BIN",
        "stocks": ["orwo_nc500", "harman_phoenix_ii", "kodak_gold_200"],
        "seed0": 0x500C4101,
        "seed1": 0x500C4102,
        "map0_rms": 45.0,
        "map0_max": 124,
        "map1_rms": 74.0,
        "map1_max": 220,
        "kurt_blend": 0.18,
        "high_freq_lift": 0.80,
    },
]


def _make_empirical_nps_map(
    seed: int,
    freq_bins: np.ndarray,
    nps_power: np.ndarray,
    target_rms: float,
    max_abs: int,
    kurt_blend: float,
    high_freq_lift: float,
) -> np.ndarray:
    """Generate an 83x83 toroidal int16 zero-mean grain tile shaped by empirical 1D NPS."""
    rng = np.random.default_rng(seed)
    w_gauss = rng.standard_normal((MAP_DIM, MAP_DIM))
    w_clump = np.tanh(1.30 * w_gauss) + kurt_blend * (w_gauss ** 3 - 3.0 * w_gauss) * 0.14

    F = np.fft.fft2(w_clump)
    freqs = np.fft.fftfreq(MAP_DIM)  # cycles/px in [-0.5, 0.5]
    fy, fx = np.meshgrid(freqs, freqs, indexing="ij")
    f_rad = np.hypot(fx, fy)
    r_idx = f_rad * MAP_DIM

    # Interpolate empirical 1D amplitude spectrum sqrt(P(f)) onto 83x83 torus
    amp_1d = np.sqrt(np.maximum(nps_power, 1e-6))
    amp_2d = np.interp(np.clip(f_rad, 0.0, 0.495), freq_bins, amp_1d)

    # Anti-tiling DC / ultra-low-freq guard (suppress cycles < 3.5 across 83px tile) + Nyquist rolloff
    hp_guard = 1.0 - np.exp(-((r_idx / 4.2) ** 2))
    lp_guard = np.exp(-((r_idx / 34.0) ** 4))
    hf_tilt = 1.0 + (high_freq_lift - 1.0) * np.clip(f_rad / 0.35, 0.0, 1.0)
    band = amp_2d * hp_guard * lp_guard * hf_tilt
    band[0, 0] = 0.0

    tex = np.fft.ifft2(F * band).real
    tex -= tex.mean()
    std = tex.std()
    if std <= 1e-9:
        raise RuntimeError("Degenerate empirical grain map")
    tex = tex * (target_rms / std)
    tex = np.clip(np.rint(tex), -max_abs, max_abs).astype(np.int64)

    # Exact integer zero-mean enforcement
    s = int(tex.sum())
    flat = tex.ravel()
    idx = 0
    while s != 0:
        if s > 0 and flat[idx] > -max_abs:
            flat[idx] -= 1
            s -= 1
        elif s < 0 and flat[idx] < max_abs:
            flat[idx] += 1
            s += 1
        idx = (idx + 1) % flat.size

    out = flat.reshape((MAP_DIM, MAP_DIM)).astype(np.int16)
    assert out.shape == (MAP_DIM, MAP_DIM)
    assert int(out.sum()) == 0
    assert int(np.max(np.abs(out))) <= max_abs
    return out


def _pack_zfg1(map0: np.ndarray, map1: np.ndarray) -> Tuple[bytes, int, int]:
    payload = map0.astype("<i2").tobytes() + map1.astype("<i2").tobytes()
    assert len(payload) == PAYLOAD_BYTES
    maps_crc32 = zlib.crc32(payload) & 0xFFFFFFFF
    hdr_zero = struct.pack(
        "<4sHHHHIII4B4B",
        b"ZFG1",
        1,
        HEADER_BYTES,
        MAP_DIM,
        2,
        PAYLOAD_BYTES,
        maps_crc32,
        0,
        5,
        23,
        32,
        223,
        0,
        0,
        0,
        0,
    )
    header_crc32 = zlib.crc32(hdr_zero) & 0xFFFFFFFF
    hdr = struct.pack(
        "<4sHHHHIII4B4B",
        b"ZFG1",
        1,
        HEADER_BYTES,
        MAP_DIM,
        2,
        PAYLOAD_BYTES,
        maps_crc32,
        header_crc32,
        5,
        23,
        32,
        223,
        0,
        0,
        0,
        0,
    )
    blob = hdr + payload
    assert len(blob) == FILE_BYTES
    return blob, maps_crc32, header_crc32


def _load_syms() -> Dict[str, int]:
    out = subprocess.check_output(["llvm-nm-21", str(PAYLOAD_ELF)], text=True)
    syms: Dict[str, int] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] in ("T", "t", "R", "r"):
            syms[parts[2]] = int(parts[0], 16)
    return syms


def _verify_bin_arm64(bin_path: Path, syms: Dict[str, int], tmp_dir: Path) -> Dict[str, Any]:
    """Verify binary grain validation + application via qemu-aarch64 + main.main on flat 256x256 mid-gray."""
    w, h = 256, 256
    in_y = tmp_dir / "flat_in.y"
    in_uv = tmp_dir / "flat_in.uv"
    out_y = tmp_dir / f"{bin_path.stem}_out.y"
    out_uv = tmp_dir / f"{bin_path.stem}_out.uv"
    if not in_y.exists():
        in_y.write_bytes(bytes([128] * (w * h)))
        in_uv.write_bytes(bytes([128] * (w * h)))

    cmd = [
        str(QEMU_USER),
        str(RUNNER_BIN),
        str(MAIN_BIN),
        str(in_y),
        str(in_uv),
        str(out_y),
        str(out_uv),
        str(w),
        str(h),
        "0",
        "0",
        "none",
        str(bin_path),
        "4",  # strength=4
        "2",  # medium
        "1",  # sharp
        "777",
        hex(syms["jpeg_cube_init"]),
        hex(syms["jpeg_cube_line"]),
        hex(syms["jpeg_cube_finish"]),
        hex(syms["jpeg_cube_cache_row_neon"]),
        hex(syms["z8_hdf_apply_styled"]),
        hex(syms["z8_zf_grain_validate_bin"]),
        hex(syms["z8_zf_grain_apply_group"]),
    ]
    info = json.loads(subprocess.check_output(cmd, text=True).strip())
    assert info.get("ok") is True, f"ARM64 runner failed: {info}"
    assert info.get("grain_rc") == 0, f"ARM64 grain failed: {info}"

    dy = np.frombuffer(out_y.read_bytes(), dtype=np.float64 if False else np.uint8).astype(np.float64) - 128.0
    duv = np.frombuffer(out_uv.read_bytes(), dtype=np.uint8).astype(np.int16) - 128
    cbcr_max = int(np.max(np.abs(duv)))
    assert cbcr_max == 0, f"Grain mutated Cb/Cr! max={cbcr_max}"
    return {
        "arm64_grain_rc": int(info["grain_rc"]),
        "arm64_midgray_output_rms": round(float(np.std(dy)), 3),
        "arm64_midgray_mean_shift": round(float(np.mean(dy)), 4),
        "cbcr_max_abs_delta": cbcr_max,
    }


def main() -> int:
    default_grain_dir = Path(__file__).resolve().parents[2] / "presets/spectral-film-v3/grain"
    parser = argparse.ArgumentParser(description="Synthesize and ARM64-verify 3 stock-class ZFG1 binaries.")
    parser.add_argument(
        "--nps-json",
        default=str(default_grain_dir / "film_grain_nps_report.json"),
    )
    parser.add_argument(
        "--out-dir",
        default=str(default_grain_dir),
    )
    args = parser.parse_args()

    nps_report = json.loads(Path(args.nps_json).read_text(encoding="utf-8"))
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path("/tmp/z8_zfg1_v2_verify")
    tmp_dir.mkdir(parents=True, exist_ok=True)
    syms = _load_syms()

    manifest: Dict[str, Any] = {"classes": {}, "ordering_verified": False}
    rms_seq: List[float] = []

    for cls in STOCK_CLASSES:
        stock_data = [nps_report["stocks"][s] for s in cls["stocks"] if s in nps_report["stocks"]]
        freq_bins = np.asarray(stock_data[0]["frequency_bins_cycles_per_px"], dtype=np.float64)
        mean_nps = np.mean([np.asarray(d["normalized_radial_nps_power"], dtype=np.float64) for d in stock_data], axis=0)

        m0 = _make_empirical_nps_map(
            cls["seed0"], freq_bins, mean_nps, cls["map0_rms"], cls["map0_max"], cls["kurt_blend"], cls["high_freq_lift"]
        )
        m1 = _make_empirical_nps_map(
            cls["seed1"], freq_bins, mean_nps, cls["map1_rms"], cls["map1_max"], cls["kurt_blend"], cls["high_freq_lift"]
        )
        blob, mcrc, hcrc = _pack_zfg1(m0, m1)
        out_path = out_dir / cls["filename"]
        out_path.write_bytes(blob)

        arm_ver = _verify_bin_arm64(out_path, syms, tmp_dir)
        rms_seq.append(arm_ver["arm64_midgray_output_rms"])
        manifest["classes"][cls["class_id"]] = {
            "filename": cls["filename"],
            "bytes": len(blob),
            "sha256": hashlib.sha256(blob).hexdigest(),
            "stocks_covered": cls["stocks"],
            "maps_crc32": f"0x{mcrc:08x}",
            "header_crc32": f"0x{hcrc:08x}",
            "map0_rms": round(float(np.sqrt(np.mean(m0.astype(np.float64) ** 2))), 2),
            "map1_rms": round(float(np.sqrt(np.mean(m1.astype(np.float64) ** 2))), 2),
            "arm64_verification": arm_ver,
        }
        print(
            f"[{cls['class_id']:12s}] {cls['filename']:24s} | map0_rms={manifest['classes'][cls['class_id']]['map0_rms']:5.2f} "
            f"| arm64_out_rms={arm_ver['arm64_midgray_output_rms']:5.3f} | CbCr_delta={arm_ver['cbcr_max_abs_delta']}"
        )

    assert rms_seq[0] < rms_seq[1] < rms_seq[2], f"Grain RMS ordering broken: {rms_seq}"
    manifest["ordering_verified"] = True
    manifest["arm64_rms_sequence_fine_cinema_coarse"] = rms_seq
    (out_dir / "zfg1_stock_classes.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Verified strict ARM64 grain RMS ordering: {rms_seq}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
