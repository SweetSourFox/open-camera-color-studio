/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Clean-Room V3 Physical Dual-Channel Spectral Red Halation Kernel (z8_halation_v3)
 * Header-only, freestanding C (zero libc headers, zero floating-point instructions),
 * <= 512 KiB caller workspace, full-range BT.601 NV16 4:2:2 in/out.
 *
 * Physical upgrades over V2 (z8_halation_v2.c):
 *   1. Independent Red-Emulsion & Green-Emulsion Back-Reflection Drivers:
 *        - Red driver:   0.922*R + 0.078*G + 0.000*B, knee 36000 (~0.55 lin)
 *          Fixes V2's ~11% red neon suppression while preserving 100% blue/cyan block.
 *        - Green driver: 0.180*R + 0.820*G + 0.000*B, knee 46000 (~0.70 lin)
 *          Eliminates fake green wash around pure-red neon and confines green-layer
 *          bloom to high-luminance green/white sources.
 *   2. Exact Center-Aligned Bilinear Upsampling on BOTH X and Y across pyramid & Stage 3:
 *        Eliminates V2's block-height (~24 px at 45.7MP) vertical stair-step banding.
 *   3. Calibrated Dual-Profile TIR/Exponential PSF & Photographic Shoulder Attenuation:
 *        - profile 0 (CineStill 800T 5219): wide crimson TIR skirt + tight orange core + 6.3% RG bleed
 *        - profile 1 (Harman Phoenix II 200): warmer amber-orange halo + 13.3% RG bleed
 *        - Stage 3 highlight headroom shoulder: head = 65535 - ((L * 115) >> 8)
 */
#ifndef Z8_HALATION_V3_H
#define Z8_HALATION_V3_H

#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned char      hz3_u8;
typedef unsigned short     hz3_u16;
typedef signed int         hz3_s32;
typedef unsigned int       hz3_u32;
typedef unsigned long long hz3_u64;
typedef unsigned long      hz3_usize;

#define HDF_V3_MAX_WIDTH    8256U
#define HDF_V3_MAX_HEIGHT   5504U
#define HDF_V3_GRID_MAX_DIM 344U
#define HDF_V3_GRID_STRIDE  352U
#define HDF_V3_GRID_N0_CAP  68608U
#define HDF_V3_GRID_N1_CAP  19200U
#define HDF_V3_GRID_N2_CAP  6144U
#define HDF_V3_VROW_PAD     40U

typedef struct {
    hz3_u32 block_size;
    hz3_u32 gw, gh, gws;
    hz3_u32 gw1, gh1, gws1;
    hz3_u32 gw2, gh2, gws2;
    hz3_u16 grid_r[HDF_V3_GRID_N0_CAP];
    hz3_u16 grid_g[HDF_V3_GRID_N0_CAP];
    hz3_u16 lvl1[HDF_V3_GRID_N1_CAP];
    hz3_u16 lvl2[HDF_V3_GRID_N2_CAP];
    hz3_u32 acc_r[HDF_V3_GRID_STRIDE];
    hz3_u32 acc_g[HDF_V3_GRID_STRIDE];
    hz3_u16 tmp_row[HDF_V3_GRID_STRIDE + HDF_V3_VROW_PAD];
    hz3_u16 vrow_r[HDF_V3_GRID_STRIDE + HDF_V3_VROW_PAD];
    hz3_u16 vrow_g[HDF_V3_GRID_STRIDE + HDF_V3_VROW_PAD];
    hz3_u16 gx1[HDF_V3_GRID_STRIDE];
    hz3_u8  fx1[HDF_V3_GRID_STRIDE];
    hz3_u16 gx2[HDF_V3_GRID_STRIDE];
    hz3_u8  fx2[HDF_V3_GRID_STRIDE];
    hz3_u16 gx_arr[HDF_V3_MAX_WIDTH];
    hz3_u8  fx_arr[HDF_V3_MAX_WIDTH];
} HdfV3Workspace;

_Static_assert(sizeof(HdfV3Workspace) <= 524288U, "HdfV3Workspace must fit in 512 KiB");

static hz3_u16 g_v3_srgb_to_lin_q16[256];
static hz3_u8  g_v3_lin_q12_to_srgb[4097];
static int     g_v3_luts_init = 0;

