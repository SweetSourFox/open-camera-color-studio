# Physical Film Stock Pairing Guide (`.cube` LUT ↔ Halation Style/Level ↔ Film Grain)

**English** | [简体中文](film-stock-pairing-guide.zh-CN.md) · [Back to Repository Home](../README.md)

This guide maps every `.cube` / `.NP3` preset in **Open Camera Color Studio** (and the 19-LUT card starter pack) to its physically accurate **Optical Halation Style & Strength**, **Film Grain Strength & Size**, **XM6 vs. ARM Grain Engine choice**, and **HDR / HLG / HEIF compatibility** so SOOC images behave like real film stocks rather than arbitrary digital overlays.

---

## 1. Optical Pipeline Order & Menu Controls

### Execution Order Inside the Camera Pipeline
1. **14-bit NEF RAW**: Always **`0-diff` untouched** regardless of LUT, Halation, or Film Grain settings.
2. **Pre-LUT Optical Halation (`style=3` `"Halation Real"` / `style=4` `"Halation Aura"`)**: Executes optically **before** the `33³ .cube` LUT (`Halation V6 -> 3D LUT -> Film Grain`), so theatrical `2383` or matte print highlight roll-off never suppresses the specular red-backscatter trigger knee.
3. **Post-LUT Lens Diffusion (`style=0..2` `"Standard"` / `"Black Mist"` / `"White Mist"`)**: Simulates physical on-lens optical mist filters **after** color grading (`3D LUT -> Optical HDF -> Film Grain`).

### Halation Styles & Strength Levels (`HDF Style` & `Optical HDF`)

| Menu Option | Physical Analog | Recommended Usage |
| :--- | :--- | :--- |
| **`Off` (`0`)** | Effective anti-halation dye or **Remjet** carbon backing | **Default for all Remjet cinema stocks (`Vision3 500T/250D`, `Eterna`), C-41 consumer/pro negatives (`Portra 400`, `Gold 200`, `Pro 400H`), E-6 slides, and B&W.** |
| **`Halation Real`** (`红晕·写实`, `style=3`) | Real 35mm **CineStill 800T** red backscatter (no Remjet; calibrated to `p0` continuous HDR oracle: crisp ring, clean cobalt blues, zero flat-field red wash) | **`Medium` (`中`)**: most physically accurate night/neon CineStill 800T SOOC look.<br>**`Weak` (`弱`)**: daytime CS800T backlit rim/chrome highlights, or clear-base **Harman Phoenix II**.<br>**`Strong` (`强`)**: pushed ISO 1600–3200 night neon or heavily overexposed tungsten bulbs. |
| **`Halation Aura`** (`红晕·电影`, `style=4`) | Stylized cinematic far-tail halation (~1.45× wider monotonic exponential glow skirt) | **`Weak` or `Medium`**: moody night cinema/portraits when you want a softer glowing skirt around shop windows and streetlights. Avoid `Strong` in daylight or on large white walls/signs. |
| **`Black Mist`** (`黑柔 (通透)`, `style=1`) | On-lens **Tiffen Black Pro-Mist** 1/8–1/4 diffusion filter (neutral white highlight bloom, clean deep shadows) | Optional **lens filter** look for Remjet-backed cinema stocks (`Vision3 500T/250D`, `Eterna 500T`) or portraits (`PRO Neg. Hi`, `Pro 160C`). **Not** film-base red halation. |
| **`White Mist`** (`白柔 (柔雾)`, `style=2`) | On-lens **White Mist** dreamy haze filter (lifted veil & glow) | Creative soft-highlight portraits or vintage dreamy daylight scenes. |
| **`Standard`** (`标准`, `style=0`) | Balanced Ricoh GR HDF highlight glow | Neutral digital HDF diffusion when no specific film red-base glow is wanted. |

### Film Grain Controls (`Film Grain = Zf Grain`) & the `XM6 Engine` Choice

- **`Grain Strength` (`0–6`)**:
  - `0`: Grain Off.
  - `1–2`: Fine-grain ISO 50–250 emulsions (`Velvia 50`, `Astia 100F`, `Acros 100`, `Portra 400`, `Vision3 250D`).
  - `3`: Standard medium-speed ISO 400–500 (`Vision3 500T`, `CS800T` daytime, `Superia X-TRA 400`, `Gold 200` punchier look).
  - `4`: Classic ISO 800 / vintage coarse grain (`CS800T` night, `ORWO NC500`, `Harman Phoenix II 200`, `Pro 800Z`).
  - `5–6`: Deliberate pushed-film (+2/+3 EV) gritty aesthetic.
