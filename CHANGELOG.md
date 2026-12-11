# Changelog

All notable releases of **Open Camera Color Studio** (100% Pure MIT) are documented in this file.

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
