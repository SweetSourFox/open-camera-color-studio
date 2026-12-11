#!/usr/bin/env python3
"""
100% Open-Source Procedural Silver-Halide Film Grain Generator (ZFG1 Format)
Zero copyright dependency; compatible with Nikon Z8 C3.11 z8_zf_grain.c (27,588 B).

Generates two 83x83 int16 seamless toroidal zero-mean bandpass-filtered organic
silver-halide clump base maps:
  - map0 (standard intensity 1..5): rms ~32, peak <= 120 (fits 8-bit fast path)
  - map1 (high intensity 6):        rms ~52, peak <= 195
"""
import argparse
import hashlib
import struct
import zlib
import numpy as np

MAP_DIM = 83
MAP_ELEMENTS = MAP_DIM * MAP_DIM
PAYLOAD_BYTES = 2 * MAP_ELEMENTS * 2  # 27,556 B
HEADER_BYTES = 32
FILE_BYTES = HEADER_BYTES + PAYLOAD_BYTES  # 27,588 B


def make_silver_halide_map(seed: int, target_rms: float, max_abs: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    # Periodic 83x83 white Gaussian noise + mild non-Gaussian silver clump kurtosis
    w_gauss = rng.standard_normal((MAP_DIM, MAP_DIM))
    w_clump = np.tanh(1.35 * w_gauss) + 0.25 * (w_gauss ** 3 - 3.0 * w_gauss) * 0.12

    # 2D FFT bandpass filter on the 83x83 torus (periodic boundary -> zero wrap seams):
    # suppresses DC and ultra-low-frequency blotches while shaping organic film grain spectrum
    F = np.fft.fft2(w_clump)
    freqs = np.fft.fftfreq(MAP_DIM) * MAP_DIM  # integer harmonic indices [-41..41]
    fy, fx = np.meshgrid(freqs, freqs, indexing="ij")
    r = np.hypot(fx, fy)

    # Smooth isotropic bandpass: roll off low freq < 3.5 cycles/tile, attenuate Nyquist ringing > 32
    hp = 1.0 - np.exp(-((r / 4.5) ** 2))
    lp = np.exp(-((r / 30.0) ** 4))
    # Subtle mid-high silver-halide grain shoulder
    band = hp * lp * (0.85 + 0.30 * np.exp(-(((r - 16.0) / 8.0) ** 2)))
    band[0, 0] = 0.0  # strict zero DC

    tex = np.fft.ifft2(F * band).real
    tex -= tex.mean()
    std = tex.std()
    if std <= 1e-9:
        raise RuntimeError("Degenerate grain map")
    tex = tex * (target_rms / std)
    tex = np.clip(np.rint(tex), -max_abs, max_abs).astype(np.int64)

    # Enforce exact integer zero mean while staying inside [-max_abs, max_abs]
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


def build_zfg1(out_path: str) -> None:
    # Two independent organic silver-halide maps
    map0 = make_silver_halide_map(seed=0x20261211, target_rms=34.0, max_abs=118)
    map1 = make_silver_halide_map(seed=0x5A384647, target_rms=56.0, max_abs=196)

    payload = map0.astype("<i2").tobytes() + map1.astype("<i2").tobytes()
    assert len(payload) == PAYLOAD_BYTES
    maps_crc32 = zlib.crc32(payload) & 0xFFFFFFFF

    # Header with header_crc32 = 0 for CRC calculation
    hdr_zero = struct.pack(
        "<4sHHHHIII4B4B",
        b"ZFG1",
        1,              # version
        HEADER_BYTES,   # header_bytes = 32
        MAP_DIM,        # map_dim = 83
        2,              # map_count = 2
        PAYLOAD_BYTES,  # payload_bytes = 27556
        maps_crc32,
        0,              # header_crc32 placeholder
        5, 23, 32, 223, # tile_period, tile_step, knee_lo, knee_hi
        0, 0, 0, 0,     # reserved[4]
    )
    assert len(hdr_zero) == HEADER_BYTES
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
        5, 23, 32, 223,
        0, 0, 0, 0,
    )
    blob = hdr + payload
    assert len(blob) == FILE_BYTES
    with open(out_path, "wb") as f:
        f.write(blob)

    sha = hashlib.sha256(blob).hexdigest()
    print(f"Wrote {out_path} ({len(blob)} B), SHA-256={sha}")
    print(f"  map0: mean={map0.mean():.4f}, rms={np.sqrt(np.mean(map0.astype(float)**2)):.2f}, min={map0.min()}, max={map0.max()}")
    print(f"  map1: mean={map1.mean():.4f}, rms={np.sqrt(np.mean(map1.astype(float)**2)):.2f}, min={map1.min()}, max={map1.max()}")
    print(f"  maps_crc32=0x{maps_crc32:08x}, header_crc32=0x{header_crc32:08x}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--output", default="ZF_GRAIN_OPENSOURCE.BIN")
    args = ap.parse_args()
    build_zfg1(args.output)