- **`Grain Size` (`Small` / `Medium` / `Large`)**:
  - `Small`: T-Grain / ultra-fine crystal structure (ISO 50–400 fine stocks: `Portra 400`, `Vision3 250D`, E-6 slides, `Acros 100`).
  - `Medium`: Classic ISO 400–800 silver-halide clump size (`CS800T`, `Vision3 500T`, `Superia 400`, `ORWO NC500`).
  - `Large`: Coarse experimental emulsions (`Harman Phoenix II`) or heavily pushed night shots.
- **`Grain Sharpness` (`Sharp` recommended vs. `Zf Exact`)**:
  - **`Sharp` (recommended)**: Blurs only the signed grain delta so native 45.7 MP lens sharpness stays intact.
  - **`Zf Exact`**: Replicates Nikon Zf's full-image `BlurLineRing` smoothing.
- **`XM6 Engine` (`Auto` vs. `ARM Only` — Important Grain Physics Note!)**:
  - **`XM6 Engine = Auto` (fastest)**: Routes Still Grain to the hardware CEVA-XM6 DSP, which uses a more uniform midtone/highlight tone knee (`knee_lo=32, knee_hi=224`).
  - **`XM6 Engine = ARM Only`**: Runs the **Shadow-Weighted NegGrain V2** ARM NEON kernel (`11.5×` shadow-to-highlight ratio — pronounced tactile grain in thin `Y=20–65` shadows and clean, smooth `Y>=170` highlights matching real color negatives). Choose `ARM Only` when maximum physical negative grain authenticity matters more than single-shot XM6 speed.

---

## 2. Preset Pairing Matrix — V5 Spectral Film Suite (`presets/spectral-film-v5/`)

> Applies equally to **Kodak `2383` Print** (`presets/`), **Direct-Negative** (`presets-direct-negative/`), and **Cinema Log** (`presets-cinema/`) variants unless noted otherwise.

| Preset `.cube` File | Stock & Lab Path | Halation Style | Halation Level | Grain Strength | Grain Size | Sharpness | Physical Rationale |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `CS800T_Night_DirectNeg_V5_33.cube`<br>`CS800T_Night_V5_33.cube`<br>`CS800T_Night_V5_Cinema_33.cube` | **CineStill 800T (Night / Tungsten)** | **`Halation Real`** *(or `Halation Aura` for stylized neon)* | **`Medium`** *(use `Strong` for pushed ISO 1600)* | **`3–4`** | **`Medium`** | **`Sharp`** | Remjet-stripped Vision3 500T rated at ISO 800; strong real crimson backscatter on specular tungsten/LED cores (`0.65%–1.85%W` FWHM). |
| `CS800T_Day_DirectNeg_V5_33.cube`<br>`CS800T_Day_V5_33.cube` | **CineStill 800T (Daylight)** | **`Halation Real`** | **`Weak`** *(`Medium` only in hard backlight)* | **`3`** | **`Medium`** | **`Sharp`** | Avoids over-blooming daytime skies while keeping subtle red rim fringing around specular chrome/sunlight. |
| `Harman_Phoenix_II_V5_33.cube` | **Harman Phoenix II 200** | **`Halation Real`** *(offline CLI also has `profile=1` Amber)* | **`Weak`** (day) / **`Medium`** (night/backlit) | **`4–5`** | **`Medium` or `Large`** | **`Sharp`** | Clear-base emulsion lacks an anti-halation dye layer (producing real warm halation) and has coarser classic crystals (`centroid = 0.0835 cy/px`). |
| `Vision3_500T_Night_V5_33.cube`<br>`Vision3_500T_Night_DirectNeg_V5_33.cube`<br>`Vision3_500T_Night_V5_Cinema_33.cube` | **Kodak Vision3 500T 5219 (Night)** | **`Off`** *(optional lens filter: `Black Mist` `Weak`)* | **`Off`** | **`3`** | **`Medium`** *(or `Small`)* | **`Sharp`** | **Has opaque carbon Remjet backing — zero red halation in real life!** Fine Vision3 T-Grain structure (`median sigma_Y = 0.0163`). |
| `Vision3_500T_Day_V5_33.cube`<br>`Vision3_500T_Day_DirectNeg_V5_33.cube` | **Kodak Vision3 500T 5219 (Day)** | **`Off`** | **`Off`** | **`2–3`** | **`Small` or `Medium`** | **`Sharp`** | Remjet absorbs base reflection; clean daylight cinema latitude. |
| `Vision3_250D_5207_V5_33.cube`<br>`Vision3_250D_5207_DirectNeg_V5_33.cube`<br>`Vision3_250D_5207_V5_Cinema_33.cube` | **Kodak Vision3 250D 5207** | **`Off`** *(optional lens filter: `Black Mist` `Weak`)* | **`Off`** | **`2`** | **`Small`** | **`Sharp`** | Remjet intact (no red halation); ultra-fine ISO 250 daylight cinema T-Grain. |
| `Kodak_Portra_400_V5_33.cube` | **Kodak Portra 400** | **`Off`** | **`Off`** | **`1–2`** | **`Small`** | **`Sharp`** | Effective C-41 anti-halation dye + world-class fine tabular grain (`PGI 37`, `median sigma_Y = 0.0155`). |
| `Kodak_Gold_200_V5_33.cube` | **Kodak Gold 200 (GB200)** | **`Off`** | **`Off`** | **`2–3`** | **`Small` or `Medium`** | **`Sharp`** | Standard C-41 anti-halation layer; warm consumer emulsion with slightly livelier visible grain than Portra 400 (`PGI 44`). |
| `ORWO_NC500_V5_33.cube` | **ORWO Wolfen NC500** | **`Off`** *(or `Halation Real` `Weak` only on extreme point lights)* | **`Off`** | **`4`** | **`Medium`** | **`Sharp`** | Dye anti-halation layer keeps reflections minimal; coarse vintage cine-derived grain (`centroid = 0.0898 cy/px`). |

