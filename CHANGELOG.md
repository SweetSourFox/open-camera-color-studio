# Changelog

All notable releases of **Open Camera Color Studio** (**CC BY-NC-SA 4.0 + `EXCEPTIONS.md`**; earlier releases `v1.0.0`–`v3.3.0` were published under MIT) are documented in this file.

## [`v3.5.0`] - 2026-12-17

### Added, Recalibrated, Accelerated & Physical Z8 HIL Verified
- **Halation V6.6 Physical 3-Tier Recalibration (`z8-firmware/halation-v6/z8_halation_v6.h`)**:
  - Recalibrated the 3 intensity tiers (`s_slope_*`, `s_bquad_*`, `s_sup_r`, `s_klvl`) against full-frame 45.7 MP night streetlamp/neon captures so 2D PSF area integration matches real 35mm CineStill 800T halation without blooming surrounding brickwork: **`Weak (L1)`** unchanged (`+0 EV` daylight/reference), **`Medium (New L2)`** newly inserted at `~1.80×` `L1` energy (night streetlamp/neon default), and **`Strong (New L3)`** carrying the former `L2` level (`+2 ~ +2.5 EV` pushed tungsten).
- **Halation V6.7 StabPerf — High-ISO LiveView Acceleration, `5.38×` Zero-Diff 45.7 MP Still & Zero Q-Spills (`z8-firmware/halation-v6/z8_halation_v6.h`, `z8_halation_v6_kernels.h`)**:
  - **45.7 MP Still NV16 `100% 0-Diff` Speedup (`5.38×–5.58×` vs V6.1 on 3-Core SMP, `HdfV6Workspace = 500,336 B` zero byte growth)**:
    - Stage 1 8-pixel dark-block pruning, `min_r`/`min_g` pre-skip, and single-pixel RGB register memoization; Stage 2 8-wide NEON `hz6_mix_2scale_g_row_v6` + `O(256)` piecewise `hz6_build_exp_lut_v6`; Stage 3 100%-leaf 8-wide NEON vectorization covering outer dark skirts, inner **`dark + dir`** halo rings (with dual cyan-shadow `B > G` and `B > R + 60` zero-division `veil_tab` safety gating), and linear midtones (`max(R,G) <= 200`), plus `(bi=15, R=1, dh_r=0)` dither boundary guard.
    - Marked leaf scalar helpers (`hz6_eval_amb_v6`, `hz6_eval_dir_v6`) with `HZ6_COLD_PA` (`preserve_all`), eliminating all 128-bit Q-register stack spills (`elf_q_spills == 0`, including `stur`/`ldur` & `[x29]`).
    - **`qemu-aarch64` 45.7 MP Still TCG (`11/11` golden planes `100% 0-diff` vs V6.6)**: *Veggie Galaxy* `8256×5504` Strict **`893.78 ms` (`5.38×` vs V6.1, 1T `2321.09 ms`)**; Aura **`1008.44 ms` (`5.58×` vs V6.1, 1T `2728.67 ms`)**; *Tainan* `8232×5490` **`872.38 ms` (1T `2320.28 ms`)**.
  - **LiveView NV12 High-ISO & EVF Acceleration (`32%–42%` High-ISO Noisy Speedup, `19%–25%` Clean-Scene Speedup)**:
    - Eliminated per-frame runtime LUT building (`0.00 ms` `S3prep`) via compile-time `1.6 KiB` L1-resident `g_v6_lv_dhu_dark` zero-change thresholds and inline `hi_q8` exp→sRGB conversion;
    - Aligned EVF `1280×852..856` to even block size **`b = 6`** (`214×143`, `-30%` grid, zero split quads / zero odd-row S1 fallbacks), relaxed smooth `2×2` quad `y_span` threshold to `56` for high-ISO sensor shot noise (preserving `ΔY > 56` edge 4-subpixel anti-bleed + odd-height tail-row single-write guard), eliminated `3,840 B` Stage 2 stack buffer in `hz6_box_blur_3pass_v6`, and added `Hz6SmpJob.base_unit` sub-batching (`<=24` S1 rows / `<=64` S3 row-pairs) for bounded cooperative RTOS yields (`1024×682` LCD `26.40 / 24.63 ms` 1T TCG, `1280×856` EVF `32.21 / 37.87 ms` 1T TCG, `PSNR = 51.33–57.45 dB`, `MAE = 0.08–0.26 LSB`).
