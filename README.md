# Open Camera Color Studio

**100% Pure MIT Cross-Camera 3D LUT Color Calibrator, Universal Nikon Flexible Color `.NP3` (`0310`) Studio, Clean-Room CineStill 800T Open Preset, and Standalone Nikon Z8 Companion Tools**

> **Zero Firmware Modification Required for Stock Cameras** — Generate or load 100% authentic **Nikon Flexible Color `.NP3` (`0310`)** profiles directly on stock Nikon EXPEED 7 cameras (`Z6III`, `Z8 C3.00+`, `Z9 C5.10+`, `Zf C2.00+`, `Z50II`, `Z5II`, `ZR`) and **Nikon NX Studio 1.7.0+**, or industry-standard `17³ / 33³ / 65³` Adobe `.cube` 3D LUTs for **any** camera brand (Nikon, Sony, Canon, Fujifilm, Leica, Panasonic, OM System, Hasselblad) and **any** NLE / RAW editor (Lightroom, Capture One, DaVinci Resolve).

---

## Visual Highlights

### 1. Clean-Room Open-Source CineStill 800T Preset (`presets/cinestill-800t/`)
Ready-to-use **`CS800T_Night.NP3`**, **`CS800T_Day.NP3`**, **`CS800T_Night_33.cube`**, and **`CS800T_Day_33.cube`** built directly from public Eastman Kodak `H-1-5219t` (Vision3 500T) & `H-1-2383t` (2383 Print) sensitometry — zero camera-to-camera conversion, 100% MIT.

![CineStill 800T Open Clean-Room Preset](docs/assets/cs800t-open-preset-preview.png)

### 2. Offline 6-Tab Web GUI + Universal Nikon `.NP3` (`0310`) Studio
![Universal Nikon NP3 Studio Web GUI](docs/images/calibrator-ui-universal-np3.png)

### 3. Perceptual CIEDE2000 Calibration Accuracy (`729` Color Grid + Neutral Gray Protection)
![Calibration Self-Test DeltaE00](docs/images/calibrator-self-test-deltaE.png)

### 4. Companion External Z8 Firmware Research Fork (`SweetSourFox/fenestra-z8` — QEMU-Verified Only)
![Z8 QEMU Full-Suite Comparison](docs/images/z8-qemu-full-suite-compare.png)

---

## What Is Included (100% Pure MIT)

| Module | Path | Audience | Hardware / Firmware Requirement |
| :--- | :--- | :--- | :--- |
| **Camera-Agnostic 3D LUT Calibrator & Offline Web GUI** | [`calibrator/`](calibrator/) | **All photographers** (any Reference Look → any Target Camera) | None (Python 3.9+, 100% offline local web UI + CLI) |
| **Universal Nikon Flexible Color `.NP3` (`0310`) Engine** | [`calibrator/np3_format.py`](calibrator/np3_format.py) | **Stock Nikon EXPEED 7 & NX Studio users** | **Zero firmware mod** — copy `.NP3` to `NIKON/CUSTOMPC/` on SD/CFexpress |
| **Clean-Room CineStill 800T Open Film Preset** | [`presets/cinestill-800t/`](presets/cinestill-800t/) | **Stock Nikon EXPEED 7 & all `.cube` users** | **Zero firmware mod** — ready-to-use `CS800T_Night` / `CS800T_Day` `.NP3` & `33³ .cube` |
| **Clean-Room Z8 Companion Python Tools** | [`z8-firmware/`](z8-firmware/) | **Embedded/QEMU researchers** working with `fenestra-z8` | Standalone MIT Python tools only (**zero binaries, zero firmware C code**) |
| **Technical Documentation** | [`docs/`](docs/) | All users & contributors | Calibration manual, `.NP3` binary spec, Z8 pipeline architecture |

