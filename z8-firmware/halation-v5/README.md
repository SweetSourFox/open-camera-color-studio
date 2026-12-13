# Clean-Room V5.2 Real-Film PSF-Calibrated Optical Halation (`z8_halation_v5`)

This directory contains **100% clean-room C source (`CC BY-NC-SA 4.0 + EXCEPTIONS.md`)** (`z8_halation_v5.h`,
`z8_halation_v5.c`, and freestanding AArch64 runner `z8_arm64_sooc_runner_v5.c`).
**Zero** Nikon firmware code, `.bin`/`.main` blobs, private RAWs, or `GPL-3.0-only` sources are present.

## What V5.2 (`v3.2.2`) Fixes Over V4 & V5.1
1. **Empirical 35mm CineStill 800T PSF Alignment (`50% @ 0.90%W`, `10% @ 2.70%W`, `6%W = 0.00 ADU`)**:
   - Replaces V5.1's wider `r2=3, r3=6` spread with a tight 3-scale optical pyramid (`r1=1U, r2=2U, r3=2U`, `wr_p0 = {124, 108, 24}`), eliminating midtone wall/foliage wash (`4K` synthetic warm bulb: `peak = 131.0 ADU`, `50% @ 0.90%W`, `10% @ 2.70%W`, `6%W far = 0.00 ADU`; `4K` knife-edge: `50% @ 0.75%W`, `10% @ 2.25%W`).
2. **Tight Specular-Selective Threshold (`knee_sup_r = 53000U` ~ `sRGB 234`) & `8×8` Micro-Point Recovery**:
   - Keeps non-clipped skies/highlights crisp (`175W = +6.61 ADU`) while `8×8 px` 4K micro point lights hit **`max_dR = 57.0 ADU`** (`27.43 ADU` mean) and `veggie_galaxy` night lights tighten cleanly (`+125 / +128 / +157 / +139 ADU`, `5_ref_red_neon = +85 ADU`).
3. **Gentle Neutral-Veil DIR Interimage Suppression (`dir_b_q8 <= 136/256`) + Cobalt-Blue Sign Protection**:
   - Turns cool-white 6000K streetlamp lens blue veils into natural crimson (`tainan_street` `(5116,1588)` `r=70 px`: `HalV5.2 R-B = +10.0 ADU`, `DirectNeg OUT R-B = +15.5 ADU`) without muddy rings, while saturated cobalt-blue LED signs (`lb >= 4*lg`) keep `B_shift = +0.18 ADU`.
4. **Zero Shadow Inversions & Flat-Field Neutrality**:
   - Smooth gray `max_step = 1.0 ADU` (`shadow_inversions = 0`), `flat sRGB 180 = [0.0, 0.0, 0.0]`, `pure_blue = [0.0, 0.0, 0.0]`, bit-exact `x86_64 == AArch64` (`profile_0 = True`, `profile_1 = True`).
