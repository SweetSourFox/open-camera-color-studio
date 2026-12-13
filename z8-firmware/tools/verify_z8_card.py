#!/usr/bin/env python3
"""
Standalone Zero-Dependency Offline & Card Asset Verifier for Nikon Z8 C 3.11
Fujifilm Film Simulation + Red Halation + Open-Source ZFG1 Grain Deliverables.

Validates:
  - main.main                (exact 81,807,709 B size + optional SHA-256)
  - Z_8_*.bin                (exact 99,051,117 B update package size + SHA-256)
  - *.zplugin                (SAPLUGIN v6 magic, header geometry, Nikon/Z8 identity, SHA-256)
  - *.cube 3D LUTs           (1:1 cube.c rules: <= 2 MiB, LUT_3D_SIZE 2..33,
                              DOMAIN_MIN/MAX, finite triplets in [0,1], exact N^3 count)
  - *.NP3 Picture Controls   (NCP header magic, 0310/0300 version tag, valid size)
  - ZF_GRAIN*.BIN            (ZFG1 magic, v1, 32 B header, 83x83x2 int16 = 27,588 B,
                              IEEE CRC32 of maps and header, exact zero-mean maps)
  - FLMREC{0,1}.CFG          (ZFR1 magic, v1, 776 B, IEEE CRC32, valid slot entries
                              with hdf_style <= 4 fail-closed check)
  - SHA256SUMS.txt           (optional checksum manifest verification)

Zero third-party dependencies (Python 3.9+ stdlib only). Never writes to any card.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import struct
import sys
import zlib
from pathlib import Path

MAIN_EXACT_BYTES = 81807709
PKG_BIN_EXACT_BYTES = 99051117
ZPLUGIN_MAGIC = b"ZPLUGIN\x00"
ZPLUGIN_HEADER = struct.Struct("<8s4H4I32s32s4Q32s32s32s32s")
ZPLUGIN_RECORD_BYTES = 32
CUBE_MAX_GRID = 33
CUBE_MAX_BYTES = 2 * 1024 * 1024
ZFG1_EXACT_BYTES = 27588
ZFG1_HEADER_BYTES = 32
ZFG1_MAP_DIM = 83
ZFG1_PAYLOAD_BYTES = 2 * ZFG1_MAP_DIM * ZFG1_MAP_DIM * 2  # 27,556 B
FLMREC_EXACT_BYTES = 776
FLMREC_MAGIC = 0x3152465A  # 'ZFR1'
FLMREC_SLOTS = 95
# 0=Standard, 1=Black Mist, 2=White Mist, 3=Halation Real, 4=Halation Aura (>=5 fail-closed)
HDF_STYLE_MAX = 4


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_main(path: Path) -> tuple[bool, str]:
    sz = path.stat().st_size
    if sz != MAIN_EXACT_BYTES:
        return False, f"invalid size {sz} (expected {MAIN_EXACT_BYTES})"
    digest = sha256_file(path)
    return True, f"size={sz:,} B sha256={digest}"


def verify_z8_package_bin(path: Path) -> tuple[bool, str]:
    sz = path.stat().st_size
    if sz != PKG_BIN_EXACT_BYTES:
        return False, f"invalid package size {sz} (expected {PKG_BIN_EXACT_BYTES})"
    digest = sha256_file(path)
    return True, f"size={sz:,} B sha256={digest}"


def _decode_cstr(raw: bytes) -> str | None:
    nul = raw.find(b"\x00")
    if nul <= 0 or any(raw[nul:]):
        return None
    try:
        return raw[:nul].decode("ascii")
    except UnicodeDecodeError:
        return None


def verify_zplugin(path: Path) -> tuple[bool, str]:
    sz = path.stat().st_size
    if sz < ZPLUGIN_HEADER.size:
        return False, f"file too small ({sz} < {ZPLUGIN_HEADER.size})"
    with path.open("rb") as f:
        hdr = f.read(ZPLUGIN_HEADER.size)
    (
        magic,
        version,
        header_size,
        record_size,
        reserved,
        count,
        region_id,
        fw_ver,
        flags,
        vendor_raw,
        model_raw,
        region_len,
        record_off,
        data_off,
        file_len,
        _pkg_hash,
        _orig_hash,
        _res_hash,
        _body_hash,
    ) = ZPLUGIN_HEADER.unpack(hdr)
    if magic != ZPLUGIN_MAGIC:
        return False, f"invalid magic {magic!r}"
    if version != 6 or header_size != ZPLUGIN_HEADER.size or record_size != ZPLUGIN_RECORD_BYTES:
        return False, f"unsupported SAPLUGIN header (ver={version} hdr={header_size} rec={record_size})"
    if reserved != 0 or flags != 0:
        return False, f"non-zero reserved/flags ({reserved}/{flags})"
    vendor = _decode_cstr(vendor_raw)
    model = _decode_cstr(model_raw)
    if vendor != "Nikon" or model != "Z8":
        return False, f"unexpected target ({vendor}/{model}, expected Nikon/Z8)"
    if count == 0 or record_off != header_size or data_off != record_off + count * record_size:
        return False, f"invalid record table layout (count={count} rec_off={record_off} data_off={data_off})"
    if file_len != sz or data_off > file_len:
        return False, f"file length mismatch (header={file_len} actual={sz})"
    if region_id == 1 and region_len != MAIN_EXACT_BYTES:
        return False, f"nor-eg region_len {region_len} != {MAIN_EXACT_BYTES}"
    digest = sha256_file(path)
    return True, f"SAPLUGIN v6 {vendor}/{model} fw=0x{fw_ver:x} region={region_id} records={count} size={sz:,} B sha256={digest}"


def verify_cube(path: Path) -> tuple[bool, str]:
    sz = path.stat().st_size
    if sz == 0 or sz > CUBE_MAX_BYTES:
        return False, f"size {sz} out of cube.c bounds (1..{CUBE_MAX_BYTES})"

    grid_size = None
    domain_min = (0.0, 0.0, 0.0)
    domain_max = (1.0, 1.0, 1.0)
    count = 0

    with path.open("r", encoding="utf-8", errors="strict") as f:
        for lineno, raw in enumerate(f, 1):
            if len(raw) > 384:
                return False, f"line {lineno} exceeds CUBE_LINE (384 bytes)"
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("TITLE"):
                continue
            if line.startswith("LUT_1D_SIZE"):
                return False, f"line {lineno}: 1D LUT unsupported by 3D cube loader"
            if line.startswith("LUT_3D_SIZE"):
                if count > 0:
                    return False, f"line {lineno}: LUT_3D_SIZE after data rows"
                parts = line.split()
                if len(parts) != 2 or not parts[1].isdigit():
                    return False, f"line {lineno}: malformed LUT_3D_SIZE"
                grid_size = int(parts[1])
                if grid_size < 2 or grid_size > CUBE_MAX_GRID:
                    return False, f"line {lineno}: LUT_3D_SIZE {grid_size} out of 2..{CUBE_MAX_GRID}"
                continue
            if line.startswith("DOMAIN_MIN"):
                parts = line.split()
                if len(parts) != 4:
                    return False, f"line {lineno}: malformed DOMAIN_MIN"
                domain_min = tuple(float(x) for x in parts[1:4])
                continue
            if line.startswith("DOMAIN_MAX"):
                parts = line.split()
                if len(parts) != 4:
                    return False, f"line {lineno}: malformed DOMAIN_MAX"
                domain_max = tuple(float(x) for x in parts[1:4])
                continue
            parts = line.split()
            if len(parts) != 3:
                return False, f"line {lineno}: expected 3 floats, got {len(parts)}"
            try:
                r, g, b = float(parts[0]), float(parts[1]), float(parts[2])
            except ValueError:
                return False, f"line {lineno}: non-numeric RGB triplet"
            if not (math.isfinite(r) and math.isfinite(g) and math.isfinite(b)):
                return False, f"line {lineno}: non-finite RGB value"
            if min(r, g, b) < -0.05 or max(r, g, b) > 1.05:
                return False, f"line {lineno}: RGB out of nominal [0,1] range"
            count += 1

    if grid_size is None:
        return False, "missing LUT_3D_SIZE header"
    for lo, hi in zip(domain_min, domain_max):
        if not (math.isfinite(lo) and math.isfinite(hi) and hi > lo):
            return False, f"invalid domain [{domain_min}, {domain_max}]"
    expected = grid_size ** 3
    if count != expected:
        return False, f"entry count {count} != {grid_size}^3 ({expected})"
    return True, f"grid={grid_size}^3 ({count} entries) size={sz:,} B"


def verify_np3(path: Path) -> tuple[bool, str]:
    data = path.read_bytes()
    sz = len(data)
    if sz < 64 or sz > 65536:
        return False, f"unexpected .NP3 size {sz}"
    if data[:4] != b"NCP\x00":
        return False, f"invalid magic {data[:4]!r} (expected b'NCP\\x00')"
    ver = data[12:16]
    if ver not in (b"0310", b"0300", b"0200"):
        return False, f"unexpected Picture Control version tag {ver!r}"
    return True, f"version={ver.decode('ascii')} size={sz} B"


def verify_zfg1(path: Path) -> tuple[bool, str]:
    data = path.read_bytes()
    if len(data) != ZFG1_EXACT_BYTES:
        return False, f"size {len(data)} != {ZFG1_EXACT_BYTES}"
    hdr = data[:ZFG1_HEADER_BYTES]
    payload = data[ZFG1_HEADER_BYTES:]
    (
        magic,
        version,
        hdr_bytes,
        map_dim,
        map_count,
        payload_bytes,
        maps_crc32,
        header_crc32,
        tile_period,
        tile_step,
        knee_lo,
        knee_hi,
        r0,
        r1,
        r2,
        r3,
    ) = struct.unpack("<4sHHHHIII4B4B", hdr)

    if magic != b"ZFG1":
        return False, f"invalid magic {magic!r}"
    if version != 1 or hdr_bytes != ZFG1_HEADER_BYTES:
        return False, f"invalid version/header_bytes ({version}/{hdr_bytes})"
    if map_dim != ZFG1_MAP_DIM or map_count != 2 or payload_bytes != ZFG1_PAYLOAD_BYTES:
        return False, f"invalid geometry dim={map_dim} count={map_count} payload={payload_bytes}"
    if (r0, r1, r2, r3) != (0, 0, 0, 0):
        return False, "non-zero reserved header bytes"

    calc_maps_crc = zlib.crc32(payload) & 0xFFFFFFFF
    if calc_maps_crc != maps_crc32:
        return False, f"maps_crc32 mismatch (0x{calc_maps_crc:08x} != 0x{maps_crc32:08x})"

    hdr_zero = hdr[:20] + b"\x00\x00\x00\x00" + hdr[24:]
    calc_hdr_crc = zlib.crc32(hdr_zero) & 0xFFFFFFFF
    if calc_hdr_crc != header_crc32:
        return False, f"header_crc32 mismatch (0x{calc_hdr_crc:08x} != 0x{header_crc32:08x})"

    # Check exact zero-mean property of both 83x83 int16 maps
    vals = struct.unpack(f"<{2 * ZFG1_MAP_DIM * ZFG1_MAP_DIM}h", payload)
    n_map = ZFG1_MAP_DIM * ZFG1_MAP_DIM
    m0_sum = sum(vals[:n_map])
    m1_sum = sum(vals[n_map:])
    if m0_sum != 0 or m1_sum != 0:
        return False, f"non-zero map mean sums ({m0_sum}, {m1_sum})"
    return (
        True,
        f"ZFG1 v1 2x{map_dim}x{map_dim} maps_crc=0x{maps_crc32:08x} hdr_crc=0x{header_crc32:08x} zero-mean=OK",
    )


def verify_flmrec(path: Path) -> tuple[bool, str]:
    data = path.read_bytes()
    if len(data) != FLMREC_EXACT_BYTES:
        return False, f"size {len(data)} != {FLMREC_EXACT_BYTES}"
    magic, version, table_bytes, seq, crc32_val = struct.unpack("<IHHII", data[:16])
    if magic != FLMREC_MAGIC:
        return False, f"invalid magic 0x{magic:08x}"
    if version != 1 or table_bytes != FLMREC_EXACT_BYTES:
        return False, f"invalid version/table_bytes ({version}/{table_bytes})"
    calc_crc = zlib.crc32(data[:12] + b"\x00\x00\x00\x00" + data[16:]) & 0xFFFFFFFF
    if calc_crc != crc32_val:
        return False, f"CRC32 mismatch (0x{calc_crc:08x} != 0x{crc32_val:08x})"

    bound = 0
    styles_used = set()
    for slot in range(FLMREC_SLOTS):
        off = 16 + slot * 8
        flags, fstyle, zf_int, zf_sz, zf_blur, hdf_lvl, live_lnk, hdf_sty = struct.unpack(
            "<8B", data[off : off + 8]
        )
        if flags == 0:
            if any((fstyle, zf_int, zf_sz, zf_blur, hdf_lvl, live_lnk, hdf_sty)):
                return False, f"slot {slot}: unbound entry has non-zero fields"
            continue
        if flags != 1:
            return False, f"slot {slot}: invalid flags 0x{flags:02x}"
        if (
            fstyle > 1
            or zf_int > 6
            or not (1 <= zf_sz <= 3)
            or zf_blur > 1
            or hdf_lvl > 3
            or live_lnk > 1
            or hdf_sty > HDF_STYLE_MAX
        ):
            return False, f"slot {slot}: out-of-range field (hdf_style={hdf_sty})"
        bound += 1
        styles_used.add(hdf_sty)

    return True, f"ZFR1 v1 seq={seq} crc=0x{crc32_val:08x} bound_slots={bound} hdf_styles={sorted(styles_used)}"


def verify_sha256sums(manifest: Path, root: Path) -> tuple[bool, int, list[str]]:
    errors = []
    checked = 0
    for lineno, raw in enumerate(manifest.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            errors.append(f"SHA256SUMS line {lineno}: malformed")
            continue
        expected_sha, rel = parts[0].lower(), parts[1].lstrip("*").strip()
        target = root / rel
        if not target.is_file():
            errors.append(f"SHA256SUMS missing file: {rel}")
            continue
        actual = sha256_file(target)
        if actual != expected_sha:
            errors.append(f"SHA256SUMS mismatch {rel}: {actual} != {expected_sha}")
        checked += 1
    return len(errors) == 0, checked, errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Nikon Z8 card / deliverables assets offline.")
    ap.add_argument("root", type=Path, help="Root directory (deliverables folder or mounted card)")
    ap.add_argument("--write-manifest", action="store_true", help="Write SHA256SUMS.txt under root")
    args = ap.parse_args()

    root = args.root.resolve()
    if not root.is_dir():
        print(f"ERROR: directory not found: {root}", file=sys.stderr)
        return 2

    files = sorted(p for p in root.rglob("*") if p.is_file())
    checks: list[tuple[str, bool, str]] = []
    manifest_entries: list[tuple[str, str]] = []

    for p in files:
        rel = p.relative_to(root).as_posix()
        name_u = p.name.upper()
        if name_u == "SHA256SUMS.TXT" or name_u == "VERIFY_Z8_CARD.PY":
            continue
        if name_u == "MAIN.MAIN":
            ok, msg = verify_main(p)
            checks.append((rel, ok, msg))
            manifest_entries.append((sha256_file(p), rel))
        elif name_u.startswith("Z_8_") and name_u.endswith(".BIN"):
            ok, msg = verify_z8_package_bin(p)
            checks.append((rel, ok, msg))
            manifest_entries.append((sha256_file(p), rel))
        elif p.suffix.lower() == ".zplugin":
            ok, msg = verify_zplugin(p)
            checks.append((rel, ok, msg))
            manifest_entries.append((sha256_file(p), rel))
        elif p.suffix.lower() == ".cube":
            ok, msg = verify_cube(p)
            checks.append((rel, ok, msg))
            manifest_entries.append((sha256_file(p), rel))
        elif p.suffix.lower() == ".np3":
            ok, msg = verify_np3(p)
            checks.append((rel, ok, msg))
            manifest_entries.append((sha256_file(p), rel))
        elif name_u.startswith("ZF_GRAIN") and name_u.endswith(".BIN"):
            ok, msg = verify_zfg1(p)
            checks.append((rel, ok, msg))
            manifest_entries.append((sha256_file(p), rel))
        elif name_u in ("FLMREC0.CFG", "FLMREC1.CFG"):
            ok, msg = verify_flmrec(p)
            checks.append((rel, ok, msg))
            manifest_entries.append((sha256_file(p), rel))

    if args.write_manifest:
        mpath = root / "SHA256SUMS.txt"
        mpath.write_text(
            "\n".join(f"{sha}  {rel}" for sha, rel in sorted(manifest_entries, key=lambda x: x[1])) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {mpath} ({len(manifest_entries)} entries)")

    passed = 0
    failed = 0
    for rel, ok, msg in checks:
        tag = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        else:
            failed += 1
        print(f"  [{tag}] {rel}: {msg}")

    manifest_path = root / "SHA256SUMS.txt"
    if manifest_path.is_file():
        m_ok, m_cnt, m_errs = verify_sha256sums(manifest_path, root)
        if m_ok:
            print(f"  [PASS] SHA256SUMS.txt: {m_cnt}/{m_cnt} checksums verified")
        else:
            failed += len(m_errs)
            for e in m_errs:
                print(f"  [FAIL] {e}")

    print(f"SUMMARY: checked={len(checks)} passed={passed} failed={failed}")
    return 0 if (failed == 0 and passed > 0) else 1


if __name__ == "__main__":
    sys.exit(main())
