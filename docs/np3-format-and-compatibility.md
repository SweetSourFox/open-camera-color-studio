# Nikon Flexible Color `.NP3` (`0310`) Binary Format & Compatibility Reference

This document summarizes the clean-room binary layout of Nikon Picture Control `.NP3` (`0310`) files implemented in [`calibrator/np3_format.py`](../calibrator/np3_format.py), cross-checked against public MIT-licensed community specifications (`ssssota/nikon-flexible-color-picture-control`, `YCX81/lut-to-np3`, `Pinksert/Nikon-Picture-Control-NCP-Analysis`) and Nikon's official Flexible Color camera specifications.

---

## 1. Nikon Picture Control Format Family

| Version Tag (`0x04..0x07`) | Extension | Camera Generation | Key Capabilities | Supported by This Tool |
| :---: | :---: | :--- | :--- | :---: |
| `0100` | `.NCP` | Legacy DSLR (D3/D700/D800 era) | Basic Sharpening / Contrast / Brightness / Saturation / Hue + curve | Inspector detection only |
| `0210` | `.NP2` | Newer DSLR (D810/D850/D500/D5) | Adds Clarity, 0.25-step sliders | Inspector detection only |
| `0300` | `.NP3` | **EXPEED 6** (`Z6/Z7/Z6II/Z7II/Z5/Zfc/Z30/Z50`, `D6/D780`) | Adds Mid-range Sharpening, Creative Picture Controls; **NO** Color Blender / **NO** 3-way Grading | Inspector detection only |
| **`0310`** | **`.NP3`** | **EXPEED 7 Flexible Color** (`Z6III`, `Z8 C3.00+`, `Z9 C5.10+`, `Zf C2.00+`, `Z50II`, `Z5II`, `ZR`) + **NX Studio 1.7.0+** | Full **Custom Tone Curve** (257×15-bit) + **8-Hue Color Blender** (H/C/B) + **3-Way Color Grading** (S/M/H) + **UTF-8 Comment** | **Full Read / Write / Fit / Validate** |

> **Important for EXPEED 6 Owners**: Attempting to copy a `0310` Flexible Color `.NP3` to a Z6/Z7/Z6II/Z7II/Z5/Zfc/Z30/Z50 will be ignored or rejected by the camera because EXPEED 6 bodies only parse `0300`. Use our `33³` or `65³ .cube` exports in Lightroom, Capture One, or DaVinci Resolve instead.

---

## 2. Verified `.NP3` (`0310`) Binary Layout `[社区开源实现]`

### File Size Modes
- **Basic (No Custom Curve, No Comment)**: exactly **`392` bytes**.
- **With Custom Tone Curve (No Comment)**: exactly **`978` bytes** (`392 B` header/params + `586 B` curve payload).
- **With Optional UTF-8 Comment**: adds `len(utf8_bytes) + 1` (plus `1` padding byte if odd so the chunk is 2-byte aligned) starting at `0x188`, shifting the custom tone curve immediately after the comment chunk.

### Header & Basic Parameters (`0x000 .. 0x187`)
| Offset | Size | Encoding | Field / Semantic |
| :---: | :---: | :--- | :--- |
| `0x000` | 3 B | ASCII | Magic `NPC` (`4E 50 43`) |
| `0x004` | 4 B | ASCII | Version `0310` (`30 33 31 30`) |
| `0x018` | 20 B | ASCII NUL-padded | In-camera Profile Name (`1..19` ASCII chars + NUL) |
| `0x040` | 1 B | `uint8` | `comment_len_u16` (`0` = no comment; max `256` UTF-16 code units; byte length = `comment_len_u16 * 2` when even-aligned) |
| `0x048` | 1 B | `uint8` | `sharpening`: `round(val * 4) + 128` (`-3.0..+9.0`, `0xFF` = Auto) |
| `0x050` | 1 B | `uint8` | `mid_range_sharpening`: `round(val * 4) + 128` (`-5.0..+5.0`) |
| `0x058` | 1 B | `uint8` | `clarity`: `round(val * 4) + 128` (`-5.0..+5.0`) |
| `0x110..0x138` (stride `8`) | 5 × 1 B | `uint8` | `contrast`, `highlights`, `shadows`, `white_level`, `black_level`: `round(val) + 128` (`-100..+100`) when no custom curve; **MUST all be `0x01` sentinel** when custom curve is enabled! |
| `0x140` | 1 B | `uint8` | `saturation`: `round(val) + 128` (`-100..+100`; `-100` for monochrome) |
| `0x148..0x15F` | 24 B | `int8` | **8-Hue Color Blender** (Red, Orange, Yellow, Green, Cyan, Blue, Purple, Magenta × 3 signed bytes `[Hue, Chroma, Brightness]` in `-100..+100`) |
| `0x168..0x182` | 3 × 8 B | `uint16 BE` + `uint8` + `int8` | **3-Way Color Grading** (`Highlights @ 0x168`, `Midtone @ 0x170`, `Shadows @ 0x178`, plus `Blending @ 0x180`, `Balance @ 0x181`): Hue `0..360°`, Chroma `0..100`, Brightness `-100..+100` |
| `0x187` | 1 B | `uint8` | Custom curve flag: `0x00` (off) or `0x02` (custom UDC tone curve present) |

### Custom Tone Curve Payload (`586` bytes, starting at `0x188 + comment_bytes`)
| Rel. Offset | Size | Encoding | Field |
| :---: | :---: | :--- | :--- |
| `+0x000` | 8 B | fixed bytes | UDC header `49 30 00 FF 00 FF 01 00` |
| `+0x008` | 1 B | `uint8` | `num_points` (`2..20`; default `17` from our fitter) |
| `+0x009` | 40 B | 20 × `(x, y)` `uint8` | Control points `(0..255)` strictly increasing in `x`, zero-padded to 20 pairs |
| `+0x031` | 23 B | `0x00` | Reserved zero padding |
| `+0x048` | 514 B | 257 × `uint16 BE` | Monotonic 15-bit LUT (`0..32767`) sampled by **PCHIP** (`PchipInterpolator` + `np.maximum.accumulate`) so cubic overshoot can never occur |

---

## 3. Stock Camera Import Instructions

1. Export your `.NP3` file with an ASCII filename (e.g., `CLASSIC1.NP3`).
2. Format or use an existing memory card in your Nikon camera, then copy `CLASSIC1.NP3` to:
   ```text
   <CARD_ROOT>/NIKON/CUSTOMPC/CLASSIC1.NP3
   ```
3. On your Nikon EXPEED 7 camera:
   - Open **Photo Shooting Menu → Manage Picture Control → Load/save → Copy to camera**.
   - Select your `.NP3` profile and save it into a custom slot (`C-1` through `C-9`).
4. Select the new custom Picture Control in shooting mode or Nikon NX Studio (`v1.7.0+`).

---

## 4. `zero_fc` vs `nikon_standard` Baseline Compensation

- **`zero_fc` (Default)**: Assumes the source camera capture was developed from a neutral 1:1 Flexible Color baseline (or RAW neutral profile). Color Blender chroma and global saturation are written directly without extra scaling.
- **`nikon_standard`**: Compensates for Nikon's Standard Picture Control having approximately `1.252×` baseline chroma relative to neutral Flexible Color (as documented in `YCX81/lut-to-np3`). Use this mode when converting a LUT that was originally built on top of Nikon Standard JPEG output.
