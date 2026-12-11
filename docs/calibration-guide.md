# Cross-Camera Color Calibration Guide

This guide covers end-to-end calibration from any **Target Camera** (the camera you shoot with) to any **Reference Look** (another camera's JPEG/film simulation, a grading house look, or a digital print target) using `calibrator/`.

---

## 1. Core Pipeline (Camera-Agnostic)

```text
[1] Display / Print 4K Chart (729 sRGB + 21 Gray + 16 Vignetting Anchors)
      ↓
[2] Capture Identical Scene with:
      • Source (Target Camera: neutral/flat sRGB capture)
      • Target (Reference Look: desired film simulation / color recipe)
      ↓
[3] Fiducial Homography + Vignetting Plane Correction + Outlier-Trimmed Extraction
      ↓
[4] P0 + P2 Solver:
      • PCHIP + PAVA Monotonic Neutral Gray Axis (Δa*/Δb* neutral lock)
      • A3 Tetrahedral Gauss-Quadrature Sparse FEM 3D LUT Projector
      • Optional OKLCh Color Chrome / FX Blue / Exact R=G=B Monochrome
      ↓
[5] Multi-Target Export:
      • Universal Nikon Flexible Color .NP3 (0310) — Zero Firmware Mod!
      • Adobe .cube 3D LUT (17³ / 33³ / 65³) — Any Camera / Any NLE
```

---

## 2. Chart Shooting Best Practices

1. **Generate the 4K chart** (`3840×2160` 8-bit sRGB PNG):
   ```bash
   python3 calibrator/generate_chart.py --out chart_4k.png
   ```
   Or open Tab 01 in the Web GUI and click **全屏展示色卡** on a calibrated IPS/OLED display (disable True Tone, Night Shift, HDR tone mapping, and dynamic contrast).
2. **Darkened room, tripod, fixed manual white balance (`5500K` or custom gray-card WB), fixed ISO (`ISO 64–200`), and manual shutter/aperture**.
3. **Avoid clipping**: check RGB histograms so the white patch (`#FFFFFF` / `255`) sits at ~`235–248` rather than hard-clipping at `255`, and the black patch sits above `4`.
4. **Target Camera (Source) setting**: shoot RAW and develop via a completely neutral, linear-ish/flat profile (no heavy vignette correction mismatch, saturation `0`, contrast `0`, sharpening `0`) to 16-bit TIFF or lossless PNG — or shoot stock **Nikon Flat / Neutral / ZeroFC** JPEG if calibrating an in-camera `.NP3` directly!
5. **Reference Look (Target) setting**: capture the exact same frame with your desired reference look (another camera body's JPEG simulation, film scan, or reference LUT applied to the same source capture).

---

## 3. Built-In Workflow Presets (`calibrate_lut.py --preset`)

| Preset | Default Grid | `.NP3` Output | Intended Target |
| :--- | :---: | :---: | :--- |
| `nikon-expeed7-np3` | `33³` | Yes (auto if `--out-np3` set) | Stock Nikon Z6III / Z8 C3.0+ / Z9 C5.1+ / Zf C2.0+ / Z50II / Z5II / ZR |
| `nikon-z-cube33` | `33³` | Optional | Strict embedded `cube.c` (`33³`, `<= 2 MiB`) + DaVinci/Lightroom |
| `compact-cube17` | `17³` | Optional | Compact mobile apps, external monitors, fast preview |
| `post-cube65` | `65³` | Optional | High-precision 16-bit cinema & photo post-production |
| `monochrome` | `33³` | Yes (`saturation=-100`) | Pure B&W recipes (`R == G == B` mathematically guaranteed) |

---

## 4. Recommended Quality Acceptance Thresholds

| Metric | Excellent | Acceptable | Action if Exceeded |
| :--- | :---: | :---: | :--- |
| **3D LUT Mean ΔE00** (729 patches) | `< 1.0` | `< 2.0` | Check fiducial corner alignment, glare on screen, or clipped highlights |
| **3D LUT P95 ΔE00** | `< 2.2` | `< 3.5` | Increase `--smooth-lambda` slightly if noise-amplified; re-shoot with lower ISO |
| **Skin-Tone Mean ΔE00** | `< 1.0` | `< 1.8` | Verify white balance match between Source and Target captures |
| **Gray Axis Monotonicity** | `100%` | `100%` | Enforced automatically by PCHIP+PAVA |
| **`.NP3` vs `.cube` Median ΔE00** | `< 1.0` | `< 2.0` | If `> 2.5`, the look contains strong 3D cross-channel twists beyond Nikon's parametric Color Blender — keep the full `33³`/`65³ .cube` for exact post-production! |
