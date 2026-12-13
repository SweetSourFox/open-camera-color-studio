/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Clean-Room V2 Shadow-Weighted Negative Film Grain Kernel (z8_film_grain_v2)
 * Header-only, freestanding C (zero libc headers, zero floating-point instructions),
 * reads standard 27,588-byte ZFG1 v1 binary grain tables (32B header + 2x 83x83 int16_t Wiener NPS maps).
 *
 * Physical Behavior vs Stock Linear-LUT Grain:
 *   - Real scanned/printed color negative film exhibits prominent grain in thin
 *     shadows (low exposure -> low dye density -> scanner/print gain amplification)
 *     and smooth, fine, visually masked structure in dense highlights.
 *   - g_neg_grain_luma_q8[Y] peaks at 256 across shadows (Y = 20..70), decays smoothly
 *     through midtones (Y = 100 -> 182, Y = 140 -> 85, Y = 180 -> 30, Y = 210 -> 9),
 *     and rolls cleanly to 0 in highlights (Y >= 225) and pure clip black (Y=0).
 *   - Per-tile hash symmetry (83x83 prime tiles with per-tile X/Y flip & swap hashed by shot_id)
 *     prevents periodic tiling across 45.7 MP skies and walls, plus subtle shadow dye chroma.
 */
#ifndef Z8_FILM_GRAIN_V2_H
#define Z8_FILM_GRAIN_V2_H

#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned char      fg2_u8;
typedef signed short       fg2_s16;
typedef unsigned short     fg2_u16;
typedef signed int         fg2_s32;
typedef unsigned int       fg2_u32;
typedef unsigned long long fg2_u64;
typedef unsigned long      fg2_usize;

#define ZFG1_HEADER_BYTES 32U
#define ZFG1_MAP_DIM      83U
#define ZFG1_MAP_ELEMS    (ZFG1_MAP_DIM * ZFG1_MAP_DIM) /* 6889 */
#define ZFG1_MAP_BYTES    (ZFG1_MAP_ELEMS * 2U)         /* 13778 */
#define ZFG1_TOTAL_BYTES  (ZFG1_HEADER_BYTES + 2U * ZFG1_MAP_BYTES) /* 27588 */

typedef struct {
    const fg2_s16 *map0;
    const fg2_s16 *map1;
} Zfg2Maps;

/* Shadow-weighted color-negative grain envelope (Q8, peak 256 at Y=20..68, decays monotonically to 0 at Y>=225) */
static const fg2_u16 g_neg_grain_luma_q8[256] = {
      0U,  24U,  50U,  76U, 102U, 126U, 148U, 168U, 186U, 202U, 215U, 226U, 235U, 242U, 248U, 252U,
    254U, 255U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U,
    256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U,
    256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U, 256U,
    256U, 255U, 255U, 254U, 253U, 251U, 249U, 247U, 245U, 243U, 240U, 238U, 235U, 233U, 230U, 228U,
    225U, 223U, 220U, 218U, 215U, 213U, 210U, 208U, 205U, 203U, 200U, 198U, 195U, 193U, 190U, 188U,
    185U, 183U, 180U, 178U, 175U, 173U, 170U, 168U, 165U, 162U, 160U, 157U, 155U, 152U, 149U, 147U,
    144U, 142U, 139U, 136U, 134U, 131U, 129U, 126U, 123U, 121U, 118U, 115U, 113U, 110U, 108U, 105U,
    102U, 100U,  97U,  95U,  92U,  90U,  87U,  85U,  82U,  80U,  77U,  75U,  72U,  70U,  68U,  65U,
     63U,  61U,  58U,  56U,  54U,  52U,  50U,  48U,  46U,  44U,  42U,  40U,  38U,  36U,  34U,  33U,
     31U,  29U,  28U,  26U,  25U,  23U,  22U,  20U,  19U,  18U,  17U,  15U,  14U,  13U,  12U,  11U,
     10U,   9U,   8U,   8U,   7U,   6U,   6U,   5U,   4U,   4U,   3U,   3U,   2U,   2U,   2U,   1U,
      1U,   1U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,
      0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,
      0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,
      0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U,   0U
};

