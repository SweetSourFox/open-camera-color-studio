# Clean-Room V2 Shadow-Weighted Negative Film Grain (`z8_film_grain_v2`)

This directory contains **100% clean-room C source (`CC BY-NC-SA 4.0 + EXCEPTIONS.md`)** (`z8_film_grain_v2.h` and `z8_film_grain_v2.c`) parsing standard `27,588`-byte `ZFG1` `83×83` empirical Wiener NPS grain tables.

## Physical Modeling Over Stock Linear `ZFG1` Grain
- **Color Negative Exposure-Grain Physics**: Scanned/printed color negative film exhibits strong grain in **thin shadows** (where low silver/dye density requires scanner/print gain amplification) and clean, visually masked smoothness in **dense highlights**.
- Stock `z8_zf_grain` applied flat `~6.8 ADU` noise deep into `Y=170..220` highlights. `z8_film_grain_v2.h` modulates `ZFG1` maps with a smooth shadow-weighted envelope `g_neg_grain_luma_q8[256]` (peak at `Y=20..68`, monotonic roll-off to `0` at `Y >= 225`), prime `83×83` per-tile hash flip/transpose anti-tiling, and subtle shadow-only CMY dye-cloud chroma noise (`Y < 160`).
- **Measured Curve (`str=4, sz=2`)**: Shadow (`Y=20–65`) `5.88 ADU` vs Highlight (`Y=170–240`) `0.51 ADU` (**`11.49×` shadow/highlight ratio**, bit-exact x86_64 == AArch64).