---

## 3. Preset Pairing Matrix — Card Starter LUT Pack (`01_Fuji_Film/` & `02_Kodak_Cinema/`)

| Folder / `.cube` File | Stock Character | Halation Style | Halation Level | Grain Strength | Grain Size | Sharpness | Physical Rationale |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| `01_Fuji_Film/Velvia_50.cube`<br>`01_Fuji_Film/Fortia_SP_50.cube`<br>`01_Fuji_Film/Astia_100F.cube` | ISO 50–100 E-6 Color Reversal Slides | **`Off`** | **`Off`** | **`Off` or `1`** | **`Small`** | **`Sharp`** | Reversal slides have dark base/AH backing and ultra-fine RMS `7–9` granularity. |
| `01_Fuji_Film/Provia_400X.cube` | ISO 400 E-6 High-Speed Slide | **`Off`** | **`Off`** | **`2`** | **`Small`** | **`Sharp`** | Crisp RMS `11` reversal slide grain, zero red halation. |
| `01_Fuji_Film/Fuji_Pro_160C.cube`<br>`01_Fuji_Film/PRO_Neg_Hi.cube` | ISO 160 Studio/Portrait Negatives | **`Off`** *(optional `Black Mist Weak`)* | **`Off`** | **`1–2`** | **`Small`** | **`Sharp`** | Ultra-clean fine portrait negative stocks. |
| `01_Fuji_Film/Pro_400H.cube` | ISO 400 4th-Color-Layer Pro Negative | **`Off`** | **`Off`** | **`2`** | **`Small` or `Medium`** | **`Sharp`** | Smooth pastel tones with controlled ISO 400 grain. |
| `01_Fuji_Film/Superia_X-TRA_400.cube` | ISO 400 Everyday Consumer C-41 | **`Off`** | **`Off`** | **`3`** | **`Medium`** | **`Sharp`** | Classic 4-layer snapshot negative with visible mid-fine grain. |
| `01_Fuji_Film/Fuji_Pro_800Z.cube` | ISO 800 High-Speed Portrait/Event C-41 | **`Off`** | **`Off`** | **`3–4`** | **`Medium`** | **`Sharp`** | Higher-speed negative grain; still has C-41 AH layer (no 800T-style red glow). |
| `01_Fuji_Film/Eterna_500T.cube`<br>`01_Fuji_Film/Eterna_Vivid.cube` | Fuji Remjet Cinema Motion Picture | **`Off`** *(optional `Black Mist Weak`)* | **`Off`** | **`2–3`** (`500T`) / **`2`** (`Vivid`) | **`Medium`** (`500T`) / **`Small`** (`Vivid`) | **`Sharp`** | Genuine Eterna cinema stock has opaque Remjet backing (no red halation). |
| `01_Fuji_Film/Acros_100.cube`<br>`01_Fuji_Film/ACROS+Ye.cube`<br>`01_Fuji_Film/ACROS+R.cube`<br>`01_Fuji_Film/ACROS+G.cube` | ISO 100 Fine-Σ Monochrome Film | **`Off`** *(firmware auto-skips color halation on mono)* | **`Off`** | **`1–2`** *(or `3–4 / Medium` for pushed look)* | **`Small`** | **`Sharp`** | Neopan 100 Acros RMS `7` world-leading smoothness. |
| `02_Kodak_Cinema/CineStill_800T.cube` | CineStill 800T Starter | **`Halation Real`** | **`Medium`** *(night)* / **`Weak`** *(day)* | **`3–4`** | **`Medium`** | **`Sharp`** | Same as V5 CS800T above. |
| `02_Kodak_Cinema/Portra_400.cube` | Kodak Portra 400 Starter | **`Off`** | **`Off`** | **`1–2`** | **`Small`** | **`Sharp`** | Same as V5 Portra 400 above. |
| `02_Kodak_Cinema/V3_250D_2383.cube` | Vision3 250D → 2383 Print | **`Off`** | **`Off`** | **`2`** | **`Small`** | **`Sharp`** | Remjet cinema stock + fine 250D grain. |
| `02_Kodak_Cinema/V3_500T_2383.cube` | Vision3 500T → 2383 Print | **`Off`** *(optional `Black Mist Weak`)* | **`Off`** | **`3`** | **`Medium`** | **`Sharp`** | Remjet cinema stock + 500T T-Grain. |