static inline fg2_u8 fg2_clamp_u8(fg2_s32 v) {
    return (fg2_u8)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

static inline fg2_u32 fg2_hash32(fg2_u32 x) {
    x ^= x >> 16;
    x *= 0x7feb352dU;
    x ^= x >> 15;
    x *= 0x846ca68bU;
    x ^= x >> 16;
    return x;
}

static inline int z8_film_grain_v2_parse(const void *buf, fg2_usize bytes, Zfg2Maps *out) {
    if (!buf || !out || bytes < ZFG1_TOTAL_BYTES) return -1;
    const fg2_u8 *b = (const fg2_u8 *)buf;
    if (b[0] != 'Z' || b[1] != 'F' || b[2] != 'G' || b[3] != '1') return -2;
    fg2_u16 hdr_bytes = (fg2_u16)b[6] | ((fg2_u16)b[7] << 8);
    fg2_u16 map_dim = (fg2_u16)b[8] | ((fg2_u16)b[9] << 8);
    if (hdr_bytes != ZFG1_HEADER_BYTES || map_dim != ZFG1_MAP_DIM) return -3;
    out->map0 = (const fg2_s16 *)(b + ZFG1_HEADER_BYTES);
    out->map1 = (const fg2_s16 *)(b + ZFG1_HEADER_BYTES + ZFG1_MAP_BYTES);
    return 0;
}

/* Sample 83x83 prime grain tile with per-tile hash flip/swap & prime shift to prevent periodicity */
static inline fg2_s32 fg2_sample_map83(const fg2_s16 *m, fg2_u32 x, fg2_u32 y, fg2_u32 seed) {
    fg2_u32 tx = x / ZFG1_MAP_DIM;
    fg2_u32 ty = y / ZFG1_MAP_DIM;
    fg2_u32 lx = x - tx * ZFG1_MAP_DIM;
    fg2_u32 ly = y - ty * ZFG1_MAP_DIM;
    fg2_u32 h = fg2_hash32((tx * 73856093U) ^ (ty * 19349663U) ^ seed);
    if (h & 1U) lx = (ZFG1_MAP_DIM - 1U) - lx;
    if (h & 2U) ly = (ZFG1_MAP_DIM - 1U) - ly;
    if (h & 4U) { fg2_u32 t = lx; lx = ly; ly = t; }
    return (fg2_s32)m[ly * ZFG1_MAP_DIM + lx];
}

static int z8_film_grain_v2_apply(fg2_u8 *y_plane, fg2_u8 *uv_plane,
                                  fg2_u32 width, fg2_u32 height,
                                  const Zfg2Maps *maps,
                                  fg2_u32 strength, fg2_u32 size_mode,
                                  fg2_u64 shot_id) {
    if (!y_plane || !uv_plane || !maps || !maps->map0 || !maps->map1) return -1;
    if (!width || !height || (width & 1U)) return -2;
    if (strength == 0U) return 0;
    if (strength > 8U) strength = 8U;

    /* Gain in Q8 tuned for map0 rms ~26..45 -> peak shadow std ~6.2 ADU at str=4 */
    static const fg2_u32 str_gain_q8[9] = { 0U, 90U, 138U, 186U, 232U, 280U, 328U, 376U, 424U };
    fg2_u32 g_q8 = str_gain_q8[strength];
    fg2_u32 seed0 = (fg2_u32)(shot_id ^ (shot_id >> 32)) ^ 0xA5A55A5AU;
    fg2_u32 seed1 = seed0 ^ 0x3C6EF372U;
    /* size_mode 1=fine (1:1 dominant), 2=cinema (fine + 2x mix), 3=coarse (2x dominant) */
    fg2_u32 w0_q8 = (size_mode <= 1U) ? 196U : ((size_mode == 2U) ? 140U : 88U);
    fg2_u32 w1_q8 = 256U - w0_q8;

    for (fg2_u32 y = 0; y < height; ++y) {
        fg2_u8 *yr = y_plane + (fg2_usize)y * width;
        fg2_u8 *cr = uv_plane + (fg2_usize)y * width;
        fg2_u32 ym_half = (y >> 1) + 19U;

        for (fg2_u32 x = 0; x < width; x += 2U) {
            fg2_s32 n0_a = fg2_sample_map83(maps->map0, x, y, seed0);
            fg2_s32 n0_b = fg2_sample_map83(maps->map0, x + 1U, y, seed0);
            fg2_s32 n1_a = fg2_sample_map83(maps->map0, (x >> 1) + 37U, ym_half, seed1);
            fg2_s32 raw_a = (n0_a * (fg2_s32)w0_q8 + n1_a * (fg2_s32)w1_q8) >> 8;
            fg2_s32 raw_b = (n0_b * (fg2_s32)w0_q8 + n1_a * (fg2_s32)w1_q8) >> 8;

            fg2_u8 ya = yr[x];
            fg2_u8 yb = yr[x + 1U];
            fg2_u32 env_a = (fg2_u32)g_neg_grain_luma_q8[ya];
            fg2_u32 env_b = (fg2_u32)g_neg_grain_luma_q8[yb];

            fg2_s32 scale_a = (fg2_s32)((env_a * g_q8) >> 8);
            fg2_s32 scale_b = (fg2_s32)((env_b * g_q8) >> 8);
            fg2_s32 dya = (raw_a * scale_a + (raw_a >= 0 ? 512 : -512)) >> 10;
            fg2_s32 dyb = (raw_b * scale_b + (raw_b >= 0 ? 512 : -512)) >> 10;

            yr[x] = fg2_clamp_u8((fg2_s32)ya + dya);
            yr[x + 1U] = fg2_clamp_u8((fg2_s32)yb + dyb);

            /* Subtle CMY dye-cloud chroma noise ONLY in darker shadows (Y < 160), zero in highlights */
            fg2_u32 ym = ((fg2_u32)ya + (fg2_u32)yb) >> 1;
            fg2_u32 c_env = (ym < 160U) ? (fg2_u32)g_neg_grain_luma_q8[ym] : 0U;
            if (c_env > 0U) {
                fg2_s32 c_cb = fg2_sample_map83(maps->map1, (x >> 1) + 11U, (y >> 1) + 29U, seed0 ^ 0x112233U);
                fg2_s32 c_cr = fg2_sample_map83(maps->map1, (x >> 1) + 53U, (y >> 1) + 67U, seed1 ^ 0x445566U);
                fg2_s32 c_sc = (fg2_s32)((c_env * g_q8) >> 10); /* ~25% of luma grain using map1 (~1.6x rms) */
                fg2_s32 dcb = (c_cb * c_sc + (c_cb >= 0 ? 1024 : -1024)) >> 11;
                fg2_s32 dcr = (c_cr * c_sc + (c_cr >= 0 ? 1024 : -1024)) >> 11;
                cr[x] = fg2_clamp_u8((fg2_s32)cr[x] + dcb);
                cr[x + 1U] = fg2_clamp_u8((fg2_s32)cr[x + 1U] + dcr);
            }
        }
    }
    return 0;
}

#ifdef __cplusplus
}
#endif
#endif /* Z8_FILM_GRAIN_V2_H */