- **Physical Nikon Z8 Hardware-in-the-Loop Sign-Off (`physical_camera_verified = true`, Companion `SweetSourFox/fenestra-z8` `v71.7-r31-halation-v6.7`)**:
  - Verified on physical Nikon Z8 hardware (`Build ID 0x99196148` production / `0xa53add0d` Mode 2 HIL overlay): **58+ minutes (`3,473+ s`) continuous operation with `0` watchdog reboots**, `selftest-ro` **`9/9 PASS`**, `v67-stabperf-gate` **`10/10 PASS`**, 9× 45.7 MP RAW+JPEG bursts with **`quarantine_cnt = 0`** and **`smp_helpers_online = 2`**, and post-burst dual-core `RedHalation L2 + 3D LUT + Grain 3` AF soak (`8/8 AF PASS`, `err_nz = False`, `FXCRASH = CLEAN`, `XM6 = 4/4`).

## [`v3.4.0`] - 2026-12-14

### Added, Accelerated & Fixed
- **Halation V6.5 Zero-Diff 45.7 MP Still Acceleration (`z8-firmware/halation-v6/z8_halation_v6.h`, `z8_halation_v6_kernels.h`)**:
  - **100% Bit-Exact `0-diff` Still NV16 Speedup (`4.38×–4.77×` on 3-Core SMP, `1.75×–1.78×` on 1-Core)**:
    - Added 3-core JPEG SMP dispatch (`use_smp == 2U`, `FX_Z8_LUT_HELPER_JPEG`, atomic `units_done` partial-suspend detection & hung-helper quarantine guard).
    - Inline Stage 1 NEON dark-chunk skip + active bitmask (`hz6_s1_accum_row_v6`), vectorized 8-pixel `hz6_hlerp_tile_v6`, 100%-leaf `hz6_comp_dark_nodir_run_neon` + exact `int16x8_t` NV16 writeback, `vmaxv_u8 < 118` bright-chunk filter, and compact **`22.4 KiB` (`22,960 B`) `Hz6ExpLut`** (monotone exact exp→sRGB + zero-`udiv` `cw0`/`fb`/`fg` DIR tables + 1-byte `dh_unch` skip, built once per frame in `~0.38 ms` host / `~1.28 ms` TCG) with `preserve_all` `exp_lut == NULL` scalar fallback (`0` Q-spills, `0` FP ops, `0` `.data`/`.bss`).
    - **`qemu-aarch64` 45.7 MP Still TCG (`0-diff` across all 17 reference buffers)**: `Veggie Galaxy 8256×5504` Strict **`4808.65 → 1007.95 ms` (`4.77×`, 1T `2702.29 ms`)**; Aura **`5627.24 → 1211.41 ms` (`4.65×`, 1T `3215.01 ms`)**; 3-plane Main+Prev+Thumb **`4890.55 → 1048.52 ms` (`4.66×`)**; `Tainan 8232×5490` (stride `8236`) **`4554.12 → 1039.42 ms` (`4.38×`)**; LiveView `1024/1280` unchanged `0-diff` (`21.06 / 30.11 ms`).
  - **Cross-Compiler AArch64 Soundness Fix**: Upgraded all `hz6_ld1_*` inline-asm helpers to `__asm__ volatile` (preventing AArch64 GCC `-O2` RTL LICM hoisting across stack buffers — verified 60/60 `0-diff` on both `clang-21 -Os` and `aarch64-gcc -O2`), restored 64-bit DIR fallback arithmetic, and added config guards for `spill_thr`/`comp_gain`/`rg_bleed`.
  - **Full-System `z8-qemu` 5-Session Telemetry Refreshed (`physical_camera_verified = false`, `z8_qemu_v6_live_telemetry.json`)**: Re-verified on companion V6.5 StillPerf integrated Z8 firmware `27765b9e...` (`Build ID 0x012bdc34`, `5/5` `lut_active=true`, `z8_unknown_io_count=0`, `panics=0`, `err_nz=false`, `layer0_grades` `10–12`, LCD `aura skirt_ge5_pct = 21.607%` vs `strict 18.013%`).
