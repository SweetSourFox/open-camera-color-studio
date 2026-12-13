# Third-Party Notices & Open-Source Attributions

This repository (`open-camera-color-studio`) is clean-room software and preset assets licensed
under **CC BY-NC-SA 4.0** with **Commercial Photography & Post-Production Grading Permission
(`EXCEPTIONS.md`)** (aligned with our companion firmware fork `SweetSourFox/fenestra-z8`). It
contains **zero** proprietary camera firmware binaries, **zero** vendor encryption keys or XOR
tables, **zero** copyrighted vendor LUT/grain assets, and **zero** source code copied from
`GPL-3.0-only` files. Earlier releases `v1.0.0`–`v3.3.0` remain governed by their original MIT
terms for copies obtained under those tags.

We gratefully acknowledge the following open-source projects, public technical datasheets, and
color-science references that informed our interoperable formats and clean-room implementations:

## 1. Open-Source Nikon Picture Control & `.NP3` Ecosystem (MIT / Public Spec)
- **`ssssota/nikon-flexible-color-picture-control`** (MIT License, Copyright (c) 2025 TOMIKAWA Sotaro)  
  <https://github.com/ssssota/nikon-flexible-color-picture-control>  
  Referenced for Nikon Flexible Color `.NP3` (`0310`) parameter byte offsets, 392-byte neutral
  template layout, 8-hue Color Blender, 3-way Color Grading, optional UTF-8 comment chunk, and
  257-entry UDC tone curve layout implemented in `calibrator/np3_format.py`.
- **`YCX81/lut-to-np3`** (MIT License)  
  <https://github.com/YCX81/lut-to-np3>  
  Referenced for Nikon Flexible Color `.NP3` (`0310`) parametric fitting concepts and
  Standard (`1.252×` chroma) vs ZeroFC baseline findings.
- **`Pinksert/Nikon-Picture-Control-NCP-Analysis`**  
  <https://github.com/Pinksert/Nikon-Picture-Control-NCP-Analysis>  
  Referenced for version tag identification across legacy `.NCP` (`0100`), `.NP2` (`0210`),
  legacy EXPEED 6 `.NP3` (`0300`), and EXPEED 7 Flexible Color `.NP3` (`0310`).

## 2. Film Sensitometry Datasheets & Open-Source References (V1 & V4 Tabulated Engine)
- **`JanLohse/spectral_film_lut`** (MIT License, Copyright (c) 2026 Jan Lohse)  
  <https://github.com/JanLohse/spectral_film_lut>  
  Digitized Kodak datasheet tables (`kodak_5219.py`, `kodak_5207.py`, `kodak_gold_200.py`, `kodak_portra_400.py`, `kodak_2383.py`) used for V1 landmarks and compiled cleanly (380–750 nm, with `5207` `stops → log10(H)` normalization) into V4 `presets/spectral-film-v4/datasheet_curves.py`.
- **Official Public Manufacturer Technical Datasheets**:
  - *Eastman Kodak Publication `H-1-5219t`* — KODAK VISION3 500T Color Negative Film 5219/7219 (`684.7 nm` Cyan dye, Status M & `d_min_sd`).
  - *Eastman Kodak Publication `H-1-5207t`* — KODAK VISION3 250D Color Negative Film 5207/7207 (`681.3 nm` Cyan dye, Status M).
  - *Eastman Kodak Publication `E-7022`* — KODAK GOLD 200 Film (`FWHM 32.1 / 30.6 nm` R/G sensitivity, Status M, `d_min_sd` & `d_ref_sd`).
  - *Eastman Kodak Publication `E-4050`* — KODAK PROFESSIONAL PORTRA 400 Film (`Dspan_B = 2.18`, matched R/G gamma `[0.545, 0.553]`, `d_min_sd` & `d_ref_sd`).
  - *Eastman Kodak Publication `H-1-2383t`* & *`H-61B`* — KODAK VISION Color Print Film 2383/3383 (`693.7 / 549.4 / 468.2 nm` sensitivity, Status A `gamma [4.45, 3.89, 4.40]`).
  - *InovisCoat GmbH `Data_sheet_Wolfen_NC500.pdf`* — ORWO WOLFEN NC500 ISO 400/27° Color Negative Film (Status M C-41 characteristic curves & `125 µm` grey triacetate base).
  - *HARMAN technology Limited Technical Information (`HARMAN Phoenix II 200`)* — ISO 200/24° C-41 film specs, unmasked acetate base, and reciprocity law formula (`Ta = Tm^1.31` above 1s).

