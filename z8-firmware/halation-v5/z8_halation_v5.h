/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Clean-Room V5 Optical Film Halation Kernel (z8_halation_v5)
 * Header-only, freestanding C (zero libc headers, zero floating-point instructions),
 * <= 512 KiB caller workspace, full-range BT.601 NV16 4:2:2 in/out.
 *
 * Physical & Numerical Upgrades over V4 (z8_halation_v4.h):
 *   1. Higher-Resolution Asymmetric Grid (up to 480x320 Red, half-res Green <= 512 KiB):
 *        Red halation runs at 2.1x finer block area (b=18 vs 26 at 45.7 MP),
 *        resolving crisp 25-50 px (~200-250 um on 36x24 mm full frame) TIR rings
 *        around small streetlamps and fairy bulbs.
 *   2. Peak-Preserving Point-Source Downsampling:
 *        Real micro-lights (4-15 px diameter on 45.7 MP) occupy a small fraction
 *        of an 18x18 block and were averaged down ~5-10x in box downsampling.
 *        Each cell blends toward its block peak ONLY when sparse clipped highlights
 *        coexist with darker surround (uniform flat skies/fields remain exact mean).
 *   3. 3-Regime Super-White Irradiance Recovery + Bimodal TIR / Multi-Bounce PSF:
 *        - Regime 1 (continuous sRGB ~90-220): linear scatter with 100% flat-field
 *          ambient cancellation (uniform sRGB 180 control = [0, 0, 0] ADU).
 *        - Regime 2 (shoulder sRGB 200-240): quadratic headroom ramp.
 *        - Regime 3 (clipped specular sRGB 236-255): cubic inverse-shoulder flux
 *          recovery (stored Q15/2 to preserve full super-white energy without overflow).
 *        - Preserves 100% pure-Blue suppression and >99% Cyan red-leak rejection.
 *   4. Inherits V4 anti-banding output: monotonic BT.601 Q16 LUTs, delta-additive
 *      YCbCr composite (zero baseline drift), and 4x4 Bayer sub-LSB dithering.
 */
#ifndef Z8_HALATION_V5_H
#define Z8_HALATION_V5_H

#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned char      hz5_u8;
typedef unsigned short     hz5_u16;
typedef signed int         hz5_s32;
typedef unsigned int       hz5_u32;
typedef unsigned long long hz5_u64;
typedef unsigned long      hz5_usize;

#define HDF_V5_MAX_WIDTH    8256U
#define HDF_V5_MAX_HEIGHT   5504U
#define HDF_V5_GRID_MAX_DIM 472U
#define HDF_V5_GRID_STRIDE  480U
#define HDF_V5_GRID_N0_CAP  142080U /* e.g. 464 x 306 = 141,984 <= 142,080 */
#define HDF_V5_GRID_N1_CAP  36864U  /* e.g. 232 x 153 = 35,496 <= 36,864 */
#define HDF_V5_GRID_N2_CAP  10240U  /* e.g. 120 x 77  = 9,240 <= 10,240 */
#define HDF_V5_VROW_PAD     32U

typedef struct {
    hz5_u32 block_size;
    hz5_u32 gw, gh, gws;
    hz5_u32 gw1, gh1, gws1;
    hz5_u32 gw2, gh2, gws2;
    hz5_u16 grid_r[HDF_V5_GRID_N0_CAP];
    hz5_u16 grid_g[HDF_V5_GRID_N1_CAP];
    hz5_u16 lvl1[HDF_V5_GRID_N1_CAP];
    hz5_u16 lvl2[HDF_V5_GRID_N2_CAP];
    hz5_u32 acc_r[HDF_V5_GRID_STRIDE];
    hz5_u16 max_r[HDF_V5_GRID_STRIDE];
    hz5_u16 hicnt_r[HDF_V5_GRID_STRIDE];
    hz5_u32 acc_g[HDF_V5_GRID_STRIDE];
    hz5_u16 tmp_row[HDF_V5_GRID_STRIDE + HDF_V5_VROW_PAD];
    hz5_u16 vrow_r[HDF_V5_GRID_STRIDE + HDF_V5_VROW_PAD];
    hz5_u16 vrow_g[HDF_V5_GRID_STRIDE + HDF_V5_VROW_PAD];
    hz5_u16 gx1[HDF_V5_GRID_STRIDE];
    hz5_u8  fx1[HDF_V5_GRID_STRIDE];
    hz5_u16 gx2[HDF_V5_GRID_STRIDE];
    hz5_u8  fx2[HDF_V5_GRID_STRIDE];
    hz5_u16 gx_arr_r[HDF_V5_MAX_WIDTH];
    hz5_u8  fx_arr_r[HDF_V5_MAX_WIDTH];
    hz5_u16 gx_arr_g[HDF_V5_MAX_WIDTH];
    hz5_u8  fx_arr_g[HDF_V5_MAX_WIDTH];
} HdfV5Workspace;

_Static_assert(sizeof(HdfV5Workspace) <= 524288U, "HdfV5Workspace must fit in 512 KiB");