- **License Alignment (`CC BY-NC-SA 4.0` + `EXCEPTIONS.md`)**: Aligned repository licensing with companion firmware fork `SweetSourFox/fenestra-z8` by adopting unmodified `CC BY-NC-SA 4.0` (`LICENSE`) plus Commercial Photography & Post-Production Grading Permission (`EXCEPTIONS.md`). Commercial photography/grading outputs remain explicitly permitted with zero attribution required, while commercial resale of covered software, `.cube` LUTs, `.NP3` preset packs, or firmware kernels is prohibited. All upstream MIT (`ssssota`, `YCX81/lut-to-np3`, `JanLohse/spectral_film_lut`, OKLab) and CC BY 4.0 (`4300streetcar`) notices are preserved in `THIRD_PARTY_NOTICES.md`.
- **Physical Film Stock Pairing Guide & HDR/HEIF Notes**: Added bilingual `docs/film-stock-pairing-guide.md` and `docs/film-stock-pairing-guide.zh-CN.md`.

## [`v3.3.0`] - 2026-12-13

### Added & Verified
- **Halation V6.1 + V6.2 LivePerf Dual-Profile Physical Optical Halation, $C^\infty$ Smooth Anti-Hard-Edge DIR, ARM64 NEON + SMP & Z8 Card Audit (`z8-firmware/halation-v6/`, `calibrator/tests/test_halation_v6.py`, `z8-firmware/tools/`)**:
  - **P0 Continuous HDR Physics Oracle (`p0_halation_physics_oracle.py`) + Dual Explicitly Labeled CS800T Profiles**:
    - **`CS800T Strict Photoreal` (`写实直出版`, `profile=0`, firmware `style=3` `"Halation Real"`)**: 4-scale isotropic Sum-of-Gaussians pyramid (`{76, 108, 48, 24}`) + non-negative Fresnel TIR ring + local-contrast source limiter + spectral warm gate + exposure-domain H&D negative superposition (`4K bulb r50 = 1.64%W`, `r10 = 3.40%W`, `r06 = 3.74%W`, `far 6%W = 1.0 ADU`). Cuts *Tainan Night* cobalt-blue sign spill (`61.81 → 36.02 ADU`) while keeping crimson halation on cool-white 6000K lamps (`r70 R-B = +13.5 ADU`).
    - **`CS800T Cinematic Aura` (`电影氛围远尾版`, `profile=2`, firmware `style=4` `"Halation Aura"`)**: Monotonic exponential 4-scale tail (`{56, 88, 68, 44}`, `r2/r3 = 3/3` still; `4K bulb r50 = 1.78%W`, `r10 = 3.69%W`, `r06 = 6.15%W`, `far 6%W = 4.00 ADU`; Tainan `r70 R-B = +16.0 ADU`; `veggie` sky `1.626 ADU` vs flat shelf `4.435`) for glowing halation skirts (`veggie` mid-window sign `max_dR`: `33.0 → 45.0 ADU`) with zero flat-wall bleed and zero pure-blue spill.
    - **V6.1 Smooth $C^\infty$ DIR Continuity Fix**: Eliminated binary DIR step gates (`add_r > 2*amb_r`, `dh_r > 256`), `ex_r < 32` truncation, `<< 2` 4-ADU quantization, and Bayer underflow below source pixels — removing all hard cookie-cutter contours across Tainan asphalt roads/walls/skies and Veggie concrete barriers (`shadow_inversions = 0`, `radial_continuity dark_night max_step = (3.5, 1.75, 2.0)` / `(3.25, 2.0, 2.0)`).
    - **Deferred**: P3 Classic C-41 micro-halation is explicitly deferred to a future release.
  - **P4 + V6.2 LiveView Fixed-Point Acceleration (`3.31×–3.52×` Over V6.1, `Host == ARM64 Scalar == ARM64 NEON` Bit-Exact)**:
    - Integer fixed-point NEON (`0` FP arithmetic ops, `0` Q-spills, `0` `.data`/`.bss`, `<= 512 KiB` workspace, zero UB via `bayer_val * 8`): Still NV16 preserves bit-exact `0-diff` parity vs V6.1 (Barrett `53000` multiply-shift + early dark/DIR skips).
    - LiveView (`is_nv12 && width <= 1280`) compact `.halv6_ro` LUTs + direct row-pair S1 + chroma vertical lerp (`dY <= 0.227 / dUV <= 0.165` ADU vs V6.1): `1024×682` LCD TCG **`105.80 → 31.25 ms` (`3.39×` Strict)** and **`123.24 → 35.01 ms` (`3.52×` Aura)**; `1280×856` EVF TCG **`170.66 → 50.96 ms` (`3.35×` Strict)** and **`193.23 → 58.35 ms` (`3.31×` Aura)**.
  - **5-Session Full-System `z8-qemu` Verification (`physical_camera_verified = false`, `z8_qemu_v6_live_telemetry.json`, `docs/images/v7-z8-qemu-live-v6-compare.jpg`)**:
    - Verified V6.2 integrated Z8 firmware `a545d5d3...` (`Build ID 0xbd3bc8c5`) across `hal_off`, `hal_v6_strict (style=3)`, `hal_v6_aura (style=4)`, `tainan_strict`, and `veggie_2383_strict` (`5/5` `lut_active=true`, `z8_unknown_io_count=0`, `panics=0`, `err_nz=false`, LiveView **`layer0_grades` `3–4` (V6.1) → `10–12`**, LCD `aura skirt_ge5_pct = 21.593%` vs `strict 18.534%`). Prior V6.1 (`0x491a4084`) was user-confirmed on physical Z8; V6.2 is emulation-verified (`physical_camera_verified = false`) pending re-flash.
  - **Z8 Card & Binary Attribution Tools (`z8-firmware/tools/`)**: Added `verify_z8_card.py` + `test_verify_z8_card.py` and updated `audit_z8_full_attribution.py` for post-Stage-3 `--extra-layer` & `--min-filmsim-free` auditing.

