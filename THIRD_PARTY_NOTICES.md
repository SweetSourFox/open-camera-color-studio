# Third-Party Notices & Open-Source Attributions

This repository (`open-camera-color-studio`) is **100% MIT-licensed clean-room open-source software**
containing **zero** proprietary camera firmware binaries, **zero** vendor encryption keys or XOR tables,
**zero** copyrighted vendor LUT/grain assets, and **zero** source code copied from GPL or CC BY-NC-SA
repositories.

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

## 2. Film Sensitometry Datasheets & Open-Source References (CineStill 800T Preset)
- **`JanLohse/spectral_film_lut`** (MIT License, Copyright (c) 2026 Jan Lohse)  
  <https://github.com/JanLohse/spectral_film_lut>  
  Referenced for independent cross-verification of digitized Eastman Kodak `5219` and `2383`
  sensitometry curve landmarks used in `presets/cinestill-800t/build_cinestill_800t_preset.py`.
- **Eastman Kodak Public Technical Datasheets**:
  - *Eastman Kodak Publication `H-1-5219t`* (Nov 2007 / Mar 2022) — KODAK VISION3 500T Color Negative Film 5219/7219 (3200 K tungsten balance, Status M `D_min` & ECN-2 sensitometry).
  - *Eastman Kodak Publication `H-1-2383t`* (Mar 2005 / 2022) & *`H-61B`* — KODAK VISION Color Print Film 2383/3383 (Status A LAD aim, `D_min`/`D_max`, theatrical print curve).

## 3. External Linked Companion Firmware Project (ZERO Code Copied Into This Repo)
- **`YCX81/fenestra-z8`** (derived from `WonderLantern/Fenestra`)  
  <https://github.com/YCX81/fenestra-z8>  
  **License**: **CC BY-NC-SA 4.0 + Commercial Photography Permission (`EXCEPTIONS.md`)**, with
  per-file SPDX licenses including **`GPL-3.0-only`** (`work/lut_preview/layer0_provider.c`).  
  **Strict Separation Notice**: **ZERO source code or diffs from `YCX81/fenestra-z8` are copied
  into this MIT repository.** All Nikon Z8 C/H firmware modifications live strictly in the separate
  native GitHub fork [`SweetSourFox/fenestra-z8` (`feat/red-halation-per-np3`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3),
  which preserves upstream `CC BY-NC-SA 4.0 + EXCEPTIONS.md` and `GPL-3.0-only` licensing intact.
  The standalone MIT Python scripts in `z8-firmware/tools/` are written 100% from scratch and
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
