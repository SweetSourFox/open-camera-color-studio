/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Clean-Room V4 Anti-Banding Continuous-Light Spectral Red Halation Kernel (z8_halation_v4)
 * Header-only, freestanding C (zero libc headers, zero floating-point instructions),
 * <= 512 KiB caller workspace, full-range BT.601 NV16 4:2:2 in/out.
 *
 * Physical & Numerical Upgrades over V3 (z8_halation_v3.h):
 *   1. Exact Monotonic 16-bit sRGB <-> Linear Mapping & 0-Error Binary Search Decode:
 *        Eliminates V3's sRGB 10->11 shadow inversion (+7/-10 ADU contour step) via
 *        exact IEEE-754 monotonic table g_v4_srgb_to_lin_q16[256] and 8-step binary search.
 *   2. Exact Zero-Quantization Early-Out + 4x4 Ordered Bayer Sub-LSB Dithering:
 *        Pixels receiving zero net halation bypass YCbCr<->RGB roundtrip bit-exact;
 *        pixels receiving faint halation skirts get scaled sub-LSB Bayer dithering
 *        to prevent 8-bit concentric banding rings.
 *   3. Two-Regime Linear-Light Scattering + Local-Contrast Ambient Subtraction:
 *        - Regime 1 (continuous non-clipped scattering): smooth C1 linear ramp above
 *          knee_lo_r=6500 (~0.10 lin, sRGB ~90) so non-clipped neon, windows, and backlit
 *          high-contrast edges (sRGB 140-230) emit physical red halation while pure
 *          Blue/Cyan (20/256 * 65535 = 5120 < 6500) still trigger 0% red scatter.
 *        - Regime 2 (clipped highlight headroom boost): smooth quadratic boost above
 *          knee_hi_r=38000 for intense point lights (sRGB 215-255).
 *        - Local-contrast ambient subtraction removes uniform flat-field Regime-1 energy
 *          (~96%) while never clamping below 0 (zero dark-halo edge artifacts).
 */
#ifndef Z8_HALATION_V4_H
#define Z8_HALATION_V4_H

#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned char      hz4_u8;
typedef unsigned short     hz4_u16;
typedef signed int         hz4_s32;
typedef unsigned int       hz4_u32;
typedef unsigned long long hz4_u64;
typedef unsigned long      hz4_usize;

#define HDF_V4_MAX_WIDTH    8256U
#define HDF_V4_MAX_HEIGHT   5504U
#define HDF_V4_GRID_MAX_DIM 344U
#define HDF_V4_GRID_STRIDE  352U
#define HDF_V4_GRID_N0_CAP  68608U
#define HDF_V4_GRID_N1_CAP  19200U
#define HDF_V4_GRID_N2_CAP  6144U
#define HDF_V4_VROW_PAD     40U

typedef struct {
    hz4_u32 block_size;
    hz4_u32 gw, gh, gws;
    hz4_u32 gw1, gh1, gws1;
    hz4_u32 gw2, gh2, gws2;
    hz4_u16 grid_r[HDF_V4_GRID_N0_CAP];
    hz4_u16 grid_g[HDF_V4_GRID_N0_CAP];
    hz4_u16 lvl1[HDF_V4_GRID_N1_CAP];
    hz4_u16 lvl2[HDF_V4_GRID_N2_CAP];
    hz4_u32 acc_r[HDF_V4_GRID_STRIDE];
    hz4_u32 acc_g[HDF_V4_GRID_STRIDE];
    hz4_u16 tmp_row[HDF_V4_GRID_STRIDE + HDF_V4_VROW_PAD];
    hz4_u16 vrow_r[HDF_V4_GRID_STRIDE + HDF_V4_VROW_PAD];
    hz4_u16 vrow_g[HDF_V4_GRID_STRIDE + HDF_V4_VROW_PAD];
    hz4_u16 gx1[HDF_V4_GRID_STRIDE];
    hz4_u8  fx1[HDF_V4_GRID_STRIDE];
    hz4_u16 gx2[HDF_V4_GRID_STRIDE];
    hz4_u8  fx2[HDF_V4_GRID_STRIDE];
    hz4_u16 gx_arr[HDF_V4_MAX_WIDTH];
    hz4_u8  fx_arr[HDF_V4_MAX_WIDTH];
} HdfV4Workspace;