> **Companion Z8 C/H Firmware Fork (External Repository — Strict License Separation)**:  
> Our 12-file Nikon Z8 C 3.11 firmware modifications (Per-NP3 `hdf_style` + `832 B` `dma_buf` fix & Pre-LUT M2 optical Red Halation `style=3`) live **exclusively** in the separate native GitHub fork **[`SweetSourFox/fenestra-z8` (`feat/red-halation-per-np3`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3)**, forked from [`YCX81/fenestra-z8`](https://github.com/YCX81/fenestra-z8) (`WonderLantern/Fenestra` lineage). That fork strictly preserves upstream **`CC BY-NC-SA 4.0 + EXCEPTIONS.md`** and **`GPL-3.0-only`** (`layer0_provider.c`) licensing, keeping this repository **100% pure MIT**.  
> **Honesty disclaimer**: those firmware changes are **verified in QEMU 11.1.1 / Host ASan+UBSan / Unicorn R-X only — NOT yet tested on physical Nikon Z8 hardware**.

---

## Camera & Software Compatibility Matrix

### Universal `.cube` 3D LUTs (Any Camera Brand)
| Output Preset | Grid Size | Typical Size | Where It Works |
| :--- | :---: | :---: | :--- |
| `compact-cube17` | `17³` | ~150 KiB | Mobile LUT apps, low-memory monitors, fast real-time preview |
| `nikon-z-cube33` | `33³` | ~950 KiB | DaVinci Resolve, Lightroom (via Camera Raw Profile), Capture One, camera monitors, embedded `cube.c` (`<= 33³`, `<= 2 MiB`) |
| `post-cube65` | `65³` | ~7.4 MiB | High-precision 16-bit cinema/still post-production grading |

### Universal Nikon Flexible Color `.NP3` (`0310`) Profiles (Zero Firmware Mod)
| Camera Body / Software | `.NP3` Version Supported | Flexible Color (`0310`) Direct Import? | Recommended Output from This Repo |
| :--- | :---: | :---: | :--- |
| **Nikon Z6III** | `0310` | **Yes (Native)** | `.NP3` (`0310`) directly to `NIKON/CUSTOMPC/` |
| **Nikon Z8** | `0310` | **Yes (FW C 3.00+, incl. C 3.11 / C 3.12)** | `.NP3` (`0310`) on stock FW; optional `33³ .cube` for post/research |
| **Nikon Z9** | `0310` | **Yes (FW C 5.10+)** | `.NP3` (`0310`) directly to `NIKON/CUSTOMPC/` |
| **Nikon Zf** | `0310` | **Yes (FW C 2.00+)** | `.NP3` (`0310`) directly to `NIKON/CUSTOMPC/` |
| **Nikon Z50II / Z5II / ZR** | `0310` | **Yes (Native)** | `.NP3` (`0310`) directly to `NIKON/CUSTOMPC/` |
| **Nikon NX Studio** | `0310` | **Yes (v1.7.0+; v1.7.1+ for Zf C2.00/Z9 C5.10+)** | `.NP3` (`0310`) import for RAW preview & export |
| **Nikon Z6 / Z7 / Z6II / Z7II / Z5 / Zfc / Z30 / Z50** (EXPEED 6) | `0300` only | **No** (no Color Blender / no 3-way Grading in-body) | Use `33³ / 65³ .cube` in Lightroom / Capture One / DaVinci Resolve |
| **Sony / Canon / Fujifilm / Leica / Panasonic / etc.** | N/A | N/A | Use `17³ / 33³ / 65³ .cube` (Real-Time LUT / monitor / post) |

> **Honest Trade-Off — `.NP3` (`0310`) vs Full `33³ .cube` 3D LUT**:  
> `.NP3` (`0310`) is Nikon's native parametric container: a 257-entry tone curve + global contrast/saturation + 8-hue Color Blender (H/C/B) + 3-way Shadow/Midtone/Highlight Color Grading. For typical film looks it achieves low perceptual error against a full `33³` 3D LUT and runs **100% natively on stock EXPEED 7 bodies with zero risk**. However, arbitrary non-monotonic 3D cross-channel twists or extreme localized split-toning can only be represented losslessly by a true `33³` or `65³` 3D LUT. Our tool reports the exact 4-subdomain (`All / Skin / Gray / High-Sat`) CIEDE2000 delta between `.NP3` and `.cube` on every export!

---

## Quick Start

### 1. Install Dependencies
```bash
pip install -r calibrator/requirements.txt
```

### 2. Try the Ready-to-Use CineStill 800T Preset Immediately
- **Stock Nikon EXPEED 7**: copy [`presets/cinestill-800t/presets/CS800T_Night.NP3`](presets/cinestill-800t/presets/CS800T_Night.NP3) or [`CS800T_Day.NP3`](presets/cinestill-800t/presets/CS800T_Day.NP3) to `<CARD>/NIKON/CUSTOMPC/`.
- **Any camera / NLE**: import [`presets/cinestill-800t/presets/CS800T_Night_33.cube`](presets/cinestill-800t/presets/CS800T_Night_33.cube) or [`CS800T_Day_33.cube`](presets/cinestill-800t/presets/CS800T_Day_33.cube).
- See [`presets/cinestill-800t/README.md`](presets/cinestill-800t/README.md) for `--cinema-shoulder` mode and Z8 Pre-LUT Red Halation pairing.

### 3. Launch the 100% Offline 6-Tab Web GUI (Recommended)
```bash
./calibrator/start_calibrator_ui.sh
# Windows: double-click calibrator\start_calibrator_ui.bat
```
Open `http://127.0.0.1:8765`:
- **Tab 01** — Generate or display fullscreen the `729`-color (`9×9×9` sRGB) + `21`-gray + `16`-vignetting anchor calibration chart.
- **Tab 02** — Import Target Camera & Reference Look chart captures (16-bit TIFF / PNG / JPEG), auto-align via 4 fiducial markers with 5× zoom loupe & 0.5 px nudging (or click **Load Synthetic Demo** to explore immediately!).
- **Tab 03** — Fit the `17³ / 33³ / 65³` 3D LUT using P0+P2 color science (PCHIP+PAVA monotonic gray axis, A3 tetrahedral Gauss-quadrature sparse FEM smoothing, OKLCh Color Chrome & FX Blue, exact `R=G=B` monochrome mode) and optionally export a matched **Nikon `.NP3` (`0310`)** simultaneously.
- **Tab 04** — Inspect 144-patch CIEDE2000 heatmap, skin/gray/saturated KPIs, `.NP3` vs `.cube` fidelity card, 3D B-slice visualizer, and real-time split-screen preview.
- **Tab 05** — Blend any two `.cube` recipes in RGB or perceptual CIE Lab space.
- **Tab 06** — **Universal Nikon `.NP3` (`0310`) Studio**: convert any existing `17³ / 33³ / 65³ .cube` to `.NP3` (`0310`), inspect existing `.NP3` binaries (auto-detecting `0310` vs legacy `0300`/`0210`/`0100`), verify strict monotonic PCHIP curves, and preview live before copying to your camera.

### 4. CLI Examples

**Convert any existing `.cube` 3D LUT to a stock-camera Nikon `.NP3` (`0310`) in one command:**
```bash
python3 calibrator/np3_format.py convert my_film_look.cube --out ClassicFilm.NP3 --name "ClassicFilm"
python3 calibrator/np3_format.py validate ClassicFilm.NP3
```

**Calibrate Target Camera → Reference Look (exporting both `33³ .cube` and `.NP3`):**
```bash
python3 calibrator/calibrate_lut.py \
  --source target_camera_chart.tif \
  --target reference_look_chart.tif \
  --preset nikon-expeed7-np3 \
  --out-cube out/MyLook_33.cube \
  --out-np3 out/MyLook.NP3 \
  --np3-name "MyLook"
```

**Run the Full Automated Verification Suite (25 tests):**
```bash
PYTHONDONTWRITEBYTECODE=1 pytest -v -p no:cacheprovider calibrator/tests/ presets/cinestill-800t/
```

---

## Repository Structure

```text
open-camera-color-studio/
├── README.md
├── LICENSE                                  # 100% Pure MIT License
├── THIRD_PARTY_NOTICES.md                   # Clean-room & open-source attributions
├── .gitignore                               # Strictly blocks *.bin, *.DAT, *.main, *.patch, RAWs
├── calibrator/                              # Camera-agnostic 3D LUT & Nikon .NP3 studio
│   ├── requirements.txt
│   ├── start_calibrator_ui.sh
│   ├── start_calibrator_ui.bat
│   ├── rgb_grid_layout.json                 # 9x9x9 + 21 gray + 16 vignetting chart spec
│   ├── generate_chart.py                    # 3840x2160 4K chart generator
│   ├── color_math.py                        # sRGB/Lab/CIEDE2000/OKLCh/A3 FEM/.cube I/O
│   ├── np3_format.py                        # Universal Nikon .NP3 (0310) encoder/parser/fitter
│   ├── calibrate_lut.py                     # Unified cross-camera CLI & preset engine
│   ├── gui_server.py                        # Zero-CDN local stdlib HTTP backend
│   ├── web/                                 # 6-tab darkroom Web UI (HTML/CSS/JS)
│   └── tests/                               # 17 automated pytest verification cases
├── presets/
│   └── cinestill-800t/                      # Clean-room MIT Kodak 5219/2383 film preset
│       ├── README.md
│       ├── build_cinestill_800t_preset.py
│       ├── render_preview.py
│       ├── test_cs800t_preset.py            # 8 automated pytest verification cases
│       └── presets/                         # Ready-to-use .NP3 (0310), 33^3 .cube & JSON
├── z8-firmware/                             # Clean-room MIT Z8 companion Python tools ONLY
│   ├── README.md                            # Links to external SweetSourFox/fenestra-z8 fork
│   └── tools/
│       ├── audit_z8_full_attribution.py
│       ├── gen_opensource_zfg1.py
│       └── verify_z8_card.py
└── docs/
    ├── calibration-guide.md
    ├── np3-format-and-compatibility.md
    ├── z8-halation-grain-3dlut-architecture.md
    ├── assets/                              # Clean-room preset preview diagrams
    └── images/                              # Curated verification figures
```

---

## Clean-Room & Legal Notice

This repository is strictly **100% clean-room open-source (MIT License)**:
- Contains **zero** proprietary firmware binaries (`main.main`, `Z_8_*.bin`, `*.DAT`), **zero** decryption keys or XOR tables, **zero** copyrighted vendor LUT/grain binaries, **zero** proprietary camera RAW samples, and **zero** GPL or CC BY-NC-SA firmware source files or patches.
- All color science, `.NP3` (`0310`) serialization, CineStill 800T sensitometry presets, and procedural `ZFG1` silver-halide grain synthesis are original or derived exclusively from MIT/public technical specifications (see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)).
- Camera and product names (Nikon, EXPEED, NX Studio, Kodak, CineStill, Fujifilm, Sony, Canon, etc.) are trademarks of their respective owners and are used solely to describe technical interoperability and film-science research.