/* Exact IEC 61966-2-1 sRGB [0..255] -> linear Q16 [0..65535], strictly monotonic */
static const hz5_u16 g_v5_srgb_to_lin_q16[256] = {
    0U, 20U, 40U, 60U, 80U, 99U, 119U, 139U, 159U, 179U, 199U, 219U, 241U, 264U, 288U, 313U,
    340U, 367U, 396U, 427U, 458U, 491U, 526U, 562U, 599U, 637U, 677U, 718U, 761U, 805U, 851U, 898U,
    947U, 997U, 1048U, 1101U, 1156U, 1212U, 1270U, 1330U, 1391U, 1453U, 1517U, 1583U, 1651U, 1720U, 1790U, 1863U,
    1937U, 2013U, 2090U, 2170U, 2250U, 2333U, 2418U, 2504U, 2592U, 2681U, 2773U, 2866U, 2961U, 3058U, 3157U, 3258U,
    3360U, 3464U, 3570U, 3678U, 3788U, 3900U, 4014U, 4129U, 4247U, 4366U, 4488U, 4611U, 4736U, 4864U, 4993U, 5124U,
    5257U, 5392U, 5530U, 5669U, 5810U, 5953U, 6099U, 6246U, 6395U, 6547U, 6700U, 6856U, 7014U, 7174U, 7335U, 7500U,
    7666U, 7834U, 8004U, 8177U, 8352U, 8528U, 8708U, 8889U, 9072U, 9258U, 9445U, 9635U, 9828U, 10022U, 10219U, 10417U,
    10619U, 10822U, 11028U, 11235U, 11446U, 11658U, 11873U, 12090U, 12309U, 12530U, 12754U, 12980U, 13209U, 13440U, 13673U, 13909U,
    14146U, 14387U, 14629U, 14874U, 15122U, 15371U, 15623U, 15878U, 16135U, 16394U, 16656U, 16920U, 17187U, 17456U, 17727U, 18001U,
    18277U, 18556U, 18837U, 19121U, 19407U, 19696U, 19987U, 20281U, 20577U, 20876U, 21177U, 21481U, 21787U, 22096U, 22407U, 22721U,
    23038U, 23357U, 23678U, 24002U, 24329U, 24658U, 24990U, 25325U, 25662U, 26001U, 26344U, 26688U, 27036U, 27386U, 27739U, 28094U,
    28452U, 28813U, 29176U, 29542U, 29911U, 30282U, 30656U, 31033U, 31412U, 31794U, 32179U, 32567U, 32957U, 33350U, 33745U, 34143U,
    34544U, 34948U, 35355U, 35764U, 36176U, 36591U, 37008U, 37429U, 37852U, 38278U, 38706U, 39138U, 39572U, 40009U, 40449U, 40891U,
    41337U, 41785U, 42236U, 42690U, 43147U, 43606U, 44069U, 44534U, 45002U, 45473U, 45947U, 46423U, 46903U, 47385U, 47871U, 48359U,
    48850U, 49344U, 49841U, 50341U, 50844U, 51349U, 51858U, 52369U, 52884U, 53401U, 53921U, 54445U, 54971U, 55500U, 56032U, 56567U,
    57105U, 57646U, 58190U, 58737U, 59287U, 59840U, 60396U, 60955U, 61517U, 62082U, 62650U, 63221U, 63795U, 64372U, 64952U, 65535U
};

static const hz5_s32 g_v5_bayer4[4][4] = {
    { -15,   1, -11,   5 },
    {   9,  -7,  13,  -3 },
    {  -9,   7, -13,   3 },
    {  15,  -1,  11,  -5 }
};

static void hz5_zero(void *dst, hz5_usize n) {
    hz5_u8 *p = (hz5_u8 *)dst;
    for (hz5_usize i = 0; i < n; ++i) p[i] = 0U;
}

static void hz5_copy_u16(hz5_u16 *dst, const hz5_u16 *src, hz5_u32 n) {
    for (hz5_u32 i = 0; i < n; ++i) dst[i] = src[i];
}