## [`v3.2.4`] - 2026-12-13

### Fixed & Verified
- **Kodak `2383` Positive Print Black-Crush Root-Cause Fix (`presets/spectral-film-v5/spectral_film_engine_v5.py`)**:
  - Replaced `KODAK_2383_PRINT_AIM = [1.56, 1.52, 1.48]` (~1.6 EV too dark) with Kodak official `H-1-2383t` **`KODAK_2383_LAD = [1.09, 1.06, 1.03]`**, set `surround_gamma_comp = 1.00` for display-referred input, tuned `dye_density_scale = 1.08` and `print_exposure_scale = 0.56–0.68`, and added realistic `0.35%` 35mm theatrical projection flare (`proj_flare = 0.0035`) with crisp linear soft-floor `0.0020`.
  - Restores clean 2383 shadow separation (`sRGB 0.20` luma `0.059–0.118 -> 0.184–0.225`; 45.7 MP *Tainan Night* shadow facade `11.8 -> 28.1 ADU` `2.38×`; *Veggie Galaxy* brick/foliage `61.7 -> 73.4 ADU`) while keeping `DirectNeg` scans `1.37×–1.59×` more open.
  - Rebuilt all 17 V5 `.cube` / `.NP3 (0310)` presets, updated `test_spectral_v5_repo.py` and `v4_vs_v5_banding_and_directneg_benchmark.json`, re-rendered 45.7 MP SOOC proofs (`docs/images/v6-2383-lad-fix-compare.jpg`), and re-verified 4 full-system `z8-qemu` live sessions (`docs/images/v6-z8-qemu-live-v52-compare.jpg`, `z8_qemu_v52_live_telemetry.json`, `max_dR = +196.0 ADU`, `panics = 0`, `z8_unk = 0`, `physical_camera_verified = false`).

## [`v3.2.3`] - 2026-12-13

