# Open Camera Color Studio

**English** | [简体中文](README.zh-CN.md) · [Physical Film Pairing Guide (`LUT ↔ Halation ↔ Grain`)](docs/film-stock-pairing-guide.md) · [Commercial Photography Permission (`EXCEPTIONS.md`)](EXCEPTIONS.md) · [Changelog (`v3.5.0`)](CHANGELOG.md) · [Z8 Companion Fork (`fenestra-z8`)](https://github.com/SweetSourFox/fenestra-z8)

[![License: CC BY-NC-SA 4.0 + EXCEPTIONS.md](https://img.shields.io/badge/License-CC_BY--NC--SA_4.0_%2B_EXCEPTIONS.md-blue.svg)](LICENSE)
[![Release](https://img.shields.io/badge/Release-v3.5.0-brightgreen.svg)](CHANGELOG.md)
[![Spectral Film V5](https://img.shields.io/badge/Spectral_Film_V5-Anti--Banding_%2B_Direct--Negative-orange.svg)](presets/spectral-film-v5/)
[![Halation V6](https://img.shields.io/badge/Z8_Halation_V6.7-5.38x_Still_%2B_High--ISO_LV_%2B_Z8_HIL_Verified-red.svg)](z8-firmware/halation-v6/)
[![Grain V2](https://img.shields.io/badge/Z8_Film_Grain_V2-Shadow--Weighted_11.5x-blue.svg)](z8-firmware/film-grain-v2/)
[![Stock Nikon EXPEED 7](https://img.shields.io/badge/Nikon_.NP3_(0310)-Zero_Firmware_Mod-purple.svg)](presets/spectral-film-v5/presets/)

**Clean-Room Cross-Camera 3D LUT Color Calibrator, Universal Nikon Flexible Color `.NP3` (`0310`) Studio, V5 Anti-Banding 38-Band Spectral Film + Direct-Negative Suite (17 Presets), Dual-Profile Optical Halation V6.7 (`z8_halation_v6.h`, NEON + 2/3-Core SMP, Physical Z8 Verified), and Shadow-Weighted Negative Film Grain V2 (`z8_film_grain_v2.h`) — Licensed under `CC BY-NC-SA 4.0` + [`EXCEPTIONS.md`](EXCEPTIONS.md) (Commercial Photography & Color Grading Explicitly Permitted)**

> **Physical Hardware Status (`physical_camera_verified = true`)**: Companion Z8 firmware integration ([`SweetSourFox/fenestra-z8`](https://github.com/SweetSourFox/fenestra-z8) `v71.7-r31-halation-v6.7`, `Build ID 0x99196148` production / `0xa53add0d` Mode 2 HIL overlay) passed full **physical Nikon Z8 Hardware-in-the-Loop verification** (58+ min continuous operation, `0` watchdog reboots, `selftest-ro` `9/9 PASS`, `v67-stabperf-gate` `10/10 PASS`, 9× 45.7 MP RAW+JPEG bursts with `quarantine_cnt = 0` & `smp_helpers_online = 2`, and post-burst dual-core `RedHalation L2 + 3D LUT + Grain 3` AF soak `8/8 PASS`), alongside all 6 automated `qemu-aarch64` / Unicorn / `z8-qemu` gates.
>
> **Zero Firmware Modification Required for Stock Cameras** — Copy any `.NP3` (`0310`) file directly onto an SD/CFexpress card (`NIKON/CUSTOMPC/`) for stock Nikon EXPEED 7 cameras (`Z6III`, `Z8 C3.00+`, `Z9 C5.10+`, `Zf C2.00+`, `Z50II`, `Z5II`, `ZR`) and **Nikon NX Studio 1.7.0+**, or load any `33³ .cube` 3D LUT into DaVinci Resolve, Lightroom, Capture One, or any camera LUT monitor. *(When copying `.cube` LUTs to a Z8 companion card, keep filename stems `<= 26` characters and verify card integrity via [`z8-firmware/tools/verify_z8_card.py`](z8-firmware/tools/verify_z8_card.py).)*

---

## Visual Showcase & Physical Verification (`v3.5.0`)

### 00. What's New in V6.7 StabPerf + V6.6 Recalibration (`v3.5.0`): `5.38×` Zero-Diff 45.7 MP Still, High-ISO LiveView (`EVF b=6`) & Physical Z8 HIL Sign-Off

0. **Dual Explicitly Labeled CS800T Optical Halation Profiles (`z8-firmware/halation-v6/z8_halation_v6.h`)**:
   - **CS800T Strict Photoreal (`profile=0`, firmware `style=3` `"Halation Real"` / `"红晕·写实"`)**: Calibrated against our continuous HDR optical oracle ([`p0_halation_physics_oracle.py`](z8-firmware/halation-v6/p0_halation_physics_oracle.py)) using a 4-scale isotropic Sum-of-Gaussians pyramid (`{76, 108, 48, 24}`) + non-negative Fresnel TIR ring + local-contrast source limiter + exposure-domain H&D superposition (`4K bulb r50 = 1.64%W`, `r10 = 3.40%W`, `r06 = 3.74%W`, `far 6%W = 1.0 ADU`). Cuts *Tainan Night* cobalt-blue sign spill (`mean dR`: `61.81 → 36.02 ADU`) while recovering crimson halation around the 6000K streetlamp (`r70 R-B = +13.5 ADU`).
   - **CS800T Cinematic Aura (`profile=2`, firmware `style=4` `"Halation Aura"` / `"红晕·电影"`)**: Monotonic exponential 4-scale tail (`{56, 88, 68, 44}`, `r2/r3 = 3/3` still) for glowing night-fixture skirts (`4K bulb r50 = 1.78%W`, `r10 = 3.69%W`, `r06 = 6.15%W`, `far 6%W = 4.00 ADU`; Tainan `r70 R-B = +16.0 ADU`; `veggie` mid-window sign `max_dR`: `33.0 → 45.0 ADU`) with clean dark skies (`1.626 ADU` vs `4.435` flat shelf), `flat_wall_interior_dR = 0.0`, and pure-blue rejection (`ring dR = 0.0`).
   - **Harman Phoenix II Amber (`profile=1`)** preserved; **P3 Classic C-41 micro-halation** is explicitly **deferred** to a future cycle.
1. **V6.1 $C^\infty$ Smooth DIR Continuity + V6.2 LiveView Fast Path (`3.31×–3.52×` Over V6.1)**:
   - Replaced V6.0 binary DIR cutoffs (`add_r > 2*amb_r`, `dh_r > 256`), `ex_r < 32` truncation, `<< 2` 4-ADU step shifts, and Bayer underflow below source pixels with smooth rational quadratic multiplicative DIR (`dh2 / (dh2 + 1200)`) and noise-floor-regularized `veil_w` — eliminating all cookie-cutter contours on Tainan roads/walls/skies and Veggie jersey barriers (`radial_continuity dark_night max_step = (3.5, 1.75, 2.0)` Strict / `(3.25, 2.0, 2.0)` Aura; `blue_wall = (3.5, 1.5, 2.5)` / `(3.25, 1.5, 3.25)`).
   - Fixed-point integer NEON kernels (`z8_halation_v6_kernels.h`: `0` FP arithmetic ops, `0` Q-spills including `stur`/`ldur` & `[x29]` via `HZ6_COLD_PA`, `0` `.data`/`.bss`, `500,336 B` workspace, `0` UB via `bayer_val * 8`, `__asm__ volatile` `ld1` passing 60/60 `0-diff` on both `clang-21 -Os` and `aarch64-gcc -O2`):
     - **V6.6 Physical 3-Tier Recalibration + V6.7 45.7 MP Still NV16 (`100% 0-diff` across all 11 golden still planes vs V6.6, `qemu-aarch64` TCG)**: 3-core JPEG SMP + Stage 1 dark pruning & RGB memo + Stage 2 NEON `hz6_mix_2scale_g_row_v6` + Stage 3 8-wide NEON `dark + dir` (dual cyan-shadow `B > G` & `B > R + 60` `veil_tab` guard) + linear midtones cut *Veggie Galaxy* `8256×5504` Strict to **`893.78 ms` (`5.38×` vs V6.1, 1T `2321.09 ms`)**, Aura to **`1008.44 ms` (`5.58×` vs V6.1, 1T `2728.67 ms`)**, and *Tainan* `8232×5490` to **`872.38 ms` (1T `2320.28 ms`)**.
     - **`1024×682` LCD NV12 (`qemu-aarch64` TCG)**: Compile-time `1.6 KiB` `g_v6_lv_dhu_dark` (`0.00 ms` `S3prep`) + high-ISO `y_span <= 56` fast path + odd-height tail-row guard cut Strict to **`26.40 ms` (`4.01×` vs V6.1)** and Aura to **`24.63 ms` (`5.00×` vs V6.1)** (`32%–42%` speedup on ISO 12800 noisy scenes, `PSNR 55.5–57.5 dB`).
     - **`1280×856` EVF NV12 (`qemu-aarch64` TCG)**: Even block alignment **`b = 6`** (`214×143`, `-30%` grid, zero split quads / odd-row fallbacks) cuts Strict to **`32.21 ms` (`5.30×` vs V6.1)** and Aura to **`37.87 ms` (`5.10×` vs V6.1)** (`PSNR 51.3–53.0 dB`).
   - **Physical Nikon Z8 HIL Sign-Off + Full-System `z8-qemu` Telemetry (`physical_camera_verified = true`, [`z8_qemu_v6_live_telemetry.json`](z8-firmware/halation-v6/z8_qemu_v6_live_telemetry.json))**: Verified on companion V6.7 StabPerf firmware `5a494ad3...` (`Build ID 0x99196148` production / `0xa53add0d` Mode 2 HIL overlay, [`fenestra-z8`](https://github.com/SweetSourFox/fenestra-z8)) on physical Nikon Z8 hardware (`58+ min` continuous soak `0` watchdog reboots, `selftest-ro` `9/9 PASS`, `v67-stabperf-gate` `10/10 PASS`, 9× 45.7 MP RAW+JPEG bursts `quarantine_cnt = 0`, `smp_helpers_online = 2`, `err_nz = false`) as well as all 6 automated `z8-qemu` / Unicorn / host gates (`45,705,600` 14-bit NEF Bayer samples `0-diff`).
   - **Firmware Integrity Tools Added**: Offline SD card layout/LUT validator ([`verify_z8_card.py`](z8-firmware/tools/verify_z8_card.py)) and whole-image 81.8 MB byte-attribution auditor ([`audit_z8_full_attribution.py`](z8-firmware/tools/audit_z8_full_attribution.py)).

| Continuous HDR Physics Oracle Reference (`p0_halation_physics_oracle.py`) |
| :---: |
| ![V6 P0 Continuous HDR Optical Oracle](docs/images/v7-p0-hdr-oracle-reference.jpg) |
| **45.7 MP ARM64 SOOC Comparison: V5.2 vs V6 `CS800T Strict Photoreal` vs V6 `CS800T Cinematic Aura`** |
| ![V6 45.7MP Strict vs Aura vs V5.2](docs/images/v7-halation-v6-strict-vs-aura-vs-v52-45mp.jpg) |
| **Full-System `z8-qemu` (QEMU 11.1.1) + Physical Nikon Z8 HIL Sign-Off (`z8_unk=0`, `panics=0`, `physical_camera_verified=true`)** |
| ![z8-qemu V6 Dual-Profile Live Proof](docs/images/v7-z8-qemu-live-v6-compare.jpg) |

### Quick-Reference Film Pairing (LUT ↔ Halation ↔ Grain)

For physically authentic SOOC film results (full table covering all V5 presets + Fuji/B&W LUTs + exposure/HDR notes in [`docs/film-stock-pairing-guide.md`](docs/film-stock-pairing-guide.md)):

| Film Stock / `.cube` Preset Family | Recommended Halation (`HDF Style` + Level) | Grain (`Strength / Size / Sharpness`) | Physical Note |
| :--- | :--- | :---: | :--- |
| **CineStill 800T Night** (`CS800T_Night_*_33.cube`) | **`Halation Real`** + **`Medium`** *(or `Halation Aura` for stylized tails)* | **`3–4` / `Medium` / `Sharp`** | No Remjet backing → real crimson backscatter (`0.65%–1.85%W`); `ARM Only` uses 11.5× shadow-weighted NegGrain V2. |
| **CineStill 800T Day** (`CS800T_Day_*_33.cube`) | **`Halation Real`** + **`Weak`** | **`3` / `Medium` / `Sharp`** | Subtle backlit rim halation without blooming bright skies. |
| **Harman Phoenix II 200** (`Harman_Phoenix_II_V5_33.cube`) | **`Halation Real`** + **`Weak`** (day) / **`Medium`** (night) | **`4–5` / `Medium` or `Large` / `Sharp`** | Clear base lacks anti-halation dye layer; coarser classic crystals. |
| **Kodak Vision3 500T / 250D** & **Fuji Eterna** | **`Off`** *(optional lens filter: `Black Mist Weak`)* | **`2–3` / `Small–Medium` / `Sharp`** | **Remjet carbon backing absorbs >99% reflection — zero real red halation.** |
| **Kodak Portra 400 / Gold 200 / Fuji Pro 400H** | **`Off`** | **`1–3` / `Small` (`Gold`: `Small–Med`) / `Sharp`** | C-41 dye anti-halation layer; Portra 400 is finest-grain (`1–2 / Small`). |
| **ORWO Wolfen NC500** (`ORWO_NC500_V5_33.cube`) | **`Off`** | **`4` / `Medium` / `Sharp`** | Vintage cine-derived coarse emulsion with anti-halation dye layer. |
| **Fuji E-6 Slides & ACROS 100** | **`Off`** | **`Off–2` / `Small` / `Sharp`** | Reversal & Super Fine-Σ monochrome films have ultra-fine grain and zero color halation. |

---

### 0. V6.2 / `v3.2.4`: Kodak 2383 Official LAD Fix, Halation V5.2, NegGrain V2 & `z8-qemu` Live Proof

0. **Kodak `2383` Print Shadow-Crush Fix (`v3.2.4`, [`presets/spectral-film-v5/spectral_film_engine_v5.py`](presets/spectral-film-v5/spectral_film_engine_v5.py))**:
   - **Root Cause Found**: Prior V5 builds had `KODAK_2383_PRINT_AIM = [1.56, 1.52, 1.48]` (1.6 EV darker than official Kodak `H-1-2383t` **`LAD = [1.09, 1.06, 1.03]`**), compounded by `surround_gamma_comp = 1.74–1.78` on already display-referred sRGB input and missing theatrical projection flare — crushing `sRGB 0.00–0.20` shadows down into `ADU 10–15` (`Tainan Night` dark facade `11.8 ADU`).
   - **Official `LAD = [1.09, 1.06, 1.03]` + `0.35%` Projection Flare Calibration**: Restores authentic 35mm theatrical contrast (`sRGB 0.20 -> 0.184–0.225` vs crushed `0.059–0.118`; *Tainan Night* dark facade ROI `11.8 -> 28.1 ADU` `2.38×`; *Veggie Galaxy* brick/foliage `61.7 -> 73.4 ADU`) while keeping Direct-Negative scans (`0.254–0.346`) distinctly more open (`1.37×–1.59×`).
   - **Rebuilt All 17 `.cube` + `.NP3` Presets**: Every rebuilt `33³ .cube` & OKLab `.NP3 (0310)` passes `embedded_cube_c_compatible = true`, smooth ramps (`<= 4.8 ADU/step`, `0` primary reversals), and all `36/36` pytest checks.

| Kodak `2383` Print Before vs After Official `H-1-2383t` LAD Fix (`45.7 MP ARM64 SOOC`: Old `LAD=1.56` vs Fixed `LAD=1.09` vs `DirectNeg`) |
| :---: |
| ![Kodak 2383 Official LAD Fix 45.7 MP Compare](docs/images/v6-2383-lad-fix-compare.jpg) |

1. **V5.2 Real-Film PSF-Calibrated TIR & Gentle Veil DIR Halation (`z8-firmware/halation-v5/z8_halation_v5.h`)**:
   - **Calibrated to Empirical 35mm CineStill 800T Backscatter (`50% @ 0.90%W`, `10% @ 2.70%W`, `6%W = 0.00 ADU`)**: Replaces V5.1's wider `3×` fog spread (`r2=3U, r3=6U`) with a tight 3-scale optical pyramid (`r1=1U, r2=2U, r3=2U`, `wr_p0 = {124, 108, 24}`), specular-selective `knee_sup_r = 53000U` (`~sRGB 234`), and gentle neutral-veil DIR inhibition (`dir_b_q8 <= 136/256`). Eliminates red wash over walls/foliage while preserving punchy halos on bright specular sources.
   - **Verified on 4K PSF Benchmarks & Full-Res 45.7 MP Scenes**: An `8×8 px` micro-bulb on 4K hits **`max_dR = 57.0 ADU`** (`27.43 ADU` mean); `veggie_galaxy` lights tighten to crisp localized crimson (`+125 / +128 / +157 / +139 ADU` `p999`, `5_ref_red_neon = +85 ADU`); Tainan cool-white LED streetlamp `(5116,1588)` shows natural crimson TIR (`r=70 px`: `HalV5.2 R-B = +10.0 ADU`, `DirectNeg OUT R-B = +15.5 ADU`); cobalt-blue sign `B_shift = +0.18 ADU`; smooth gray ramp `max_step = 1.0 ADU` (`shadow_inversions = 0`); `flat sRGB 180` = **`[0.0, 0.0, 0.0] ADU`**; pure Blue = **`[0.0, 0.0, 0.0]`**.

2. **V2 Shadow-Weighted Color Negative Film Grain (`z8-firmware/film-grain-v2/z8_film_grain_v2.h`)**:
   - **Fixes Inverted Digital-Like Highlight Grain**: Real color negatives exhibit prominent granularity in **thin underexposed shadows** (amplified by scanner/print gain) and smooth, visually masked dye clouds in **dense highlights** — the opposite of stock `ZFG1` linear grain (`~6.8 ADU` even in `Y=170..220` highlights).
   - **Measured Luminance Profile (`str=4, sz=2`)**: Shadow (`Y=20–65`) mean `std = 5.88 ADU` vs Highlight (`Y=170–240`) **`0.51 ADU`** (**`11.49×` shadow-to-highlight ratio**), with prime `83×83` per-tile anti-tiling and shadow-only CMY dye chroma (`Y < 160`).

| `veggie_galaxy` Full-Frame Upgrade: V5 (`HalV4 + Stock ZFG1`) vs V6.2 (`HalV5.2 Tight PSF + Shadow-Weighted NegGrain V2`) |
| :---: |
| ![V6 Full-Frame veggie_galaxy Before vs After](docs/images/v6-veggie-galaxy-fullframe-compare.jpg) |
| **1:1 Crops of All 4 VeggieGalaxy Lights + Tainan Cool-White Streetlamp + Cobalt-Blue Sign Control** |
| ![Halation V5.2 Lights 1:1 Proof](docs/images/v6-four-circled-lights-halation-proof.jpg) |
| **Color Negative Grain Luminance Curve & 1:1 Shadow vs Bright Barrier Crops (`11.49×` Shadow/Highlight Ratio)** |
| ![NegGrain V2 Shadow vs Highlight Proof](docs/images/v6-shadow-weighted-grain-v2-proof.jpg) |
| **Full-System `z8-qemu` (QEMU 11.1.1, Firmware Build `0x4f732c06`) 4-Session Live-View Real-Machine Proof (`z8_unk=0`, `panics=0`, [`z8_qemu_v52_live_telemetry.json`](z8-firmware/halation-v5/z8_qemu_v52_live_telemetry.json))** |
| ![Full-System z8-qemu V5.2 Live-View Proof](docs/images/v6-z8-qemu-live-v52-compare.jpg) |

- **Full-System `z8-qemu` Live-View Real-Machine Telemetry (`physical_camera_verified = false`)**: Verified in companion firmware [`SweetSourFox/fenestra-z8` (`v71.7-r31-halation-v5.2`)](https://github.com/SweetSourFox/fenestra-z8/releases/tag/v71.7-r31-halation-v5.2) across 4 live sessions with the rebuilt `LAD=1.09` 2383 & DirectNeg LUTs (`veggie_v62_hal_off` `18/16`, `veggie_v62_hal_v52` `4/3` with `max_dR = +196.0 ADU`, `p995_dR = +51.0 ADU`, `deep_sky_mean_abs_dR = 3.51 ADU`, `tainan_v62_hal_v52` `3/3` with cobalt-blue preserved, and `veggie_v62_2383_hal_v52` `4/3` with recovered brick/foliage shadows, all `z8_unknown_io_count = 0`, `panics = 0`, `err_nz = false`), plus ARM64 vs host bit-exact parity (`Y=True, UV=True`) and `0.221 s` `1024×682` LiveView runtime under QEMU TCG.

---

### 0A. V5 (`v3.1.0`): Banding Elimination, Continuous Halation V4 & Direct-Negative Suite (`presets/spectral-film-v5/`)

1. **Root-Cause Color Banding (`色彩断层`) Forensics & Elimination (`presets/spectral-film-v5/`)**:
   - **Fixed Kodak `2383` Out-of-Gamut `x^0.26` Singularity**: V4 hard-clamped negative linear sRGB projections (`lin_raw < 0`) at `1e-12` before `(.)^(1/1.74) → sRGB`, producing infinite derivatives (`+9.17` to `+23.43 ADU` steps). V5 inserts C-infinity log-sum-exp linear-gamut soft compression + positive floor (`margin=0.018, soft_floor=0.0055`), cutting `blue_to_white_sky` from **`23.43 → 2.54 ADU`** (`9.2×`), `pure_blue` from **`22.02 → 0.95 ADU`** (`23.1×`), and `neon_red_to_blk_sat` from **`7.75 → 0.47 ADU`** (`16.3×`).
   - **Fixed Shadow Jakob–Hanika IR Metamerism**: Adaptive shadow Tikhonov regularization (`reg_vec = 2e-6 * exp(-y_init / 0.025) + 1e-8`) prevents Gauss–Newton IR tail flips on deep dark primaries (`Vision3_250D_DirectNeg` `red_neon`: `6.59 → 1.91 ADU`).
   - **ARM64 4:2:2 NV16 Hardware Pipeline Behavior**: Under `qemu-aarch64` (`z8_arm64_sooc_runner_v4` + stock `jpeg_cube_row_neon`), 4:2:2 `Cr` step quantization across Kodak `2383`'s steep `gamma = 4.45` print slope drops from **`25.00 ADU` (V4+HalV3) → `13.00 ADU` (`V5 2383`) → `4.00 ADU` (`CS800T DirectNeg` & `Kodak Gold 200`)** with **`0`** macro gray shadow inversions (`shadow_inversions_lt_m25 = 0`).

2. **Continuous Non-Clipped Optical Halation V4 (`z8-firmware/halation-v4/z8_halation_v4.h`)**:
   - **Eliminates V3 Shadow Inversion**: Replaces V3's piecewise gamma LUT (`10.0 ADU` inversion between `sRGB 10 → 11`) with a strictly monotonic BT.601 sRGB-to-linear Q16 LUT + delta-additive YCbCr updates + **4×4 Bayer sub-LSB dithering** (`v4_arm64 max_step_adu = 3.0 ADU`, `shadow_inversions = 0`).
   - **Triggers Below Clipping (`sRGB ~130–255`)**: Adds **Regime-1 continuous linear scatter** on top of Regime-2 specular headroom (`+7.45 ADU` @ `150`, **`+10.67 ADU` @ `175`**, `+13.89 ADU` @ `200`, `+20.48 ADU` @ `225`, `+38.45 ADU` @ `255` white edges), while **100% flat-field ambient cancellation** keeps uniform `sRGB 180` frames at **`[0.0, 0.0, 0.0] ADU`** shift with `100%` Blue rejection.

3. **New Direct-Out Original Negative Suite (`presets-direct-negative/`, 5 Presets)**:
   - Bypasses Kodak `2383` theatrical print density/crossover to reproduce unprinted camera negative stock latitude (`CS800T Night/Day`, `Vision3 500T 5219 Night/Day`, `Vision3 250D 5207`) matching neutral narrow-band LED scans (`sRGB 0.20` shadow luminance **`0.254–0.346`**, remaining `1.37×–1.59×` more open than `v3.2.4` corrected `2383` `0.184–0.225`).

| V4+HalV3 vs V5+HalV4 Anti-Banding Proof (ARM64 NV16 Ramps + Real 45.7 MP Backlit Foliage/Sky Edge) |
| :---: |
| ![V5 Anti-Banding Elimination Proof](docs/images/v5-banding-elimination-proof.jpg) |
| **Halation V4 Continuous Non-Clipped Exposure Ladder (`sRGB 150..255`), `[0.0, 0.0, 0.0]` Flat-Field Control & 45.7 MP Crops** |
| ![Halation V4 Exposure Ladder Proof](docs/images/v5-halation-v4-exposure-ladder.jpg) |
| **Kodak `2383` Print vs Direct-Out Original Negative (`presets-direct-negative/`, 45.7 MP ARM64 SOOC)** |
| ![V5 2383 Print vs Direct-Negative Compare](docs/images/v5-2383-vs-direct-negative.jpg) |
| **45.7 MP Real Z8 Night/Daylight SOOC Crops + Dual `z8-qemu` Full-System Live Captures (`2383` vs `DirectNeg`)** |
| ![V5 45.7MP SOOC and Live Emulation Showcase](docs/images/v5-real-45mp-sooc-showcase.jpg) |

---

### 0B. V4 (`v3.0.0`): Published Manufacturer Datasheet Audit & 38-Band Engine (`presets/spectral-film-v4/`)
Every self-scan-derived preset was cross-checked and upgraded from V3 synthetic Gaussians (`380–730 nm`) to **exact tabulated official manufacturer datasheets on a 38-band `380–750 nm` optical grid** plus realistic multi-coated lens UV filtration (`T_LENS_UV`, `415 nm`):

- **Kodak `H-1-5219t`, `H-1-5207t`, `E-7022` (Gold 200), `E-4050` (Portra 400), `H-1-2383t` Print**: Fixed V3 `2383` print red sensitivity (`650 nm → 693.7 nm`, `R² = 0.072 → 1.0`) and green spike (`FWHM 50 → 10 nm`), `5219` Cyan dye (`655 → 684.7 nm`), `Gold 200` razor-narrow `FWHM 32/31 nm` sensitivities (`R² = 0.699 → 1.0`), `Portra 400` `Dspan_B = 2.18` latitude & matched `[0.545, 0.553]` skin-tone gamma, and `5207` `stops → log10(H)` H&D unit fix.
- **InovisCoat `WOLFEN NC500` PDF & HARMAN `Phoenix II 200`**: Directly digitized Status M C-41 characteristic curves (`Dmin [0.327, 0.566, 0.986]`, `Dspan ~ 1.30`) and recalibrated `Phoenix II` contrast/latitude to match its smoother C-41 datasheet behavior.
- **Optical Lens UV-Cut (`415 nm`)**: Blocks Jakob–Hanika's `380–405 nm` quadratic reflectance bounce on extreme neon reds, eliminating false magenta cast around bright red tubes (`[1.0, 0.10, 0.05] → [0.858, 0.000, 0.014]` pure crimson).

| Official Published Datasheet Curves (Solid) vs V3 Gaussians (Dashed) |
| :---: |
| ![V4 Datasheet Curves Proof](docs/images/v4-datasheet-curves-proof.png) |
| **V3 vs V4 ColorChecker24 & Neutrals Split Swatches Across All 7 Film Stocks** |
| ![V3 vs V4 ColorChecker Compare](docs/images/v3-vs-v4-colorchecker-compare.png) |
| **45.7 MP ARM64 SOOC 1:1 Night Neon Crops: V3 vs V4 (`CS800T` Crimson Neon & `Phoenix II`)** |
| ![V3 vs V4 Fullres Night Neon Compare](docs/images/v3-vs-v4-fullres-neon-compare.jpg) |
| **45.7 MP ARM64 SOOC Daylight Public Z8 NEFs: V3 vs V4 (`Gold 200`, `Phoenix II`, `Portra 400`, `250D`, `ORWO NC500`)** |
| ![V3 vs V4 Daylight Stocks Compare](docs/images/v3-vs-v4-daylight-stocks-compare.jpg) |

---

### 1. Real 45.7 MP Nikon Z 8 Night Neon — 1:1 Native-Pixel ARM64 SOOC Proofs
Rendered natively in AArch64 (`qemu-aarch64`) on CC BY 4.0 full-resolution Nikon Z 8 night photographs (`8256×5504` *Veggie Galaxy* & `8234×5490` *Tainan Street Traffic*, photo credit: `4300streetcar`). Compare raw NV16 baseline, V1 firmware halation, V3 CS800T Night, V3 Vision3 500T (Remjet intact — zero halation), and V3 Harman Phoenix II:

| *Veggie Galaxy* (`8256×5504`) — Red Neon Bars, Window `darling` Script & Fairy Lights (1:1 Crops) |
| :---: |
| ![Veggie Galaxy 45.7MP 1:1 Neon Crops](docs/images/v3-neon-1to1-crops-veggie-galaxy.jpg) |
| ***Tainan Night* (`8234×5490`) — Cobalt Blue LED Sign Suppression vs Streetlight & Headlight Roll-Off (1:1 Crops)** |
| ![Tainan Street 45.7MP 1:1 Neon Crops](docs/images/v3-neon-1to1-crops-tainan-street.jpg) |

---

### 2. Dual-Channel Spectral Red Halation Physics (`V1 → V2 → V3`)
Real film halation only occurs when unabsorbed **long-wavelength light (580–690 nm)** penetrates the blue-absorbing **Carey Lea yellow filter (~496 nm)** and reflects back at the film base / air interface above the highlight knee — meaning pure blue/cyan signs must **not** trigger false red bleed, while pure red neon must produce deep crimson halation.

![V1 vs V2 vs V3 6-Bar Spectral Halation Proof](docs/images/v3-halation-6bar-spectral-proof.png)

| Kernel Version (ARM64 Bit-Exact) | Pure Blue `dRGB` | Cyan `dRGB` (Red Leak) | Pure Green `dRGB` | Pure Red `dRGB` (Outer `G/R`) | White Core → Skirt `G/R` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **V1 ARM64 (`style=3`)** | `[25.84, 8.63, 0.18]` | `[25.84, 8.63, 0.18]` | `[27.62, 9.73, -0.17]` | `[27.62, 9.73, -0.17]` (`-0.0`) | `0.440 → 0.145` |
| **V2 CS800T (`profile=0`)** | `[0.00, 0.00, 0.00]` | `[0.00, 0.00, 0.00]` | `[0.00, 0.00, 0.00]` | **`[2.17, 0.58, 0.47]`** *(crushed)* | `0.547 → 0.124` |
| **V3 CS800T ARM64 (`style=4`)** | **`[0.00, 0.00, 0.00]`** | **`[0.06, 3.84, 0.14]`** *(99.8% red block)* | **`[0.08, 4.54, -0.07]`** *(green bloom only)* | **`[33.68, 3.70, -0.29]`** (**`0.057`**, `15.5×` recovery) | **`0.578 → 0.227`** |
| **V3 Phoenix II ARM64 (`style=5`)** | **`[0.00, 0.00, 0.00]`** | `[0.10, 5.88, -0.17]` | `[0.03, 6.87, 0.00]` | **`[36.46, 11.92, -0.25]`** (`0.164` amber) | `0.712 → 0.473` |

---

### 3. All 9 V3 36-Band Spectral Film Presets & Empirical 1D Wiener Grain NPS
Each preset models Wyman–Sloan–Shirley CIE 1931 CMFs, Jakob–Hanika nonnegative spectral upsampling (`0.00013` median ΔE00), Carey Lea 496 nm yellow pre-filtration, Richards H&D + 3×3 DIR interlayer matrix, Hanson (1950) exposure-dependent colored masking couplers, and Beer–Lambert dye readout onto Kodak 2383 Print or a `455/525/630 nm` RGB LED scanner:

| All 9 V3 Presets Rendered End-to-End via ARM64 QEMU (`CS800T`, `Vision3 500T/250D`, `Gold 200`, `Portra 400`, `ORWO NC500`, `Phoenix II`) |
| :---: |
| ![All 9 V3 Presets on Veggie Galaxy](docs/images/v3-arm64-all9-veggie-galaxy-grid.jpg) |
| **ColorChecker 24 Swatch Fidelity & Measured 7-Stock Empirical 1D Radial Wiener Grain NPS** |
| ![Spectral Palette and Grain NPS](docs/images/v2-spectral-palette-and-grain-nps.png) |

---

### 4. Offline 6-Tab Web GUI, CIEDE2000 Self-Test & QEMU Firmware Suite

| 6-Tab Offline Web Darkroom + Universal `.NP3` (`0310`) Studio | `729`-Patch CIEDE2000 Calibration Self-Test Heatmap |
| :---: | :---: |
| ![Universal Nikon NP3 Studio Web GUI](docs/images/calibrator-ui-universal-np3.png) | ![Calibration Self-Test DeltaE00](docs/images/calibrator-self-test-deltaE.png) |

---

## V4 Tabulated-Datasheet Film Catalog (`presets/spectral-film-v4/`) — 7 Stocks / 15 Presets

All 15 V4 `33³ .cube` LUTs and 15 matched OKLab-regularized `.NP3` (`0310`) profiles are prebuilt, verified for strict embedded `cube.c` compatibility, and stored under `presets/spectral-film-v4/` (legacy V3 presets remain preserved in `presets/spectral-film-v3/`):

| Preset ID | Datasheet / Readout Path | Target WB | Halation V3 | Grain Class (Empirical `fc`) | `.NP3` Median ΔE00 (All / Skin) | Curve Flips |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `CS800T_Night_V4` | `H-1-5219t` C-41 + `2383` Print | `3200K–3800K` | Profile 0 (`Lvl 2`) | `CINEMA_500T` (`0.117`) | `4.02 / 3.33` | `1` |
| `CS800T_Day_V4` | `H-1-5219t` C-41 + `2383` Print | `5000K–5500K` | Profile 0 (`Lvl 1`) | `CINEMA_500T` (`0.117`) | `4.02 / 4.04` | `1` |
| `Vision3_500T_Night_V4` | `H-1-5219t` ECN-2 + `2383` Print | `3200K–3600K` | OFF *(Remjet)* | `CINEMA_500T` (`0.125`) | `3.80 / 3.61` | `1` |
| `Vision3_500T_Day_V4` | `H-1-5219t` ECN-2 + `2383` Print | `5000K–5500K` | OFF *(Remjet)* | `CINEMA_500T` (`0.125`) | `4.07 / 3.09` | `2` |
| `Vision3_250D_5207_V4` | `H-1-5207t` ECN-2 + `2383` Print | `5200K–5500K` | OFF *(Remjet)* | `FINE_T` (`0.140`) | `3.56 / 3.25` | `3` |
| `Kodak_Gold_200_V4` | `E-7022` Status M + RGB LED Scan | `5500K–6000K` | OFF | `COARSE_C41` (`0.105`) | `3.59 / 2.58` | `2` |
| `Kodak_Portra_400_V4` | `E-4050` Status M + RGB LED Scan | `Auto / 5200K–5600K` | OFF | `FINE_T` (`0.131`) | `3.36 / 2.44` | `0` |
| `ORWO_NC500_V4` | InovisCoat PDF Status M + LED Scan | `5200K–5800K` | OFF | `COARSE_C41` (`0.090`) | `3.78 / 2.70` | `1` |
| `Harman_Phoenix_II_V4` | HARMAN Tech Info + LED Scan | `5000K–5500K` | Profile 1 Amber (`Lvl 2`) | `COARSE_C41` (`0.084`) | `2.87 / 2.32` | `2` |
| *Cinema Shoulder (3)* (`presets-cinema/`) | `2383` Cinema Toe | Matches stock | Matches stock | Matches stock | `3.32 – 3.87` | `1` |
| *Virtual LED Scan (3)* (`presets-scanner/`) | RGB LED (`455/525/630 nm`) | Matches stock | Matches stock | Matches stock | `2.60 – 3.05` | `0` |

## V3 Spectral Film Catalog (`presets/spectral-film-v3/`) — 7 Stocks / 15 Presets

All 15 `33³ .cube` LUTs and 15 matched OKLab-regularized `.NP3` (`0310`) profiles are prebuilt, verified for strict embedded `cube.c` compatibility, and stored under `presets/spectral-film-v3/`:

| Preset ID | Readout Path | Target WB | Halation V3 | Grain Class (Empirical `fc`) | `.NP3` Median ΔE00 (All / Skin) | Curve Flips |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `CS800T_Night_V3` | 2383 Print | `3200K–3800K` | Profile 0 (`Lvl 2`) | `CINEMA_500T` (`0.117`) | `3.36 / 2.28` | `3` |
| `CS800T_Day_V3` | 2383 Print | `5000K–5500K` | Profile 0 (`Lvl 1`) | `CINEMA_500T` (`0.117`) | `2.89 / 2.38` | `2` |
| `Vision3_500T_Night_V3` | 2383 Print | `3200K–3600K` | OFF *(Remjet)* | `CINEMA_500T` (`0.125`) | `2.98 / 1.71` | `2` |
| `Vision3_500T_Day_V3` | 2383 Print | `5000K–5500K` | OFF *(Remjet)* | `CINEMA_500T` (`0.125`) | `2.96 / 2.20` | `0` |
| `Vision3_250D_5207_V3` | 2383 Print | `5200K–5500K` | OFF *(Remjet)* | `FINE_T` (`0.140`) | `2.90 / 2.39` | `2` |
| `Kodak_Gold_200_V3` | RGB LED Scan | `5500K–6000K` | OFF | `COARSE_C41` (`0.105`) | `2.80 / 1.79` | `0` |
| `Kodak_Portra_400_V3` | RGB LED Scan | `Auto / 5200K–5600K` | OFF | `FINE_T` (`0.131`) | `3.11 / 1.85` | `0` |
| `ORWO_NC500_V3` | RGB LED Scan | `5200K–5800K` | OFF | `COARSE_C41` (`0.090`) | `3.10 / 1.43` | `3` |
| `Harman_Phoenix_II_V3` | RGB LED Scan | `5000K–5500K` | Profile 1 Amber (`Lvl 2`) | `COARSE_C41` (`0.084`) | `3.74 / 3.36` | `2` |
| *Cinema Shoulder (3)* (`presets-cinema/`) | 2383 Cinema Toe | Matches stock | Matches stock | Matches stock | `2.72 – 3.33` | `2` |
| *Virtual LED Scan (3)* (`presets-scanner/`) | RGB LED (`455/525/630 nm`) | Matches stock | Matches stock | Matches stock | `2.51 – 3.08` | `2 – 3` |

*Legacy clean-room V1 CineStill 800T Open Presets remain preserved in [`presets/cinestill-800t/`](presets/cinestill-800t/).*

---

## Quick Start & Copy-Paste Examples

### 1. Load Ready-to-Use V5 Presets on Stock Cameras or Any NLE
```bash
# Example A: Stock Nikon EXPEED 7 body (Z8/Zf/Z6III/Z9/Z50II/Z5II/ZR) or Nikon NX Studio
# Copy any V5 2383 Print or Direct-Negative .NP3 profile directly to your SD/CFexpress card:
cp presets/spectral-film-v5/presets/CS800T_Night_V5.NP3 /path/to/CARD/NIKON/CUSTOMPC/
cp presets/spectral-film-v5/presets-direct-negative/CS800T_Night_DirectNeg_V5.NP3 /path/to/CARD/NIKON/CUSTOMPC/
cp presets/spectral-film-v5/presets/Kodak_Portra_400_V5.NP3 /path/to/CARD/NIKON/CUSTOMPC/

# Example B: Resolve / Lightroom / Camera Monitor / Fenestra-Z8
# Load presets/spectral-film-v5/presets-direct-negative/CS800T_Night_DirectNeg_V5_33.cube
# Or 2383 Print Emulation: presets/spectral-film-v5/presets/Vision3_500T_Night_V5_33.cube
```

### 2. Launch the 100% Offline 6-Tab Web Darkroom GUI
```bash
pip install -r calibrator/requirements.txt
./calibrator/start_calibrator_ui.sh     # Windows: double-click calibrator\start_calibrator_ui.bat
# Open http://127.0.0.1:8765 in your browser (or click "Load Synthetic Demo" in Tab 02)
```

### 3. Convert Any `.cube` LUT to Nikon `.NP3` (`0310`) or Rebuild V5 Presets
```bash
# Convert an arbitrary .cube LUT to stock Nikon Flexible Color .NP3 (0310)
python3 calibrator/np3_format.py convert my_film_look.cube --out ClassicFilm.NP3 --name "ClassicFilm"
python3 calibrator/np3_format.py validate ClassicFilm.NP3

# Cross-camera calibration from shot reference chart pairs
python3 calibrator/calibrate_lut.py \
  --source target_camera_chart.tif --target reference_look_chart.tif \
  --preset nikon-expeed7-np3 --out-cube out/MyLook_33.cube --out-np3 out/MyLook.NP3 --np3-name "MyLook"

# Regenerate all 17 V5 Anti-Banding Spectral Film & Direct-Negative presets from scratch
python3 presets/spectral-film-v5/build_v5_spectral_presets.py --out-root presets/spectral-film-v5
```

### 4. Compile Clean-Room Halation V6 (`z8-firmware/halation-v6/`) & Film Grain V2
```bash
cd z8-firmware/halation-v6
clang -O2 -Wall -Wextra -Werror -DHZ6_CLI_HOST=1 z8_halation_v6.c -o /tmp/z8_halation_v6_host
/tmp/z8_halation_v6_host in.y in.uv out.y out.uv 8256 5504 0 2 0   # profile=0 (CS800T Strict)
/tmp/z8_halation_v6_host in.y in.uv out.y out.uv 8256 5504 2 2 0   # profile=2 (CS800T Aura)
```

### 5. Run Full Automated Verification Suite (`39` Tests, Zero Proprietary Inputs Needed)
```bash
PYTHONDONTWRITEBYTECODE=1 pytest -v -p no:cacheprovider
```

---

## Camera & Software Compatibility Matrix

| Target Camera / Software | Recommended Format | Direct Import / Zero FW Mod? | Notes |
| :--- | :---: | :---: | :--- |
| **Nikon Z6III / Z8 (`C3.00+`) / Z9 (`C5.10+`) / Zf (`C2.00+`) / Z50II / Z5II / ZR** | `.NP3` (`0310`) | **Yes (Native)** | Copy `.NP3` to `NIKON/CUSTOMPC/`; median OKLab ΔE00 `2.51–3.74` vs full `33³` 3D LUT |
| **Nikon NX Studio (`v1.7.0+`)** | `.NP3` (`0310`) | **Yes (Native)** | Full RAW preview & export support |
| **Nikon EXPEED 6 (`Z6 / Z7 / Z6II / Z7II / Z5 / Zfc / Z30 / Z50`)** | `33³ / 65³ .cube` | In post (`.NP3 0300` lacks Blender) | Load `33³ .cube` in Lightroom / Capture One / DaVinci Resolve |
| **Sony / Canon / Fujifilm / Leica / Panasonic / DaVinci Resolve** | `17³ / 33³ / 65³ .cube` | **Yes (Standard Adobe Cube)** | Strict `embedded_cube_c_compatible` (`<= 33³`, `<= 2 MiB`) also honored |
| **Nikon Z8 HLG / 10-bit HEIF (`.HIF`)** *(companion FW)* | — | **Not supported (Safe Bypass)** | Pipeline runs in 8-bit SDR `Rec.709/sRGB` (`NV16`/`NV12`); 10-bit `.HIF` cleanly bypasses (`0-touch`); 14-bit NEF always `0-diff` |

---

## Repository Structure

```text
open-camera-color-studio/
├── README.md                                # English Homepage
├── README.zh-CN.md                          # Simplified Chinese Documentation
├── CHANGELOG.md                             # Version history (v1.0.0 -> v3.3.0)
├── LICENSE                                  # CC BY-NC-SA 4.0 International License
├── EXCEPTIONS.md                            # Commercial Photography & Color Grading Permission
├── THIRD_PARTY_NOTICES.md                   # Upstream MIT & CC BY 4.0 attributions
├── calibrator/                              # Camera-agnostic 3D LUT & Universal .NP3 (0310) Studio
│   ├── color_math.py, np3_format.py, calibrate_lut.py, gui_server.py, web/
│   └── tests/                               # 20 automated pytest verification cases (incl. Halation V6)
├── presets/
│   ├── cinestill-800t/                      # V1 Clean-room CineStill 800T Open Preset (8 tests)
│   ├── spectral-film-v3/                    # V3 36-band Spectral Film Suite (7 Stocks / 15 Presets, 3 tests)
│   ├── spectral-film-v4/                    # V4 38-band Official Datasheet Suite (7 Stocks / 15 Presets, 3 tests)
│   └── spectral-film-v5/                    # V5 Anti-Banding & Direct-Negative Suite (17 Presets, 2 tests)
│       ├── datasheet_curves.py, spectral_film_engine_v5.py, build_v5_spectral_presets.py
│       ├── v4_vs_v5_banding_and_directneg_benchmark.json, test_spectral_v5_repo.py
│       └── presets/, presets-cinema/, presets-direct-negative/
├── z8-firmware/                             # Clean-room companion C/Python tools & verification
│   ├── halation-v3/, halation-v4/           # Historical clean-room integer halation kernels
│   ├── halation-v5/                         # V5.2 Real-Film PSF kernel, SOOC runner & z8-qemu telemetry
│   ├── halation-v6/                         # V6 Dual CS800T (Strict + Aura) NEON+SMP kernels & P0 oracle
│   ├── film-grain-v2/                       # Shadow-weighted Negative Film Grain V2 + test_v6_optics_repo.py (3 tests)
│   └── tools/                               # Empirical NPS ZFG1 builder, card verifier & attribution audit
└── docs/                                    # Architecture manuals & curated visual proofs (v1..v6)
```

---

## License, Commercial Photography Permission & Companion Firmware Fork

> **License Alignment (`CC BY-NC-SA 4.0` + [`EXCEPTIONS.md`](EXCEPTIONS.md))**:  
> This repository uses the same **`CC BY-NC-SA 4.0` + [`EXCEPTIONS.md`](EXCEPTIONS.md)** license model as our companion firmware fork **[`SweetSourFox/fenestra-z8`](https://github.com/SweetSourFox/fenestra-z8)**:
> - **Commercial photography, filmmaking, and color grading are explicitly permitted**: Using this software, `.cube` LUTs, or `.NP3` profiles in cameras or post-production apps (NX Studio, DaVinci Resolve, Lightroom, Capture One) to produce paid photos/videos is free and requires zero attribution on media outputs.
> - **No commercial resale of software or preset packs**: Selling, renting, charging for access to, or commercially distributing the software, `.cube` LUTs, `.NP3` profiles, firmware kernels, or paid preset/installation services is **not** permitted.
> - **Clean-room asset boundary**: This repository still contains **zero** camera firmware binaries (`main.main`, `Z_8_*.bin`), zero `*.BIN` grain blobs, zero proprietary camera RAWs, and zero `GPL-3.0-only` source files (such as `layer0_provider.c`, which lives strictly in `SweetSourFox/fenestra-z8`).
> - **Prior releases**: Copies obtained under earlier tags `v1.0.0`–`v3.3.0` remain governed by their original MIT terms.

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for upstream MIT references, technical citations, and **CC BY 4.0** Wikimedia Commons photo attributions (`4300streetcar`).
