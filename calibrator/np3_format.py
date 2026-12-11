#!/usr/bin/env python3
"""
Universal Nikon Flexible Color Picture Control (.NP3, version 0310) Engine.

Clean-room open-source binary serializer, parser, structural validator, round-trip
verifier, and parametric fitter (from any 3D .cube LUT or paired RGB calibration
samples) targeting Nikon EXPEED 7 cameras (Z6III, Z8 C3.00+, Z9 C5.10+, Zf C2.00+,
Z50II, Z5II, ZR) and Nikon NX Studio 1.7.0+.

Binary template & offset layout derived from MIT-licensed open-source reference:
  - ssssota/nikon-flexible-color-picture-control (Copyright (c) 2025 TOMIKAWA Sotaro)
  - Cross-checked against YCX81/lut-to-np3 (MIT) and Pinksert/Nikon-Picture-Control-NCP-Analysis.

Zero proprietary vendor firmware binaries, keys, or LUT tables are included.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import sys
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares

# Allow standalone CLI invocation or import from calibrator/
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from color_math import (  # noqa: E402
    delta_e2000_srgb,
    evaluate_subdomain_delta_e,
    summarize_delta_e,
    tetrahedral_interpolate_lut,
    validate_and_load_cube,
)

# ---------------------------------------------------------------------------
# 1. Exact Nikon Flexible Color (.NP3 0310) Binary Constants & Templates
# ---------------------------------------------------------------------------

NP3_MAGIC = b"NCP\x00"
NP3_VERSION_FLEXIBLE = b"0310"
NP3_VERSION_LEGACY_Z = b"0300"
NP3_VERSION_NP2 = b"0210"
NP3_VERSION_NCP = b"0100"

NP3_BASE_SIZE = 392              # 0x188 (no comment, no tone curve)
NP3_CURVE_BLOCK_SIZE = 586       # 4B len + 64B UDC header/points + 514B raw_257 + 4B end
NP3_CURVE_SIZE = 978             # 0x3D2 (no comment, with tone curve)
NP3_CURVE_CHUNK_LEN = 0x00000242 # 578 bytes
NP3_UDC_SIGNATURE = bytes([0x49, 0x30, 0x00, 0xFF, 0x00, 0xFF, 0x01, 0x00])

# Header & fixed-body byte offsets (0x000..0x187)
OFFSET_MAGIC = 0x000
OFFSET_VERSION = 0x00C
OFFSET_NAME = 0x018              # 19 ASCII chars + NUL (20-byte field)
OFFSET_SHARPENING = 0x052        # -3.0..9.0, step 0.25 -> 0x80 + round(v * 4)
OFFSET_CLARITY = 0x05C           # -5.0..5.0, step 0.25 -> 0x80 + round(v * 4)
OFFSET_MID_SHARPENING = 0x0F2    # -5.0..5.0, step 0.25 -> 0x80 + round(v * 4)

# Basic tone sliders (set to 0x01 sentinel whenever custom tone curve is active)
OFFSET_CONTRAST = 0x110          # -100..+100 -> 0x80 + v (or 0x01 if curve)
OFFSET_HIGHLIGHTS = 0x11A        # -100..+100 -> 0x80 + v (or 0x01 if curve)
OFFSET_SHADOWS = 0x124           # -100..+100 -> 0x80 + v (or 0x01 if curve)
OFFSET_WHITE_LEVEL = 0x12E       # -100..+100 -> 0x80 + v (or 0x01 if curve)
OFFSET_BLACK_LEVEL = 0x138       # -100..+100 -> 0x80 + v (or 0x01 if curve)
TONE_SLIDER_OFFSETS = (
    OFFSET_CONTRAST,
    OFFSET_HIGHLIGHTS,
    OFFSET_SHADOWS,
    OFFSET_WHITE_LEVEL,
    OFFSET_BLACK_LEVEL,
)
TONE_CURVE_OVERRIDE_SENTINEL = 0x01

OFFSET_SATURATION = 0x142        # -100..+100 -> 0x80 + v

# 8-hue Color Blender (3 bytes each: [hue, chroma, brightness], each -100..+100)
COLOR_BLENDER_NAMES = (
    "red",
    "orange",
    "yellow",
    "green",
    "cyan",
    "blue",
    "purple",
    "magenta",
)
COLOR_BLENDER_OFFSETS = (0x14C, 0x14F, 0x152, 0x155, 0x158, 0x15B, 0x15E, 0x161)

# 3-way Color Grading (4 bytes each: [0x80+(hue>>8), hue&0xFF, 0x80+chroma, 0x80+brightness])
OFFSET_CG_HIGHLIGHTS = 0x170
OFFSET_CG_MIDTONE = 0x174
OFFSET_CG_SHADOWS = 0x178
OFFSET_CG_BLENDING = 0x180       # 0..100 (default 50 -> 0xB2)
OFFSET_CG_BALANCE = 0x182        # -100..+100 (default 0 -> 0x80)

# Chunk flags at tail of 392-byte fixed block
OFFSET_COMMENT_FLAG_A = 0x185    # 0x01 when UTF-8 comment chunk follows
OFFSET_COMMENT_FLAG_B = 0x186    # 0x01 when UTF-8 comment chunk follows
OFFSET_TONE_CURVE_FLAG = 0x187   # 0x02 when tone curve follows directly (no comment)

# Relative offsets inside the 586-byte tone curve chunk (starting at tone_curve_start)
REL_CURVE_CHUNK_LEN = 0x00       # 4B BE: 0x00000242 (578)
REL_CURVE_UDC_SIG = 0x04         # 8B: 49 30 00 FF 00 FF 01 00
REL_CURVE_POINT_COUNT = 0x0C     # 1B: 2..20
REL_CURVE_POINTS = 0x0D          # up to 40B: pointCount * (x, y) in 0..255
REL_CURVE_RAW_257 = 0x44         # 514B: 257 * uint16 BE in 0..32767
REL_CURVE_END_MARKER = 0x246     # 4B: 0x00000000

# MIT-licensed 0310 base header (392 bytes, no tone curve, neutral sliders)
_NP3_BASE_WITH_CURVE_HEADER = bytes(
    [
        0x4E, 0x43, 0x50, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x04, 0x30, 0x33, 0x31, 0x30,
        0x00, 0x00, 0x02, 0x00, 0x00, 0x00, 0x00, 0x14, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
        0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03, 0x00,
        0x00, 0x00, 0x00, 0x02, 0x00, 0x20, 0x00, 0x00, 0x04, 0x00, 0x00, 0x00, 0x00, 0x02, 0x00, 0x00,
        0x00, 0x00, 0x05, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x01, 0x00, 0x00, 0x06, 0x00, 0x00, 0x00,
        0x00, 0x02, 0x88, 0x04, 0x00, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00, 0x02, 0x82, 0x04, 0x00, 0x00,
        0x08, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x04, 0x00, 0x00, 0x09, 0x00, 0x00, 0x00, 0x00, 0x02,
        0xFF, 0x04, 0x00, 0x00, 0x0A, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x04, 0x00, 0x00, 0x0B, 0x00,
        0x00, 0x00, 0x00, 0x02, 0xFF, 0x04, 0x00, 0x00, 0x0C, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x00,
        0x00, 0x00, 0x0D, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x00, 0x00, 0x00, 0x0E, 0x00, 0x00, 0x00,
        0x00, 0x02, 0xFF, 0x04, 0x00, 0x00, 0x0F, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x01, 0x00, 0x00,
        0x10, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x01, 0x00, 0x00, 0x11, 0x00, 0x00, 0x00, 0x00, 0x02,
        0xFF, 0x01, 0x00, 0x00, 0x12, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x01, 0x00, 0x00, 0x13, 0x00,
        0x00, 0x00, 0x00, 0x02, 0xFF, 0x01, 0x00, 0x00, 0x14, 0x00, 0x00, 0x00, 0x00, 0x02, 0x80, 0x01,
        0x00, 0x00, 0x15, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x0A, 0x00, 0x00, 0x16, 0x00, 0x00, 0x00,
        0x00, 0x02, 0x84, 0x04, 0x00, 0x00, 0x17, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x04, 0x00, 0x00,
        0x18, 0x00, 0x00, 0x00, 0x00, 0x02, 0xFF, 0x04, 0x00, 0x00, 0x19, 0x00, 0x00, 0x00, 0x00, 0x02,
        0x01, 0x01, 0x00, 0x00, 0x1A, 0x00, 0x00, 0x00, 0x00, 0x02, 0x01, 0x01, 0x00, 0x00, 0x1B, 0x00,
        0x00, 0x00, 0x00, 0x02, 0x01, 0x01, 0x00, 0x00, 0x1C, 0x00, 0x00, 0x00, 0x00, 0x02, 0x01, 0x01,
        0x00, 0x00, 0x1D, 0x00, 0x00, 0x00, 0x00, 0x02, 0x01, 0x01, 0x00, 0x00, 0x1E, 0x00, 0x00, 0x00,
        0x00, 0x02, 0x80, 0x01, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00, 0x00, 0x1C, 0x80, 0x80, 0x80, 0x80,
        0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80, 0x80,
        0x80, 0x80, 0x80, 0x80, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00, 0x20, 0x00, 0x00, 0x00, 0x00, 0x14,
        0x80, 0x00, 0x80, 0x80, 0x80, 0x00, 0x80, 0x80, 0x80, 0x00, 0x80, 0x80, 0x01, 0x01, 0x01, 0x00,
        0xB2, 0x01, 0x80, 0x01, 0x00, 0x00, 0x00, 0x02,
    ]
)
assert len(_NP3_BASE_WITH_CURVE_HEADER) == NP3_BASE_SIZE


def _make_base_392() -> bytes:
    b = bytearray(_NP3_BASE_WITH_CURVE_HEADER)
    for off in TONE_SLIDER_OFFSETS:
        b[off] = 0x80
    b[OFFSET_TONE_CURVE_FLAG] = 0x00
    return bytes(b)


NP3_BASE_392 = _make_base_392()

_HUE_SECTORS_DEG = np.array([0.0, 30.0, 60.0, 120.0, 180.0, 240.0, 285.0, 325.0], dtype=np.float64)


# ---------------------------------------------------------------------------
# 2. Data Structures
# ---------------------------------------------------------------------------

@dataclass
class ColorBlenderChannel:
    hue: int = 0          # -100..+100
    chroma: int = 0       # -100..+100
    brightness: int = 0   # -100..+100


@dataclass
class ColorGradingWheel:
    hue: int = 0          # 0..359 degrees
    chroma: int = 0       # -100..+100
    brightness: int = 0   # -100..+100


@dataclass
class NP3Profile:
    """Complete structured representation of a Nikon Flexible Color (.NP3 0310) profile."""

    name: str = "CustomLook"
    version: str = "0310"
    sharpening: float = 2.0            # -3.0..9.0 (step 0.25)
    mid_range_sharpening: float = 1.0  # -5.0..5.0 (step 0.25)
    clarity: float = 0.0               # -5.0..5.0 (step 0.25)

    # Basic tone sliders (used only when tone_curve_points is None)
    contrast: Optional[int] = None      # -100..+100
    highlights: Optional[int] = None    # -100..+100
    shadows: Optional[int] = None       # -100..+100
    white_level: Optional[int] = None   # -100..+100
    black_level: Optional[int] = None   # -100..+100

    saturation: int = 0                 # -100..+100

    # 8-hue Color Blender (keys: red, orange, yellow, green, cyan, blue, purple, magenta)
    color_blender: Dict[str, ColorBlenderChannel] = field(
        default_factory=lambda: {k: ColorBlenderChannel() for k in COLOR_BLENDER_NAMES}
    )

    # 3-way Color Grading
    cg_highlights: ColorGradingWheel = field(default_factory=ColorGradingWheel)
    cg_midtone: ColorGradingWheel = field(default_factory=ColorGradingWheel)
    cg_shadows: ColorGradingWheel = field(default_factory=ColorGradingWheel)
    cg_blending: int = 50               # 0..100
    cg_balance: int = 0                 # -100..+100

    # Custom Tone Curve (2..20 control points (x, y) in 0..255 + 257-entry 0..32767 table)
    tone_curve_points: Optional[List[Tuple[int, int]]] = None
    tone_curve_raw_257: Optional[List[int]] = None

    # Optional UTF-8 description / comment chunk (<= 256 UTF-16 code units)
    description: str = ""


@dataclass
class NP3ValidationReport:
    valid: bool
    format_family: str                  # "flexible_0310", "legacy_z_0300", "np2_0210", "ncp_0100", "unknown"
    version: str
    byte_size: int
    profile_name: str
    has_comment: bool
    has_tone_curve: bool
    tone_curve_point_count: int
    tone_curve_monotonic: bool
    camera_compatible_expeed7: bool     # True for valid 0310 Flexible Color
    round_trip_exact: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 3. Helpers & Encoding / Decoding
# ---------------------------------------------------------------------------

def sanitize_np3_name(name: str, fallback: str = "CustomLook") -> str:
    """Enforce Nikon 1..19 printable ASCII name constraint."""
    cleaned = re.sub(r"[^A-Za-z0-9 _().+-]", "", str(name or "")).strip()
    cleaned = cleaned[:19].strip()
    return cleaned if cleaned else fallback[:19]


def _clamp_int(val: float, lo: int, hi: int) -> int:
    return int(max(lo, min(hi, round(float(val)))))


def _encode_signed_byte(val: int, lo: int = -100, hi: int = 100) -> int:
    return 0x80 + _clamp_int(val, lo, hi)


def _decode_signed_byte(b: int) -> int:
    return int(b) - 0x80


def _encode_quarter_step(val: float, lo: float, hi: float) -> int:
    clamped = max(lo, min(hi, float(val)))
    return 0x80 + int(round(clamped * 4.0))


def _decode_quarter_step(b: int) -> float:
    return (int(b) - 0x80) / 4.0


def build_monotonic_raw_257(points: Sequence[Tuple[int, int]]) -> List[int]:
    """
    Build a strictly monotonic, zero-overshoot 257-entry uint16 (0..32767) curve table
    from 2..20 control points (x, y) in 0..255 using PCHIP interpolation.
    """
    if len(points) < 2 or len(points) > 20:
        raise ValueError(f"Tone curve requires 2..20 control points, got {len(points)}")
    pts = sorted([(int(max(0, min(255, x))), int(max(0, min(255, y)))) for x, y in points], key=lambda p: p[0])
    # Deduplicate strictly increasing x
    dedup: List[Tuple[int, int]] = []
    for x, y in pts:
        if not dedup or x > dedup[-1][0]:
            dedup.append((x, y))
    if len(dedup) < 2:
        raise ValueError("Tone curve control points must have at least 2 distinct x coordinates")

    xs = np.array([p[0] / 255.0 for p in dedup], dtype=np.float64)
    ys = np.array([p[1] / 255.0 for p in dedup], dtype=np.float64)
    ys = np.maximum.accumulate(np.clip(ys, 0.0, 1.0))

    grid = np.linspace(0.0, 1.0, 257, dtype=np.float64)
    if len(dedup) == 2:
        raw = np.interp(grid, xs, ys)
    else:
        pchip = PchipInterpolator(xs, ys, extrapolate=True)
        raw = np.clip(pchip(grid), 0.0, 1.0)
        # Clamp flat outside endpoint domain if endpoints are inset from [0, 1]
        raw = np.where(grid < xs[0], ys[0], raw)
        raw = np.where(grid > xs[-1], ys[-1], raw)
    raw = np.maximum.accumulate(np.clip(raw, 0.0, 1.0))
    return [int(max(0, min(32767, round(v * 32767.0)))) for v in raw]


def _encode_comment_payload(description: str) -> bytes:
    """
    Encode optional UTF-8 comment payload per Nikon Flexible Color 0310 chunk format:
      - Clamp to <= 256 UTF-16 code units
      - UTF-8 bytes + NUL terminator + optional padding NUL so payload byte length is even.
    """
    # Trim safely to <= 256 UTF-16 code units
    units = 0
    chars: List[str] = []
    for ch in description:
        add = 2 if ord(ch) > 0xFFFF else 1
        if units + add > 256:
            break
        chars.append(ch)
        units += add
    text = "".join(chars)
    raw = text.encode("utf-8") + b"\x00"
    if len(raw) % 2 == 1:
        raw += b"\x00"
    return raw


# ---------------------------------------------------------------------------
# 4. Binary Serializer, Parser & Structural Validator
# ---------------------------------------------------------------------------

def serialize_np3(profile: NP3Profile) -> bytes:
    """
    Serialize an NP3Profile to a camera-ready Nikon Flexible Color (.NP3 0310) binary.

    Supports:
      - 392-byte basic-slider profile (no tone curve, no comment)
      - 978-byte custom tone-curve profile (no comment)
      - Variable-length profile with optional UTF-8 comment chunk (with or without tone curve)
    """
    has_curve = profile.tone_curve_points is not None
    has_comment = bool(profile.description)

    buf = bytearray(_NP3_BASE_WITH_CURVE_HEADER if has_curve else NP3_BASE_392)

    # Profile name (1..19 ASCII chars, NUL-padded across 20 bytes)
    clean_name = sanitize_np3_name(profile.name)
    buf[OFFSET_NAME : OFFSET_NAME + 20] = b"\x00" * 20
    name_bytes = clean_name.encode("ascii")
    buf[OFFSET_NAME : OFFSET_NAME + len(name_bytes)] = name_bytes

    # Detail parameters
    buf[OFFSET_SHARPENING] = _encode_quarter_step(profile.sharpening, -3.0, 9.0)
    buf[OFFSET_CLARITY] = _encode_quarter_step(profile.clarity, -5.0, 5.0)
    buf[OFFSET_MID_SHARPENING] = _encode_quarter_step(profile.mid_range_sharpening, -5.0, 5.0)

    # Tone sliders vs custom tone-curve override sentinel (0x01)
    if has_curve:
        for off in TONE_SLIDER_OFFSETS:
            buf[off] = TONE_CURVE_OVERRIDE_SENTINEL
    else:
        buf[OFFSET_CONTRAST] = _encode_signed_byte(profile.contrast or 0)
        buf[OFFSET_HIGHLIGHTS] = _encode_signed_byte(profile.highlights or 0)
        buf[OFFSET_SHADOWS] = _encode_signed_byte(profile.shadows or 0)
        buf[OFFSET_WHITE_LEVEL] = _encode_signed_byte(profile.white_level or 0)
        buf[OFFSET_BLACK_LEVEL] = _encode_signed_byte(profile.black_level or 0)

    # Global saturation
    buf[OFFSET_SATURATION] = _encode_signed_byte(profile.saturation)

    # 8-hue Color Blender
    for name_key, off in zip(COLOR_BLENDER_NAMES, COLOR_BLENDER_OFFSETS):
        ch = profile.color_blender.get(name_key) or ColorBlenderChannel()
        buf[off] = _encode_signed_byte(ch.hue)
        buf[off + 1] = _encode_signed_byte(ch.chroma)
        buf[off + 2] = _encode_signed_byte(ch.brightness)

    # 3-way Color Grading (Highlights, Midtone, Shadows)
    for off, wheel in (
        (OFFSET_CG_HIGHLIGHTS, profile.cg_highlights),
        (OFFSET_CG_MIDTONE, profile.cg_midtone),
        (OFFSET_CG_SHADOWS, profile.cg_shadows),
    ):
        hue = int(round(wheel.hue)) % 360
        buf[off] = 0x80 + ((hue >> 8) & 0x0F)
        buf[off + 1] = hue & 0xFF
        buf[off + 2] = _encode_signed_byte(wheel.chroma)
        buf[off + 3] = _encode_signed_byte(wheel.brightness)

    buf[OFFSET_CG_BLENDING] = _encode_signed_byte(profile.cg_blending, 0, 100)
    buf[OFFSET_CG_BALANCE] = _encode_signed_byte(profile.cg_balance, -100, 100)

    # Optional UTF-8 comment chunk
    if has_comment:
        payload = _encode_comment_payload(profile.description)
        buf[OFFSET_COMMENT_FLAG_A] = 0x01
        buf[OFFSET_COMMENT_FLAG_B] = 0x01
        buf[OFFSET_TONE_CURVE_FLAG] = 0x00
        buf.extend(struct.pack(">I", len(payload)))
        buf.extend(payload)
        buf.extend(struct.pack(">I", 0x02 if has_curve else 0x00))
    else:
        buf[OFFSET_COMMENT_FLAG_A] = 0x00
        buf[OFFSET_COMMENT_FLAG_B] = 0x00
        buf[OFFSET_TONE_CURVE_FLAG] = 0x02 if has_curve else 0x00

    # Optional 586-byte UDC Tone Curve chunk
    if has_curve:
        pts = profile.tone_curve_points or [(0, 0), (255, 255)]
        if len(pts) < 2 or len(pts) > 20:
            raise ValueError(f"Tone curve requires 2..20 control points, got {len(pts)}")
        pts_clean = sorted(
            [(int(max(0, min(255, x))), int(max(0, min(255, y)))) for x, y in pts],
            key=lambda p: p[0],
        )
        for i in range(1, len(pts_clean)):
            if pts_clean[i][0] <= pts_clean[i - 1][0]:
                raise ValueError(f"Tone curve x coordinates must be strictly increasing: {pts_clean}")

        raw_257 = (
            list(profile.tone_curve_raw_257)
            if profile.tone_curve_raw_257 is not None and len(profile.tone_curve_raw_257) == 257
            else build_monotonic_raw_257(pts_clean)
        )

        chunk = bytearray(NP3_CURVE_BLOCK_SIZE)
        struct.pack_into(">I", chunk, REL_CURVE_CHUNK_LEN, NP3_CURVE_CHUNK_LEN)
        chunk[REL_CURVE_UDC_SIG : REL_CURVE_UDC_SIG + 8] = NP3_UDC_SIGNATURE
        chunk[REL_CURVE_POINT_COUNT] = len(pts_clean)
        for idx, (px, py) in enumerate(pts_clean):
            chunk[REL_CURVE_POINTS + idx * 2] = px
            chunk[REL_CURVE_POINTS + idx * 2 + 1] = py
        for idx, val in enumerate(raw_257):
            struct.pack_into(">H", chunk, REL_CURVE_RAW_257 + idx * 2, int(max(0, min(32767, val))))
        struct.pack_into(">I", chunk, REL_CURVE_END_MARKER, 0)
        buf.extend(chunk)

    return bytes(buf)


def parse_np3(data: bytes) -> NP3Profile:
    """Parse a Nikon Flexible Color (.NP3 0310) binary into an NP3Profile."""
    if len(data) < 16 or data[:4] != NP3_MAGIC:
        raise ValueError(f"Not a Nikon Picture Control file (invalid magic: {data[:4]!r})")
    ver = data[OFFSET_VERSION : OFFSET_VERSION + 4].decode("ascii", errors="replace")
    if ver != "0310":
        raise ValueError(
            f"Unsupported Picture Control version '{ver}' for Flexible Color parser "
            "(expected '0310'; 0300=legacy EXPEED 6 Z, 0210=NP2, 0100=NCP)"
        )
    if len(data) < NP3_BASE_SIZE:
        raise ValueError(f"Truncated Flexible Color .NP3 file ({len(data)} < {NP3_BASE_SIZE} bytes)")

    raw_name = data[OFFSET_NAME : OFFSET_NAME + 20].split(b"\x00", 1)[0]
    name = raw_name.decode("ascii", errors="replace").strip()

    sharpening = _decode_quarter_step(data[OFFSET_SHARPENING])
    clarity = _decode_quarter_step(data[OFFSET_CLARITY])
    mid_sharpening = _decode_quarter_step(data[OFFSET_MID_SHARPENING])

    # Determine comment chunk and tone curve chunk offsets
    has_comment = (data[OFFSET_COMMENT_FLAG_A] == 0x01 and data[OFFSET_COMMENT_FLAG_B] == 0x01)
    description = ""
    cursor = NP3_BASE_SIZE
    has_curve = False

    if has_comment:
        if len(data) < cursor + 8:
            raise ValueError("Truncated UTF-8 comment chunk header in .NP3")
        payload_len = struct.unpack_from(">I", data, cursor)[0]
        cursor += 4
        if len(data) < cursor + payload_len + 4:
            raise ValueError(f"Truncated UTF-8 comment payload ({payload_len} bytes)")
        raw_desc = data[cursor : cursor + payload_len].rstrip(b"\x00")
        description = raw_desc.decode("utf-8", errors="replace")
        cursor += payload_len
        next_chunk_type = struct.unpack_from(">I", data, cursor)[0]
        cursor += 4
        has_curve = (next_chunk_type == 0x02)
    else:
        has_curve = (data[OFFSET_TONE_CURVE_FLAG] == 0x02)

    if has_curve:
        contrast = highlights = shadows = white_level = black_level = None
    else:
        contrast = _decode_signed_byte(data[OFFSET_CONTRAST])
        highlights = _decode_signed_byte(data[OFFSET_HIGHLIGHTS])
        shadows = _decode_signed_byte(data[OFFSET_SHADOWS])
        white_level = _decode_signed_byte(data[OFFSET_WHITE_LEVEL])
        black_level = _decode_signed_byte(data[OFFSET_BLACK_LEVEL])

    saturation = _decode_signed_byte(data[OFFSET_SATURATION])

    color_blender: Dict[str, ColorBlenderChannel] = {}
    for key, off in zip(COLOR_BLENDER_NAMES, COLOR_BLENDER_OFFSETS):
        color_blender[key] = ColorBlenderChannel(
            hue=_decode_signed_byte(data[off]),
            chroma=_decode_signed_byte(data[off + 1]),
            brightness=_decode_signed_byte(data[off + 2]),
        )

    def _read_wheel(off: int) -> ColorGradingWheel:
        b0, b1, b2, b3 = data[off], data[off + 1], data[off + 2], data[off + 3]
        hue = ((b0 & 0x0F) << 8) + b1
        return ColorGradingWheel(
            hue=hue,
            chroma=_decode_signed_byte(b2),
            brightness=_decode_signed_byte(b3),
        )

    cg_hi = _read_wheel(OFFSET_CG_HIGHLIGHTS)
    cg_mid = _read_wheel(OFFSET_CG_MIDTONE)
    cg_sh = _read_wheel(OFFSET_CG_SHADOWS)
    cg_blending = _decode_signed_byte(data[OFFSET_CG_BLENDING])
    cg_balance = _decode_signed_byte(data[OFFSET_CG_BALANCE])

    tone_curve_points: Optional[List[Tuple[int, int]]] = None
    tone_curve_raw_257: Optional[List[int]] = None

    if has_curve:
        if len(data) < cursor + NP3_CURVE_BLOCK_SIZE:
            raise ValueError(
                f"Truncated tone curve chunk: need {cursor + NP3_CURVE_BLOCK_SIZE} B, got {len(data)} B"
            )
        chunk_len = struct.unpack_from(">I", data, cursor + REL_CURVE_CHUNK_LEN)[0]
        if chunk_len != NP3_CURVE_CHUNK_LEN:
            raise ValueError(f"Unexpected tone curve chunk length 0x{chunk_len:08x} (expected 0x00000242)")
        pt_count = data[cursor + REL_CURVE_POINT_COUNT]
        if pt_count < 2 or pt_count > 20:
            raise ValueError(f"Invalid tone curve point count {pt_count} (expected 2..20)")
        tone_curve_points = [
            (
                int(data[cursor + REL_CURVE_POINTS + i * 2]),
                int(data[cursor + REL_CURVE_POINTS + i * 2 + 1]),
            )
            for i in range(pt_count)
        ]
        tone_curve_raw_257 = [
            int(struct.unpack_from(">H", data, cursor + REL_CURVE_RAW_257 + i * 2)[0])
            for i in range(257)
        ]

    return NP3Profile(
        name=name,
        version=ver,
        sharpening=sharpening,
        mid_range_sharpening=mid_sharpening,
        clarity=clarity,
        contrast=contrast,
        highlights=highlights,
        shadows=shadows,
        white_level=white_level,
        black_level=black_level,
        saturation=saturation,
        color_blender=color_blender,
        cg_highlights=cg_hi,
        cg_midtone=cg_mid,
        cg_shadows=cg_sh,
        cg_blending=cg_blending,
        cg_balance=cg_balance,
        tone_curve_points=tone_curve_points,
        tone_curve_raw_257=tone_curve_raw_257,
        description=description,
    )


def validate_np3(source: Union[bytes, bytearray, str, os.PathLike]) -> Tuple[Optional[NP3Profile], NP3ValidationReport]:
    """
    Strictly validate any .NP3 binary (from bytes or file path) against Nikon's
    Flexible Color (0310) binary specification, detecting legacy 0300/0210/0100 files,
    out-of-range parameters, non-monotonic tone curves, and round-trip mismatches.
    """
    if isinstance(source, (str, os.PathLike)):
        with open(source, "rb") as f:
            data = f.read()
    else:
        data = bytes(source)

    sz = len(data)
    errors: List[str] = []
    warnings: List[str] = []

    if sz < 16:
        return None, NP3ValidationReport(
            valid=False, format_family="unknown", version="", byte_size=sz,
            profile_name="", has_comment=False, has_tone_curve=False,
            tone_curve_point_count=0, tone_curve_monotonic=False,
            camera_compatible_expeed7=False, round_trip_exact=False,
            errors=[f"File too small ({sz} bytes < 16)"],
        )

    if data[:4] != NP3_MAGIC:
        return None, NP3ValidationReport(
            valid=False, format_family="unknown", version="", byte_size=sz,
            profile_name="", has_comment=False, has_tone_curve=False,
            tone_curve_point_count=0, tone_curve_monotonic=False,
            camera_compatible_expeed7=False, round_trip_exact=False,
            errors=[f"Invalid magic {data[:4]!r} (expected b'NCP\\x00')"],
        )

    ver_bytes = data[OFFSET_VERSION : OFFSET_VERSION + 4]
    ver = ver_bytes.decode("ascii", errors="replace")

    if ver_bytes == NP3_VERSION_LEGACY_Z:
        return None, NP3ValidationReport(
            valid=True, format_family="legacy_z_0300", version=ver, byte_size=sz,
            profile_name="", has_comment=False, has_tone_curve=(sz > 512),
            tone_curve_point_count=0, tone_curve_monotonic=True,
            camera_compatible_expeed7=True, round_trip_exact=False,
            warnings=[
                "Legacy EXPEED 6/7 Picture Control (.NP3 version 0300): lacks Flexible Color "
                "8-hue Color Blender and 3-way Color Grading."
            ],
        )
    if ver_bytes == NP3_VERSION_NP2:
        return None, NP3ValidationReport(
            valid=True, format_family="np2_0210", version=ver, byte_size=sz,
            profile_name="", has_comment=False, has_tone_curve=False,
            tone_curve_point_count=0, tone_curve_monotonic=True,
            camera_compatible_expeed7=False, round_trip_exact=False,
            warnings=["Legacy DSLR .NP2 (version 0210) file."],
        )
    if ver_bytes == NP3_VERSION_NCP:
        return None, NP3ValidationReport(
            valid=True, format_family="ncp_0100", version=ver, byte_size=sz,
            profile_name="", has_comment=False, has_tone_curve=(sz >= 638),
            tone_curve_point_count=0, tone_curve_monotonic=True,
            camera_compatible_expeed7=False, round_trip_exact=False,
            warnings=["Legacy DSLR .NCP (version 0100) file."],
        )
    if ver_bytes != NP3_VERSION_FLEXIBLE:
        return None, NP3ValidationReport(
            valid=False, format_family="unknown", version=ver, byte_size=sz,
            profile_name="", has_comment=False, has_tone_curve=False,
            tone_curve_point_count=0, tone_curve_monotonic=False,
            camera_compatible_expeed7=False, round_trip_exact=False,
            errors=[f"Unrecognized Picture Control version '{ver}'"],
        )

    try:
        profile = parse_np3(data)
    except Exception as exc:
        return None, NP3ValidationReport(
            valid=False, format_family="flexible_0310", version=ver, byte_size=sz,
            profile_name="", has_comment=False, has_tone_curve=False,
            tone_curve_point_count=0, tone_curve_monotonic=False,
            camera_compatible_expeed7=False, round_trip_exact=False,
            errors=[f"Parse error: {exc}"],
        )

    has_comment = (data[OFFSET_COMMENT_FLAG_A] == 0x01 and data[OFFSET_COMMENT_FLAG_B] == 0x01)
    has_curve = profile.tone_curve_points is not None

    # Exact byte length check
    expected_size = NP3_BASE_SIZE
    if has_comment:
        payload_len = struct.unpack_from(">I", data, NP3_BASE_SIZE)[0]
        if payload_len % 2 != 0:
            errors.append(f"Comment payload length {payload_len} must be even")
        expected_size += 4 + payload_len + 4
    if has_curve:
        expected_size += NP3_CURVE_BLOCK_SIZE
    if sz != expected_size:
        errors.append(f"File size {sz} B != expected {expected_size} B for 0310 layout")

    # Name validation
    if not profile.name or len(profile.name) > 19:
        errors.append(f"Profile name '{profile.name}' must be 1..19 ASCII characters")
    if any(ord(c) < 0x20 or ord(c) > 0x7E for c in profile.name):
        errors.append(f"Profile name '{profile.name}' contains non-printable ASCII characters")

    # Detail bounds
    if not (-3.0 <= profile.sharpening <= 9.0):
        errors.append(f"Sharpening {profile.sharpening} outside [-3.0, 9.0]")
    if not (-5.0 <= profile.mid_range_sharpening <= 5.0):
        errors.append(f"Mid-range sharpening {profile.mid_range_sharpening} outside [-5.0, 5.0]")
    if not (-5.0 <= profile.clarity <= 5.0):
        errors.append(f"Clarity {profile.clarity} outside [-5.0, 5.0]")
    if not (-100 <= profile.saturation <= 100):
        errors.append(f"Saturation {profile.saturation} outside [-100, 100]")

    # Sentinel consistency for tone curve vs basic sliders
    if has_curve:
        for off in TONE_SLIDER_OFFSETS:
            if data[off] != TONE_CURVE_OVERRIDE_SENTINEL:
                errors.append(
                    f"Tone slider at 0x{off:03X} is 0x{data[off]:02X}, must be 0x01 sentinel when tone curve is active"
                )
    else:
        for label, val in (
            ("contrast", profile.contrast),
            ("highlights", profile.highlights),
            ("shadows", profile.shadows),
            ("white_level", profile.white_level),
            ("black_level", profile.black_level),
        ):
            if val is None or not (-100 <= val <= 100):
                errors.append(f"Basic slider {label}={val} outside [-100, 100]")

    # 8-hue Color Blender bounds
    for key, ch in profile.color_blender.items():
        for fld, v in (("hue", ch.hue), ("chroma", ch.chroma), ("brightness", ch.brightness)):
            if not (-100 <= v <= 100):
                errors.append(f"Color Blender {key}.{fld}={v} outside [-100, 100]")

    # 3-way Color Grading bounds
    for label, wheel in (
        ("highlights", profile.cg_highlights),
        ("midtone", profile.cg_midtone),
        ("shadows", profile.cg_shadows),
    ):
        if not (0 <= wheel.hue <= 359):
            errors.append(f"Color Grading {label}.hue={wheel.hue} outside [0, 359]")
        if not (-100 <= wheel.chroma <= 100):
            errors.append(f"Color Grading {label}.chroma={wheel.chroma} outside [-100, 100]")
        if not (-100 <= wheel.brightness <= 100):
            errors.append(f"Color Grading {label}.brightness={wheel.brightness} outside [-100, 100]")

    if not (-100 <= profile.cg_blending <= 100):
        errors.append(f"Color Grading blending={profile.cg_blending} outside [-100, 100]")
    if not (-100 <= profile.cg_balance <= 100):
        errors.append(f"Color Grading balance={profile.cg_balance} outside [-100, 100]")

    # Tone curve checks
    curve_mono = True
    pt_count = 0
    if has_curve and profile.tone_curve_points is not None and profile.tone_curve_raw_257 is not None:
        pts = profile.tone_curve_points
        pt_count = len(pts)
        for i in range(1, len(pts)):
            if pts[i][0] <= pts[i - 1][0]:
                errors.append(f"Tone curve x not strictly increasing at index {i}: {pts[i - 1]} -> {pts[i]}")
        raw = profile.tone_curve_raw_257
        if any(v < 0 or v > 32767 for v in raw):
            errors.append("Tone curve raw_257 contains value outside [0, 32767]")
        diffs = np.diff(np.asarray(raw, dtype=np.int64))
        if int(np.min(diffs)) < 0:
            curve_mono = False
            warnings.append(f"Tone curve raw_257 is non-monotonic (min step {int(np.min(diffs))})")

        # Check UDC signature & trailing end marker
        curve_start = expected_size - NP3_CURVE_BLOCK_SIZE
        if data[curve_start + REL_CURVE_UDC_SIG : curve_start + REL_CURVE_UDC_SIG + 8] != NP3_UDC_SIGNATURE:
            errors.append("Tone curve UDC signature mismatch (expected 49 30 00 FF 00 FF 01 00)")
        end_marker = struct.unpack_from(">I", data, curve_start + REL_CURVE_END_MARKER)[0]
        if end_marker != 0:
            errors.append(f"Tone curve end marker is 0x{end_marker:08X} (expected 0x00000000)")

    # Round-trip re-serialization consistency check
    round_trip_exact = False
    if not errors:
        try:
            reserialized = serialize_np3(profile)
            reparsed = parse_np3(reserialized)
            round_trip_exact = (asdict(reparsed) == asdict(profile))
            if not round_trip_exact:
                errors.append("Round-trip parse(serialize(profile)) mismatch")
        except Exception as exc:
            errors.append(f"Round-trip serialization failed: {exc}")

    return profile, NP3ValidationReport(
        valid=(len(errors) == 0),
        format_family="flexible_0310",
        version=ver,
        byte_size=sz,
        profile_name=profile.name,
        has_comment=has_comment,
        has_tone_curve=has_curve,
        tone_curve_point_count=pt_count,
        tone_curve_monotonic=curve_mono,
        camera_compatible_expeed7=(len(errors) == 0),
        round_trip_exact=round_trip_exact,
        errors=errors,
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# 5. Open-Source Parametric Forward Model & Fitter (.cube / RGB pairs -> .NP3)
# ---------------------------------------------------------------------------

def _rgb_to_hsl(rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    cmax = np.maximum(np.maximum(r, g), b)
    cmin = np.minimum(np.minimum(r, g), b)
    delta = cmax - cmin
    l = 0.5 * (cmax + cmin)
    s = np.where(delta < 1e-8, 0.0, delta / np.maximum(1.0 - np.abs(2.0 * l - 1.0), 1e-8))
    h = np.zeros_like(l)
    m_r = (delta >= 1e-8) & (cmax == r)
    m_g = (delta >= 1e-8) & (~m_r) & (cmax == g)
    m_b = (delta >= 1e-8) & (~m_r) & (~m_g)
    h[m_r] = 60.0 * (((g[m_r] - b[m_r]) / delta[m_r]) % 6.0)
    h[m_g] = 60.0 * (((b[m_g] - r[m_g]) / delta[m_g]) + 2.0)
    h[m_b] = 60.0 * (((r[m_b] - g[m_b]) / delta[m_b]) + 4.0)
    return h % 360.0, np.clip(s, 0.0, 1.0), np.clip(l, 0.0, 1.0)


def _hsl_to_rgb(h: np.ndarray, s: np.ndarray, l: np.ndarray) -> np.ndarray:
    c = (1.0 - np.abs(2.0 * l - 1.0)) * np.clip(s, 0.0, 1.0)
    hp = (h % 360.0) / 60.0
    x = c * (1.0 - np.abs((hp % 2.0) - 1.0))
    m = np.clip(l, 0.0, 1.0) - 0.5 * c
    z = np.zeros_like(c)
    r1 = np.select([hp < 1, hp < 2, hp < 3, hp < 4, hp < 5], [c, x, z, z, x], default=c)
    g1 = np.select([hp < 1, hp < 2, hp < 3, hp < 4, hp < 5], [x, c, c, x, z], default=z)
    b1 = np.select([hp < 1, hp < 2, hp < 3, hp < 4, hp < 5], [z, z, x, c, c], default=x)
    return np.clip(np.stack([r1 + m, g1 + m, b1 + m], axis=-1), 0.0, 1.0)


def _apply_basic_tone_sliders(
    rgb: np.ndarray,
    contrast: float,
    highlights: float,
    shadows: float,
    white_level: float,
    black_level: float,
) -> np.ndarray:
    """Smooth parametric approximation of Nikon Flexible Color basic tone sliders (392 B mode)."""
    x = np.clip(rgb, 0.0, 1.0)
    # Black & white endpoint pivots
    b_shift = (black_level / 100.0) * 0.14
    w_shift = (white_level / 100.0) * 0.14
    x = np.clip(x * (1.0 + w_shift - b_shift) + b_shift, 0.0, 1.0)
    # S-curve contrast around 0.5
    c_amt = (contrast / 100.0) * 0.45
    x = np.clip(x + c_amt * (x - 0.5) * (1.0 - 4.0 * (x - 0.5) ** 2) * 2.0, 0.0, 1.0)
    # Shadows & highlights zone lift
    sh_w = np.clip(1.0 - x / 0.55, 0.0, 1.0) ** 1.6
    hi_w = np.clip((x - 0.45) / 0.55, 0.0, 1.0) ** 1.6
    x = x + (shadows / 100.0) * 0.22 * sh_w + (highlights / 100.0) * 0.22 * hi_w
    return np.clip(x, 0.0, 1.0)


def _eval_np3_forward(
    rgb: np.ndarray,
    params: np.ndarray,
    use_tone_curve: bool = True,
    n_curve_pts: int = 17,
) -> np.ndarray:
    """
    Monotone-PCHIP differentiable forward model approximating Nikon Flexible Color (0310):
      1. Custom 17-point PCHIP Tone Curve (or 5 basic tone sliders if use_tone_curve=False)
      2. Global Saturation + 8-Hue Color Blender (Hue, Chroma, Brightness)
      3. 3-Way Color Grading (Shadows, Midtones, Highlights)
    """
    x = np.clip(np.asarray(rgb, dtype=np.float64), 0.0, 1.0)
    if use_tone_curve:
        curve_x = np.linspace(0.0, 1.0, n_curve_pts)
        curve_y = np.maximum.accumulate(np.clip(params[0:n_curve_pts], 0.0, 1.0))
        pchip = PchipInterpolator(curve_x, curve_y, extrapolate=True)
        curved = np.clip(pchip(x), 0.0, 1.0)
        off = n_curve_pts
    else:
        curved = _apply_basic_tone_sliders(
            x, params[0], params[1], params[2], params[3], params[4]
        )
        off = 5

    h, s, l = _rgb_to_hsl(curved)
    sat_global = params[off] / 100.0
    cb = params[off + 1 : off + 25].reshape(8, 3) / 100.0

    dh = (h[:, None] - _HUE_SECTORS_DEG[None, :] + 180.0) % 360.0 - 180.0
    w = np.exp(-0.5 * (dh / 26.0) ** 2)
    w = w / np.maximum(np.sum(w, axis=1, keepdims=True), 1e-8)

    hue_shift = (w @ cb[:, 0]) * 30.0 * np.clip(s * 2.0, 0.0, 1.0)
    chroma_shift = (w @ cb[:, 1]) * 0.55
    bright_shift = (w @ cb[:, 2]) * 0.25 * s

    h2 = (h + hue_shift) % 360.0
    s2 = np.clip(s * max(0.0, 1.0 + 0.85 * sat_global) * np.maximum(0.0, 1.0 + chroma_shift), 0.0, 1.0)
    l2 = np.clip(l + bright_shift, 0.0, 1.0)
    out = _hsl_to_rgb(h2, s2, l2)

    cg_p = params[off + 25 : off + 34].reshape(3, 3)
    luma = 0.2126 * out[:, 0] + 0.7152 * out[:, 1] + 0.0722 * out[:, 2]
    w_sh = np.clip(1.0 - luma / 0.55, 0.0, 1.0) ** 1.5
    w_hi = np.clip((luma - 0.45) / 0.55, 0.0, 1.0) ** 1.5
    w_mid = np.clip(1.0 - np.abs(luma - 0.5) * 2.0, 0.0, 1.0) ** 1.2
    zones = np.stack([w_sh, w_mid, w_hi], axis=-1)

    for z_idx in range(3):
        wz = zones[:, z_idx : z_idx + 1]
        a_t, b_t, l_t = cg_p[z_idx, 0] * 0.18, cg_p[z_idx, 1] * 0.18, cg_p[z_idx, 2] * 0.12
        tint_rgb = np.array(
            [a_t + 0.5 * b_t + l_t, -0.5 * a_t + 0.5 * b_t + l_t, -b_t + l_t],
            dtype=np.float64,
        )
        out = out + wz * tint_rgb[None, :]

    return np.clip(out, 0.0, 1.0)


def apply_np3_preview(rgb_img: np.ndarray, profile: NP3Profile) -> np.ndarray:
    """
    Evaluate an NP3Profile approximately over an (H, W, 3) or (N, 3) sRGB array
    for interactive GUI previews and fidelity evaluation.
    """
    arr = np.asarray(rgb_img, dtype=np.float64)
    orig_shape = arr.shape
    flat = arr.reshape(-1, 3)
    use_curve = profile.tone_curve_points is not None

    if use_curve:
        pts = profile.tone_curve_points or [(0, 0), (255, 255)]
        # Resample profile curve onto 17 uniform knots for forward model evaluation
        raw_257 = (
            np.asarray(profile.tone_curve_raw_257, dtype=np.float64) / 32767.0
            if profile.tone_curve_raw_257 and len(profile.tone_curve_raw_257) == 257
            else np.asarray(build_monotonic_raw_257(pts), dtype=np.float64) / 32767.0
        )
        knots_17 = np.interp(np.linspace(0.0, 256.0, 17), np.arange(257.0), raw_257)
        tone_vec = knots_17
    else:
        tone_vec = np.array(
            [
                float(profile.contrast or 0),
                float(profile.highlights or 0),
                float(profile.shadows or 0),
                float(profile.white_level or 0),
                float(profile.black_level or 0),
            ],
            dtype=np.float64,
        )

    cb_vec = []
    for k in COLOR_BLENDER_NAMES:
        ch = profile.color_blender.get(k) or ColorBlenderChannel()
        cb_vec.extend([float(ch.hue), float(ch.chroma), float(ch.brightness)])

    cg_vec = []
    for w in (profile.cg_shadows, profile.cg_midtone, profile.cg_highlights):
        rad = math.radians(float(w.hue))
        mag = float(w.chroma) / 100.0
        cg_vec.extend([mag * math.cos(rad), mag * math.sin(rad), float(w.brightness) / 100.0])

    params = np.concatenate(
        [tone_vec, np.array([float(profile.saturation)], dtype=np.float64), np.array(cb_vec), np.array(cg_vec)]
    )
    out = _eval_np3_forward(flat, params, use_tone_curve=use_curve, n_curve_pts=17)
    return out.reshape(orig_shape)


def fit_np3_from_pairs(
    src_rgb: np.ndarray,
    dst_rgb: np.ndarray,
    name: str = "CustomLook",
    sharpening: float = 2.0,
    mid_range_sharpening: float = 1.0,
    clarity: float = 0.0,
    include_tone_curve: bool = True,
    n_curve_pts: int = 17,
    camera_baseline: str = "zero_fc",
    description: str = "",
    max_nfev: int = 140,
) -> Tuple[NP3Profile, bytes, NP3ValidationReport, Dict[str, Any]]:
    """
    Fit a universal Nikon Flexible Color (.NP3 0310) profile directly to paired
    (src_rgb, dst_rgb) samples in [0, 1]^3.

    camera_baseline:
      - "zero_fc": direct 1:1 sRGB mapping (target calibrated against Neutral/Flat/ZeroFC)
      - "nikon_standard": applies a modest chroma de-boost compensation (~1.252x baseline
        delta observed in community Nikon Standard vs ZeroFC profiling) before fitting.
    """
    src = np.clip(np.asarray(src_rgb, dtype=np.float64).reshape(-1, 3), 0.0, 1.0)
    dst = np.clip(np.asarray(dst_rgb, dtype=np.float64).reshape(-1, 3), 0.0, 1.0)
    if src.shape != dst.shape or src.shape[0] < 16:
        raise ValueError(f"Expected >= 16 paired RGB samples, got {src.shape} vs {dst.shape}")

    n_curve_pts = max(2, min(20, int(n_curve_pts)))
    target = dst.copy()

    # Optional Nikon Standard baseline chroma compensation (community-measured ~1.252x)
    if camera_baseline == "nikon_standard":
        h_t, s_t, l_t = _rgb_to_hsl(target)
        target = _hsl_to_rgb(h_t, np.clip(s_t / 1.252, 0.0, 1.0), l_t)

    # Detect monochrome target (mean RGB channel spread < 0.012 across target samples)
    rgb_spread = np.max(target, axis=1) - np.min(target, axis=1)
    is_mono = bool(float(np.percentile(rgb_spread, 90)) < 0.015)

    # Estimate initial neutral tone curve from near-neutral samples
    src_spread = np.max(src, axis=1) - np.min(src, axis=1)
    gray_mask = src_spread < 0.08
    if int(np.sum(gray_mask)) >= 5:
        g_in = 0.2126 * src[gray_mask, 0] + 0.7152 * src[gray_mask, 1] + 0.0722 * src[gray_mask, 2]
        g_out = 0.2126 * target[gray_mask, 0] + 0.7152 * target[gray_mask, 1] + 0.0722 * target[gray_mask, 2]
        order = np.argsort(g_in)
        curve_init = np.interp(np.linspace(0.0, 1.0, n_curve_pts), g_in[order], g_out[order])
    else:
        curve_init = np.linspace(0.0, 1.0, n_curve_pts)
    curve_init = np.maximum.accumulate(np.clip(curve_init, 0.0, 1.0))

    if include_tone_curve:
        n_tone = n_curve_pts
        p0 = np.zeros(n_tone + 34, dtype=np.float64)
        p0[:n_tone] = curve_init
        lb = np.concatenate([np.zeros(n_tone), np.full(25, -100.0), np.full(9, -1.0)])
        ub = np.concatenate([np.ones(n_tone), np.full(25, 100.0), np.full(9, 1.0)])
    else:
        n_tone = 5
        p0 = np.zeros(n_tone + 34, dtype=np.float64)
        lb = np.concatenate([np.full(5, -100.0), np.full(25, -100.0), np.full(9, -1.0)])
        ub = np.concatenate([np.full(5, 100.0), np.full(25, 100.0), np.full(9, 1.0)])

    if is_mono:
        # Lock global saturation near -100 and zero out Color Blender chroma/hue noise
        p0[n_tone] = -100.0
        lb[n_tone] = -100.0
        ub[n_tone] = -95.0
        lb[n_tone + 1 : n_tone + 25] = -1e-6
        ub[n_tone + 1 : n_tone + 25] = 1e-6

    def residuals(p: np.ndarray) -> np.ndarray:
        pred = _eval_np3_forward(src, p, use_tone_curve=include_tone_curve, n_curve_pts=n_curve_pts)
        diff = (pred - target).ravel()
        reg_cb = 0.002 * (p[n_tone : n_tone + 25] / 100.0)
        reg_cg = 0.004 * p[n_tone + 25 : n_tone + 34]
        if include_tone_curve:
            # Encourage smooth monotone curve without sharp kinks
            reg_curve = 0.015 * np.diff(p[:n_tone], n=2) if n_tone >= 3 else np.zeros(0)
            return np.concatenate([diff, reg_cb, reg_cg, reg_curve])
        reg_tone = 0.001 * (p[:5] / 100.0)
        return np.concatenate([diff, reg_tone, reg_cb, reg_cg])

    res = least_squares(residuals, p0, bounds=(lb, ub), max_nfev=max_nfev, xtol=1e-4, ftol=1e-4)
    best_p = res.x

    # Build NP3Profile from optimized parameters
    clean_name = sanitize_np3_name(name)
    cb_dict: Dict[str, ColorBlenderChannel] = {}
    cb_vals = best_p[n_tone + 1 : n_tone + 25].reshape(8, 3)
    for key, (dh, dc, db) in zip(COLOR_BLENDER_NAMES, cb_vals):
        cb_dict[key] = ColorBlenderChannel(
            hue=_clamp_int(dh, -100, 100),
            chroma=_clamp_int(dc, -100, 100),
            brightness=_clamp_int(db, -100, 100),
        )

    cg_vals = best_p[n_tone + 25 : n_tone + 34].reshape(3, 3)
    wheels: List[ColorGradingWheel] = []
    for a_t, b_t, l_t in cg_vals:  # order: shadows, midtone, highlights
        mag = math.hypot(float(a_t), float(b_t))
        hue_deg = int(round(math.degrees(math.atan2(float(b_t), float(a_t))) % 360.0)) % 360 if mag > 1e-4 else 0
        wheels.append(
            ColorGradingWheel(
                hue=hue_deg,
                chroma=_clamp_int(mag * 100.0, -100, 100),
                brightness=_clamp_int(float(l_t) * 100.0, -100, 100),
            )
        )
    cg_sh, cg_mid, cg_hi = wheels

    tone_pts: Optional[List[Tuple[int, int]]] = None
    raw_257: Optional[List[int]] = None
    c_val = h_val = s_val = w_val = b_val = None

    if include_tone_curve:
        curve_x = np.linspace(0.0, 1.0, n_curve_pts)
        curve_y = np.maximum.accumulate(np.clip(best_p[:n_curve_pts], 0.0, 1.0))
        tone_pts = [
            (
                int(max(0, min(255, round(cx * 255.0)))),
                int(max(0, min(255, round(cy * 255.0)))),
            )
            for cx, cy in zip(curve_x, curve_y)
        ]
        # Ensure strictly non-decreasing y on quantized uint8 control points
        running_y = 0
        fixed_pts: List[Tuple[int, int]] = []
        for px, py in tone_pts:
            running_y = max(running_y, py)
            fixed_pts.append((px, running_y))
        tone_pts = fixed_pts
        raw_257 = build_monotonic_raw_257(tone_pts)
    else:
        c_val = _clamp_int(best_p[0], -100, 100)
        h_val = _clamp_int(best_p[1], -100, 100)
        s_val = _clamp_int(best_p[2], -100, 100)
        w_val = _clamp_int(best_p[3], -100, 100)
        b_val = _clamp_int(best_p[4], -100, 100)

    profile = NP3Profile(
        name=clean_name,
        version="0310",
        sharpening=round(max(-3.0, min(9.0, float(sharpening))) * 4.0) / 4.0,
        mid_range_sharpening=round(max(-5.0, min(5.0, float(mid_range_sharpening))) * 4.0) / 4.0,
        clarity=round(max(-5.0, min(5.0, float(clarity))) * 4.0) / 4.0,
        contrast=c_val,
        highlights=h_val,
        shadows=s_val,
        white_level=w_val,
        black_level=b_val,
        saturation=-100 if is_mono else _clamp_int(best_p[n_tone], -100, 100),
        color_blender=cb_dict,
        cg_highlights=cg_hi,
        cg_midtone=cg_mid,
        cg_shadows=cg_sh,
        cg_blending=50,
        cg_balance=0,
        tone_curve_points=tone_pts,
        tone_curve_raw_257=raw_257,
        description=description,
    )

    np3_bytes = serialize_np3(profile)
    _, val_report = validate_np3(np3_bytes)
    if not val_report.valid:
        raise RuntimeError(f"Generated .NP3 failed self-validation: {val_report.errors}")

    # Evaluate fidelity of the *quantized* NP3Profile (post-serialization!) against target
    pred_quant = apply_np3_preview(src, profile)
    de_all = delta_e2000_srgb(pred_quant, target)
    de_summary = summarize_delta_e(de_all)
    subdomains = evaluate_subdomain_delta_e(src, pred_quant, target)

    report = {
        "profile_name": profile.name,
        "version": profile.version,
        "np3_bytes": len(np3_bytes),
        "has_tone_curve": include_tone_curve,
        "has_comment": bool(description),
        "monochrome_detected": is_mono,
        "camera_baseline": camera_baseline,
        "engine": "open-source-flexible-color-0310-pchip",
        "deltaE2000_vs_target": de_summary,
        "subdomains_vs_target": subdomains,
        "validation": asdict(val_report),
    }
    return profile, np3_bytes, val_report, report


def fit_np3_from_lut(
    lut_3d: np.ndarray,
    np3_path: Optional[str] = None,
    name: str = "CustomLook",
    sharpening: float = 2.0,
    mid_range_sharpening: float = 1.0,
    clarity: float = 0.0,
    include_tone_curve: bool = True,
    n_curve_pts: int = 17,
    camera_baseline: str = "zero_fc",
    description: str = "",
) -> Tuple[NP3Profile, bytes, Dict[str, Any]]:
    """
    Fit a universal Nikon Flexible Color (.NP3 0310) profile to any (N, N, N, 3) 3D LUT.
    Optionally writes the binary file to `np3_path` and returns (profile, bytes, report).
    """
    # Dense 9x9x9 RGB cube (729) + 33-step neutral gray axis for faithful tone/chroma fitting
    axis = np.linspace(0.0, 1.0, 9)
    bb, gg, rr = np.meshgrid(axis, axis, axis, indexing="ij")
    probe_cube = np.stack([rr, gg, bb], axis=-1).reshape(-1, 3)
    gray_axis = np.linspace(0.0, 1.0, 33)
    probe_gray = np.stack([gray_axis, gray_axis, gray_axis], axis=-1)
    probe_in = np.vstack([probe_cube, probe_gray])
    probe_target = tetrahedral_interpolate_lut(lut_3d, probe_in)

    profile, np3_bytes, _, report = fit_np3_from_pairs(
        src_rgb=probe_in,
        dst_rgb=probe_target,
        name=name,
        sharpening=sharpening,
        mid_range_sharpening=mid_range_sharpening,
        clarity=clarity,
        include_tone_curve=include_tone_curve,
        n_curve_pts=n_curve_pts,
        camera_baseline=camera_baseline,
        description=description,
    )
    report["deltaE2000_vs_cube"] = report["deltaE2000_vs_target"]
    report["source_lut_grid"] = int(lut_3d.shape[0])

    if np3_path:
        os.makedirs(os.path.dirname(os.path.abspath(np3_path)), exist_ok=True)
        with open(np3_path, "wb") as f:
            f.write(np3_bytes)
        report["np3_path"] = os.path.abspath(np3_path)

    return profile, np3_bytes, report


def convert_cube_to_np3(
    cube_path: str,
    np3_path: str,
    name: Optional[str] = None,
    sharpening: float = 2.0,
    mid_range_sharpening: float = 1.0,
    clarity: float = 0.0,
    include_tone_curve: bool = True,
    camera_baseline: str = "zero_fc",
    description: str = "",
) -> Dict[str, Any]:
    """Load any valid .cube (up to 65^3), fit a Nikon Flexible Color .NP3 (0310), and write it."""
    lut, cube_rep = validate_and_load_cube(cube_path, strict_embedded=False)
    if not cube_rep.valid or lut is None:
        raise ValueError(f"Invalid .cube file '{cube_path}': {cube_rep.errors}")
    stem = os.path.splitext(os.path.basename(cube_path))[0]
    prof_name = sanitize_np3_name(name or stem)
    _, _, report = fit_np3_from_lut(
        lut_3d=lut,
        np3_path=np3_path,
        name=prof_name,
        sharpening=sharpening,
        mid_range_sharpening=mid_range_sharpening,
        clarity=clarity,
        include_tone_curve=include_tone_curve,
        camera_baseline=camera_baseline,
        description=description,
    )
    report["input_cube"] = os.path.abspath(cube_path)
    return report


# ---------------------------------------------------------------------------
# 6. Standalone CLI (convert / inspect / validate)
# ---------------------------------------------------------------------------

def _cli_main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Universal Nikon Flexible Color (.NP3 0310) Converter, Parser & Validator."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_conv = sub.add_parser("convert", help="Convert any .cube 3D LUT into a camera-ready Nikon .NP3 (0310)")
    p_conv.add_argument("--in-cube", required=True, help="Input .cube 3D LUT file (17^3, 33^3, or 65^3)")
    p_conv.add_argument("--out-np3", required=True, help="Output .NP3 path (ASCII filename recommended)")
    p_conv.add_argument("--name", default=None, help="In-camera Picture Control name (1..19 ASCII chars)")
    p_conv.add_argument("--sharpening", type=float, default=2.0, help="Sharpening [-3.0..9.0]")
    p_conv.add_argument("--mid-sharpening", type=float, default=1.0, help="Mid-range sharpening [-5.0..5.0]")
    p_conv.add_argument("--clarity", type=float, default=0.0, help="Clarity [-5.0..5.0]")
    p_conv.add_argument("--no-curve", action="store_true", help="Export 392 B basic-slider .NP3 without custom tone curve")
    p_conv.add_argument("--baseline", choices=["zero_fc", "nikon_standard"], default="zero_fc")
    p_conv.add_argument("--comment", default="", help="Optional UTF-8 comment embedded in .NP3")

    p_insp = sub.add_parser("inspect", help="Parse and inspect any .NP3 Picture Control binary")
    p_insp.add_argument("np3_file", help="Path to .NP3 file")
    p_insp.add_argument("--json", action="store_true", help="Print full JSON dump")

    p_val = sub.add_parser("validate", help="Strictly validate one or more .NP3 files")
    p_val.add_argument("np3_files", nargs="+", help="Path(s) to .NP3 file(s)")

    args = parser.parse_args(argv)

    if args.cmd == "convert":
        rep = convert_cube_to_np3(
            cube_path=args.in_cube,
            np3_path=args.out_np3,
            name=args.name,
            sharpening=args.sharpening,
            mid_range_sharpening=args.mid_sharpening,
            clarity=args.clarity,
            include_tone_curve=not args.no_curve,
            camera_baseline=args.baseline,
            description=args.comment,
        )
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "inspect":
        profile, vrep = validate_np3(args.np3_file)
        out = {
            "validation": asdict(vrep),
            "profile": asdict(profile) if profile is not None else None,
        }
        if args.json:
            print(json.dumps(out, indent=2, ensure_ascii=False))
        else:
            print(f"File       : {args.np3_file} ({vrep.byte_size} bytes)")
            print(f"Format     : {vrep.format_family} (version={vrep.version})")
            print(f"Valid      : {'PASS' if vrep.valid else 'FAIL'} | EXPEED 7 Compatible: {vrep.camera_compatible_expeed7}")
            if profile:
                print(f"Name       : {profile.name}")
                print(
                    f"Detail     : Sharp={profile.sharpening:+.2f}, MidSharp={profile.mid_range_sharpening:+.2f}, "
                    f"Clarity={profile.clarity:+.2f}, Sat={profile.saturation:+d}"
                )
                if profile.tone_curve_points:
                    print(f"Tone Curve : {len(profile.tone_curve_points)} pts (monotonic={vrep.tone_curve_monotonic})")
                else:
                    print(
                        f"Tone Sliders: Contrast={profile.contrast:+d}, Hi={profile.highlights:+d}, "
                        f"Sh={profile.shadows:+d}, White={profile.white_level:+d}, Black={profile.black_level:+d}"
                    )
                if profile.description:
                    print(f"Comment    : {profile.description}")
            for err in vrep.errors:
                print(f"  [ERROR] {err}")
            for warn in vrep.warnings:
                print(f"  [WARN]  {warn}")
        return 0 if vrep.valid else 1

    if args.cmd == "validate":
        all_ok = True
        for path in args.np3_files:
            _, vrep = validate_np3(path)
            status = "PASS" if vrep.valid else "FAIL"
            print(f"[{status}] {path} | {vrep.format_family} | {vrep.byte_size} B | name='{vrep.profile_name}'")
            for e in vrep.errors:
                print(f"         ERROR: {e}")
            if not vrep.valid:
                all_ok = False
        return 0 if all_ok else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(_cli_main())