### Added & Verified
- **Full-System `z8-qemu` (QEMU 11.1.1) Real-Machine Live-View Proof for Halation V5.2 + NegGrain V2 (`docs/images/v6-z8-qemu-live-v52-compare.jpg`, `z8-firmware/halation-v5/z8_qemu_v52_live_telemetry.json`)**:
  - Verified compiled-in V5.2 firmware (`SweetSourFox/fenestra-z8` `v71.7-r31-halation-v5.2`, `Build ID 0x4f732c06`, `physical_camera_verified = false`) across 4 full-system live sessions (`veggie_v62_hal_off`, `veggie_v62_hal_v52`, `tainan_v62_hal_v52`, `veggie_v62_2383_hal_v52`): `lut_active=true`, `z8_unknown_io_count=0`, `panics=0`, `err_nz=false`, live `max_dR = +125.0 ADU`, `p995_dR = +50.0 ADU`, `deep_sky_mean_abs_dR = 3.62 ADU`.
- **README & Quick-Start Modernization**:
  - Updated [`README.md`](README.md) and [`README.zh-CN.md`](README.zh-CN.md) to reflect V5 / V5.2 / NegGrain V2 paths, `36`-test pytest suite, current tool paths, and companion firmware release link `v71.7-r31-halation-v5.2`.

## [`v3.2.2`] - 2026-12-12

### Added & Fixed
- **Real-Film Optical PSF Calibration — Halation V5.2 (`z8-firmware/halation-v5/z8_halation_v5.h`)**:
  - **Tight 3-Scale Empirical CineStill 800T PSF**: Measured empirical 35mm CineStill 800T optical backscatter profiles (`50%` half-max `0.65%W – 1.85%W`, `<10%` by `2.8% – 4.1%W`, `0%` by `~5%W`). Recalibrated V5.2 from `r2=3U, r3=6U` (`3×` too wide) to tight `r1=1U, r2=2U, r3=2U`, `wr_p0 = {124, 108, 24}`, raised super-white threshold to `knee_sup_r = 53000U` (`~sRGB 234`, `sup_boost_r = {0, 155k, 255k, 350k}`, `k_lvl[2] = 1260U`), and dialed DIR veil inhibition to gentle optical compensation (`dir_b_q8 <= 136/256`, `dir_g_q8 = 39% * dir_b`).
  - **Verified Quantitative Fit (`4K PSF`, `45.7 MP SOOC`)**:
    - `4K` synthetic warm bulb (`r=1.75%W`): `peak = 131.0 ADU`, **`50% @ 0.90%W`**, **`10% @ 2.70%W`**, **`6%W far = 0.00 ADU`**; `4K` knife-edge: `50% @ 0.75%W`, `10% @ 2.25%W`.
    - `veggie_galaxy` circled lights (`p999` dark dR): tightened from V5.1 blowout to clean localized halation (`+125 / +128 / +157 / +139 ADU`, `5_ref_red_neon = +85 ADU`); `8×8 px` 4K micro-light retains `max_dR = 57.0 ADU`.
    - *Tainan Night* circled streetlamp `(5116, 1588)` `r=70 px`: `HalV5.2 R-B = +10.0 ADU`, `DirectNeg OUT R-B = +15.5 ADU`; cobalt-blue sign `B_shift = +0.18 ADU`; `max_step = 1.0 ADU` (`shadow_inversions = 0`), `flat sRGB 180 = [0, 0, 0]`, `pure_blue = [0, 0, 0]`.

## [`v3.2.1`] - 2026-12-12