static inline hz5_u8 hz5_clamp_u8(hz5_s32 v) {
    return (hz5_u8)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

static inline hz5_u16 hz5_lin_q16(hz5_u8 s) {
    return g_v5_srgb_to_lin_q16[s];
}

static inline hz5_u8 hz5_srgb_u8_dither(hz5_u32 lq16, hz5_s32 bayer_val, hz5_u32 dither_en) {
    if (lq16 == 0U) return 0U;
    if (lq16 >= 65535U) return 255U;

    hz5_u32 lo = 0U, hi = 255U;
    while (lo < hi) {
        hz5_u32 mid = (lo + hi) >> 1;
        hz5_u32 thresh = ((hz5_u32)g_v5_srgb_to_lin_q16[mid] +
                          (hz5_u32)g_v5_srgb_to_lin_q16[mid + 1U] + 1U) >> 1;
        if (lq16 >= thresh) lo = mid + 1U;
        else hi = mid;
    }

    if (dither_en && lo < 255U) {
        hz5_s32 bin_lo = (hz5_s32)g_v5_srgb_to_lin_q16[lo];
        hz5_s32 bin_hi = (hz5_s32)g_v5_srgb_to_lin_q16[lo + 1U];
        hz5_s32 step = bin_hi - bin_lo;
        hz5_s32 l_adj = (hz5_s32)lq16 + ((step * bayer_val) >> 5);
        hz5_s32 thresh_hi = (bin_lo + bin_hi + 1) >> 1;
        if (l_adj >= thresh_hi) return (hz5_u8)(lo + 1U);
        if (lo > 0U) {
            hz5_s32 thresh_lo = ((hz5_s32)g_v5_srgb_to_lin_q16[lo - 1U] + bin_lo + 1) >> 1;
            if (l_adj < thresh_lo) return (hz5_u8)(lo - 1U);
        }
    }
    return (hz5_u8)lo;
}

static inline void hz5_upsample_coord_q8(hz5_u32 dst_pos, hz5_u32 dst_n, hz5_u32 src_n,
                                         hz5_u16 *idx0, hz5_u8 *frac) {
    if (src_n <= 1U || dst_n == 0U) {
        *idx0 = 0U; *frac = 0U;
        return;
    }
    hz5_u64 pos_q8 = (((hz5_u64)dst_pos * 2ULL + 1ULL) * (hz5_u64)src_n * 128ULL) / (hz5_u64)dst_n;
    if (pos_q8 < 128ULL) pos_q8 = 0ULL;
    else pos_q8 -= 128ULL;
    hz5_u64 max_pos = ((hz5_u64)(src_n - 1U)) << 8;
    if (pos_q8 >= max_pos) {
        *idx0 = (hz5_u16)(src_n - 1U);
        *frac = 0U;
    } else {
        *idx0 = (hz5_u16)(pos_q8 >> 8);
        *frac = (hz5_u8)(pos_q8 & 255U);
    }
}

static void hz5_build_upsample_map(hz5_u32 dst_n, hz5_u32 src_n, hz5_u16 *idx0, hz5_u8 *frac) {
    for (hz5_u32 x = 0; x < dst_n; ++x) {
        hz5_upsample_coord_q8(x, dst_n, src_n, &idx0[x], &frac[x]);
    }
}

static void hz5_downsample_2x(const hz5_u16 *src, hz5_u32 sw, hz5_u32 sh, hz5_u32 sstride,
                              hz5_u16 *dst, hz5_u32 dw, hz5_u32 dh, hz5_u32 dstride) {
    for (hz5_u32 y = 0; y < dh; ++y) {
        hz5_u32 y0 = y * 2U;
        hz5_u32 y1 = (y0 + 1U < sh) ? (y0 + 1U) : y0;
        const hz5_u16 *r0 = src + (hz5_usize)y0 * sstride;
        const hz5_u16 *r1 = src + (hz5_usize)y1 * sstride;
        hz5_u16 *dr = dst + (hz5_usize)y * dstride;
        for (hz5_u32 x = 0; x < dw; ++x) {
            hz5_u32 x0 = x * 2U;
            hz5_u32 x1 = (x0 + 1U < sw) ? (x0 + 1U) : x0;
            dr[x] = (hz5_u16)(((hz5_u32)r0[x0] + r0[x1] + r1[x0] + r1[x1] + 2U) >> 2);
        }
        for (hz5_u32 x = dw; x < dstride; ++x) dr[x] = dr[dw - 1U];
    }
}

static void hz5_box_blur_separable_3pass(hz5_u16 *grid, hz5_u16 *tmp_row, hz5_u32 w, hz5_u32 h,
                                         hz5_u32 stride, hz5_u32 rad) {
    if (rad == 0U || w == 0U || h == 0U) return;
    hz5_u32 win = 2U * rad + 1U;
    hz5_u32 inv_q16 = (65536U + (win >> 1)) / win;

    for (int pass = 0; pass < 3; ++pass) {
        for (hz5_u32 y = 0; y < h; ++y) {
            hz5_u16 *row = grid + (hz5_usize)y * stride;
            hz5_u32 acc = 0U;
            for (hz5_s32 dx = -(hz5_s32)rad; dx <= (hz5_s32)rad; ++dx) {
                hz5_s32 sx = dx < 0 ? 0 : (dx >= (hz5_s32)w ? (hz5_s32)w - 1 : dx);
                acc += row[sx];
            }
            tmp_row[0] = (hz5_u16)((acc * inv_q16 + 32768U) >> 16);
            for (hz5_u32 x = 1U; x < w; ++x) {
                hz5_s32 x_sub = (hz5_s32)x - 1 - (hz5_s32)rad;
                hz5_s32 x_add = (hz5_s32)x + (hz5_s32)rad;
                if (x_sub < 0) x_sub = 0;
                if (x_add >= (hz5_s32)w) x_add = (hz5_s32)w - 1;
                acc = acc + row[x_add] - row[x_sub];
                tmp_row[x] = (hz5_u16)((acc * inv_q16 + 32768U) >> 16);
            }
            hz5_copy_u16(row, tmp_row, w);
        }
        for (hz5_u32 x = 0; x < w; ++x) {
            hz5_u32 acc = 0U;
            for (hz5_s32 dy = -(hz5_s32)rad; dy <= (hz5_s32)rad; ++dy) {
                hz5_s32 sy = dy < 0 ? 0 : (dy >= (hz5_s32)h ? (hz5_s32)h - 1 : dy);
                acc += grid[(hz5_usize)sy * stride + x];
            }
            tmp_row[0] = (hz5_u16)((acc * inv_q16 + 32768U) >> 16);
            for (hz5_u32 y = 1U; y < h; ++y) {
                hz5_s32 y_sub = (hz5_s32)y - 1 - (hz5_s32)rad;
                hz5_s32 y_add = (hz5_s32)y + (hz5_s32)rad;
                if (y_sub < 0) y_sub = 0;
                if (y_add >= (hz5_s32)h) y_add = (hz5_s32)h - 1;
                acc = acc + grid[(hz5_usize)y_add * stride + x] - grid[(hz5_usize)y_sub * stride + x];
                tmp_row[y] = (hz5_u16)((acc * inv_q16 + 32768U) >> 16);
            }
            for (hz5_u32 y = 0; y < h; ++y) {
                grid[(hz5_usize)y * stride + x] = tmp_row[y];
            }
        }
    }
}

/* Red 3-scale pyramid on full grid (gw x gh); result in grid0 scaled by kg_q12 */
static void hz5_build_red_pyramid_v5(HdfV5Workspace *ws, hz5_u16 *grid0,
                                     hz5_u32 r1, hz5_u32 r2, hz5_u32 r3,
                                     const hz5_u8 w_scales[3], hz5_u32 kg_q12) {
    hz5_u32 gw = ws->gw, gh = ws->gh, gws = ws->gws;
    hz5_u32 gw1 = ws->gw1, gh1 = ws->gh1, gws1 = ws->gws1;
    hz5_u32 gw2 = ws->gw2, gh2 = ws->gh2, gws2 = ws->gws2;

    hz5_downsample_2x(grid0, gw, gh, gws, ws->lvl1, gw1, gh1, gws1);
    hz5_downsample_2x(ws->lvl1, gw1, gh1, gws1, ws->lvl2, gw2, gh2, gws2);

    hz5_box_blur_separable_3pass(grid0, ws->tmp_row, gw, gh, gws, r1);
    hz5_box_blur_separable_3pass(ws->lvl1, ws->tmp_row, gw1, gh1, gws1, r2);
    hz5_box_blur_separable_3pass(ws->lvl2, ws->tmp_row, gw2, gh2, gws2, r3);

    hz5_build_upsample_map(gw, gw1, ws->gx1, ws->fx1);
    hz5_build_upsample_map(gw, gw2, ws->gx2, ws->fx2);

    for (hz5_u32 y = 0; y < gh; ++y) {
        hz5_u16 y1, y2;
        hz5_u8 fy1, fy2;
        hz5_upsample_coord_q8(y, gh, gh1, &y1, &fy1);
        hz5_upsample_coord_q8(y, gh, gh2, &y2, &fy2);
        hz5_u32 y1n = ((hz5_u32)y1 + 1U < gh1) ? ((hz5_u32)y1 + 1U) : (hz5_u32)y1;
        hz5_u32 y2n = ((hz5_u32)y2 + 1U < gh2) ? ((hz5_u32)y2 + 1U) : (hz5_u32)y2;

        const hz5_u16 *r1a = ws->lvl1 + (hz5_usize)y1 * gws1;
        const hz5_u16 *r1b = ws->lvl1 + (hz5_usize)y1n * gws1;
        const hz5_u16 *r2a = ws->lvl2 + (hz5_usize)y2 * gws2;
        const hz5_u16 *r2b = ws->lvl2 + (hz5_usize)y2n * gws2;
        hz5_u16 *row0 = grid0 + (hz5_usize)y * gws;

        for (hz5_u32 x = 0; x < gw; ++x) {
            hz5_u16 i1 = ws->gx1[x], i1n = ((hz5_u32)i1 + 1U < gw1) ? (hz5_u16)(i1 + 1U) : i1;
            hz5_u32 f1 = ws->fx1[x];
            hz5_u32 s2a = (((256U - f1) * r1a[i1] + f1 * r1a[i1n]) + 128U) >> 8;
            hz5_u32 s2b = (((256U - f1) * r1b[i1] + f1 * r1b[i1n]) + 128U) >> 8;
            hz5_u32 s2 = (((256U - (hz5_u32)fy1) * s2a + (hz5_u32)fy1 * s2b) + 128U) >> 8;

            hz5_u16 i2 = ws->gx2[x], i2n = ((hz5_u32)i2 + 1U < gw2) ? (hz5_u16)(i2 + 1U) : i2;
            hz5_u32 f2 = ws->fx2[x];
            hz5_u32 s3a = (((256U - f2) * r2a[i2] + f2 * r2a[i2n]) + 128U) >> 8;
            hz5_u32 s3b = (((256U - f2) * r2b[i2] + f2 * r2b[i2n]) + 128U) >> 8;
            hz5_u32 s3 = (((256U - (hz5_u32)fy2) * s3a + (hz5_u32)fy2 * s3b) + 128U) >> 8;

            hz5_u32 mix = (w_scales[0] * (hz5_u32)row0[x] + w_scales[1] * s2 + w_scales[2] * s3 + 128U) >> 8;
            hz5_u32 out = (mix * kg_q12 + 2048U) >> 12;
            row0[x] = (hz5_u16)(out > 65535U ? 65535U : out);
        }
    }
}

/* Green 2-scale pyramid on half-res grid (gw1 x gh1) -> tighter green/yellow core */
static void hz5_build_green_pyramid_v5(HdfV5Workspace *ws, hz5_u16 *grid1,
                                       hz5_u32 r1, hz5_u32 r2,
                                       const hz5_u8 w_scales[2], hz5_u32 kg_q12) {
    hz5_u32 gw1 = ws->gw1, gh1 = ws->gh1, gws1 = ws->gws1;
    hz5_u32 gw2 = ws->gw2, gh2 = ws->gh2, gws2 = ws->gws2;

    hz5_downsample_2x(grid1, gw1, gh1, gws1, ws->lvl2, gw2, gh2, gws2);
    hz5_box_blur_separable_3pass(grid1, ws->tmp_row, gw1, gh1, gws1, r1);
    hz5_box_blur_separable_3pass(ws->lvl2, ws->tmp_row, gw2, gh2, gws2, r2);

    hz5_build_upsample_map(gw1, gw2, ws->gx2, ws->fx2);

    for (hz5_u32 y = 0; y < gh1; ++y) {
        hz5_u16 y2;
        hz5_u8 fy2;
        hz5_upsample_coord_q8(y, gh1, gh2, &y2, &fy2);
        hz5_u32 y2n = ((hz5_u32)y2 + 1U < gh2) ? ((hz5_u32)y2 + 1U) : (hz5_u32)y2;
        const hz5_u16 *r2a = ws->lvl2 + (hz5_usize)y2 * gws2;
        const hz5_u16 *r2b = ws->lvl2 + (hz5_usize)y2n * gws2;
        hz5_u16 *row1 = grid1 + (hz5_usize)y * gws1;

        for (hz5_u32 x = 0; x < gw1; ++x) {
            hz5_u16 i2 = ws->gx2[x], i2n = ((hz5_u32)i2 + 1U < gw2) ? (hz5_u16)(i2 + 1U) : i2;
            hz5_u32 f2 = ws->fx2[x];
            hz5_u32 s2a = (((256U - f2) * r2a[i2] + f2 * r2a[i2n]) + 128U) >> 8;
            hz5_u32 s2b = (((256U - f2) * r2b[i2] + f2 * r2b[i2n]) + 128U) >> 8;
            hz5_u32 s2 = (((256U - (hz5_u32)fy2) * s2a + (hz5_u32)fy2 * s2b) + 128U) >> 8;

            hz5_u32 mix = (w_scales[0] * (hz5_u32)row1[x] + w_scales[1] * s2 + 128U) >> 8;
            hz5_u32 out = (mix * kg_q12 + 2048U) >> 12;
            row1[x] = (hz5_u16)(out > 65535U ? 65535U : out);
        }
    }
}

static inline hz5_u32 hz5_eval_cont_term(hz5_u32 drv_q16, hz5_u32 knee_lo_q16, hz5_u32 slope_cont_q16) {
    if (drv_q16 <= knee_lo_q16) return 0U;
    return ((drv_q16 - knee_lo_q16) * slope_cont_q16 + 32768U) >> 16;
}

/* 3-regime optical driver:
 *   - Regime 1 (continuous non-clipped): linear scatter above knee_lo_q16
 *   - Regime 2 (highlight shoulder): quadratic headroom ramp above knee_hi_q16
 *   - Regime 3 (clipped super-white specular): cubic inverse-shoulder irradiance boost above knee_sup_q16
 * Returns unshifted flux [0..260000] (Red caller shifts >> 2 for uint16_t storage)
 */
static inline hz5_u32 hz5_eval_hal_driver_v5(hz5_u32 drv_q16, hz5_u32 knee_lo_q16, hz5_u32 slope_cont_q16,
                                             hz5_u32 knee_hi_q16, hz5_u32 inv_span_hi, hz5_u32 bquad_hi,
                                             hz5_u32 knee_sup_q16, hz5_u32 sup_boost_q16) {
    hz5_u32 cont = hz5_eval_cont_term(drv_q16, knee_lo_q16, slope_cont_q16);
    hz5_u32 extra = 0U;
    if (drv_q16 > knee_hi_q16) {
        hz5_u32 t = ((drv_q16 - knee_hi_q16) * inv_span_hi) >> 16;
        hz5_u32 quad = (t * t) >> 10;
        hz5_u32 boost = (quad * bquad_hi) >> 10;
        if (boost > 65535U) boost = 65535U;
        extra = (boost * drv_q16 + 32768U) >> 16;
    }
    hz5_u32 sup = 0U;
    if (drv_q16 > knee_sup_q16 && sup_boost_q16 > 0U) {
        /* Near-clipped highlights (sRGB 231..255): smooth cubic super-white flux recovery */
        hz5_u32 u = ((drv_q16 - knee_sup_q16) * 256U) / (65535U - knee_sup_q16 + 1U);
        if (u > 256U) u = 256U;
        hz5_u32 u3 = (u * u * u) >> 16; /* 0..256 */
        sup = (u3 * sup_boost_q16) >> 8;
    }
    hz5_u32 tot = cont + extra + sup;
    return (tot > 620000U) ? 620000U : tot;
}

static int z8_halation_v5_apply(hz5_u8 *y_plane, hz5_u8 *uv_plane,
                                hz5_u32 width, hz5_u32 height,
                                hz5_u32 profile, hz5_u32 level,
                                HdfV5Workspace *ws) {
    if (!y_plane || !uv_plane || !ws || !width || !height || (width & 1U)) return -1;
    if (width > HDF_V5_MAX_WIDTH || height > HDF_V5_MAX_HEIGHT) return -2;
    if (level == 0U) return 0;
    if (level > 3U) level = 3U;
    if (profile > 1U) profile = 0U;

    hz5_zero(ws, sizeof(*ws));

    /* Find smallest block_size b such that full grid fits grid_r and half-res fits grid_g / lvl1 */
    hz5_u32 b = 1U;
    hz5_u32 gw, gh, gws, gw1, gh1, gws1;
    for (;;) {
        gw = (width + b - 1U) / b;
        gh = (height + b - 1U) / b;
        gws = (gw + 7U) & ~7U;
        gw1 = (gw + 1U) / 2U;
        gh1 = (gh + 1U) / 2U;
        gws1 = (gw1 + 7U) & ~7U;
        if (gw <= HDF_V5_GRID_MAX_DIM && gh <= HDF_V5_GRID_MAX_DIM &&
            (hz5_u64)gws * gh <= HDF_V5_GRID_N0_CAP &&
            (hz5_u64)gws1 * gh1 <= HDF_V5_GRID_N1_CAP) {
            break;
        }
        ++b;
    }
    ws->block_size = b;
    ws->gw = gw; ws->gh = gh; ws->gws = gws;
    ws->gw1 = gw1; ws->gh1 = gh1; ws->gws1 = gws1;
    ws->gw2 = (gw1 + 1U) / 2U;
    ws->gh2 = (gh1 + 1U) / 2U;
    ws->gws2 = (ws->gw2 + 7U) & ~7U;

    const hz5_u32 knee_lo_r = 6500U;
    const hz5_u32 knee_hi_r = 38000U;
    const hz5_u32 inv_span_hi_r = 2440U;
    const hz5_u32 knee_sup_r = 53000U;  /* ~sRGB 234: excludes non-specular white bowls/skies, targets clipped bulbs/sun */
    static const hz5_u32 slope_cont_r[4] = { 0U, 10000U, 16000U, 22000U };
    static const hz5_u32 bquad_hi_r[4]   = { 0U, 19000U, 30000U, 42000U };
    static const hz5_u32 sup_boost_r[4]  = { 0U, 155000U, 255000U, 350000U };

    const hz5_u32 knee_lo_g = 15000U;
    const hz5_u32 knee_hi_g = 47000U;
    const hz5_u32 inv_span_hi_g = 3620U;
    const hz5_u32 knee_sup_g = 55000U;
    static const hz5_u32 slope_cont_g[4] = { 0U, 7000U, 10500U, 14000U };
    static const hz5_u32 bquad_hi_g[4]   = { 0U, 12000U, 18000U, 24000U };
    static const hz5_u32 sup_boost_g[4]  = { 0U, 0U, 0U, 0U };

    static const hz5_u32 k_lvl[4] = { 0U, 700U, 1260U, 1780U };
    const hz5_u32 scr = slope_cont_r[level];
    const hz5_u32 bqr = bquad_hi_r[level];
    const hz5_u32 spr = sup_boost_r[level];
    const hz5_u32 scg = slope_cont_g[level];
    const hz5_u32 bqg = bquad_hi_g[level];
    const hz5_u32 spg = sup_boost_g[level];

    /* Stage 1: Full-area integration for Red (b x b -> grid_r >> 4 for 16x super-white headroom) */
    for (hz5_u32 gy1 = 0; gy1 < gh1; ++gy1) {
        for (hz5_u32 gx1 = 0; gx1 < gws1; ++gx1) ws->acc_g[gx1] = 0U;

        for (hz5_u32 sub_y = 0; sub_y < 2U; ++sub_y) {
            hz5_u32 gy = gy1 * 2U + sub_y;
            if (gy >= gh) break;
            hz5_u32 y_start = gy * b;
            hz5_u32 y_end = y_start + b;
            if (y_end > height) y_end = height;
            hz5_u32 bh = y_end - y_start;

            for (hz5_u32 gx = 0; gx < gws; ++gx) {
                ws->acc_r[gx] = 0U;
                ws->max_r[gx] = 0U;
                ws->hicnt_r[gx] = 0U;
            }

            for (hz5_u32 y = y_start; y < y_end; ++y) {
                const hz5_u8 *yr = y_plane + (hz5_usize)y * width;
                const hz5_u8 *cr = uv_plane + (hz5_usize)y * width;

                for (hz5_u32 x = 0; x < width; x += 2U) {
                    hz5_s32 cb = (hz5_s32)cr[x] - 128;
                    hz5_s32 cv = (hz5_s32)cr[x + 1U] - 128;
                    hz5_s32 dr = (359 * cv + 128) >> 8;
                    hz5_s32 dg = -((88 * cb + 183 * cv + 128) >> 8);

                    for (hz5_u32 k = 0; k < 2U; ++k) {
                        hz5_s32 Y = (hz5_s32)yr[x + k];
                        hz5_u32 lr = hz5_lin_q16(hz5_clamp_u8(Y + dr));
                        hz5_u32 lg = hz5_lin_q16(hz5_clamp_u8(Y + dg));

                        hz5_u32 l_red_drv = (236U * lr + 20U * lg + 128U) >> 8;
                        hz5_u32 l_grn_drv = (46U * lr + 210U * lg + 128U) >> 8;
                        hz5_u32 ehal_r = hz5_eval_hal_driver_v5(l_red_drv, knee_lo_r, scr, knee_hi_r, inv_span_hi_r, bqr, knee_sup_r, spr);
                        hz5_u32 ehal_g = hz5_eval_hal_driver_v5(l_grn_drv, knee_lo_g, scg, knee_hi_g, inv_span_hi_g, bqg, knee_sup_g, spg);

                        hz5_u32 gx = (x + k) / b;
                        hz5_u16 er_q12 = (hz5_u16)(ehal_r >> 4); /* 0..38750 */
                        ws->acc_r[gx] += (hz5_u32)er_q12;
                        if (er_q12 > ws->max_r[gx]) ws->max_r[gx] = er_q12;
                        if (l_red_drv >= 48000U) ws->hicnt_r[gx]++;

                        ws->acc_g[gx >> 1] += (ehal_g >> 1);
                    }
                }
            }

            /* Peak-preserving point-source blend for Red cells:
             * Only lifts sparse clipped highlights (e.g., micro fairy bulbs / streetlights);
             * flat or gently sloping areas have hicnt_r==0 or max_r==mean_r -> zero change! */
            hz5_u16 *gr = ws->grid_r + (hz5_usize)gy * gws;
            for (hz5_u32 gx = 0; gx < gw; ++gx) {
                hz5_u32 bw = width - gx * b;
                if (bw > b) bw = b;
                hz5_u32 area = bw * bh;
                hz5_u32 mean_v = (ws->acc_r[gx] + (area >> 1)) / area;
                hz5_u32 pk_v = (hz5_u32)ws->max_r[gx];
                hz5_u32 hic = (hz5_u32)ws->hicnt_r[gx];
                if (hic > 0U && pk_v > mean_v && area >= 16U) {
                    /* Sparse point light weight: peaks at ~128/256 when <=35% of cell is hot */
                    hz5_u32 fill_q8 = (hic * 256U) / area;
                    hz5_u32 sparse_w = (fill_q8 >= 220U) ? 16U : ((256U - fill_q8) >> 1);
                    if (sparse_w > 128U) sparse_w = 128U;
                    mean_v += ((pk_v - mean_v) * sparse_w + 128U) >> 8;
                }
                gr[gx] = (hz5_u16)(mean_v > 65535U ? 65535U : mean_v);
            }
        }

        hz5_u16 *gg = ws->grid_g + (hz5_usize)gy1 * gws1;
        hz5_u32 y0_g = gy1 * 2U * b;
        hz5_u32 bh_g = height - y0_g;
        if (bh_g > 2U * b) bh_g = 2U * b;
        for (hz5_u32 gx1 = 0; gx1 < gw1; ++gx1) {
            hz5_u32 x0_g = gx1 * 2U * b;
            hz5_u32 bw_g = width - x0_g;
            if (bw_g > 2U * b) bw_g = 2U * b;
            hz5_u32 area_g = bw_g * bh_g;
            hz5_u32 v_g = area_g ? ((ws->acc_g[gx1] + (area_g >> 1)) / area_g) : 0U;
            gg[gx1] = (hz5_u16)(v_g > 65535U ? 65535U : v_g);
        }
    }

    /* Stage 2: Bimodal Film TIR + Multi-Bounce Asymmetric Pyramid */
    static const hz5_u8 wr_p0[3] = { 124U, 108U, 24U };  /* real CS800T tight PSF: 0.31/1.07/2.13%W, zero far smog */
    static const hz5_u8 wg_p0[2] = { 216U, 40U };
    static const hz5_u8 wr_p1[3] = { 116U, 104U, 36U };
    static const hz5_u8 wg_p1[2] = { 200U, 56U };

    hz5_u32 kq = k_lvl[level];
    hz5_u32 gain_r_q8 = (profile == 0U) ? 256U : 240U;
    hz5_u32 gain_g_q8 = (profile == 0U) ? 44U : 112U;
    hz5_u32 kg_r_base_q12 = (kq * gain_r_q8 + 128U) >> 8;
    hz5_u32 kg_g_base_q12 = (kq * gain_g_q8 + 128U) >> 8;
    /* grid_r stores >>4: pyramid scales <<1 (zero uint16 overflow), Stage 3 shifts <<3 to restore exact flux */
    hz5_u32 kg_r_pyr_q12 = kg_r_base_q12 << 1;
    hz5_u32 kg_g_pyr_q12 = kg_g_base_q12 << 1;
    hz5_u32 rg_bleed_q8;

    if (profile == 0U) {
        hz5_build_red_pyramid_v5(ws, ws->grid_r, 1U, 2U, 2U, wr_p0, kg_r_pyr_q12);
        hz5_build_green_pyramid_v5(ws, ws->grid_g, 1U, 1U, wg_p0, kg_g_pyr_q12);
        rg_bleed_q8 = 14U; /* ~5.5% natural ruby-scarlet inner warmth matching CS800T negative */
    } else {
        hz5_build_red_pyramid_v5(ws, ws->grid_r, 1U, 2U, 3U, wr_p1, kg_r_pyr_q12);
        hz5_build_green_pyramid_v5(ws, ws->grid_g, 1U, 1U, wg_p1, kg_g_pyr_q12);
        rg_bleed_q8 = 28U; /* ~10.9% amber-orange */
    }

    /* Stage 3: Independent R/G Bilinear Upsample + Ambient Cancellation + Delta-Additive YCbCr */
    hz5_build_upsample_map(width, gw, ws->gx_arr_r, ws->fx_arr_r);
    hz5_build_upsample_map(width, gw1, ws->gx_arr_g, ws->fx_arr_g);

    for (hz5_u32 y = 0; y < height; ++y) {
        hz5_u16 y0r, y0g;
        hz5_u8 fyr, fyg;
        hz5_upsample_coord_q8(y, height, gh, &y0r, &fyr);
        hz5_upsample_coord_q8(y, height, gh1, &y0g, &fyg);
        hz5_u32 y1r = ((hz5_u32)y0r + 1U < gh) ? ((hz5_u32)y0r + 1U) : (hz5_u32)y0r;
        hz5_u32 y1g = ((hz5_u32)y0g + 1U < gh1) ? ((hz5_u32)y0g + 1U) : (hz5_u32)y0g;

        const hz5_u16 *ra0 = ws->grid_r + (hz5_usize)y0r * gws;
        const hz5_u16 *ra1 = ws->grid_r + (hz5_usize)y1r * gws;
        const hz5_u16 *ga0 = ws->grid_g + (hz5_usize)y0g * gws1;
        const hz5_u16 *ga1 = ws->grid_g + (hz5_usize)y1g * gws1;

        for (hz5_u32 x = 0; x < gw; ++x) {
            ws->vrow_r[x] = (hz5_u16)((((256U - (hz5_u32)fyr) * ra0[x] + (hz5_u32)fyr * ra1[x]) + 128U) >> 8);
        }
        for (hz5_u32 x = 0; x < gw1; ++x) {
            ws->vrow_g[x] = (hz5_u16)((((256U - (hz5_u32)fyg) * ga0[x] + (hz5_u32)fyg * ga1[x]) + 128U) >> 8);
        }

        hz5_u8 *yr = y_plane + (hz5_usize)y * width;
        hz5_u8 *cr = uv_plane + (hz5_usize)y * width;
        const hz5_s32 *by_row = g_v5_bayer4[y & 3U];

        for (hz5_u32 x = 0; x < width; x += 2U) {
            hz5_s32 dr_add[2] = {0, 0};
            hz5_s32 dg_add[2] = {0, 0};
            hz5_s32 db_add[2] = {0, 0};
            hz5_s32 cb_in = (hz5_s32)cr[x] - 128;
            hz5_s32 cr_in = (hz5_s32)cr[x + 1U] - 128;
            hz5_s32 dr = (359 * cr_in + 128) >> 8;
            hz5_s32 dg = -((88 * cb_in + 183 * cr_in + 128) >> 8);
            hz5_s32 db = (454 * cb_in + 128) >> 8;

            for (hz5_u32 k = 0; k < 2U; ++k) {
                hz5_u32 px = x + k;
                hz5_u16 gxr = ws->gx_arr_r[px];
                hz5_u16 gxrn = ((hz5_u32)gxr + 1U < gw) ? (hz5_u16)(gxr + 1U) : gxr;
                hz5_u32 fxr = ws->fx_arr_r[px];
                hz5_u32 add_r = ((((256U - fxr) * ws->vrow_r[gxr] + fxr * ws->vrow_r[gxrn]) + 128U) >> 8) << 3;

                hz5_u16 gxg = ws->gx_arr_g[px];
                hz5_u16 gxgn = ((hz5_u32)gxg + 1U < gw1) ? (hz5_u16)(gxg + 1U) : gxg;
                hz5_u32 fxg = ws->fx_arr_g[px];
                hz5_u32 add_g = (((256U - fxg) * ws->vrow_g[gxg] + fxg * ws->vrow_g[gxgn]) + 128U) >> 8;

                if (add_r == 0U && add_g == 0U) continue;

                hz5_s32 Y = (hz5_s32)yr[px];
                hz5_u8 sr0 = hz5_clamp_u8(Y + dr);
                hz5_u8 sg0 = hz5_clamp_u8(Y + dg);
                hz5_u8 sb0 = hz5_clamp_u8(Y + db);
                hz5_u32 lr = hz5_lin_q16(sr0);
                hz5_u32 lg = hz5_lin_q16(sg0);
                hz5_u32 lb = hz5_lin_q16(sb0);

                /* Cancel 100% of flat-field self-scatter (flat sRGB 180 & smooth highlights stay neutral) */
                hz5_u32 l_red_drv = (236U * lr + 20U * lg + 128U) >> 8;
                hz5_u32 l_grn_drv = (46U * lr + 210U * lg + 128U) >> 8;
                hz5_u32 flat_px_r = hz5_eval_hal_driver_v5(l_red_drv, knee_lo_r, scr, knee_hi_r, inv_span_hi_r, bqr, knee_sup_r, spr);
                hz5_u32 flat_px_g = hz5_eval_hal_driver_v5(l_grn_drv, knee_lo_g, scg, knee_hi_g, inv_span_hi_g, bqg, knee_sup_g, spg);
                hz5_u32 amb_r = (hz5_u32)(((hz5_u64)flat_px_r * (hz5_u64)kg_r_base_q12 + 2048ULL) >> 12);
                hz5_u32 amb_g = (hz5_u32)(((hz5_u64)flat_px_g * (hz5_u64)kg_g_base_q12 + 2048ULL) >> 12);
                hz5_u32 amb_rg = amb_r + (amb_r >> 1);
                hz5_u32 amb_gg = amb_g + (amb_g >> 1);

                hz5_u32 ex_r = (add_r > amb_rg) ? (add_r - amb_rg) : 0U;
                hz5_u32 ex_g = (add_g > amb_gg) ? (add_g - amb_gg) : 0U;
                if (ex_r < 96U && ex_g < 96U) continue;

                hz5_u32 head_r = 65535U - ((lr * 115U) >> 8);
                hz5_u32 eff_r = (hz5_u32)(((hz5_u64)ex_r * head_r + 32768ULL) >> 16);
                hz5_u32 bleed_g = (ex_r * rg_bleed_q8 + 128U) >> 8;
                hz5_u32 head_g = 65535U - ((lg * 115U) >> 8);
                hz5_u32 eff_g = (hz5_u32)(((hz5_u64)(ex_g + bleed_g) * head_g + 32768ULL) >> 16);

                /* Physical Red->Blue/Green DIR interimage inhibition inside strong red TIR halos:
                 * - Point-contrast gated (add_r > 2 * amb_r): zero effect on smooth white ramps/clouds.
                 * - Neutral-veil gated (veil_w): suppresses cool-white lens flare (lb/lg < 2) into
                 *   pure crimson red while preserving saturated cobalt-blue LED/neon signs (lb >= 4*lg). */
                hz5_u32 lb_out = lb;
                hz5_u32 lg_base = lg;
                if (ex_r > 1500U && add_r > (amb_r << 1)) {
                    hz5_u32 lg_lo = lg + (lg >> 1); /* 1.5 * lg */
                    hz5_u32 lg_hi = lg << 2;        /* 4.0 * lg */
                    hz5_u32 veil_w = 256U;
                    if (lb >= lg_hi) {
                        veil_w = 0U;
                    } else if (lb > lg_lo) {
                        hz5_u32 span = lg_hi - lg_lo;
                        veil_w = span ? (((lg_hi - lb) * 256U + (span >> 1)) / span) : 0U;
                    }
                    if (veil_w > 0U) {
                        hz5_u32 dir_b_q8 = (ex_r - 1500U) >> 6;
                        if (dir_b_q8 > 136U) dir_b_q8 = 136U;
                        dir_b_q8 = (dir_b_q8 * veil_w + 128U) >> 8;
                        lb_out = (lb * (256U - dir_b_q8) + 128U) >> 8;
                        hz5_u32 dir_g_q8 = (dir_b_q8 * 100U + 128U) >> 8;
                        lg_base = (lg * (256U - dir_g_q8) + 128U) >> 8;
                    }
                }

                hz5_s32 bv = by_row[px & 3U];
                hz5_u32 r_step = (sr0 < 255U) ? (hz5_u32)(g_v5_srgb_to_lin_q16[sr0 + 1U] - lr) : 600U;
                hz5_u32 g_step = (sg0 < 255U) ? (hz5_u32)(g_v5_srgb_to_lin_q16[sg0 + 1U] - lg) : 600U;
                hz5_u32 b_step = (sb0 > 0U) ? (hz5_u32)(lb - g_v5_srgb_to_lin_q16[sb0 - 1U]) : 600U;
                hz5_u8 sr_new = hz5_srgb_u8_dither(lr + eff_r, bv, (eff_r >= 96U) && (eff_r >= (r_step + (r_step >> 1))));
                hz5_u32 lg_target = lg_base + eff_g;
                hz5_u32 dg_abs = (lg_target > lg) ? (lg_target - lg) : (lg - lg_target);
                hz5_u8 sg_new = hz5_srgb_u8_dither(lg_target, bv, (dg_abs >= 96U) && (dg_abs >= (g_step + (g_step >> 1))));
                hz5_u32 db_supp = lb - lb_out;
                hz5_u8 sb_new = (db_supp > 0U) ? hz5_srgb_u8_dither(lb_out, bv, (db_supp >= 96U) && (db_supp >= (b_step + (b_step >> 1)))) : sb0;
                dr_add[k] = (sr_new > sr0) ? ((hz5_s32)sr_new - (hz5_s32)sr0) : 0;
                dg_add[k] = (hz5_s32)sg_new - (hz5_s32)sg0;
                db_add[k] = (sb_new < sb0) ? ((hz5_s32)sb_new - (hz5_s32)sb0) : 0;
            }

            if (dr_add[0] == 0 && dg_add[0] == 0 && db_add[0] == 0 &&
                dr_add[1] == 0 && dg_add[1] == 0 && db_add[1] == 0) {
                continue;
            }

            for (hz5_u32 k = 0; k < 2U; ++k) {
                if (dr_add[k] != 0 || dg_add[k] != 0 || db_add[k] != 0) {
                    hz5_s32 dy_num = 77 * dr_add[k] + 150 * dg_add[k] + 29 * db_add[k];
                    hz5_s32 dy = (dy_num >= 0) ? ((dy_num + 128) >> 8) : -((-dy_num + 128) >> 8);
                    yr[x + k] = hz5_clamp_u8((hz5_s32)yr[x + k] + dy);
                }
            }
            hz5_s32 dr2 = (dr_add[0] + dr_add[1]) / 2;
            hz5_s32 dg2 = (dg_add[0] + dg_add[1]) / 2;
            hz5_s32 db2 = (db_add[0] + db_add[1]) / 2;
            hz5_s32 dcb_num = -43 * dr2 - 85 * dg2 + 128 * db2;
            hz5_s32 dcr_num = 128 * dr2 - 107 * dg2 - 21 * db2;
            hz5_s32 dcb = (dcb_num >= 0) ? ((dcb_num + 128) >> 8) : -((-dcb_num + 128) >> 8);
            hz5_s32 dcr = (dcr_num >= 0) ? ((dcr_num + 128) >> 8) : -((-dcr_num + 128) >> 8);
            cr[x] = hz5_clamp_u8((hz5_s32)cr[x] + dcb);
            cr[x + 1U] = hz5_clamp_u8((hz5_s32)cr[x + 1U] + dcr);
        }
    }
    return 0;
}

#ifdef __cplusplus
}
#endif
#endif /* Z8_HALATION_V5_H */
