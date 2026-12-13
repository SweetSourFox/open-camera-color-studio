# Nikon Z8 (C 3.11) Clean-Room Companion Tools (`z8-firmware/`)

> **Strict Clean-Room, License & Safety Boundary (`CC BY-NC-SA 4.0 + EXCEPTIONS.md`)**  
> This directory contains **ONLY** standalone clean-room C/Python generator and verification utilities written from scratch (licensed under `CC BY-NC-SA 4.0` + [`../EXCEPTIONS.md`](../EXCEPTIONS.md)). It contains **ZERO** Nikon or Fujifilm firmware binaries (`main.main`, `Z_8_0311.bin`, `Z_8_0312.bin`, `*.DAT`), **ZERO** proprietary LUT/grain binaries, **ZERO** encryption keys or XOR tables, **ZERO** flashing utilities, and **ZERO** upstream firmware C/H source code, `.patch` files, or `GPL-3.0-only` code.
>
> **For Stock Camera Users (Zero Firmware Modification)**: You do **not** need anything in this directory! Use [`../calibrator/`](../calibrator/) and [`../presets/cinestill-800t/`](../presets/cinestill-800t/) to generate or load universal **Nikon Flexible Color `.NP3` (`0310`)** profiles natively on stock Nikon EXPEED 7 cameras (`Z6III`, `Z8 C3.00+`, `Z9 C5.10+`, `Zf C2.00+`, `Z50II`, `Z5II`, `ZR`) with zero risk.

---

## Companion External Firmware Fork (Aligned `CC BY-NC-SA 4.0 + EXCEPTIONS.md`)

All Nikon Z8 C 3.11 firmware C/H source modifications live in our separate native GitHub fork rather than inside this repository:

- **Companion Fork Branch**: **[`SweetSourFox/fenestra-z8` — `feat/red-halation-per-np3`](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3)**
- **Upstream Credit**: Forked natively from [`YCX81/fenestra-z8`](https://github.com/YCX81/fenestra-z8) (`z8-c311` branch, `ee81d180`), derived from [`WonderLantern/Fenestra`](https://github.com/WonderLantern/Fenestra).
- **License Alignment & Separation**: Both repositories share **`CC BY-NC-SA 4.0 + EXCEPTIONS.md`** (commercial photography permission), while upstream per-file **`GPL-3.0-only`** sources (`work/lut_preview/layer0_provider.c`) remain strictly inside `fenestra-z8`.
- **What `feat/red-halation-per-np3` Adds** (12 C/H files, `+671 / -192` lines, 2 atomic commits):
  1. **Per-NP3 `hdf_style` Persistence & `832 B` `ExtCfgCtx.dma_buf` Fix** — stores `hdf_style` in `Z8Np3SlotEntry` byte 7 (`FLMREC0/1.CFG`, `ZFR1` v1 `776 B`), widens `dma_buf` from `128 B` to `832 B` for atomic writes, and wires `Bind Active NP3` / `Clear Active NP3` menu actions.
  2. **M2 Optical Red Halation (`Z8_HDF_STYLE_HALATION_RED = 3U`) + Pre-LUT Ordering** — pure open-source ARM64 C/NEON asymmetric Red/Orange halation (explicitly bypassing closed-source XM6 DSP, 0-LSB zero-scatter passthrough, fail-closed `style >= 4`), executed optically **Pre-LUT** (`Red Halation → 3D LUT → Grain`) across LCD LiveView, EVF LiveView, and 45.4MP Still JPEG.
- **Honesty & Verification Status**: Verified in **QEMU 11.1.1 (dual-track ROM/DRAM) / Host ASan+UBSan / Unicorn strict R-X emulation ONLY** — **NOT yet tested on physical Nikon Z8 hardware (`physical_camera_verified = false`)**.

---

## Standalone Clean-Room Python Tools Included Here (`tools/`)

| Path | Description | Dependencies |
| :--- | :--- | :--- |
| [`tools/gen_opensource_zfg1.py`](tools/gen_opensource_zfg1.py) | 100% clean-room procedural silver-halide film grain generator producing `ZFG1` v1 containers (`27,588 B`: 32 B header + 2 × 83×83 int16 seamless toroidal 2D-FFT bandpass strictly zero-mean maps + dual IEEE CRC32). Zero copyrighted vendor assets. | Python 3.9+ + `numpy` |
| [`tools/verify_z8_card.py`](tools/verify_z8_card.py) | Standalone zero-dependency offline & card asset verifier (`main.main` size/SHA-256, `*.cube` 1:1 `cube.c` rules, `*.NP3`, `ZFG1` dual CRC32 + zero-mean, `FLMREC{0,1}.CFG` `ZFR1` CRC32 + `hdf_style <= 3`, `SHA256SUMS.txt`). Read-only; never writes to any card. | Python 3.9+ stdlib only |
| [`tools/audit_z8_full_attribution.py`](tools/audit_z8_full_attribution.py) | Clean-room P1 full-image byte-attribution & zero cross-stage overlap auditor for local builds (`--build-dir <out>`). Reports only stage byte counts, ELF section usage/headroom, and PASS/FAIL. | Python 3.9+ stdlib only |

---

## Quick Verification Examples (Offline)

### 1. Generate a Clean-Room Procedural Silver-Halide `ZFG1` Grain Asset
```bash
python3 z8-firmware/tools/gen_opensource_zfg1.py --out /tmp/ZF_GRAIN_OPENSOURCE.BIN
python3 z8-firmware/tools/verify_z8_card.py /tmp/
```

### 2. Verify Any Folder of `.cube` / `.NP3` / `ZFG1` / `FLMREC` Assets
```bash
python3 z8-firmware/tools/verify_z8_card.py /path/to/assets_or_card
```

### 3. Clone the Separate Companion Firmware Fork
```bash
git clone -b feat/red-halation-per-np3 https://github.com/SweetSourFox/fenestra-z8.git
```

For architectural details, ELF section headroom, and verified dual-track `z8-qemu` results, see [`../docs/z8-halation-grain-3dlut-architecture.md`](../docs/z8-halation-grain-3dlut-architecture.md).