### Added & Fixed
- **Halation V5.1 Hotfix (`z8-firmware/halation-v5/z8_halation_v5.h`) — Cool-White 6000K Streetlamp Crimson TIR & Blue LED Sign Preservation**:
  - **Root-Cause Fix for Missing Red Halation Around Cool-White Streetlamps**: Cool-white 6000K LED streetlamps (`tainan_street` `(5116, 1588)`) cast a strong camera-lens blue flare veil (`B - R ≈ +45 to +59 ADU`) that masked purely additive red halation. Added point-contrast- (`add_r > 2 * amb_r`) and neutral-veil-gated (`lb < 4 * lg`) **Red→Blue/Green DIR interimage inhibition** (`dir_b_q8 <= 176/256`, `dir_g_q8 = 0.55 * dir_b_q8`) paired with tightened `CS800T` green scatter (`gain_g_q8 = 40`, `rg_bleed_q8 = 8`) and `340,000U` cubic super-white flux recovery (`wr_p0 = {120, 104, 32}`, `r2 = 3U`).
  - **Verified on 45.7 MP *Tainan Night* & *Veggie Galaxy***:
    - Tainan circled streetlamp `(5116, 1588)` at `r=70 px`: switches from cold blue veil to genuine crimson halo (`HalV5.1 R-B = +44.5 ADU`, `DirectNeg OUT R-B = +57.2 ADU`; `r=90 px`: `OUT R-B = +29.0 ADU`).
    - Saturated cobalt-blue `"上琳媽媽"` LED sign (`lb >= 4*lg`): `veil_w = 0`, preserving pure blue (`B_shift = +0.32 ADU`).
    - Smooth gray ramp improves further to `max_step_adu = 1.0 ADU`, `shadow_inversions = 0`; `4K 8×8` micro-light achieves `41.0 ADU` max (`30.60 ADU` mean); `veggie_galaxy` circled lights bloom `+134 / +144 / +184 / +159 ADU` (`p999`).

## [`v3.2.0`] - 2026-12-12

### Added & Fixed
- **Point-Source Super-White TIR Halation V5 (`z8-firmware/halation-v5/z8_halation_v5.h`)**:
  - Upgraded asymmetric Red grid (`480×320`, `2.1×` finer block area within `512 KiB`) with **peak-preserving sparse point-source downsampling** + **3-regime cubic super-white flux recovery (`sRGB 228–255`)** and bimodal film TIR + multi-bounce PSF (`wr_p0 = {108, 96, 52}`).
  - Eliminates micro-light dilution and clipped highlight halation dropouts: `8×8 px` 4K point light increases `5.0 → 39.0 ADU` max (`1.17 → 16.98 ADU` mean); `veggie_galaxy` streetlamp `+24 → +89 ADU`, micro fairy-light orb `+14 → +84 ADU`, clipped window fixtures `+53 → +119 ADU` & `+44 → +104 ADU`.
  - Preserves `[0.0, 0.0, 0.0] ADU` flat-field cancellation (`sRGB 180`), `100%` Blue block, `>99%` Cyan red rejection, `max_step = 2.0 ADU` (`shadow_inversions = 0`), and bit-exact x86_64 == AArch64 parity.
- **Shadow-Weighted Color Negative Film Grain V2 (`z8-firmware/film-grain-v2/z8_film_grain_v2.h`)**:
  - Replaces flat-to-highlight linear grain (`~6.8 ADU` in `Y=170..220`) with a monotonic **shadow-weighted envelope** (`5.88 ADU` at `Y=20–65` vs `0.51 ADU` at `Y=170–240`, **`11.49×` shadow/highlight ratio**), prime `83×83` per-tile hash anti-tiling, and shadow-only CMY dye chroma (`Y < 160`).
- **Verification & Proofs (`docs/images/v6-*`, `z8-firmware/film-grain-v2/test_v6_optics_repo.py`)**:
  - Verified with 8 full-res 45.7 MP ARM64 SOOC renders (`physical_camera_verified = false`) and 3 visual proof sheets.

## [`v3.1.0`] - 2026-12-12

### Added & Fixed
- **V5 Anti-Banding 38-Band Spectral Film & Direct-Negative Suite (`presets/spectral-film-v5/`) — 17 Presets**:
  - **Root-Cause Color Banding Elimination**: Fixed Kodak `2383` out-of-gamut `x^0.26` singularity via smooth C-infinity linear-gamut soft compression (`margin=0.018, soft_floor=0.0055`), cutting `blue_to_white_sky` (`23.43 → 2.54 ADU`), `pure_blue` (`22.02 → 0.95 ADU`), and `neon_red_to_blk_sat` (`7.75 → 0.47 ADU`); added adaptive shadow Tikhonov regularization to eliminate deep-red Jakob–Hanika IR metamer flips (`Vision3_250D_DirectNeg` `red_neon`: `6.59 → 1.91 ADU`).
  - **Direct-Out Original Negative Suite (`presets-direct-negative/`)**: 5 presets (`CS800T Night/Day`, `Vision3 500T 5219 Night/Day`, `Vision3 250D 5207`) bypassing `2383` print contrast/cast to recover open negative shadow latitude (`2.93×–4.34×` higher shadow luma at `sRGB 0.20`: `0.254–0.346` vs `0.059–0.118`).
