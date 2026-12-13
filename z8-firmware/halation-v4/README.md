# Clean-Room V4 Anti-Banding Continuous Optical Halation (`z8_halation_v4`)

This directory contains **100% clean-room C source (`CC BY-NC-SA 4.0 + EXCEPTIONS.md`)** (`z8_halation_v4.h`,
`z8_halation_v4.c`, and freestanding AArch64 runner `z8_arm64_sooc_runner_v4.c`).
**Zero** Nikon firmware code, `.bin`/`.main` blobs, or `GPL-3.0-only` sources are present here.

## What V4 Fixes Over V3 (`z8_halation_v3`)

1. **Zero Shadow Inversion & Anti-Banding Output**:
   - Replaces V3's piecewise sRGB-to-linear gamma approximation (which had a `10.0 ADU` LUT inversion between `sRGB 10 → 11` and `6.0 ADU` low-midtone drift) with a strictly monotonic 256-entry BT.601 sRGB-to-linear Q16 LUT + `16384`-entry inverse sqrt LUT (`v4_arm64 max_step_adu = 3.0 ADU`, `shadow_inversions = 0`).
   - Uses **delta-additive YCbCr updates** (`dY, dCb, dCr`) so pixels with zero halation experience bit-exact zero `(Y, Cb, Cr) <-> RGB` round-trip drift, plus **4×4 Bayer sub-LSB dithering** for smooth radial halation skirts (`eff >= 96`).
2. **Continuous Non-Clipped Optical Halation (Regime-1 + Regime-2)**:
   - **Regime-1 Continuous Linear Scatter (`sRGB ~130–255`)**: Eliminates V3's hard `knee_r = 36000` (`sRGB 196`) cutoff so sunlit rooflines, tungsten bulbs, and non-clipped bright neon edges bloom naturally (`+7.45 ADU` @ `150`, **`+10.67 ADU` @ `175`**, `+13.89 ADU` @ `200`, `+20.48 ADU` @ `225`, `+38.45 ADU` @ `255` on white edges).
   - **100% Flat-Field Ambient Subtraction**: Uniform bright surfaces (`sRGB 180` flat field) measure **`[0.0, 0.0, 0.0] ADU`** shift — zero global orange wash.
   - **Spectral Selectivity**: `100%` Blue rejection (`[0.0, 0.0, 0.0]` on pure blue) and `>99%` Cyan red rejection.
   - Verified **bit-exact** across x86_64 host and AArch64 `qemu-aarch64` (`profile_0 = True`, `profile_1 = True`).

## Quick Compile

```bash
clang-21 -O2 -Wall -Wextra -Werror z8_halation_v4.c -o /tmp/z8_halation_v4_host
# Freestanding AArch64 runner:
clang-21 -target aarch64-linux-gnu -ffreestanding -nostdlib -nostartfiles \
  -static -fuse-ld=lld -O2 -Wall -Wextra -Werror \
  z8_arm64_sooc_runner_v4.c -o /tmp/z8_arm64_sooc_runner_v4
```
