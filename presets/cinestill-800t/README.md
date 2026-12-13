# Clean-Room Open CineStill 800T Preset (`CC BY-NC-SA 4.0 + EXCEPTIONS.md`)

**Standalone, camera-agnostic `33³ .cube` 3D LUTs and Universal Nikon Flexible Color `.NP3` (`0310`) profiles built directly from public Eastman Kodak film sensitometry — zero camera-to-camera conversion, zero proprietary vendor LUTs, licensed under `CC BY-NC-SA 4.0 + EXCEPTIONS.md` (commercial photography/grading permitted).**

![CineStill 800T Open Clean-Room Preset — Synthetic Reference Strip & Sensitometry Diagnostics](../../docs/assets/cs800t-open-preset-preview.png)

*(Above preview is explicitly rendered on a synthetic reference strip — night neon, daylight skin/sky, 24-patch ColorChecker, and neutral H&D curves — not a real camera capture.)*

---

## Clean-Room Provenance

Both variants (`CS800T_Night` and `CS800T_Day`) are synthesized analytically from public sensitometric datasheets and open color-science equations in [`build_cinestill_800t_preset.py`](build_cinestill_800t_preset.py):

1. **Eastman Kodak Publication `H-1-5219t`** — *KODAK VISION3 500T Color Negative Film 5219/7219* (3200 K tungsten balance, Status M `D_min` / ECN-2 straight-line gamma, remjet-removed C-41 push & DIR interlayer coupler dynamics).
2. **Eastman Kodak Publication `H-1-2383t` & `H-61B`** — *KODAK VISION Color Print Film 2383/3383* (Status A LAD aim `[1.09, 1.06, 1.03]`, blue `D_min` highlight warmth & red shadow slope driving cyan-teal shadows, dark-cinema-to-sRGB surround compensation).
3. **Cross-Verification & Open-Source References (MIT)**:
   - [`JanLohse/spectral_film_lut`](https://github.com/JanLohse/spectral_film_lut) (MIT) — independent cross-check of digitized Kodak `5219` / `2383` curve landmarks.
   - [`ssssota/nikon-flexible-color-picture-control`](https://github.com/ssssota/nikon-flexible-color-picture-control) (MIT) — `.NP3` (`0310`) binary container specification used via [`../../calibrator/np3_format.py`](../../calibrator/np3_format.py).

**Zero camera-to-camera conversion**: Unlike recipes derived from another camera brand's JPEG film simulations, every curve, split-tone vector, and subtractive OKLCh dye weight comes purely from public film chemistry math.

---

## Ready-to-Use Prebuilt Assets (`presets/`)

| Asset | Format | Target & Highlights |
| :--- | :---: | :--- |
| [`presets/CS800T_Night.NP3`](presets/CS800T_Night.NP3) | Nikon `.NP3` (`0310`, `1,032 B`) | **Stock Nikon EXPEED 7** (`Z6III`, `Z8 C3.00+`, `Z9 C5.10+`, `Zf C2.00+`, `Z50II`, `Z5II`, `ZR`) & NX Studio 1.7.0+ — tungsten/neon night look (cyan-teal shadows, warm amber highlights, crimson reds; median `ΔE00 ≈ 2.59` vs `33³ .cube`). |
| [`presets/CS800T_Day.NP3`](presets/CS800T_Day.NP3) | Nikon `.NP3` (`0310`, `1,030 B`) | **Stock Nikon EXPEED 7** & NX Studio 1.7.0+ — uncorrected 3200 K stock in daylight with cool cyan-blue mids/shadows and healthy warm skin retention (median `ΔE00 ≈ 2.74` vs `33³ .cube`). |
| [`presets/CS800T_Night_33.cube`](presets/CS800T_Night_33.cube) | Adobe `.cube` (`33³`, `971 KiB`) | **Any camera / NLE / RAW editor** (DaVinci Resolve, Lightroom, Capture One, camera monitors) and embedded `cube.c` (`<= 33³`, `<= 2 MiB`). |
| [`presets/CS800T_Day_33.cube`](presets/CS800T_Day_33.cube) | Adobe `.cube` (`33³`, `971 KiB`) | **Any camera / NLE / RAW editor** — daylight tungsten crossover look, strictly monotonic neutral ramp (`< 0.015` median `ΔE00` vs analytic film model). |
| [`presets/cs800t_presets.json`](presets/cs800t_presets.json) | JSON manifest | Full validation stats, 4-subdomain CIEDE2000 fidelity (`All / Skin / Gray / High-Sat`), physical color probes, and recommended camera WB/EV/ADL settings. |

---

## Usage

### 1. Stock Nikon EXPEED 7 Cameras (Zero Firmware Modification)
1. Copy `presets/CS800T_Night.NP3` and/or `presets/CS800T_Day.NP3` to `<CARD_ROOT>/NIKON/CUSTOMPC/`.
2. On your camera: **Photo Shooting Menu → Manage Picture Control → Load/save → Copy to camera** (slots `C-1`–`C-9`).
3. Suggested starting settings:
   - **Night**: WB `3200K–3800K` (or Auto WB Keep Warm Lighting Colors OFF), EV `-0.3` to `0.0`, Active D-Lighting `Off` or `Low`.
   - **Day**: WB `Daylight (5200K)` (or `4600K–5000K` for a cooler tungsten shift), EV `+0.0` to `+0.3`, Active D-Lighting `Low` or `Normal`.

### 2. Universal `33³ .cube` 3D LUTs (Any Camera / NLE)
Load `presets/CS800T_Night_33.cube` or `presets/CS800T_Day_33.cube` directly in DaVinci Resolve, Capture One, Lightroom / Adobe Camera Raw profiles, or external LUT monitors.

### 3. Rebuild & Optional `--cinema-shoulder` Pairing with the Z8 Pre-LUT Red Halation Fork
```bash
# Default luminous full-range shoulder (~0.96-0.99 sRGB peak white)
python3 presets/cinestill-800t/build_cinestill_800t_preset.py

# Theatrical 2383 matte projection shoulder (~0.88-0.91 sRGB peak white, lifted matte toe)
python3 presets/cinestill-800t/build_cinestill_800t_preset.py --cinema-shoulder --out-dir /tmp/cs800t_cinema
```

> **Pairing with Nikon Z8 Pre-LUT Red Halation (`hdf_style=3`)**:  
> In our companion external firmware fork ([`SweetSourFox/fenestra-z8` branch `feat/red-halation-per-np3`](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3), licensed under upstream `CC BY-NC-SA 4.0 + EXCEPTIONS.md` / `GPL-3.0-only`, verified in QEMU 11.1.1 / ASan+UBSan / Unicorn R-X only — NOT yet tested on physical Z8 hardware), optical Red Halation runs **Pre-LUT** (`Red Halation → 3D LUT → ZFG1 Grain`). Because specular highlights cross the `44000` knee *before* 3D LUT highlight roll-off, **both** default `--full-range` and matte `--cinema-shoulder` presets preserve full crimson/amber halation without threshold starvation.

### 4. Run Automated Verification Tests
```bash
PYTHONDONTWRITEBYTECODE=1 pytest -v -p no:cacheprovider presets/cinestill-800t/test_cs800t_preset.py
```
