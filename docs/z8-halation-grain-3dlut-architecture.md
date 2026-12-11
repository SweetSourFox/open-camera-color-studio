# Clean-Room Nikon Z8 C 3.11 Research Architecture (Red Halation + ZFG1 Grain + 3D LUT + Per-NP3)

This document summarizes the clean-room engineering findings and verified emulation outcomes for the optional Nikon Z8 (`C 3.11`) firmware research assets in [`../z8-firmware/`](../z8-firmware/). Every claim is tagged by its evidence level: `[源码实证]` (verified directly in clean-room source/build/emulation), `[官方规格]` (official vendor specification), or `[工程推演]` (engineering analysis).

---

## 1. Pipeline Ordering Root Cause & Fix `[源码实证]`

Early film-simulation stacks applied **3D LUT → HDF/Halation → Grain**. When pairing optical Red Halation (`Z8_HDF_STYLE_HALATION_RED = 3U`) with cinema print LUTs (e.g., Kodak 2383 / matte highlight-rolloff recipes whose peak white rolls off to `235–242`), post-LUT halation never crossed the physical `44000` (16-bit linear) highlight knee — causing the crimson halation to vanish completely while still active on neutral profiles!

### Verified Fix ([`SweetSourFox/fenestra-z8` branch `feat/red-halation-per-np3`](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3))
Both LiveView (`layer0_provider.c` — LCD & EVF) and Still JPEG (`z8_native_filmsim_photo.c` — 45.4MP full-res) were unified to follow physical film optics:

```text
Linear Sensor / Highlight Headroom
  ↓
[Stage 1] Optical Red Halation (ARM64 NEON, linear-light knee 44000, wide R / tight G, B pruned)
  ↓
[Stage 2] 3D LUT (33³ tetrahedral interpolation, strict cube.c <= 2 MiB)
  ↓
[Stage 3] ZFG1 Silver-Halide Grain (dual 83×83 seamless zero-mean maps)
```

- **Verified Pixel Delta on `z8-qemu` (`build_id=0xd1a513f8`)**:
  - Neutral LUT + Red Halation + Grain: ring `ΔR = +123.5, ΔG = +15.8, ΔB = -5.7`
  - Matte Cinema 3D LUT + Red Halation + Grain (after pre-LUT fix): ring **`ΔR = +95.4, ΔG = +11.6, ΔB = -5.9`** (restored from `ΔR = +0.1` pre-fix!)
  - Shadow-area identity check: **0-LSB zero-scatter passthrough** (`vceqzq_u16 + vbslq_u8`) guarantees dark regions away from specular highlights suffer zero color shift.

![Z8 QEMU Full-Suite Comparison](images/z8-qemu-full-suite-compare.png)

---

## 2. Open-Source ARM64 NEON Halation & Zero Closed-Source Toolchains `[源码实证]`

- Upstream `YCX81/fenestra-z8` uses a precompiled CEVA-XM6 DSP blob for Standard / Black Mist / White Mist HDF and Zf Grain.
- Rather than depending on any proprietary CEVA toolchain, `Z8_HDF_STYLE_HALATION_RED = 3U` routes exclusively in `z8_xm6_bridge.c` to **clean-room C + ARM64 NEON** (`z8_hdf_kernels.c`), compiled with standard open-source **LLVM `clang-21 --target=aarch64-none-elf`**:
  - Zero FP instructions (`0` in `.text`), zero non-kernel SIMD, zero Q-register spills, zero `.data/.bss`.
  - Fail-closed validation: any invalid `style >= 4U` returns `Z8_HDF_ERR_PARAM` and leaves pixels untouched.
  - All existing `0 = Standard`, `1 = Black Mist`, `2 = White Mist`, and Zf Grain code paths remain bit-for-bit intact.

---

## 3. Unified Per-NP3 `FLMREC{0,1}.CFG` Persistence `[源码实证]`

- Uses `Z8Np3SlotEntry` reserved byte 7 (`hdf_style`, `0..3`) and `Z8Np3Recipe.flags` bits `[2:1]` (`ZFR1` v1 container, `776 B`, IEEE CRC32) with full backward compatibility for existing `FLMREC` files (old zero bytes decode cleanly to `0 = Standard`).
- Fixed `ExtCfgCtx.dma_buf` from `128 B` to `832 B` in `ext_cfg.c` so `776 B` `FLMREC{0,1}.CFG` writes execute atomically inside the camera's DMA-aligned buffer without truncation.
- Exposed 4-language (`EN / 简体中文 / 繁體中文 / 日本語`) menu items for `Red Halation`, `Bind Active NP3`, and `Clear Active NP3`.

---

## 4. Clean-Room Procedural Silver-Halide `ZFG1` Grain (`gen_opensource_zfg1.py`) `[源码实证]`

- Generates a 100% copyright-free `27,588 B` `ZFG1` v1 binary (`32 B` header + `2 × 83×83 int16` fine & coarse seamless toroidal 2D-FFT bandpass silver-halide clump maps + dual IEEE CRC32).
- Strictly zero-mean (`sum == 0` on both maps), preventing global exposure or white-balance drift across 45.4MP stills.
- Verified reproducible SHA-256 (`6609ba3928fa5bce91c94dc2c3adf9f138e19e199f73bb0f01d866daeeceedc`) and validated by `verify_z8_card.py` (`checked=1 passed=1 failed=0`).

---

## 5. Offline Verification Summary (`build_id=0xd1a513f8`) `[源码实证]`

| Verification Gate | Result |
| :--- | :--- |
| P1 Full-Image Byte Attribution (`audit_z8_full_attribution.py`) | **PASS** — `0` unexplained bytes, `0` cross-stage overlaps, ELF `80.1%` used (`83.6 KiB` headroom) |
| Dual-Track `z8-qemu` (`0x00..0x0F` / `0x10..0xFF` ROM/DRAM + Unicorn `R-X`) | **PASS** — `overrun=0`, `hidden_bytes=0`, `z8_unk=0`, `panics=0`, `0` ROM write faults |
| Host ASan + UBSan Unit & Integration Harness | **PASS** — `0` sanitizer errors, `0` memory leaks |
| Procedural `ZFG1` + `verify_z8_card.py` | **PASS** — dual CRC32 valid, `mean == 0.0000`, `std` within silver-halide envelope |

> **Verification Boundary**: All firmware results above are verified in **QEMU 11.1.1 / Host ASan+UBSan / Unicorn strict R-X emulation only** — **NOT yet tested on physical Nikon Z8 hardware (`physical_camera_verified = false`)**. Firmware C/H source lives exclusively in the external native fork [`SweetSourFox/fenestra-z8`](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3) under upstream `CC BY-NC-SA 4.0 + EXCEPTIONS.md` & `GPL-3.0-only` (`layer0_provider.c`).