- **Continuous Non-Clipped Optical Halation V4 (`z8-firmware/halation-v4/`)**:
  - Replaced V3's shadow-inverting piecewise LUT (`10.0 ADU` inversion between `sRGB 10 → 11`) with monotonic BT.601 LUT + delta-additive YCbCr output + 4×4 Bayer sub-LSB dithering (`v4_arm64 max_step_adu = 3.0 ADU`, `shadow_inversions = 0`).
  - Added continuous non-clipped linear optical scatter across `sRGB 130–255` (`+7.45` @ `150`, `+10.67` @ `175`, `+13.89` @ `200`, `+38.45 ADU` @ `255`) with 100% flat-field ambient cancellation (`[0.0, 0.0, 0.0] ADU` at uniform `sRGB 180`), `100%` Blue rejection, and bit-exact x86_64 == AArch64 parity.
- **Verification & Visual Proofs (`docs/images/v5-*`, `test_spectral_v5_repo.py`)**:
  - Verified with full-res 45.7 MP ARM64 SOOC renders, two `z8-qemu` live sessions (`cs800t_v5_2383_live`, `cs800t_v5_directneg_live`), and 4 visual proof sheets (`physical_camera_verified = false`).

## [`v3.0.0`] - 2026-12-12

### Added
- **V4 Published-Datasheet 38-Band (`380–750 nm`) Spectral Film Suite (`presets/spectral-film-v4/`) — 7 Stocks / 15 Presets + Audit (`datasheet_audit_v3_vs_v4.json`)**:
  - Upgraded from V3 analytic Gaussians to **exact tabulated official manufacturer curves** (`datasheet_curves.py`, PCHIP-interpolated Status M/A H&D + tabulated `log_sensitivity` + differential CMY dyes + `d_min_sd`):
    - **Kodak Vision3 500T 5219 (`H-1-5219t`)**, **CineStill 800T** (`5219` C-41 CD-4 cross-process transform), **Kodak Vision3 250D 5207 (`H-1-5207t`, fixed `stops → log10(H)`)**, **Kodak Gold 200 (`E-7022`)** (`FWHM 32.1/30.6 nm` R/G sensitivity + `0.0125 OD` C-41 dye fit to `d_ref_sd`), **Kodak Portra 400 (`E-4050`)** (`Dspan_B = 2.18` latitude + `0.0136 OD` C-41 dye fit), and **Kodak Vision Color Print 2383 (`H-1-2383t`)** (`693.7/549.4/468.2 nm` sensitivity, `gamma 4.45/3.89/4.40`).
    - **ORWO Wolfen NC500**: Digitized directly from InovisCoat GmbH official `Data_sheet_Wolfen_NC500.pdf` Status M C-41 curves (`Dmin [0.327, 0.566, 0.986]`, `Dspan ~ 1.30`, `125 µm` grey triacetate base).
    - **Harman Phoenix II 200**: Recalibrated contrast/latitude to match Harman's smoother Phoenix II C-41 datasheet profile + unmasked pale-purple base.
  - **Optical Taking-Lens UV Filtration (`T_LENS_UV`, 415 nm)**: Eliminates Jakob–Hanika's `380–405 nm` quadratic reflectance bounce on extreme saturated red neon (`[1.0, 0.10, 0.05] → [0.858, 0.000, 0.014]` pure crimson without magenta cast).
  - **15 Prebuilt `33³ .cube` + OKLab `.NP3 (0310)` Presets**: `0–3` curve flips, `2.60–4.07` median ΔE00 (`2.32–4.04` skin), `embedded_cube_c_compatible = true`.
  - **Clean-Room Self-Tests (`presets/spectral-film-v4/test_spectral_v4_repo.py`)** + curated bilingual visual proof sheets (`docs/images/v4-*`, `v3-vs-v4-*`).

