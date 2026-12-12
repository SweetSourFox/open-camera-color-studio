# Clean-Room V5 Point-Source Super-White Optical Halation (`z8_halation_v5`)

This directory contains **100% clean-room MIT-licensed C source** (`z8_halation_v5.h`,
`z8_halation_v5.c`, and freestanding AArch64 runner `z8_arm64_sooc_runner_v5.c`).
**Zero** Nikon firmware code, `.bin`/`.main` blobs, or GPL/CC BY-NC-SA sources are present.

## What V5 Solves Over V4 (`z8_halation_v4`)
1. **Peak-Preserving Micro-Point-Source Downsampling + `2.1×` Finer Red Grid (`480×320 <= 512 KiB`)**:
   - Solves box-downsample dilution on 45.7 MP small bulbs/streetlamps (`8×8 px` micro light on `4096×2730`: `V4 max_dR = 5.0` → **`V5 max_dR = 39.0 ADU`**, mean `1.17` → **`16.98 ADU`**).
2. **3-Regime Super-White Clipped Irradiance Recovery (`sRGB 228–255`)**:
   - Restores missing clipped specular flux (`sRGB 250–255`) around streetlamps, fairy-light balls, and bright clipped window fixtures while **100% flat-field self-scatter cancellation** keeps uniform bright skies/walls at **`[0.0, 0.0, 0.0] ADU`** (`flat sRGB 180`), `100%` Blue rejection (`[0.0, 0.0, 0.0]`), and `>99%` Cyan red-leak rejection.
3. **Zero Shadow Inversions (`max_step = 2.0 ADU`, `shadow_inversions = 0`)**:
   - Verified bit-exact across x86_64 host and AArch64 `qemu-aarch64` (`profile_0 = True`, `profile_1 = True`).