---

## 4. Field Tips: Metering & One-Switch `Per-NP3` Automation

1. **Night Metering for Authentic Red Halation**: Use Nikon **Highlight-Weighted Metering** (`亮部重点测光`) or **`-0.3` to `-0.7 EV`** exposure compensation at night. Keeping point lights localized (near specular saturation while surrounding walls/signage stay exposed properly) produces sharp crimson halos around light fixtures instead of washing out bright buildings.
2. **Use `Apply Mode = Per-NP3` for Effortless Stock Switching**: Pair a `.NP3` into Nikon Custom Picture Control slots (`C-1` CineStill 800T, `C-2` Portra 400 / PRO Neg. Hi, `C-3` ACROS+R), configure the recommended Halation + Grain values, and run **`Bind Active NP3`**. Setting **`Apply Mode = Per-NP3`** automatically applies Red Halation only when you switch to your CineStill slot, and keeps clean zero-halation rendering on Portra/Vision3/Acros.

---

## 5. HDR / HLG / 10-bit HEIF (`.HIF`) Compatibility

| Camera Tone / Output Mode | Still Grading (LUT + Halation + Grain) | Live View WYSIWYG (`Layer 0`) | Live Photo Clip | Details |
| :--- | :---: | :---: | :---: | :--- |
| **8-bit SDR JPEG (`NV16`)** | **Supported** | **Supported (`NV12`)** | **Supported** | Full 8-bit Rec.709/sRGB BT.601 YCbCr pipeline (`Stage 0/1/2`). |
| **HLG 10-bit HEIF (`.HIF`, Tone Mode = HLG)** | **Not supported (Safe Bypass)** | **Bypassed cleanly** | **Aborted cleanly** | Nikon `.NP3` Flexible Color is disabled in HLG mode; custom still/live planes require 8-bit `format=1, layout=0` (`NV16`) / 8-bit `NV12`. Any 10-bit HLG surface is cleanly skipped (`0-touch`, zero crash or corruption). |
| **10-bit SDR HEIF (`.HIF`)** | **Not supported (Safe Bypass)** | **Supported only if LV is 8-bit `NV12`** | **Requires `JPEG` / `RAW+JPEG`** | 10-bit `.HIF` still buffers are not 8-bit `NV16` and fail closed harmlessly; 14-bit NEF RAW remains `0-diff`. |
| **In-Camera `HDR Overlay` (when set to 8-bit JPEG)** | **Best-effort / SDR JPEG only** | N/A | N/A | Processed only if Nikon's HDR merge emits standard 8-bit `format=1, layout=0` NV16; otherwise safely bypassed. |
| **14-bit NEF RAW** | **`0-diff` Preserved** | Independent | Works with `RAW + JPEG` | Shoot `RAW + JPEG` to keep both stylized film SOOC JPEGs and untouched 14-bit NEFs. |
