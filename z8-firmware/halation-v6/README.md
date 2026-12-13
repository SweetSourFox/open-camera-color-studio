# Clean-Room V6 Physical Optical Halation (`z8_halation_v6`)

This directory contains **100% clean-room source & verification artifacts (`CC BY-NC-SA 4.0 + EXCEPTIONS.md`)**
for Halation V6 (`z8_halation_v6.h`, `z8_halation_v6_kernels.h`, `z8_halation_v6.c`,
`z8_arm64_sooc_runner_v6.c`, and P0 continuous HDR oracle `p0_halation_physics_oracle.py`).
**Zero** Nikon firmware code, `.bin`/`.main` blobs, private RAWs, or `GPL-3.0-only` sources are present.

> **Hardware Status (`physical_camera_verified = false`)**: All runtime benchmarks, 45.7 MP SOOC renders, and 5-session full-system LiveView checks were verified under `qemu-aarch64-static` and `z8-qemu` emulation; no physical Nikon Z8 camera is attached.

## What V6 / V6.1 / V6.2 LivePerf Delivers (P0 → P1 → P2 → P4; P3 Classic C-41 Deferred)

1. **Dual Explicitly Labeled CS800T Profiles (Plus Harman Phoenix II Amber)**:
   - **Profile `0` (`style=3`, `"Halation Real"` / `"红晕·写实"`) — CS800T Strict Photoreal (`写实直出版`)**: Calibrated against our continuous HDR optical oracle ([`p0_halation_physics_oracle.py`](p0_halation_physics_oracle.py)) using a 4-scale isotropic Sum-of-Gaussians pyramid (`s_w_r = {76, 108, 48, 24}`) + non-negative Fresnel TIR ring + local-contrast source limiter + exposure-domain H&D superposition (`4K bulb r50 = 1.64%W`, `r10 = 3.40%W`, `r06 = 3.74%W`, `far 6%W = 1.0 ADU`). Suppresses flat walls (`0.00 ADU`) and keeps Tainan cobalt-blue signs blue (`mean dR`: `61.81 → 36.02 ADU`, `pure_blue/cyan ring dR = 0.0`) while recovering genuine crimson halation (`r70 R-B = +13.5 ADU`) around cool-white 6000K lamps.
   - **Profile `2` (`style=4`, `"Halation Aura"` / `"红晕·电影"`) — CS800T Cinematic Aura (`电影氛围远尾版`)**: Monotonic exponential 4-scale tail (`s_w_r = {56, 88, 68, 44}`, `r2/r3 = 3/3` still, `2/2` live) giving a wider glowing skirt (`4K bulb r50 = 1.78%W`, `r10 = 3.69%W`, `r06 = 6.15%W`, `far 6%W = 4.00 ADU`; Tainan `r70 R-B = +16.0 ADU`; `veggie` sky contamination cut from `4.435` to `1.626 ADU` without any flat fog shelf) while maintaining `flat_wall_interior_dR = 0.0` and pure-blue blocking (`ring dR = 0.0`).
   - **Profile `1` — Harman Phoenix II Amber**: Preserved warm amber anti-halation scatter profile.
   - *(Note: P3 Classic C-41 micro-halation is explicitly deferred to a future release.)*
2. **V6.1 $C^\infty$ Smooth Anti-Hard-Edge DIR & Exact Rounding**:
   - Eliminates V6.0's binary DIR iso-contour cutoffs (`add_r > 2*amb_r`, `dh_r > 256`), dark-sky `lb/lg` shot-noise cliffs, `ex_r < 32` hard truncation, `<< 2` 4-ADU step quantization, and Bayer dither underflow below source levels. Uses quadratic-onset rational multiplicative DIR (`dh2 / (dh2 + 1200)`) and noise-floor-regularized `veil_w`, achieving **`0` shadow inversions**, smooth radial continuity (`dark_night max_step = (3.5, 1.75, 2.0)` Strict / `(3.25, 2.0, 2.0)` Aura; `blue_wall = (3.5, 1.5, 2.5)` / `(3.25, 1.5, 3.25)`), and clean roads/barriers/skies.
3. **P2 Exposure-Domain H&D Superposition & Smooth Banding-Free Tone Mapping**:
   - Branchless `toe64 + hi1024` LUT + 66-entry PWL exposure-to-linear curve (`0` shadow inversions, `max_step_adu = 1` on smooth ramps, `flat sRGB 180 = [0.0, 0.0, 0.0]`).
4. **P4 + V6.2 LiveView Fixed-Point Acceleration (`3.31×–3.52×` Over V6.1; `Host == ARM64 Scalar == ARM64 NEON` Bit-Exact)**:
   - Zero floating-point arithmetic instructions, zero Q-register stack spills, zero `.data`/`.bss`, `<= 512 KiB` caller workspace, `0` UB (`bayer_val * 8`). Still NV16 retains **bit-exact `0-diff`** vs V6.1 via Barrett `53000` reciprocal multiply-shift and early dark/DIR skips.
   - **V6.2 LiveView NV12 Fast Path (`is_nv12 && width <= 1280`)**: Precomputed `.halv6_ro` tone/DIR/reciprocal compact LUTs + direct row-pair S1 accumulation + half-width chroma vertical interpolation (`hz6_vlerp_row_u16_v6`, `hz6_composite_nv12_pair_v6`) while matching V6.1 within **`dY <= 0.227 / dUV <= 0.165` ADU** (`Host == Scalar == NEON` bit-exact):
     - **`1024×682` LCD NV12 (`qemu-aarch64` in-process TCG)**: Strict **`105.80 → 31.25 ms` (`3.39×`)**; Aura **`123.24 → 35.01 ms` (`3.52×`)** (CLI: `0.221 s` V5.2 → `0.087 / 0.107 s` V6.1 → **`0.036 / 0.039 s` V6.2**).
     - **`1280×856` EVF NV12 (`qemu-aarch64` in-process TCG)**: Strict **`170.66 → 50.96 ms` (`3.35×`)**; Aura **`193.23 → 58.35 ms` (`3.31×`)** (CLI: `0.129 / 0.160 s` V6.1 → **`0.052 / 0.057 s` V6.2**).
   - **Full-System `z8-qemu` (`main SHA-256 a545d5d3...`, `Build ID 0xbd3bc8c5`)**: 5/5 live sessions passed (`lut_active=true`, `z8_unknown_io_count=0`, `panics=0`, `err_nz=false`), LiveView throughput rose **`3–4` frames (V6.1) → `10–12` frames (`style=3/4`)**, LCD `aura skirt_ge5_pct = 21.593%` vs `strict 18.534%`. Note: Prior V6.1 (`0x491a4084`) is user-confirmed working on physical Z8 hardware; V6.2 LivePerf is emulation-verified (`physical_camera_verified = false`) pending re-flash.
