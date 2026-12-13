#!/usr/bin/env python3
"""Unit tests for verify_z8_card.py (Halation V6 hdf_style=4, fail-closed >=5, .bin, .zplugin)."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

from verify_z8_card import (
    FLMREC_EXACT_BYTES,
    FLMREC_MAGIC,
    MAIN_EXACT_BYTES,
    PKG_BIN_EXACT_BYTES,
    ZPLUGIN_HEADER,
    ZPLUGIN_MAGIC,
    verify_flmrec,
    verify_z8_package_bin,
    verify_zplugin,
)


def _make_flmrec(hdf_style: int) -> bytes:
    buf = bytearray(FLMREC_EXACT_BYTES)
    struct.pack_into("<IHHII", buf, 0, FLMREC_MAGIC, 1, FLMREC_EXACT_BYTES, 1, 0)
    # Slot 0 bound: flags=1, fstyle=1, zf_int=3, zf_sz=2, zf_blur=1, hdf_lvl=2, live_lnk=0, hdf_sty=hdf_style
    struct.pack_into("<8B", buf, 16, 1, 1, 3, 2, 1, 2, 0, hdf_style)
    crc = zlib.crc32(bytes(buf[:12]) + b"\x00\x00\x00\x00" + bytes(buf[16:])) & 0xFFFFFFFF
    struct.pack_into("<I", buf, 12, crc)
    return bytes(buf)


def test_flmrec_hdf_style_4_and_fail_closed_5(tmp_path: Path) -> None:
    for sty in (0, 3, 4):
        p = tmp_path / f"FLMREC_s{sty}.CFG"
        p.write_bytes(_make_flmrec(sty))
        ok, msg = verify_flmrec(p)
        assert ok, msg
        assert f"hdf_styles={[sty]}" in msg

    p_bad = tmp_path / "FLMREC_s5.CFG"
    p_bad.write_bytes(_make_flmrec(5))
    ok, msg = verify_flmrec(p_bad)
    assert not ok
    assert "hdf_style=5" in msg


def test_z8_package_bin_size(tmp_path: Path) -> None:
    p_bad = tmp_path / "Z_8_0416.bin"
    p_bad.write_bytes(b"\x00" * 1024)
    ok, _ = verify_z8_package_bin(p_bad)
    assert not ok

    # Sparse file of exact PKG_BIN_EXACT_BYTES
    p_ok = tmp_path / "Z_8_0416_full.bin"
    with p_ok.open("wb") as f:
        f.truncate(PKG_BIN_EXACT_BYTES)
    ok, msg = verify_z8_package_bin(p_ok)
    assert ok, msg


def test_zplugin_header_check(tmp_path: Path) -> None:
    rec_off = ZPLUGIN_HEADER.size
    data_off = rec_off + 32
    file_len = data_off + 4
    hdr = ZPLUGIN_HEADER.pack(
        ZPLUGIN_MAGIC,
        6,
        ZPLUGIN_HEADER.size,
        32,
        0,
        1,
        1,
        (3 << 16) | 11,
        0,
        b"Nikon".ljust(32, b"\x00"),
        b"Z8".ljust(32, b"\x00"),
        MAIN_EXACT_BYTES,
        rec_off,
        data_off,
        file_len,
        b"\x11" * 32,
        b"\x22" * 32,
        b"\x33" * 32,
        b"\x44" * 32,
    )
    p = tmp_path / "test.zplugin"
    p.write_bytes(hdr + b"\x00" * 32 + b"\xaa\xbb\xcc\xdd")
    ok, msg = verify_zplugin(p)
    assert ok, msg
    assert "Nikon/Z8" in msg

    # Wrong model must fail
    hdr_zr = ZPLUGIN_HEADER.pack(
        ZPLUGIN_MAGIC,
        6,
        ZPLUGIN_HEADER.size,
        32,
        0,
        1,
        1,
        (1 << 16) | 10,
        0,
        b"Nikon".ljust(32, b"\x00"),
        b"ZR".ljust(32, b"\x00"),
        MAIN_EXACT_BYTES,
        rec_off,
        data_off,
        file_len,
        b"\x11" * 32,
        b"\x22" * 32,
        b"\x33" * 32,
        b"\x44" * 32,
    )
    p_zr = tmp_path / "zr.zplugin"
    p_zr.write_bytes(hdr_zr + b"\x00" * 32 + b"\xaa\xbb\xcc\xdd")
    ok, msg = verify_zplugin(p_zr)
    assert not ok
    assert "Nikon/Z8" in msg