_Static_assert(sizeof(HdfV4Workspace) <= 524288U, "HdfV4Workspace must fit in 512 KiB");

/* Exact IEC 61966-2-1 sRGB [0..255] -> linear Q16 [0..65535], strictly monotonic */
static const hz4_u16 g_v4_srgb_to_lin_q16[256] = {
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

/* 4x4 centered Bayer threshold offsets in [-15..+15] */
static const hz4_s32 g_v4_bayer4[4][4] = {
    { -15,   1, -11,   5 },
    {   9,  -7,  13,  -3 },
    {  -9,   7, -13,   3 },
    {  15,  -1,  11,  -5 }
};

static void hz4_zero(void *dst, hz4_usize n) {
    hz4_u8 *p = (hz4_u8 *)dst;
    for (hz4_usize i = 0; i < n; ++i) p[i] = 0U;
}

static void hz4_copy_u16(hz4_u16 *dst, const hz4_u16 *src, hz4_u32 n) {
    for (hz4_u32 i = 0; i < n; ++i) dst[i] = src[i];
}

static inline hz4_u8 hz4_clamp_u8(hz4_s32 v) {
    return (hz4_u8)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

static inline hz4_u16 hz4_lin_q16(hz4_u8 s) {
    return g_v4_srgb_to_lin_q16[s];
}

/* Exact O(log2 256)=8-step binary search sRGB inverse with sub-LSB Bayer dithering */
static inline hz4_u8 hz4_srgb_u8_dither(hz4_u32 lq16, hz4_s32 bayer_val, hz4_u32 dither_en) {
    if (lq16 == 0U) return 0U;
    if (lq16 >= 65535U) return 255U;

    hz4_u32 lo = 0U, hi = 255U;
    while (lo < hi) {
        hz4_u32 mid = (lo + hi) >> 1;
        hz4_u32 thresh = ((hz4_u32)g_v4_srgb_to_lin_q16[mid] +
                          (hz4_u32)g_v4_srgb_to_lin_q16[mid + 1U] + 1U) >> 1;
        if (lq16 >= thresh) lo = mid + 1U;
        else hi = mid;
    }

    if (dither_en && lo < 255U) {
        /* Apply symmetric +/- 0.45 LSB fractional linear threshold dither using bin width */
        hz4_s32 bin_lo = (hz4_s32)g_v4_srgb_to_lin_q16[lo];
        hz4_s32 bin_hi = (hz4_s32)g_v4_srgb_to_lin_q16[lo + 1U];
        hz4_s32 step = bin_hi - bin_lo;
        hz4_s32 l_adj = (hz4_s32)lq16 + ((step * bayer_val) >> 5);
        hz4_s32 thresh_hi = (bin_lo + bin_hi + 1) >> 1;
        if (l_adj >= thresh_hi) return (hz4_u8)(lo + 1U);
        if (lo > 0U) {
            hz4_s32 thresh_lo = ((hz4_s32)g_v4_srgb_to_lin_q16[lo - 1U] + bin_lo + 1) >> 1;
            if (l_adj < thresh_lo) return (hz4_u8)(lo - 1U);
        }
    }
    return (hz4_u8)lo;
}

static inline void hz4_upsample_coord_q8(hz4_u32 dst_pos, hz4_u32 dst_n, hz4_u32 src_n,
                                         hz4_u16 *idx0, hz4_u8 *frac) {
    if (src_n <= 1U || dst_n == 0U) {
        *idx0 = 0U;
        *frac = 0U;
        return;
    }
    hz4_u64 pos_q8 = (((hz4_u64)dst_pos * 2ULL + 1ULL) * (hz4_u64)src_n * 128ULL) / (hz4_u64)dst_n;
    if (pos_q8 < 128ULL) pos_q8 = 0ULL;
    else pos_q8 -= 128ULL;
    hz4_u64 max_pos = ((hz4_u64)(src_n - 1U)) << 8;
    if (pos_q8 >= max_pos) {
        *idx0 = (hz4_u16)(src_n - 1U);
        *frac = 0U;
    } else {
        *idx0 = (hz4_u16)(pos_q8 >> 8);
        *frac = (hz4_u8)(pos_q8 & 255U);
    }
}

static void hz4_build_upsample_map(hz4_u32 dst_n, hz4_u32 src_n, hz4_u16 *idx0, hz4_u8 *frac) {
    for (hz4_u32 x = 0; x < dst_n; ++x) {
        hz4_upsample_coord_q8(x, dst_n, src_n, &idx0[x], &frac[x]);
    }
}

static void hz4_downsample_2x(const hz4_u16 *src, hz4_u32 sw, hz4_u32 sh, hz4_u32 sstride,
                              hz4_u16 *dst, hz4_u32 dw, hz4_u32 dh, hz4_u32 dstride) {
    for (hz4_u32 y = 0; y < dh; ++y) {
        hz4_u32 y0 = y * 2U;
        hz4_u32 y1 = (y0 + 1U < sh) ? (y0 + 1U) : y0;
        const hz4_u16 *r0 = src + (hz4_usize)y0 * sstride;
        const hz4_u16 *r1 = src + (hz4_usize)y1 * sstride;
        hz4_u16 *dr = dst + (hz4_usize)y * dstride;
        for (hz4_u32 x = 0; x < dw; ++x) {
            hz4_u32 x0 = x * 2U;
            hz4_u32 x1 = (x0 + 1U < sw) ? (x0 + 1U) : x0;
            dr[x] = (hz4_u16)(((hz4_u32)r0[x0] + r0[x1] + r1[x0] + r1[x1] + 2U) >> 2);
        }
        for (hz4_u32 x = dw; x < dstride; ++x) dr[x] = dr[dw - 1U];
    }
}

static void hz4_box_blur_separable_3pass(hz4_u16 *grid, hz4_u16 *tmp_row, hz4_u32 w, hz4_u32 h,
                                         hz4_u32 stride, hz4_u32 rad) {
    if (rad == 0U || w == 0U || h == 0U) return;
    hz4_u32 win = 2U * rad + 1U;
    hz4_u32 inv_q16 = (65536U + (win >> 1)) / win;

    for (int pass = 0; pass < 3; ++pass) {
        for (hz4_u32 y = 0; y < h; ++y) {
            hz4_u16 *row = grid + (hz4_usize)y * stride;
            hz4_u32 acc = 0U;
            for (hz4_s32 dx = -(hz4_s32)rad; dx <= (hz4_s32)rad; ++dx) {
                hz4_s32 sx = dx < 0 ? 0 : (dx >= (hz4_s32)w ? (hz4_s32)w - 1 : dx);
                acc += row[sx];
            }
            tmp_row[0] = (hz4_u16)((acc * inv_q16 + 32768U) >> 16);
            for (hz4_u32 x = 1U; x < w; ++x) {
                hz4_s32 x_sub = (hz4_s32)x - 1 - (hz4_s32)rad;
                hz4_s32 x_add = (hz4_s32)x + (hz4_s32)rad;
                if (x_sub < 0) x_sub = 0;
                if (x_add >= (hz4_s32)w) x_add = (hz4_s32)w - 1;
                acc = acc + row[x_add] - row[x_sub];
                tmp_row[x] = (hz4_u16)((acc * inv_q16 + 32768U) >> 16);
            }
            hz4_copy_u16(row, tmp_row, w);
        }
        for (hz4_u32 x = 0; x < w; ++x) {
            hz4_u32 acc = 0U;
            for (hz4_s32 dy = -(hz4_s32)rad; dy <= (hz4_s32)rad; ++dy) {
                hz4_s32 sy = dy < 0 ? 0 : (dy >= (hz4_s32)h ? (hz4_s32)h - 1 : dy);
                acc += grid[(hz4_usize)sy * stride + x];
            }
            tmp_row[0] = (hz4_u16)((acc * inv_q16 + 32768U) >> 16);
            for (hz4_u32 y = 1U; y < h; ++y) {
                hz4_s32 y_sub = (hz4_s32)y - 1 - (hz4_s32)rad;
                hz4_s32 y_add = (hz4_s32)y + (hz4_s32)rad;
                if (y_sub < 0) y_sub = 0;
                if (y_add >= (hz4_s32)h) y_add = (hz4_s32)h - 1;
                acc = acc + grid[(hz4_usize)y_add * stride + x] - grid[(hz4_usize)y_sub * stride + x];
                tmp_row[y] = (hz4_u16)((acc * inv_q16 + 32768U) >> 16);
            }
            for (hz4_u32 y = 0; y < h; ++y) {
                grid[(hz4_usize)y * stride + x] = tmp_row[y];
            }
        }
    }
}

static void hz4_build_channel_pyramid_v4(HdfV4Workspace *ws, hz4_u16 *grid0,
                                         hz4_u32 r1, hz4_u32 r2, hz4_u32 r3,
                                         const hz4_u8 w_scales[3], hz4_u32 kg_q12) {
    hz4_u32 gw = ws->gw, gh = ws->gh, gws = ws->gws;
    hz4_u32 gw1 = ws->gw1, gh1 = ws->gh1, gws1 = ws->gws1;
    hz4_u32 gw2 = ws->gw2, gh2 = ws->gh2, gws2 = ws->gws2;

    hz4_downsample_2x(grid0, gw, gh, gws, ws->lvl1, gw1, gh1, gws1);
    hz4_downsample_2x(ws->lvl1, gw1, gh1, gws1, ws->lvl2, gw2, gh2, gws2);

    hz4_box_blur_separable_3pass(grid0, ws->tmp_row, gw, gh, gws, r1);
    hz4_box_blur_separable_3pass(ws->lvl1, ws->tmp_row, gw1, gh1, gws1, r2);
    hz4_box_blur_separable_3pass(ws->lvl2, ws->tmp_row, gw2, gh2, gws2, r3);

    hz4_build_upsample_map(gw, gw1, ws->gx1, ws->fx1);
    hz4_build_upsample_map(gw, gw2, ws->gx2, ws->fx2);

    for (hz4_u32 y = 0; y < gh; ++y) {
        hz4_u16 y1, y2;
        hz4_u8 fy1, fy2;
        hz4_upsample_coord_q8(y, gh, gh1, &y1, &fy1);
        hz4_upsample_coord_q8(y, gh, gh2, &y2, &fy2);
        hz4_u32 y1n = ((hz4_u32)y1 + 1U < gh1) ? ((hz4_u32)y1 + 1U) : (hz4_u32)y1;
        hz4_u32 y2n = ((hz4_u32)y2 + 1U < gh2) ? ((hz4_u32)y2 + 1U) : (hz4_u32)y2;

        const hz4_u16 *r1a = ws->lvl1 + (hz4_usize)y1 * gws1;
        const hz4_u16 *r1b = ws->lvl1 + (hz4_usize)y1n * gws1;
        const hz4_u16 *r2a = ws->lvl2 + (hz4_usize)y2 * gws2;
        const hz4_u16 *r2b = ws->lvl2 + (hz4_usize)y2n * gws2;
        hz4_u16 *row0 = grid0 + (hz4_usize)y * gws;

        for (hz4_u32 x = 0; x < gw; ++x) {
            hz4_u16 i1 = ws->gx1[x], i1n = ((hz4_u32)i1 + 1U < gw1) ? (hz4_u16)(i1 + 1U) : i1;
            hz4_u32 f1 = ws->fx1[x];
            hz4_u32 s2a = (((256U - f1) * r1a[i1] + f1 * r1a[i1n]) + 128U) >> 8;
            hz4_u32 s2b = (((256U - f1) * r1b[i1] + f1 * r1b[i1n]) + 128U) >> 8;
            hz4_u32 s2 = (((256U - (hz4_u32)fy1) * s2a + (hz4_u32)fy1 * s2b) + 128U) >> 8;

            hz4_u16 i2 = ws->gx2[x], i2n = ((hz4_u32)i2 + 1U < gw2) ? (hz4_u16)(i2 + 1U) : i2;
            hz4_u32 f2 = ws->fx2[x];
            hz4_u32 s3a = (((256U - f2) * r2a[i2] + f2 * r2a[i2n]) + 128U) >> 8;
            hz4_u32 s3b = (((256U - f2) * r2b[i2] + f2 * r2b[i2n]) + 128U) >> 8;
            hz4_u32 s3 = (((256U - (hz4_u32)fy2) * s3a + (hz4_u32)fy2 * s3b) + 128U) >> 8;

            hz4_u32 mix = (w_scales[0] * (hz4_u32)row0[x] + w_scales[1] * s2 + w_scales[2] * s3 + 128U) >> 8;
            hz4_u32 out = (mix * kg_q12 + 2048U) >> 12;
            row0[x] = (hz4_u16)(out > 65535U ? 65535U : out);
        }
    }
}

/* Continuous Regime-1 linear-light scattering term above low physical knee */
static inline hz4_u32 hz4_eval_cont_term(hz4_u32 drv_q16, hz4_u32 knee_lo_q16, hz4_u32 slope_cont_q16) {
    if (drv_q16 <= knee_lo_q16) return 0U;
    return ((drv_q16 - knee_lo_q16) * slope_cont_q16 + 32768U) >> 16;
}

/* Two-regime driver: continuous non-clipped scatter + clipped point-source headroom boost */
static inline hz4_u32 hz4_eval_hal_driver_v4(hz4_u32 drv_q16, hz4_u32 knee_lo_q16, hz4_u32 slope_cont_q16,
                                             hz4_u32 knee_hi_q16, hz4_u32 inv_span_hi, hz4_u32 bquad_hi) {
    hz4_u32 cont = hz4_eval_cont_term(drv_q16, knee_lo_q16, slope_cont_q16);
    hz4_u32 extra = 0U;
    if (drv_q16 > knee_hi_q16) {
        hz4_u32 t = ((drv_q16 - knee_hi_q16) * inv_span_hi) >> 16;
        hz4_u32 quad = (t * t) >> 10;
        hz4_u32 boost = (quad * bquad_hi) >> 10;
        if (boost > 52000U) boost = 52000U;
        extra = (boost * drv_q16 + 32768U) >> 16;
    }
    hz4_u32 tot = cont + extra;
    return (tot > 65535U) ? 65535U : tot;
}

static int z8_halation_v4_apply(hz4_u8 *y_plane, hz4_u8 *uv_plane,
                                hz4_u32 width, hz4_u32 height,
                                hz4_u32 profile, hz4_u32 level,
                                HdfV4Workspace *ws) {
    if (!y_plane || !uv_plane || !ws || !width || !height || (width & 1U)) return -1;
    if (width > HDF_V4_MAX_WIDTH || height > HDF_V4_MAX_HEIGHT) return -2;
    if (level == 0U) return 0;
    if (level > 3U) level = 3U;
    if (profile > 1U) profile = 0U;

    hz4_zero(ws, sizeof(*ws));

    hz4_u32 b = 1U;
    hz4_u32 gw, gh, gws;
    for (;;) {
        gw = (width + b - 1U) / b;
        gh = (height + b - 1U) / b;
        gws = (gw + 7U) & ~7U;
        if (gw <= HDF_V4_GRID_MAX_DIM && gh <= HDF_V4_GRID_MAX_DIM &&
            (hz4_u64)gws * gh <= HDF_V4_GRID_N0_CAP) {
            break;
        }
        ++b;
    }
    ws->block_size = b;
    ws->gw = gw; ws->gh = gh; ws->gws = gws;
    ws->gw1 = (gw + 1U) / 2U; ws->gh1 = (gh + 1U) / 2U; ws->gws1 = (ws->gw1 + 7U) & ~7U;
    ws->gw2 = (ws->gw1 + 1U) / 2U; ws->gh2 = (ws->gh1 + 1U) / 2U; ws->gws2 = (ws->gw2 + 7U) & ~7U;

    /* Regime 1 (continuous non-clipped) & Regime 2 (clipped highlight headroom boost) */
    const hz4_u32 knee_lo_r = 6500U;   /* ~0.10 lin (sRGB ~90); pure Cyan l_red_drv=5120 -> 0 */
    const hz4_u32 knee_hi_r = 38000U;  /* ~0.58 lin (sRGB ~200) */
    const hz4_u32 inv_span_hi_r = 2440U;
    static const hz4_u32 slope_cont_r[4] = { 0U, 17000U, 26500U, 35000U };
    static const hz4_u32 bquad_hi_r[4]   = { 0U, 26000U, 35000U, 44000U };

    const hz4_u32 knee_lo_g = 14000U;
    const hz4_u32 knee_hi_g = 46000U;
    const hz4_u32 inv_span_hi_g = 3435U;
    static const hz4_u32 slope_cont_g[4] = { 0U, 9500U, 14500U, 19500U };
    static const hz4_u32 bquad_hi_g[4]   = { 0U, 22000U, 30000U, 38000U };

    static const hz4_u32 k_lvl[4] = { 0U, 620U, 1180U, 1680U };
    const hz4_u32 scr = slope_cont_r[level];
    const hz4_u32 bqr = bquad_hi_r[level];
    const hz4_u32 scg = slope_cont_g[level];
    const hz4_u32 bqg = bquad_hi_g[level];

    /* Stage 1: Full-area integration with continuous + headroom Red & Green spectral drivers */
    for (hz4_u32 gy = 0; gy < gh; ++gy) {
        hz4_u32 y_start = gy * b;
        hz4_u32 y_end = y_start + b;
        if (y_end > height) y_end = height;
        hz4_u32 bh = y_end - y_start;

        for (hz4_u32 gx = 0; gx < gws; ++gx) { ws->acc_r[gx] = 0U; ws->acc_g[gx] = 0U; }

        for (hz4_u32 y = y_start; y < y_end; ++y) {
            const hz4_u8 *yr = y_plane + (hz4_usize)y * width;
            const hz4_u8 *cr = uv_plane + (hz4_usize)y * width;

            for (hz4_u32 x = 0; x < width; x += 2U) {
                hz4_s32 cb = (hz4_s32)cr[x] - 128;
                hz4_s32 cv = (hz4_s32)cr[x + 1U] - 128;
                hz4_s32 dr = (359 * cv + 128) >> 8;
                hz4_s32 dg = -((88 * cb + 183 * cv + 128) >> 8);

                for (hz4_u32 k = 0; k < 2U; ++k) {
                    hz4_s32 Y = (hz4_s32)yr[x + k];
                    hz4_u32 lr = hz4_lin_q16(hz4_clamp_u8(Y + dr));
                    hz4_u32 lg = hz4_lin_q16(hz4_clamp_u8(Y + dg));

                    hz4_u32 l_red_drv = (236U * lr + 20U * lg + 128U) >> 8;
                    hz4_u32 l_grn_drv = (46U * lr + 210U * lg + 128U) >> 8;
                    hz4_u32 ehal_r = hz4_eval_hal_driver_v4(l_red_drv, knee_lo_r, scr, knee_hi_r, inv_span_hi_r, bqr);
                    hz4_u32 ehal_g = hz4_eval_hal_driver_v4(l_grn_drv, knee_lo_g, scg, knee_hi_g, inv_span_hi_g, bqg);

                    hz4_u32 gx = (x + k) / b;
                    ws->acc_r[gx] += ehal_r;
                    ws->acc_g[gx] += ehal_g;
                }
            }
        }
        hz4_u16 *gr = ws->grid_r + (hz4_usize)gy * gws;
        hz4_u16 *gg = ws->grid_g + (hz4_usize)gy * gws;
        for (hz4_u32 gx = 0; gx < gw; ++gx) {
            hz4_u32 bw = width - gx * b;
            if (bw > b) bw = b;
            hz4_u32 area = bw * bh;
            gr[gx] = (hz4_u16)((ws->acc_r[gx] + (area >> 1)) / area);
            gg[gx] = (hz4_u16)((ws->acc_g[gx] + (area >> 1)) / area);
        }
    }

    /* Stage 2: Calibrated Dual-Profile Optical TIR + Exponential PSF */
    static const hz4_u8 wr_p0[3] = { 62U, 100U, 94U };
    static const hz4_u8 wg_p0[3] = { 216U, 36U, 4U };
    static const hz4_u8 wr_p1[3] = { 92U, 112U, 52U };
    static const hz4_u8 wg_p1[3] = { 192U, 52U, 12U };

    hz4_u32 kq = k_lvl[level];
    hz4_u32 gain_r_q8 = (profile == 0U) ? 256U : 240U;
    hz4_u32 gain_g_q8 = (profile == 0U) ? 112U : 152U;
    hz4_u32 kg_r_q12 = (kq * gain_r_q8 + 128U) >> 8;
    hz4_u32 kg_g_q12 = (kq * gain_g_q8 + 128U) >> 8;
    hz4_u32 rg_bleed_q8;

    if (profile == 0U) {
        hz4_build_channel_pyramid_v4(ws, ws->grid_r, 1U, 4U, 7U, wr_p0, kg_r_q12);
        hz4_build_channel_pyramid_v4(ws, ws->grid_g, 1U, 2U, 2U, wg_p0, kg_g_q12);
        rg_bleed_q8 = 16U; /* ~6.3% red->green overlap */
    } else {
        hz4_build_channel_pyramid_v4(ws, ws->grid_r, 1U, 3U, 5U, wr_p1, kg_r_q12);
        hz4_build_channel_pyramid_v4(ws, ws->grid_g, 1U, 2U, 3U, wg_p1, kg_g_q12);
        rg_bleed_q8 = 34U; /* ~13.3% amber-orange overlap */
    }

    /* Stage 3: Center-Aligned Bilinear Upsample + Ambient Contrast Excess + Exact Identity/Dither Composite */
    hz4_build_upsample_map(width, gw, ws->gx_arr, ws->fx_arr);
    for (hz4_u32 y = 0; y < height; ++y) {
        hz4_u16 y0;
        hz4_u8 fy;
        hz4_upsample_coord_q8(y, height, gh, &y0, &fy);
        hz4_u32 y1 = ((hz4_u32)y0 + 1U < gh) ? ((hz4_u32)y0 + 1U) : (hz4_u32)y0;
        const hz4_u16 *ra0 = ws->grid_r + (hz4_usize)y0 * gws;
        const hz4_u16 *ra1 = ws->grid_r + (hz4_usize)y1 * gws;
        const hz4_u16 *ga0 = ws->grid_g + (hz4_usize)y0 * gws;
        const hz4_u16 *ga1 = ws->grid_g + (hz4_usize)y1 * gws;

        for (hz4_u32 x = 0; x < gw; ++x) {
            ws->vrow_r[x] = (hz4_u16)((((256U - (hz4_u32)fy) * ra0[x] + (hz4_u32)fy * ra1[x]) + 128U) >> 8);
            ws->vrow_g[x] = (hz4_u16)((((256U - (hz4_u32)fy) * ga0[x] + (hz4_u32)fy * ga1[x]) + 128U) >> 8);
        }

        hz4_u8 *yr = y_plane + (hz4_usize)y * width;
        hz4_u8 *cr = uv_plane + (hz4_usize)y * width;
        const hz4_s32 *by_row = g_v4_bayer4[y & 3U];

        for (hz4_u32 x = 0; x < width; x += 2U) {
            hz4_s32  dr_add[2] = {0, 0};
            hz4_s32  dg_add[2] = {0, 0};
            hz4_s32 cb_in = (hz4_s32)cr[x] - 128;
            hz4_s32 cr_in = (hz4_s32)cr[x + 1U] - 128;
            hz4_s32 dr = (359 * cr_in + 128) >> 8;
            hz4_s32 dg = -((88 * cb_in + 183 * cr_in + 128) >> 8);
            hz4_s32 db = (454 * cb_in + 128) >> 8;
            (void)db;

            for (hz4_u32 k = 0; k < 2U; ++k) {
                hz4_u32 px = x + k;
                hz4_u16 gx = ws->gx_arr[px];
                hz4_u16 gxn = ((hz4_u32)gx + 1U < gw) ? (hz4_u16)(gx + 1U) : gx;
                hz4_u32 fx = ws->fx_arr[px];
                hz4_u32 add_r = (((256U - fx) * ws->vrow_r[gx] + fx * ws->vrow_r[gxn]) + 128U) >> 8;
                hz4_u32 add_g = (((256U - fx) * ws->vrow_g[gx] + fx * ws->vrow_g[gxn]) + 128U) >> 8;

                if (add_r == 0U && add_g == 0U) continue;

                hz4_s32 Y = (hz4_s32)yr[px];
                hz4_u8  sr0 = hz4_clamp_u8(Y + dr);
                hz4_u8  sg0 = hz4_clamp_u8(Y + dg);
                hz4_u32 lr = hz4_lin_q16(sr0);
                hz4_u32 lg = hz4_lin_q16(sg0);

                /* Full 100% flat-field Regime-1 ambient self-scatter subtraction */
                hz4_u32 l_red_drv = (236U * lr + 20U * lg + 128U) >> 8;
                hz4_u32 l_grn_drv = (46U * lr + 210U * lg + 128U) >> 8;
                hz4_u32 cont_px_r = hz4_eval_cont_term(l_red_drv, knee_lo_r, scr);
                hz4_u32 cont_px_g = hz4_eval_cont_term(l_grn_drv, knee_lo_g, scg);
                hz4_u32 amb_r = (hz4_u32)(((hz4_u64)cont_px_r * (hz4_u64)kg_r_q12 + 2048ULL) >> 12);
                hz4_u32 amb_g = (hz4_u32)(((hz4_u64)cont_px_g * (hz4_u64)kg_g_q12 + 2048ULL) >> 12);
                hz4_u32 ex_r = (add_r > amb_r) ? (add_r - amb_r) : 0U;
                hz4_u32 ex_g = (add_g > amb_g) ? (add_g - amb_g) : 0U;

                if (ex_r < 64U && ex_g < 64U) continue;

                hz4_u32 head_r = 65535U - ((lr * 115U) >> 8);
                hz4_u32 eff_r = (hz4_u32)(((hz4_u64)ex_r * head_r + 32768ULL) >> 16);
                hz4_u32 bleed_g = (ex_r * rg_bleed_q8 + 128U) >> 8;
                hz4_u32 head_g = 65535U - ((lg * 115U) >> 8);
                hz4_u32 eff_g = (hz4_u32)(((hz4_u64)(ex_g + bleed_g) * head_g + 32768ULL) >> 16);

                hz4_s32 bv = by_row[px & 3U];
                hz4_u8 sr_new = hz4_srgb_u8_dither(lr + eff_r, bv, eff_r >= 96U);
                hz4_u8 sg_new = hz4_srgb_u8_dither(lg + eff_g, bv, eff_g >= 96U);
                dr_add[k] = (sr_new > sr0) ? ((hz4_s32)sr_new - (hz4_s32)sr0) : 0;
                dg_add[k] = (sg_new > sg0) ? ((hz4_s32)sg_new - (hz4_s32)sg0) : 0;
            }

            if (dr_add[0] == 0 && dg_add[0] == 0 && dr_add[1] == 0 && dg_add[1] == 0) {
                continue;
            }

            /* Delta-additive YCbCr update: zero baseline YCbCr->RGB->YCbCr round-trip shift */
            for (hz4_u32 k = 0; k < 2U; ++k) {
                if (dr_add[k] != 0 || dg_add[k] != 0) {
                    hz4_s32 dy = (77 * dr_add[k] + 150 * dg_add[k] + 128) >> 8;
                    yr[x + k] = hz4_clamp_u8((hz4_s32)yr[x + k] + dy);
                }
            }
            hz4_s32 dr2 = (dr_add[0] + dr_add[1] + 1) >> 1;
            hz4_s32 dg2 = (dg_add[0] + dg_add[1] + 1) >> 1;
            hz4_s32 dcb = -((43 * dr2 + 85 * dg2 + 128) >> 8);
            hz4_s32 ncr_num = 128 * dr2 - 107 * dg2;
            hz4_s32 dcr = (ncr_num >= 0) ? ((ncr_num + 128) >> 8) : -((-ncr_num + 128) >> 8);
            cr[x] = hz4_clamp_u8((hz4_s32)cr[x] + dcb);
            cr[x + 1U] = hz4_clamp_u8((hz4_s32)cr[x + 1U] + dcr);
        }
    }
    return 0;
}

#ifdef __cplusplus
}
#endif
#endif /* Z8_HALATION_V4_H */