## [`v2.0.0`] - 2026-12-12

### Added
- **V3 36-Band Physical Spectral Film Suite (`presets/spectral-film-v3/`) — 7 Stocks / 15 Presets**:
  - Stocks: `CineStill 800T` (`Night` & `Day`), `Kodak Vision3 500T 5219` (`Night` & `Day`), `Kodak Vision3 250D 5207`, `Kodak Gold 200`, `Kodak Portra 400`, `ORWO Wolfen NC500`, and `Harman Phoenix II 200`, plus 3 Cinema-Shoulder variants (`presets-cinema/`) and 3 narrow-band RGB LED Scanner (`455/525/630 nm`) variants (`presets-scanner/`).
  - **Carey Lea Silver Yellow Filter Pre-Filtration (496 nm)** attenuating 440 nm blue cross-talk to `0.64%` (`< 2%`) on Kodak/ORWO stocks (`6%` leak on experimental Harman Phoenix II).
  - **Hanson (1950) Exposure-Dependent Colored Masking Couplers** (`mask_consume = 0.82` for Kodak orange mask, `0.48` for ORWO light tan, `0.0` for unmasked Phoenix II), improving high-saturation chroma & OKLab `.NP3` skin fidelity (`1.43–3.36` median ΔE00).
  - **Midtone-Preserving Inverse-Display Highlight Headroom Expansion** (`0.18 → 0.18`, `1.0 → 1.523`, `+3.08 EV` above middle gray).
  - **OKLab-Weighted Regularized `.NP3` (`0310`) Profiles**: `[1.0, 1.8, 1.8]` OKLab chroma weighting with `reg_curve = 3.2`, achieving `0–3` curve flips and `2.51–3.74` median ΔE00 across all 15 `.NP3` files.
- **Clean-Room MIT V3 Dual-Channel Spectral Red Halation Reference (`z8-firmware/halation-v3/`)**:
  - `z8_halation_v3.h`, `z8_halation_v3.c`, and freestanding AArch64 `z8_arm64_sooc_runner_v3.c`.
  - Independent Red-Emulsion (`0.922R + 0.078G`, knee `36000`) & Green-Emulsion (`0.180R + 0.820G`, knee `46000`) back-reflection drivers, exact center-aligned X/Y bilinear upsampling, and log-exposure highlight shoulder attenuation.
  - Verified bit-exact across x86_64 and AArch64 `qemu-aarch64`: `100%` false-halo suppression on pure blue, `99.77%` red-channel rejection on cyan, and `+33.68 ADU` crimson halation recovery on pure red neon (`15.5×` over V2).
- **Empirical 1D Wiener NPS Film Grain Synthesizer (`z8-firmware/tools/build_stock_zfg1_grain.py`)** + extracted 7-stock spectral NPS report (`presets/spectral-film-v3/grain/film_grain_nps_report.json`).
- **Full-Resolution (45.7 MP) CC BY 4.0 Nikon Z 8 Night Neon Proofs & Bilingual Visual Docs**:
  - English homepage `README.md` + Simplified Chinese `README.zh-CN.md` with 1:1 native-pixel crops (`Veggie Galaxy` `8256×5504` & `Tainan Street` `8234×5490`), 6-bar spectral proof, and all-9 grid.

## [`v1.0.0`] - 2026-12-11

### Added
- Camera-agnostic 3D LUT Color Calibrator (`17³ / 33³ / 65³ .cube`), 100% offline 6-tab Web UI (`calibrator/gui_server.py`), and `calibrator/np3_format.py` Universal Nikon Flexible Color `.NP3` (`0310`) engine.
- Clean-room MIT CineStill 800T Open Preset (`presets/cinestill-800t/`).
- Standalone MIT Nikon Z8 companion card/attribution tools (`z8-firmware/tools/`).
