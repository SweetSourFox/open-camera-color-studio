# Open Camera Color Studio

**English** | [简体中文](README.zh-CN.md) · [Changelog (`v3.2.1`)](CHANGELOG.md) · [Z8 Companion Fork (`fenestra-z8`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/badge/Release-v3.2.1-brightgreen.svg)](CHANGELOG.md)
[![Spectral Film V5](https://img.shields.io/badge/Spectral_Film_V5-Anti--Banding_%2B_Direct--Negative-orange.svg)](presets/spectral-film-v5/)
[![Halation V5.1](https://img.shields.io/badge/Z8_Halation_V5.1-Super--White_TIR_%2B_DIR-red.svg)](z8-firmware/halation-v5/)
[![Grain V2](https://img.shields.io/badge/Z8_Film_Grain_V2-Shadow--Weighted_11.5x-blue.svg)](z8-firmware/film-grain-v2/)
[![Stock Nikon EXPEED 7](https://img.shields.io/badge/Nikon_.NP3_(0310)-Zero_Firmware_Mod-purple.svg)](presets/spectral-film-v5/presets/)

**100% Pure MIT Cross-Camera 3D LUT Color Calibrator, Universal Nikon Flexible Color `.NP3` (`0310`) Studio, V5 Anti-Banding 38-Band Spectral Film + Direct-Negative Suite (17 Presets), Clean-Room Point-Source TIR Halation V5.1 (`z8_halation_v5.h`), and Shadow-Weighted Negative Film Grain V2 (`z8_film_grain_v2.h`)**

> **Physical Hardware Status (`physical_camera_verified = false`)**: Firmware halation/grain/LUT integration, 45.7 MP SOOC NV16 renders, and live-view sessions were verified under `qemu-aarch64` user-mode and `z8-qemu` full-system emulation (no physical Nikon Z8 camera is attached).
>
> **Zero Firmware Modification Required for Stock Cameras** — Copy any `.NP3` (`0310`) file directly onto an SD/CFexpress card (`NIKON/CUSTOMPC/`) for stock Nikon EXPEED 7 cameras (`Z6III`, `Z8 C3.00+`, `Z9 C5.10+`, `Zf C2.00+`, `Z50II`, `Z5II`, `ZR`) and **Nikon NX Studio 1.7.0+**, or load any `33³ .cube` 3D LUT into DaVinci Resolve, Lightroom, Capture One, or any camera LUT monitor. *(When importing `.cube` LUTs to a Z8 companion card, keep filename stems `<= 26` characters via `z8-firmware/tools/import_luts_to_card.py`.)*

---

## Visual Showcase & Physical Verification (`v3.2.1`)

### 0. What's New in V6 / V6.1 (`v3.2.1`): Point-Source TIR + DIR Halation V5.1 & Shadow-Weighted Film Grain V2

1. **V5.1 Micro-Point-Source Super-White TIR & Neutral-Veil DIR Halation (`z8-firmware/halation-v5/z8_halation_v5.h`)**:
   - **Solves Micro-Light Dilution, Highlight Clipping & Cool-White 6000K Streetlamp Blue Veils**: Increases Red halation resolution to `480×320` (`2.1×` finer block area within `512 KiB`), adds **peak-preserving sparse point-source downsampling**, **3-regime cubic super-white flux recovery (`sRGB 230–255`)**, and **point-contrast + neutral-veil-gated (`lb < 4*lg`) Red→Blue/Green DIR interimage inhibition** to replace digital lens blue flare around cool-white streetlamps with true crimson halation while protecting saturated cobalt-blue signs (`B_shift = +0.32 ADU`).
   - **Verified on 4K Micro-Lights & Full-Res 45.7 MP Scenes**: An `8×8 px` micro-bulb on a 4K canvas jumps from `5.0 → 41.0 ADU` max (`1.17 → 30.60 ADU` mean); `veggie_galaxy` circled lights bloom `+134 / +144 / +184 / +159 ADU` (`p999`); Tainan cool-white LED streetlamp `(5116,1588)` turns from cold blue veil into crimson TIR (`r=70 px`: `HalV5.1 R-B = +44.5 ADU`, `DirectNeg OUT R-B = +57.2 ADU`; `r=90 px`: `+29.0 ADU`); smooth gray ramp holds `max_step = 1.0 ADU` (`shadow_inversions = 0`); `flat sRGB 180` = **`[0.0, 0.0, 0.0] ADU`**; pure Blue = **`[0.0, 0.0, 0.0]`**.

2. **V2 Shadow-Weighted Color Negative Film Grain (`z8-firmware/film-grain-v2/z8_film_grain_v2.h`)**:
   - **Fixes Inverted Digital-Like Highlight Grain**: Real color negatives exhibit prominent granularity in **thin underexposed shadows** (amplified by scanner/print gain) and smooth, visually masked dye clouds in **dense highlights** — the opposite of stock `ZFG1` linear grain (`~6.8 ADU` even in `Y=170..220` highlights).
   - **Measured Luminance Profile (`str=4, sz=2`)**: Shadow (`Y=20–65`) mean `std = 5.88 ADU` vs Highlight (`Y=170–240`) **`0.51 ADU`** (**`11.49×` shadow-to-highlight ratio**), with prime `83×83` per-tile anti-tiling and shadow-only CMY dye chroma (`Y < 160`).

| `veggie_galaxy` Full-Frame Upgrade: V5 (`HalV4 + Stock ZFG1`) vs V6.1 (`HalV5.1 + Shadow-Weighted NegGrain V2`) |
| :---: |
| ![V6 Full-Frame veggie_galaxy Before vs After](docs/images/v6-veggie-galaxy-fullframe-compare.jpg) |
| **1:1 Crops of All 4 VeggieGalaxy Lights + Tainan Cool-White Streetlamp + Cobalt-Blue Sign Control** |
| ![Halation V5.1 Lights 1:1 Proof](docs/images/v6-four-circled-lights-halation-proof.jpg) |
| **Color Negative Grain Luminance Curve & 1:1 Shadow vs Bright Barrier Crops (`11.49×` Shadow/Highlight Ratio)** |
| ![NegGrain V2 Shadow vs Highlight Proof](docs/images/v6-shadow-weighted-grain-v2-proof.jpg) |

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
   - Bypasses Kodak `2383` theatrical print density/crossover to reproduce unprinted camera negative stock latitude (`CS800T Night/Day`, `Vision3 500T 5219 Night/Day`, `Vision3 250D 5207`) matching neutral narrow-band LED scans (`sRGB 0.20` shadow luminance opens **`2.93×–4.34×`**, from `0.059–0.118` to **`0.254–0.346`**).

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

### 1. Load Ready-to-Use Presets on Stock Cameras or Any NLE
```bash
# Example A: Stock Nikon EXPEED 7 body (Z8/Zf/Z6III/Z9/Z50II/Z5II/ZR) or Nikon NX Studio
# Copy any V4 .NP3 profile directly to your SD/CFexpress card:
cp presets/spectral-film-v4/presets/CS800T_Night_V4.NP3 /path/to/CARD/NIKON/CUSTOMPC/
cp presets/spectral-film-v4/presets/Kodak_Portra_400_V4.NP3 /path/to/CARD/NIKON/CUSTOMPC/

# Example B: Resolve / Lightroom / Camera Monitor / Fenestra-Z8
# Load presets/spectral-film-v4/presets/Vision3_500T_Night_V4_33.cube
# Or Cinema Shoulder: presets/spectral-film-v4/presets-cinema/CS800T_Night_V4_Cinema_33.cube
```

### 2. Launch the 100% Offline 6-Tab Web Darkroom GUI
```bash
pip install -r calibrator/requirements.txt
./calibrator/start_calibrator_ui.sh     # Windows: double-click calibrator\start_calibrator_ui.bat
# Open http://127.0.0.1:8765 in your browser (or click "Load Synthetic Demo" in Tab 02)
```

### 3. Convert Any `.cube` LUT to Nikon `.NP3` (`0310`) or Rebuild V3 Presets
```bash
# Convert an arbitrary .cube LUT to stock Nikon Flexible Color .NP3 (0310)
python3 calibrator/np3_format.py convert my_film_look.cube --out ClassicFilm.NP3 --name "ClassicFilm"
python3 calibrator/np3_format.py validate ClassicFilm.NP3

# Cross-camera calibration from shot reference chart pairs
python3 calibrator/calibrate_lut.py \
  --source target_camera_chart.tif --target reference_look_chart.tif \
  --preset nikon-expeed7-np3 --out-cube out/MyLook_33.cube --out-np3 out/MyLook.NP3 --np3-name "MyLook"

# Regenerate all 15 V4 Datasheet-Calibrated Spectral Film .cube & .NP3 presets from scratch
python3 presets/spectral-film-v4/build_v4_spectral_presets.py --out-root presets/spectral-film-v4
```

### 4. Compile Clean-Room V3 Spectral Red Halation C Reference (`z8-firmware/halation-v3/`)
```bash
cd z8-firmware/halation-v3
clang-21 -O2 -Wall -Wextra -Werror z8_halation_v3.c -o /tmp/z8_halation_v3_host
/tmp/z8_halation_v3_host in.y in.uv out.y out.uv 8256 5504 0 2   # profile=0 (CS800T), level=2
```

### 5. Run Full Automated Verification Suite (`31` Tests, Zero Proprietary Inputs Needed)
```bash
PYTHONDONTWRITEBYTECODE=1 pytest -v -p no:cacheprovider calibrator/tests/ presets/cinestill-800t/ presets/spectral-film-v3/ presets/spectral-film-v4/
```

---

## Camera & Software Compatibility Matrix

| Target Camera / Software | Recommended Format | Direct Import / Zero FW Mod? | Notes |
| :--- | :---: | :---: | :--- |
| **Nikon Z6III / Z8 (`C3.00+`) / Z9 (`C5.10+`) / Zf (`C2.00+`) / Z50II / Z5II / ZR** | `.NP3` (`0310`) | **Yes (Native)** | Copy `.NP3` to `NIKON/CUSTOMPC/`; median OKLab ΔE00 `2.51–3.74` vs full `33³` 3D LUT |
| **Nikon NX Studio (`v1.7.0+`)** | `.NP3` (`0310`) | **Yes (Native)** | Full RAW preview & export support |
| **Nikon EXPEED 6 (`Z6 / Z7 / Z6II / Z7II / Z5 / Zfc / Z30 / Z50`)** | `33³ / 65³ .cube` | In post (`.NP3 0300` lacks Blender) | Load `33³ .cube` in Lightroom / Capture One / DaVinci Resolve |
| **Sony / Canon / Fujifilm / Leica / Panasonic / DaVinci Resolve** | `17³ / 33³ / 65³ .cube` | **Yes (Standard Adobe Cube)** | Strict `embedded_cube_c_compatible` (`<= 33³`, `<= 2 MiB`) also honored |

---

## Repository Structure

```text
open-camera-color-studio/
├── README.md                                # English Homepage
├── README.zh-CN.md                          # Simplified Chinese Documentation
├── CHANGELOG.md                             # Version history (v1.0.0 -> v3.0.0)
├── LICENSE                                  # 100% Pure MIT License
├── THIRD_PARTY_NOTICES.md                   # Open-source & CC BY 4.0 attributions
├── calibrator/                              # Camera-agnostic 3D LUT & Universal .NP3 (0310) Studio
│   ├── color_math.py, np3_format.py, calibrate_lut.py, gui_server.py, web/
│   └── tests/                               # 17 automated pytest verification cases
├── presets/
│   ├── cinestill-800t/                      # V1 Clean-room MIT CineStill 800T Open Preset (8 tests)
│   ├── spectral-film-v3/                    # V3 36-band Spectral Film Suite (7 Stocks / 15 Presets, 3 tests)
│   └── spectral-film-v4/                    # V4 38-band Official Datasheet Suite (7 Stocks / 15 Presets, 3 tests)
│       ├── datasheet_curves.py, spectral_film_engine_v4.py, build_v4_spectral_presets.py
│       ├── datasheet_audit_v3_vs_v4.json, test_spectral_v4_repo.py
│       └── presets/, presets-cinema/, presets-scanner/
├── z8-firmware/                             # Clean-room MIT companion C/Python tools ONLY
│   ├── halation-v3/                         # Zero-FP, <=512 KiB z8_halation_v3.h / CLI / AArch64 runner
│   └── tools/                               # Empirical NPS ZFG1 builder, card verifier & attribution audit
└── docs/                                    # Architecture manuals & curated visual proofs
```

---

## External Firmware Companion Fork & Clean-Room Boundaries

> **Strict License Separation**:  
> This repository is **100% Pure MIT** and contains **zero** camera firmware binaries (`main.main`, `Z_8_*.bin`), zero `*.BIN` grain blobs, zero proprietary camera RAWs, and zero `CC BY-NC-SA 4.0` or `GPL-3.0-only` code.  
> All Nikon Z8 C 3.11 firmware patches (Per-NP3 `hdf_style` + `832 B` `dma_buf` fix & Pre-LUT Optical Red Halation across LiveView / EVF / 45.7 MP JPEG) live exclusively in the separate native fork **[`SweetSourFox/fenestra-z8` (`feat/red-halation-per-np3`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3)**, which preserves upstream `CC BY-NC-SA 4.0 + EXCEPTIONS.md` and `GPL-3.0-only` licensing.

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for full technical citations and **CC BY 4.0** Wikimedia Commons photo attributions (`4300streetcar`).