static void hz3_zero(void *dst, hz3_usize n) {
    hz3_u8 *p = (hz3_u8 *)dst;
    for (hz3_usize i = 0; i < n; ++i) p[i] = 0U;
}

static void hz3_copy_u16(hz3_u16 *dst, const hz3_u16 *src, hz3_u32 n) {
    for (hz3_u32 i = 0; i < n; ++i) dst[i] = src[i];
}

static hz3_u32 hz3_isqrt_u64(hz3_u64 x) {
    hz3_u64 r = 0ULL, bit = 1ULL << 62;
    while (bit > x) bit >>= 2;
    while (bit != 0ULL) {
        if (x >= r + bit) {
            x -= r + bit;
            r = (r >> 1) + bit;
        } else {
            r >>= 1;
        }
        bit >>= 2;
    }
    return (hz3_u32)r;
}

static void hz3_init_gamma_luts(void) {
    if (g_v3_luts_init) return;
    for (hz3_u32 i = 0; i < 256U; ++i) {
        if (i <= 10U) {
            g_v3_srgb_to_lin_q16[i] = (hz3_u16)((i * 65535U + 1647U) / 3295U);
        } else {
            hz3_u64 num = ((hz3_u64)i * 1000ULL + 14025ULL) * 65535ULL;
            hz3_u64 t = (num + 134512ULL) / 269025ULL;
            if (t > 65535ULL) t = 65535ULL;
            hz3_u64 t2 = (t * t + 32768ULL) >> 16;
            hz3_u64 sq = hz3_isqrt_u64(t << 16);
            hz3_u64 blend = (39322ULL * sq + 26214ULL * t + 32768ULL) >> 16;
            hz3_u64 lin = (t2 * blend + 32768ULL) >> 16;
            if (lin > 65535ULL) lin = 65535ULL;
            g_v3_srgb_to_lin_q16[i] = (hz3_u16)lin;
        }
    }
    g_v3_srgb_to_lin_q16[255] = 65535U;

    for (hz3_u32 k = 0; k <= 4096U; ++k) {
        hz3_u32 lin16 = (k == 4096U) ? 65535U : (k << 4);
        hz3_u32 best_i = 0U;
        for (hz3_u32 i = 0; i < 255U; ++i) {
            hz3_u32 mid = ((hz3_u32)g_v3_srgb_to_lin_q16[i] +
                           (hz3_u32)g_v3_srgb_to_lin_q16[i + 1U] + 1U) >> 1;
            if (lin16 >= mid) best_i = i + 1U;
            else break;
        }
        g_v3_lin_q12_to_srgb[k] = (hz3_u8)best_i;
    }
    g_v3_luts_init = 1;
}