## 3. External Linked Companion Firmware Project (ZERO Code Copied Into This Repo)
- **`YCX81/fenestra-z8`** (derived from `WonderLantern/Fenestra`)  
  <https://github.com/YCX81/fenestra-z8>  
  **License**: **CC BY-NC-SA 4.0 + Commercial Photography Permission (`EXCEPTIONS.md`)**, with
  per-file SPDX licenses including **`GPL-3.0-only`** (`work/lut_preview/layer0_provider.c`).  
  **Strict Separation Notice**: **ZERO upstream firmware diffs or `GPL-3.0-only` files from
  `YCX81/fenestra-z8` are copied into this repository.** All Nikon Z8 C/H firmware modifications
  live in the separate native GitHub fork
  [`SweetSourFox/fenestra-z8` (`feat/red-halation-per-np3`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3),
  which preserves upstream `CC BY-NC-SA 4.0 + EXCEPTIONS.md` and `GPL-3.0-only` licensing intact.
  The standalone Python scripts in `z8-firmware/tools/` are written 100% from scratch and
  interoperate only at the documented public container format boundary (`ZFG1`, `ZFR1`, `cube.c`
  constraints `<= 33³`, `<= 2 MiB`).
- **`YCX81/z8-qemu`**  
  <https://github.com/YCX81/z8-qemu>  
  External QEMU emulation harness used to verify pixel-accurate ARM64 NEON rendering offline.

## 4. Public Color Science & Mathematical Algorithms
- **IEC 61966-2-1 (sRGB)** & **CIE 1976 (L\*a\*b\*)** standard colorimetry.
- **Sharma, Wu & Dalal (2005)**, *"The CIEDE2000 Color-Difference Formula: Implementation Notes, Supplementary Test Data, and Mathematical Observations"*, Color Research & Application 30(1):21–30.
- **Björn Ottosson (2020)**, *OKLab / OKLCh Perceptual Color Space* (MIT / Public Domain) — used in our clean-room high-chroma lightness deepening and subtractive dye filters.
- **Fritsch & Carlson (1980)**, *Monotone Piecewise Cubic Interpolation (PCHIP)* & **Pool Adjacent Violators Algorithm (PAVA)** — used via SciPy/NumPy for zero-overshoot tone curves and neutral gray axis protection.
- **R. W. G. Hunt**, *The Reproduction of Color* (6th ed.) & **E. J. Giorgianni & T. E. Madden**, *Digital Color Management* (2nd ed.) — standard references for DIR interlayer couplers and cinema-to-sRGB surround compensation.
- **Adobe Cube LUT Specification 1.0** — open standard 3D LUT text format.

## 5. Python Runtime Dependencies
- **NumPy** (BSD-3-Clause), **SciPy** (BSD-3-Clause), **Pillow** (HPND/MIT-CMU), **Matplotlib** (PSF-based), and optional **tifffile** (BSD-3-Clause).

## 6. Open-Access Verification Photography (CC BY 4.0)
The V3 full-resolution (45.7 MP) night neon 1:1 crop verification figures in `docs/images/` are rendered from the following open-access original photographs from Wikimedia Commons:
- **`File:Veggie Galaxy at night October 2026.jpg`** (`8256×5504`, Nikon Z 8, ISO 500, 1/20 s, f/3.2, 50 mm)  
  Author: `4300streetcar` (<https://commons.wikimedia.org/wiki/User:4300streetcar>)  
  Source: <https://commons.wikimedia.org/wiki/File:Veggie_Galaxy_at_night_October_2026.jpg>  
  License: **CC BY 4.0** (<https://creativecommons.org/licenses/by/4.0>)
- **`File:Tainan street traffic at night May 2025.jpg`** (`8234×5490`, Nikon Z 8, ISO 500, 1/80 s, f/1.8, 50 mm)  
  Author: `4300streetcar` (<https://commons.wikimedia.org/wiki/User:4300streetcar>)  
  Source: <https://commons.wikimedia.org/wiki/File:Tainan_street_traffic_at_night_May_2025.jpg>  
  License: **CC BY 4.0** (<https://creativecommons.org/licenses/by/4.0>)