static inline hz3_u8 hz3_clamp_u8(hz3_s32 v) {
    return (hz3_u8)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

static inline hz3_u16 hz3_lin_q16(hz3_u8 s) {
    return g_v3_srgb_to_lin_q16[s];
}

static inline hz3_u8 hz3_srgb_u8(hz3_u32 lq16) {
    if (lq16 >= 65535U) return 255U;
    return g_v3_lin_q12_to_srgb[(lq16 + 8U) >> 4];
}

static inline void hz3_upsample_coord_q8(hz3_u32 dst_pos, hz3_u32 dst_n, hz3_u32 src_n,
                                         hz3_u16 *idx0, hz3_u8 *frac) {
    if (src_n <= 1U || dst_n == 0U) {
        *idx0 = 0U;
        *frac = 0U;
        return;
    }
    hz3_u64 pos_q8 = (((hz3_u64)dst_pos * 2ULL + 1ULL) * (hz3_u64)src_n * 128ULL) / (hz3_u64)dst_n;
    if (pos_q8 < 128ULL) pos_q8 = 0ULL;
    else pos_q8 -= 128ULL;
    hz3_u64 max_pos = ((hz3_u64)(src_n - 1U)) << 8;
    if (pos_q8 >= max_pos) {
        *idx0 = (hz3_u16)(src_n - 1U);
        *frac = 0U;
    } else {
        *idx0 = (hz3_u16)(pos_q8 >> 8);
        *frac = (hz3_u8)(pos_q8 & 255U);
    }
}

static void hz3_build_upsample_map(hz3_u32 dst_n, hz3_u32 src_n, hz3_u16 *idx0, hz3_u8 *frac) {
    for (hz3_u32 x = 0; x < dst_n; ++x) {
        hz3_upsample_coord_q8(x, dst_n, src_n, &idx0[x], &frac[x]);
    }
}

static void hz3_downsample_2x(const hz3_u16 *src, hz3_u32 sw, hz3_u32 sh, hz3_u32 sstride,
                              hz3_u16 *dst, hz3_u32 dw, hz3_u32 dh, hz3_u32 dstride) {
    for (hz3_u32 y = 0; y < dh; ++y) {
        hz3_u32 y0 = y * 2U;
        hz3_u32 y1 = (y0 + 1U < sh) ? (y0 + 1U) : y0;
        const hz3_u16 *r0 = src + (hz3_usize)y0 * sstride;
        const hz3_u16 *r1 = src + (hz3_usize)y1 * sstride;
        hz3_u16 *dr = dst + (hz3_usize)y * dstride;
        for (hz3_u32 x = 0; x < dw; ++x) {
            hz3_u32 x0 = x * 2U;
            hz3_u32 x1 = (x0 + 1U < sw) ? (x0 + 1U) : x0;
            dr[x] = (hz3_u16)(((hz3_u32)r0[x0] + r0[x1] + r1[x0] + r1[x1] + 2U) >> 2);
        }
        for (hz3_u32 x = dw; x < dstride; ++x) dr[x] = dr[dw - 1U];
    }
}

static void hz3_box_blur_separable_3pass(hz3_u16 *grid, hz3_u16 *tmp_row, hz3_u32 w, hz3_u32 h,
                                         hz3_u32 stride, hz3_u32 rad) {
    if (rad == 0U || w == 0U || h == 0U) return;
    hz3_u32 win = 2U * rad + 1U;
    hz3_u32 inv_q16 = (65536U + (win >> 1)) / win;

    for (int pass = 0; pass < 3; ++pass) {
        for (hz3_u32 y = 0; y < h; ++y) {
            hz3_u16 *row = grid + (hz3_usize)y * stride;
            hz3_u32 acc = 0U;
            for (hz3_s32 dx = -(hz3_s32)rad; dx <= (hz3_s32)rad; ++dx) {
                hz3_s32 sx = dx < 0 ? 0 : (dx >= (hz3_s32)w ? (hz3_s32)w - 1 : dx);
                acc += row[sx];
            }
            tmp_row[0] = (hz3_u16)((acc * inv_q16 + 32768U) >> 16);
            for (hz3_u32 x = 1U; x < w; ++x) {
                hz3_s32 x_sub = (hz3_s32)x - 1 - (hz3_s32)rad;
                hz3_s32 x_add = (hz3_s32)x + (hz3_s32)rad;
                if (x_sub < 0) x_sub = 0;
                if (x_add >= (hz3_s32)w) x_add = (hz3_s32)w - 1;
                acc = acc + row[x_add] - row[x_sub];
                tmp_row[x] = (hz3_u16)((acc * inv_q16 + 32768U) >> 16);
            }
            hz3_copy_u16(row, tmp_row, w);
        }
        for (hz3_u32 x = 0; x < w; ++x) {
            hz3_u32 acc = 0U;
            for (hz3_s32 dy = -(hz3_s32)rad; dy <= (hz3_s32)rad; ++dy) {
                hz3_s32 sy = dy < 0 ? 0 : (dy >= (hz3_s32)h ? (hz3_s32)h - 1 : dy);
                acc += grid[(hz3_usize)sy * stride + x];
            }
            tmp_row[0] = (hz3_u16)((acc * inv_q16 + 32768U) >> 16);
            for (hz3_u32 y = 1U; y < h; ++y) {
                hz3_s32 y_sub = (hz3_s32)y - 1 - (hz3_s32)rad;
                hz3_s32 y_add = (hz3_s32)y + (hz3_s32)rad;
                if (y_sub < 0) y_sub = 0;
                if (y_add >= (hz3_s32)h) y_add = (hz3_s32)h - 1;
                acc = acc + grid[(hz3_usize)y_add * stride + x] - grid[(hz3_usize)y_sub * stride + x];
                tmp_row[y] = (hz3_u16)((acc * inv_q16 + 32768U) >> 16);
            }
            for (hz3_u32 y = 0; y < h; ++y) {
                grid[(hz3_usize)y * stride + x] = tmp_row[y];
            }
        }
    }
}

static void hz3_build_channel_pyramid_v3(HdfV3Workspace *ws, hz3_u16 *grid0,
                                         hz3_u32 r1, hz3_u32 r2, hz3_u32 r3,
                                         const hz3_u8 w_scales[3], hz3_u32 k_q12,
                                         hz3_u32 gain_q8) {
    hz3_u32 gw = ws->gw, gh = ws->gh, gws = ws->gws;
    hz3_u32 gw1 = ws->gw1, gh1 = ws->gh1, gws1 = ws->gws1;
    hz3_u32 gw2 = ws->gw2, gh2 = ws->gh2, gws2 = ws->gws2;

    hz3_downsample_2x(grid0, gw, gh, gws, ws->lvl1, gw1, gh1, gws1);
    hz3_downsample_2x(ws->lvl1, gw1, gh1, gws1, ws->lvl2, gw2, gh2, gws2);

    hz3_box_blur_separable_3pass(grid0, ws->tmp_row, gw, gh, gws, r1);
    hz3_box_blur_separable_3pass(ws->lvl1, ws->tmp_row, gw1, gh1, gws1, r2);
    hz3_box_blur_separable_3pass(ws->lvl2, ws->tmp_row, gw2, gh2, gws2, r3);

    hz3_build_upsample_map(gw, gw1, ws->gx1, ws->fx1);
    hz3_build_upsample_map(gw, gw2, ws->gx2, ws->fx2);

    hz3_u32 kg_q12 = (k_q12 * gain_q8 + 128U) >> 8;
    for (hz3_u32 y = 0; y < gh; ++y) {
        hz3_u16 y1, y2;
        hz3_u8 fy1, fy2;
        hz3_upsample_coord_q8(y, gh, gh1, &y1, &fy1);
        hz3_upsample_coord_q8(y, gh, gh2, &y2, &fy2);
        hz3_u32 y1n = ((hz3_u32)y1 + 1U < gh1) ? ((hz3_u32)y1 + 1U) : (hz3_u32)y1;
        hz3_u32 y2n = ((hz3_u32)y2 + 1U < gh2) ? ((hz3_u32)y2 + 1U) : (hz3_u32)y2;

        const hz3_u16 *r1a = ws->lvl1 + (hz3_usize)y1 * gws1;
        const hz3_u16 *r1b = ws->lvl1 + (hz3_usize)y1n * gws1;
        const hz3_u16 *r2a = ws->lvl2 + (hz3_usize)y2 * gws2;
        const hz3_u16 *r2b = ws->lvl2 + (hz3_usize)y2n * gws2;
        hz3_u16 *row0 = grid0 + (hz3_usize)y * gws;

        for (hz3_u32 x = 0; x < gw; ++x) {
            hz3_u16 i1 = ws->gx1[x], i1n = ((hz3_u32)i1 + 1U < gw1) ? (hz3_u16)(i1 + 1U) : i1;
            hz3_u32 f1 = ws->fx1[x];
            hz3_u32 s2a = (((256U - f1) * r1a[i1] + f1 * r1a[i1n]) + 128U) >> 8;
            hz3_u32 s2b = (((256U - f1) * r1b[i1] + f1 * r1b[i1n]) + 128U) >> 8;
            hz3_u32 s2 = (((256U - (hz3_u32)fy1) * s2a + (hz3_u32)fy1 * s2b) + 128U) >> 8;

            hz3_u16 i2 = ws->gx2[x], i2n = ((hz3_u32)i2 + 1U < gw2) ? (hz3_u16)(i2 + 1U) : i2;
            hz3_u32 f2 = ws->fx2[x];
            hz3_u32 s3a = (((256U - f2) * r2a[i2] + f2 * r2a[i2n]) + 128U) >> 8;
            hz3_u32 s3b = (((256U - f2) * r2b[i2] + f2 * r2b[i2n]) + 128U) >> 8;
            hz3_u32 s3 = (((256U - (hz3_u32)fy2) * s3a + (hz3_u32)fy2 * s3b) + 128U) >> 8;

            hz3_u32 mix = (w_scales[0] * (hz3_u32)row0[x] + w_scales[1] * s2 + w_scales[2] * s3 + 128U) >> 8;
            hz3_u32 out = (mix * kg_q12 + 2048U) >> 12;
            row0[x] = (hz3_u16)(out > 65535U ? 65535U : out);
        }
    }
}

static inline hz3_u32 hz3_eval_hal_driver(hz3_u32 drv_q16, hz3_u32 knee_q16,
                                          hz3_u32 inv_span, hz3_u32 bquad, hz3_u32 max_boost) {
    if (drv_q16 <= knee_q16) return 0U;
    hz3_u32 t = ((drv_q16 - knee_q16) * inv_span) >> 16;
    hz3_u32 quad = (t * t) >> 10;
    hz3_u32 boost = (quad * bquad) >> 10;
    if (boost > max_boost) boost = max_boost;
    hz3_u32 ehal = (boost * drv_q16 + 32768U) >> 16;
    return (ehal > 65535U) ? 65535U : ehal;
}

static int z8_halation_v3_apply(hz3_u8 *y_plane, hz3_u8 *uv_plane,
                                hz3_u32 width, hz3_u32 height,
                                hz3_u32 profile, hz3_u32 level,
                                HdfV3Workspace *ws) {
    if (!y_plane || !uv_plane || !ws || !width || !height || (width & 1U)) return -1;
    if (width > HDF_V3_MAX_WIDTH || height > HDF_V3_MAX_HEIGHT) return -2;
    if (level == 0U) return 0;
    if (level > 3U) level = 3U;
    if (profile > 1U) profile = 0U;

    hz3_init_gamma_luts();
    hz3_zero(ws, sizeof(*ws));

    hz3_u32 b = 1U;
    hz3_u32 gw, gh, gws;
    for (;;) {
        gw = (width + b - 1U) / b;
        gh = (height + b - 1U) / b;
        gws = (gw + 7U) & ~7U;
        if (gw <= HDF_V3_GRID_MAX_DIM && gh <= HDF_V3_GRID_MAX_DIM &&
            (hz3_u64)gws * gh <= HDF_V3_GRID_N0_CAP) {
            break;
        }
        ++b;
    }
    ws->block_size = b;
    ws->gw = gw; ws->gh = gh; ws->gws = gws;
    ws->gw1 = (gw + 1U) / 2U; ws->gh1 = (gh + 1U) / 2U; ws->gws1 = (ws->gw1 + 7U) & ~7U;
    ws->gw2 = (ws->gw1 + 1U) / 2U; ws->gh2 = (ws->gh1 + 1U) / 2U; ws->gws2 = (ws->gw2 + 7U) & ~7U;

    const hz3_u32 knee_r = 36000U;
    const hz3_u32 inv_span_r = 2272U;
    static const hz3_u32 bquad_r[4] = { 0U, 34000U, 44000U, 54000U };

    const hz3_u32 knee_g = 46000U;
    const hz3_u32 inv_span_g = 3435U;
    static const hz3_u32 bquad_g[4] = { 0U, 26000U, 36000U, 46000U };

    static const hz3_u32 k_lvl[4] = { 0U, 560U, 1080U, 1560U };
    const hz3_u32 bqr = bquad_r[level];
    const hz3_u32 bqg = bquad_g[level];

    /* Stage 1: Full-area integration with independent Red and Green spectral drivers */
    for (hz3_u32 gy = 0; gy < gh; ++gy) {
        hz3_u32 y_start = gy * b;
        hz3_u32 y_end = y_start + b;
        if (y_end > height) y_end = height;
        hz3_u32 bh = y_end - y_start;

        for (hz3_u32 gx = 0; gx < gws; ++gx) { ws->acc_r[gx] = 0U; ws->acc_g[gx] = 0U; }

        for (hz3_u32 y = y_start; y < y_end; ++y) {
            const hz3_u8 *yr = y_plane + (hz3_usize)y * width;
            const hz3_u8 *cr = uv_plane + (hz3_usize)y * width;

            for (hz3_u32 x = 0; x < width; x += 2U) {
                hz3_s32 cb = (hz3_s32)cr[x] - 128;
                hz3_s32 cv = (hz3_s32)cr[x + 1U] - 128;
                hz3_s32 dr = (359 * cv + 128) >> 8;
                hz3_s32 dg = -((88 * cb + 183 * cv + 128) >> 8);
                hz3_s32 db = (454 * cb + 128) >> 8;

                for (hz3_u32 k = 0; k < 2U; ++k) {
                    hz3_s32 Y = (hz3_s32)yr[x + k];
                    hz3_u32 lr = hz3_lin_q16(hz3_clamp_u8(Y + dr));
                    hz3_u32 lg = hz3_lin_q16(hz3_clamp_u8(Y + dg));
                    (void)db;

                    hz3_u32 l_red_drv = (236U * lr + 20U * lg + 128U) >> 8;
                    hz3_u32 l_grn_drv = (46U * lr + 210U * lg + 128U) >> 8;
                    hz3_u32 ehal_r = hz3_eval_hal_driver(l_red_drv, knee_r, inv_span_r, bqr, 58000U);
                    hz3_u32 ehal_g = hz3_eval_hal_driver(l_grn_drv, knee_g, inv_span_g, bqg, 58000U);

                    hz3_u32 gx = (x + k) / b;
                    ws->acc_r[gx] += ehal_r;
                    ws->acc_g[gx] += ehal_g;
                }
            }
        }
        hz3_u16 *gr = ws->grid_r + (hz3_usize)gy * gws;
        hz3_u16 *gg = ws->grid_g + (hz3_usize)gy * gws;
        for (hz3_u32 gx = 0; gx < gw; ++gx) {
            hz3_u32 bw = width - gx * b;
            if (bw > b) bw = b;
            hz3_u32 area = bw * bh;
            gr[gx] = (hz3_u16)((ws->acc_r[gx] + (area >> 1)) / area);
            gg[gx] = (hz3_u16)((ws->acc_g[gx] + (area >> 1)) / area);
        }
    }

    /* Stage 2: Calibrated Dual-Profile Optical TIR + Exponential PSF */
    static const hz3_u8 wr_p0[3] = { 62U, 100U, 94U };
    static const hz3_u8 wg_p0[3] = { 216U, 36U, 4U };
    static const hz3_u8 wr_p1[3] = { 92U, 112U, 52U };
    static const hz3_u8 wg_p1[3] = { 192U, 52U, 12U };

    hz3_u32 kq = k_lvl[level];
    hz3_u32 rg_bleed_q8;
    if (profile == 0U) {
        hz3_build_channel_pyramid_v3(ws, ws->grid_r, 1U, 4U, 7U, wr_p0, kq, 256U);
        hz3_build_channel_pyramid_v3(ws, ws->grid_g, 1U, 2U, 2U, wg_p0, kq, 112U);
        rg_bleed_q8 = 16U; /* ~6.3% red->green overlap */
    } else {
        hz3_build_channel_pyramid_v3(ws, ws->grid_r, 1U, 3U, 5U, wr_p1, kq, 240U);
        hz3_build_channel_pyramid_v3(ws, ws->grid_g, 1U, 2U, 3U, wg_p1, kq, 152U);
        rg_bleed_q8 = 34U; /* ~13.3% amber-orange overlap */
    }

    /* Stage 3: Center-Aligned Bilinear Upsample + Photographic Log-Exposure Shoulder + NV16 Composite */
    hz3_build_upsample_map(width, gw, ws->gx_arr, ws->fx_arr);
    for (hz3_u32 y = 0; y < height; ++y) {
        hz3_u16 y0;
        hz3_u8 fy;
        hz3_upsample_coord_q8(y, height, gh, &y0, &fy);
        hz3_u32 y1 = ((hz3_u32)y0 + 1U < gh) ? ((hz3_u32)y0 + 1U) : (hz3_u32)y0;
        const hz3_u16 *ra0 = ws->grid_r + (hz3_usize)y0 * gws;
        const hz3_u16 *ra1 = ws->grid_r + (hz3_usize)y1 * gws;
        const hz3_u16 *ga0 = ws->grid_g + (hz3_usize)y0 * gws;
        const hz3_u16 *ga1 = ws->grid_g + (hz3_usize)y1 * gws;

        for (hz3_u32 x = 0; x < gw; ++x) {
            ws->vrow_r[x] = (hz3_u16)((((256U - (hz3_u32)fy) * ra0[x] + (hz3_u32)fy * ra1[x]) + 128U) >> 8);
            ws->vrow_g[x] = (hz3_u16)((((256U - (hz3_u32)fy) * ga0[x] + (hz3_u32)fy * ga1[x]) + 128U) >> 8);
        }

        hz3_u8 *yr = y_plane + (hz3_usize)y * width;
        hz3_u8 *cr = uv_plane + (hz3_usize)y * width;
        for (hz3_u32 x = 0; x < width; x += 2U) {
            hz3_s32 cb_in = (hz3_s32)cr[x] - 128;
            hz3_s32 cr_in = (hz3_s32)cr[x + 1U] - 128;
            hz3_s32 dr = (359 * cr_in + 128) >> 8;
            hz3_s32 dg = -((88 * cb_in + 183 * cr_in + 128) >> 8);
            hz3_s32 db = (454 * cb_in + 128) >> 8;

            hz3_u32 r2 = 0U, g2 = 0U, b2 = 0U;
            for (hz3_u32 k = 0; k < 2U; ++k) {
                hz3_u32 px = x + k;
                hz3_s32 Y = (hz3_s32)yr[px];
                hz3_u32 lr = hz3_lin_q16(hz3_clamp_u8(Y + dr));
                hz3_u32 lg = hz3_lin_q16(hz3_clamp_u8(Y + dg));
                hz3_u32 lb = hz3_lin_q16(hz3_clamp_u8(Y + db));

                hz3_u16 gx = ws->gx_arr[px];
                hz3_u16 gxn = ((hz3_u32)gx + 1U < gw) ? (hz3_u16)(gx + 1U) : gx;
                hz3_u32 fx = ws->fx_arr[px];
                hz3_u32 add_r = (((256U - fx) * ws->vrow_r[gx] + fx * ws->vrow_r[gxn]) + 128U) >> 8;
                hz3_u32 add_g = (((256U - fx) * ws->vrow_g[gx] + fx * ws->vrow_g[gxn]) + 128U) >> 8;

                hz3_u32 head_r = 65535U - ((lr * 115U) >> 8);
                hz3_u32 eff_r = (hz3_u32)(((hz3_u64)add_r * head_r + 32768ULL) >> 16);
                hz3_u32 bleed_g = (add_r * rg_bleed_q8 + 128U) >> 8;
                hz3_u32 head_g = 65535U - ((lg * 115U) >> 8);
                hz3_u32 eff_g = (hz3_u32)(((hz3_u64)(add_g + bleed_g) * head_g + 32768ULL) >> 16);

                hz3_u8 sr = hz3_srgb_u8(lr + eff_r);
                hz3_u8 sg = hz3_srgb_u8(lg + eff_g);
                hz3_u8 sb = hz3_srgb_u8(lb);
                yr[px] = hz3_clamp_u8((hz3_s32)((77U * sr + 150U * sg + 29U * sb + 128U) >> 8));
                r2 += sr; g2 += sg; b2 += sb;
            }
            r2 = (r2 + 1U) >> 1; g2 = (g2 + 1U) >> 1; b2 = (b2 + 1U) >> 1;
            hz3_s32 ncb = 128 + (((-43 * (hz3_s32)r2 - 85 * (hz3_s32)g2 + 128 * (hz3_s32)b2 + 128)) >> 8);
            hz3_s32 ncr = 128 + (((128 * (hz3_s32)r2 - 107 * (hz3_s32)g2 - 21 * (hz3_s32)b2 + 128)) >> 8);
            cr[x] = hz3_clamp_u8(ncb);
            cr[x + 1U] = hz3_clamp_u8(ncr);
        }
    }
    return 0;
}

#ifdef __cplusplus
}
#endif
#endif /* Z8_HALATION_V3_H */
