/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Clean-Room V6 Physical Optical Halation Orchestrator
 *   - 4-Scale Isotropic Sum-of-Gaussians (SoG) + Non-Negative Fresnel TIR Ring
 *   - Local-Contrast Source Limiter + Spectral Warm Gate (Pure Blue Protected)
 *   - Exposure-Domain H&D Negative Superposition + Neutral-Veil DIR Inhibition
 *   - Dual CS800T Profiles: Strict Photoreal (profile=0) & Cinematic Aura (profile=2)
 *   - Freestanding C11 (-mgeneral-regs-only safe), zero float, zero .data/.bss,
 *     <= 512 KiB caller workspace, optional 2-Core SMP striping (HZ6_HAVE_SMP).
 */
#ifndef Z8_HALATION_V6_H
#define Z8_HALATION_V6_H

#include "z8_halation_v6_kernels.h"

#ifdef __cplusplus
extern "C" {
#endif

#define HDF_V6_MAX_WIDTH    8256U
#define HDF_V6_MAX_HEIGHT   8256U
#define HDF_V6_GRID_MAX_DIM 472U
#define HDF_V6_GRID_STRIDE  480U
#define HDF_V6_GRID_N0_CAP  142080U
#define HDF_V6_GRID_N1_CAP  36864U
#define HDF_V6_GRID_N2_CAP  10240U
#define HDF_V6_GRID_N3_CAP  2880U
#define HDF_V6_VROW_PAD     32U

typedef int (*hz6_cancel_fn)(void *ctx);

typedef struct {
    hz6_u32 acc_r[HDF_V6_GRID_STRIDE];
    hz6_u16 max_r[HDF_V6_GRID_STRIDE];
    hz6_u16 hicnt_r[HDF_V6_GRID_STRIDE];
    hz6_u32 acc_sup[HDF_V6_GRID_STRIDE / 2U];
    hz6_u32 acc_g[HDF_V6_GRID_STRIDE / 2U];
    hz6_u32 acc_y[HDF_V6_GRID_STRIDE / 2U];
} Hz6S1Worker;

typedef struct {
    hz6_u16 _Alignas(16) vrow_r[HDF_V6_GRID_STRIDE + HDF_V6_VROW_PAD];
    hz6_u16 _Alignas(16) vrow_g[HDF_V6_GRID_STRIDE + HDF_V6_VROW_PAD];
    hz6_u16 _Alignas(16) tile_sr[512];
    hz6_u16 _Alignas(16) tile_sg[512];
    hz6_s8  dcb_stash[HDF_V6_MAX_WIDTH / 2U];
    hz6_s8  dcr_stash[HDF_V6_MAX_WIDTH / 2U];
} Hz6S3Worker;

typedef struct {
    hz6_u32 block_size;
    hz6_u32 gw, gh, gws;
    hz6_u32 gw1, gh1, gws1;
    hz6_u32 gw2, gh2, gws2;
    hz6_u32 gw3, gh3, gws3;
    hz6_u32 width, height;
    hz6_u32 y_stride, c_stride;
    hz6_u32 is_nv12, profile, level;
    hz6_u32 cancel_flag;
    hz6_u32 units_done;
    hz6_u8 *y_plane;
    hz6_u8 *uv_plane;
    hz6_cancel_fn cancelled;
    void *cancel_ctx;
    Hz6S1Cfg s1_cfg;
    Hz6CompCfg comp_cfg;

    hz6_u16 _Alignas(16) grid_r[HDF_V6_GRID_N0_CAP];
    hz6_u16 _Alignas(16) grid_g[HDF_V6_GRID_N1_CAP];
    union {
        hz6_u8    _Alignas(16) grid_bg[HDF_V6_GRID_N1_CAP];
        Hz6ExpLut exp_lut;
    } bg_or_lut;

    union {
        struct {
            hz6_u16 _Alignas(16) sup_r[HDF_V6_GRID_N1_CAP];
            Hz6S1Worker w[3];
        } s1;

        struct {
            hz6_u16 _Alignas(16) lvl1[HDF_V6_GRID_N1_CAP];
            hz6_u16 _Alignas(16) lvl2[HDF_V6_GRID_N2_CAP];
            hz6_u16 _Alignas(16) lvl3[HDF_V6_GRID_N3_CAP];
            hz6_u16 _Alignas(16) tmp_row[HDF_V6_GRID_STRIDE + HDF_V6_VROW_PAD];
            hz6_u16 gx1[HDF_V6_GRID_STRIDE];
            hz6_u8  fx1[HDF_V6_GRID_STRIDE];
            hz6_u16 gx2[HDF_V6_GRID_STRIDE];
            hz6_u8  fx2[HDF_V6_GRID_STRIDE];
            hz6_u16 gx3[HDF_V6_GRID_STRIDE];
            hz6_u8  fx3[HDF_V6_GRID_STRIDE];
        } s2;

        struct {
            hz6_u16 gx_arr_r[HDF_V6_MAX_WIDTH];
            hz6_u8  fx_arr_r[HDF_V6_MAX_WIDTH];
            hz6_u16 gx_arr_g[HDF_V6_MAX_WIDTH];
            hz6_u8  fx_arr_g[HDF_V6_MAX_WIDTH];
            Hz6S3Worker w[3];
        } s3;
    } u;
} HdfV6Workspace;

_Static_assert(sizeof(Hz6ExpLut) <= HDF_V6_GRID_N1_CAP, "Hz6ExpLut must fit inside grid_bg");
_Static_assert(sizeof(HdfV6Workspace) <= 524288U, "HdfV6Workspace must fit inside 512 KiB");

static void HZ6_NOINL hz6_zero(void *dst, hz6_usize n) {
    volatile hz6_u8 *vp = (volatile hz6_u8 *)dst;
    hz6_u32 *w = (hz6_u32 *)dst;
    hz6_usize nw = n >> 2;
    for (hz6_usize j = 0U; j < nw; ++j) w[j] = 0U;
    __asm__ volatile("" :: "r"(w) : "memory");
    for (hz6_usize i = nw << 2; i < n; ++i) vp[i] = 0U;
}

static inline int hz6_is_cancelled(hz6_cancel_fn fn, void *ctx) {
    return (fn && fn(ctx) != 0) ? 1 : 0;
}

static inline void hz6_upsample_coord_q8(hz6_u32 dst_pos, hz6_u32 dst_n, hz6_u32 src_n,
                                         hz6_u16 *idx0, hz6_u8 *frac) {
    if (src_n <= 1U || dst_n == 0U) {
        *idx0 = 0U; *frac = 0U;
        return;
    }
    hz6_u64 pos_q8 = (((hz6_u64)dst_pos * 2ULL + 1ULL) * (hz6_u64)src_n * 128ULL) / (hz6_u64)dst_n;
    if (pos_q8 < 128ULL) pos_q8 = 0ULL;
    else pos_q8 -= 128ULL;
    hz6_u64 max_pos = ((hz6_u64)(src_n - 1U)) << 8;
    if (pos_q8 >= max_pos) {
        *idx0 = (hz6_u16)(src_n - 1U);
        *frac = 0U;
    } else {
        *idx0 = (hz6_u16)(pos_q8 >> 8);
        *frac = (hz6_u8)(pos_q8 & 255U);
    }
}

static void HZ6_FN hz6_build_upsample_map(hz6_u32 dst_n, hz6_u32 src_n, hz6_u16 *idx0, hz6_u8 *frac) {
    for (hz6_u32 x = 0U; x < dst_n; ++x) {
        hz6_upsample_coord_q8(x, dst_n, src_n, &idx0[x], &frac[x]);
    }
}

typedef struct {
    HdfV6Workspace *ws;
    hz6_u32 base_unit;
    hz6_u32 pad_u32;
} Hz6SmpJob;

static void HZ6_NOINL hz6_s1_stripe_cb(void *opaque, hz6_u32 gy1_begin, hz6_u32 gy1_end, unsigned worker_idx) {
    const Hz6SmpJob *job = (const Hz6SmpJob *)opaque;
    HdfV6Workspace *ws = job->ws;
    gy1_begin += job->base_unit;
    gy1_end   += job->base_unit;
    hz6_u32 widx = (worker_idx < 3U) ? worker_idx : 0U;
    Hz6S1Worker *wk = &ws->u.s1.w[widx];
    hz6_u32 b = ws->block_size;
    hz6_u32 gw = ws->gw, gh = ws->gh, gws = ws->gws;
    hz6_u32 gw1 = ws->gw1, gws1 = ws->gws1;
    hz6_u32 is_nv12 = ws->is_nv12;
    hz6_u32 y_stride = ws->y_stride, c_stride = ws->c_stride;
    hz6_u32 width = ws->width, height = ws->height;

    for (hz6_u32 gy1 = gy1_begin; gy1 < gy1_end; ++gy1) {
        if ((gy1 & 1U) == 0U || gy1 == gy1_begin) {
            if (__atomic_load_n(&ws->cancel_flag, __ATOMIC_ACQUIRE) != 0U) return;
            if (worker_idx == 0U && hz6_is_cancelled(ws->cancelled, ws->cancel_ctx)) {
                __atomic_store_n(&ws->cancel_flag, 1U, __ATOMIC_RELEASE);
                return;
            }
        }
        for (hz6_u32 gx1 = 0U; gx1 < gws1; ++gx1) {
            wk->acc_sup[gx1] = 0U;
            wk->acc_g[gx1] = 0U;
            wk->acc_y[gx1] = 0U;
        }

        hz6_u32 area1_y_rows = 0U;
        for (hz6_u32 sub_y = 0U; sub_y < 2U; ++sub_y) {
            hz6_u32 gy = gy1 * 2U + sub_y;
            if (gy >= gh) break;
            hz6_u32 y_start = gy * b;
            hz6_u32 y_end = y_start + b;
            if (y_end > height) y_end = height;
            hz6_u32 bh = y_end - y_start;
            area1_y_rows += bh;

            for (hz6_u32 gx = 0U; gx < gws; ++gx) {
                wk->acc_r[gx] = 0U;
                wk->max_r[gx] = 0U;
                wk->hicnt_r[gx] = 0U;
            }

            if (is_nv12 && width <= 1280U) {
                hz6_u32 y = y_start;
                if ((y & 1U) != 0U && y < y_end) {
                    const hz6_u8 *yr = ws->y_plane + (hz6_usize)y * y_stride;
                    const hz6_u8 *cr = ws->uv_plane + (hz6_usize)(y >> 1) * c_stride;
                    hz6_s1_accum_row_v6(yr, cr, width, b, gw, gw1, &ws->s1_cfg,
                                        wk->acc_r, wk->max_r, wk->hicnt_r,
                                        wk->acc_sup, wk->acc_g, wk->acc_y);
                    ++y;
                }
                for (; y + 1U < y_end; y += 2U) {
                    const hz6_u8 *yr0 = ws->y_plane + (hz6_usize)y * y_stride;
                    const hz6_u8 *yr1 = yr0 + y_stride;
                    const hz6_u8 *cr = ws->uv_plane + (hz6_usize)(y >> 1) * c_stride;
                    hz6_s1_accum_rowpair_nv12_v6(yr0, yr1, cr, width, b, gw, gw1, &ws->s1_cfg,
                                                 wk->acc_r, wk->max_r, wk->hicnt_r,
                                                 wk->acc_sup, wk->acc_g, wk->acc_y);
                }
                if (y < y_end) {
                    const hz6_u8 *yr = ws->y_plane + (hz6_usize)y * y_stride;
                    const hz6_u8 *cr = ws->uv_plane + (hz6_usize)(y >> 1) * c_stride;
                    hz6_s1_accum_row_v6(yr, cr, width, b, gw, gw1, &ws->s1_cfg,
                                        wk->acc_r, wk->max_r, wk->hicnt_r,
                                        wk->acc_sup, wk->acc_g, wk->acc_y);
                }
            } else {
                for (hz6_u32 y = y_start; y < y_end; ++y) {
                    const hz6_u8 *yr = ws->y_plane + (hz6_usize)y * y_stride;
                    const hz6_u8 *cr = ws->uv_plane + (hz6_usize)(is_nv12 ? (y >> 1) : y) * c_stride;
                    hz6_s1_accum_row_v6(yr, cr, width, b, gw, gw1, &ws->s1_cfg,
                                        wk->acc_r, wk->max_r, wk->hicnt_r,
                                        wk->acc_sup, wk->acc_g, wk->acc_y);
                }
            }

            hz6_u16 *gr = ws->grid_r + (hz6_usize)gy * gws;
            for (hz6_u32 gx = 0U; gx < gw; ++gx) {
                hz6_u32 bw = width - gx * b;
                if (bw > b) bw = b;
                hz6_u32 area = bw * bh;
                hz6_u32 mean_r = (area > 0U) ? ((wk->acc_r[gx] + (area >> 1)) / area) : 0U;
                hz6_u32 vr = (mean_r + 8U) >> 4;
                /* Peak-preserving blend for sparse sub-block clipped point lights */
                hz6_u32 pk = (hz6_u32)wk->max_r[gx];
                hz6_u32 hic = (hz6_u32)wk->hicnt_r[gx];
                if (hic > 0U && pk > vr && area >= 16U) {
                    hz6_u32 fill_q8 = (hic * 256U) / area;
                    hz6_u32 sp_w = (fill_q8 >= 220U) ? 16U : ((256U - fill_q8) >> 1);
                    if (sp_w > 112U) sp_w = 112U;
                    vr += ((pk - vr) * sp_w + 128U) >> 8;
                }
                gr[gx] = (hz6_u16)(vr > 65535U ? 65535U : vr);
            }
            for (hz6_u32 gx = gw; gx < gws; ++gx) gr[gx] = gr[gw - 1U];
        }

        hz6_u16 *gg = ws->grid_g + (hz6_usize)gy1 * gws1;
        hz6_u16 *gs = ws->u.s1.sup_r + (hz6_usize)gy1 * gws1;
        hz6_u8  *gb = ws->bg_or_lut.grid_bg + (hz6_usize)gy1 * gws1;
        for (hz6_u32 gx1 = 0U; gx1 < gw1; ++gx1) {
            hz6_u32 x0 = gx1 * 2U * b;
            hz6_u32 bw1 = width - x0;
            if (bw1 > b * 2U) bw1 = b * 2U;
            hz6_u32 area1 = bw1 * area1_y_rows;
            if (area1 > 0U) {
                hz6_u32 mg = (wk->acc_g[gx1] + (area1 >> 1)) / area1;
                hz6_u32 ms = (wk->acc_sup[gx1] + (area1 >> 1)) / area1;
                hz6_u32 my = (wk->acc_y[gx1] + (area1 >> 1)) / area1;
                hz6_u32 vg = (mg + 8U) >> 4;
                hz6_u32 vs = (ms + 8U) >> 4;
                gg[gx1] = (hz6_u16)(vg > 65535U ? 65535U : vg);
                gs[gx1] = (hz6_u16)(vs > 65535U ? 65535U : vs);
                gb[gx1] = (hz6_u8)(my > 255U ? 255U : my);
            } else {
                gg[gx1] = 0U; gs[gx1] = 0U; gb[gx1] = 0U;
            }
        }
        for (hz6_u32 gx1 = gw1; gx1 < gws1; ++gx1) {
            gg[gx1] = gg[gw1 - 1U];
            gs[gx1] = gs[gw1 - 1U];
            gb[gx1] = gb[gw1 - 1U];
        }
    }
    __atomic_fetch_add(&ws->units_done, gy1_end - gy1_begin, __ATOMIC_RELEASE);
}

static void HZ6_NOINL hz6_s3_stripe_cb(void *opaque, hz6_u32 unit_begin, hz6_u32 unit_end, unsigned worker_idx) {
    const Hz6SmpJob *job = (const Hz6SmpJob *)opaque;
    HdfV6Workspace *ws = job->ws;
    unit_begin += job->base_unit;
    unit_end   += job->base_unit;
    hz6_u32 widx = (worker_idx < 3U) ? worker_idx : 0U;
    Hz6S3Worker *wk = &ws->u.s3.w[widx];
    hz6_u32 gw = ws->gw, gh = ws->gh, gws = ws->gws;
    hz6_u32 gw1 = ws->gw1, gh1 = ws->gh1, gws1 = ws->gws1;
    hz6_u32 is_nv12 = ws->is_nv12;
    hz6_u32 width = ws->width, height = ws->height;
    hz6_u32 y_stride = ws->y_stride, c_stride = ws->c_stride;

    for (hz6_u32 u = unit_begin; u < unit_end; ++u) {
        if ((u & 7U) == 0U || u == unit_begin) {
            if (__atomic_load_n(&ws->cancel_flag, __ATOMIC_ACQUIRE) != 0U) return;
            if (worker_idx == 0U && hz6_is_cancelled(ws->cancelled, ws->cancel_ctx)) {
                __atomic_store_n(&ws->cancel_flag, 1U, __ATOMIC_RELEASE);
                return;
            }
        }
        if (is_nv12 && width <= 1280U) {
            hz6_u32 y0 = u * 2U;
            if (y0 >= height) continue;
            hz6_u32 units = (height + 1U) >> 1;
            hz6_u16 yr0, yg0;
            hz6_u8 fyr, fyg;
            hz6_upsample_coord_q8(u, units, gh, &yr0, &fyr);
            hz6_upsample_coord_q8(u, units, gh1, &yg0, &fyg);
            hz6_u32 yr1 = ((hz6_u32)yr0 + 1U < gh) ? ((hz6_u32)yr0 + 1U) : (hz6_u32)yr0;
            hz6_u32 yg1 = ((hz6_u32)yg0 + 1U < gh1) ? ((hz6_u32)yg0 + 1U) : (hz6_u32)yg0;

            hz6_vlerp_row_u16_v6(ws->grid_r + (hz6_usize)yr0 * gws,
                                 ws->grid_r + (hz6_usize)yr1 * gws,
                                 fyr, wk->vrow_r, gw);
            wk->vrow_r[gw] = wk->vrow_r[gw - 1U];

            hz6_vlerp_row_u16_v6(ws->grid_g + (hz6_usize)yg0 * gws1,
                                 ws->grid_g + (hz6_usize)yg1 * gws1,
                                 fyg, wk->vrow_g, gw1);
            wk->vrow_g[gw1] = wk->vrow_g[gw1 - 1U];

            hz6_u8 *y_row0 = ws->y_plane + (hz6_usize)y0 * y_stride;
            hz6_u8 *y_row1 = (y0 + 1U < height) ? (y_row0 + y_stride) : y_row0;
            hz6_u8 *c_row  = ws->uv_plane + (hz6_usize)u * c_stride;
            hz6_composite_nv12_pair_v6(y_row0, y_row1, c_row,
                                       wk->vrow_r, wk->vrow_g,
                                       ws->u.s3.gx_arr_r, ws->u.s3.fx_arr_r,
                                       ws->u.s3.gx_arr_g, ws->u.s3.fx_arr_g,
                                       wk->tile_sr, wk->tile_sg,
                                       width, u, &ws->comp_cfg);
            continue;
        }
        hz6_u32 y_rep = is_nv12 ? 2U : 1U;
        for (hz6_u32 sub = 0U; sub < y_rep; ++sub) {
            hz6_u32 y = is_nv12 ? (u * 2U + sub) : u;
            if (y >= height) break;

            hz6_u16 yr0, yg0;
            hz6_u8 fyr, fyg;
            hz6_upsample_coord_q8(y, height, gh, &yr0, &fyr);
            hz6_upsample_coord_q8(y, height, gh1, &yg0, &fyg);
            hz6_u32 yr1 = ((hz6_u32)yr0 + 1U < gh) ? ((hz6_u32)yr0 + 1U) : (hz6_u32)yr0;
            hz6_u32 yg1 = ((hz6_u32)yg0 + 1U < gh1) ? ((hz6_u32)yg0 + 1U) : (hz6_u32)yg0;

            hz6_vlerp_row_u16_v6(ws->grid_r + (hz6_usize)yr0 * gws,
                                 ws->grid_r + (hz6_usize)yr1 * gws,
                                 fyr, wk->vrow_r, gw);
            wk->vrow_r[gw] = wk->vrow_r[gw - 1U];

            hz6_vlerp_row_u16_v6(ws->grid_g + (hz6_usize)yg0 * gws1,
                                 ws->grid_g + (hz6_usize)yg1 * gws1,
                                 fyg, wk->vrow_g, gw1);
            wk->vrow_g[gw1] = wk->vrow_g[gw1 - 1U];

            hz6_u32 chroma_mode = 0U;
            if (is_nv12) {
                if ((y & 1U) == 0U) chroma_mode = (y + 1U < height) ? 1U : 0U;
                else chroma_mode = 2U;
            }
            hz6_u8 *y_row = ws->y_plane + (hz6_usize)y * y_stride;
            hz6_u8 *c_row = ws->uv_plane + (hz6_usize)(is_nv12 ? (y >> 1) : y) * c_stride;
            hz6_composite_row_v6(y_row, c_row,
                                 wk->vrow_r, wk->vrow_g,
                                 ws->u.s3.gx_arr_r, ws->u.s3.fx_arr_r,
                                 ws->u.s3.gx_arr_g, ws->u.s3.fx_arr_g,
                                 wk->tile_sr, wk->tile_sg,
                                 wk->dcb_stash, wk->dcr_stash,
                                 width, y, chroma_mode, &ws->comp_cfg);
        }
    }
    __atomic_fetch_add(&ws->units_done, unit_end - unit_begin, __ATOMIC_RELEASE);
}

/* Main Halation V6 entry point:
 *   profile: 0 = CS800T Strict Photoreal, 1 = Phoenix II Amber, 2 = CS800T Cinematic Aura
 *   level  : 0 = Off, 1 = Weak, 2 = Medium, 3 = Strong
 *   Return : 0 = OK, 2 = cancelled clean, 3 = cancelled dirty, <0 = arg error
 */
static int HZ6_NOINL z8_halation_v6_apply_strided(
    hz6_u8 *y_plane, hz6_u32 y_stride,
    hz6_u8 *uv_plane, hz6_u32 c_stride,
    hz6_u32 width, hz6_u32 height,
    hz6_u32 is_nv12, hz6_u32 profile, hz6_u32 level,
    hz6_u32 use_smp,
    hz6_cancel_fn cancelled, void *cancel_ctx,
    void *workspace)
{
    if (!y_plane || !uv_plane || !workspace || !width || !height || (width & 1U)) return -1;
    if (width > HDF_V6_MAX_WIDTH || height > HDF_V6_MAX_HEIGHT) return -2;
    if (y_stride < width || c_stride < width) return -3;
    if (level == 0U) return 0;
    if (level > 3U) level = 3U;
    if (profile > 2U) profile = 0U;
    if (hz6_is_cancelled(cancelled, cancel_ctx)) return 2;

    HdfV6Workspace *ws = (HdfV6Workspace *)workspace;
    hz6_zero(ws, __builtin_offsetof(HdfV6Workspace, grid_r));

    /* Grid resolution selector: matches Live/EVF to gw=256 and Still 45.7MP to gw=459 */
    hz6_u32 b = 1U;
    if (is_nv12 && width <= 1280U) {
        b = (width + 255U) / 256U;
        if (b < 2U) b = 2U;
        if ((b & 1U) != 0U) ++b; /* Even block_size (LCD b=4, EVF b=6): zero split 2x2 quads & zero odd-row S1 fallbacks */
    }
    hz6_u32 gw, gh, gws, gw1, gh1, gws1;
    for (;;) {
        gw = (width + b - 1U) / b;
        gh = (height + b - 1U) / b;
        gws = (gw + 7U) & ~7U;
        gw1 = (gw + 1U) / 2U;
        gh1 = (gh + 1U) / 2U;
        gws1 = (gw1 + 7U) & ~7U;
        if (gw <= HDF_V6_GRID_MAX_DIM && gh <= HDF_V6_GRID_MAX_DIM &&
            (hz6_u64)gws * gh <= HDF_V6_GRID_N0_CAP &&
            (hz6_u64)gws1 * gh1 <= HDF_V6_GRID_N1_CAP) {
            break;
        }
        ++b;
    }

    ws->block_size = b;
    ws->gw = gw; ws->gh = gh; ws->gws = gws;
    ws->gw1 = gw1; ws->gh1 = gh1; ws->gws1 = gws1;
    ws->gw2 = (gw1 + 1U) / 2U; ws->gh2 = (gh1 + 1U) / 2U; ws->gws2 = (ws->gw2 + 7U) & ~7U;
    ws->gw3 = (ws->gw2 + 1U) / 2U; ws->gh3 = (ws->gh2 + 1U) / 2U; ws->gws3 = (ws->gw3 + 7U) & ~7U;
    ws->width = width; ws->height = height;
    ws->y_stride = y_stride; ws->c_stride = c_stride;
    ws->is_nv12 = is_nv12; ws->profile = profile; ws->level = level;
    ws->y_plane = y_plane; ws->uv_plane = uv_plane;
    ws->cancelled = cancelled; ws->cancel_ctx = cancel_ctx;
    __atomic_store_n(&ws->cancel_flag, 0U, __ATOMIC_RELAXED);

    /* Profile tables in .ext_menu.halv6_ro */
    static const hz6_u32 s_slope_r[4]   HZ6_RO = { 0U,  8500U, 11000U, 13800U };
    static const hz6_u32 s_bquad_r[4]   HZ6_RO = { 0U, 16500U, 21000U, 26000U };
    static const hz6_u32 s_sup_r[4]     HZ6_RO = { 0U, 150000U, 195000U, 245000U };
    static const hz6_u32 s_slope_g[4]   HZ6_RO = { 0U,  6200U,  7800U,  9600U };
    static const hz6_u32 s_bquad_g[4]   HZ6_RO = { 0U, 11000U, 13600U, 16500U };
    /* k_lvl[profile][level] in Q12 */
    static const hz6_u32 s_klvl[3][4]   HZ6_RO = {
        { 0U,  980U, 1360U, 1820U }, /* 0: CS800T Strict Photoreal */
        { 0U, 1020U, 1410U, 1880U }, /* 1: Harman Phoenix II Amber */
        { 0U, 1140U, 1560U, 2080U }, /* 2: CS800T Cinematic Aura */
    };
    static const hz6_u8 s_w_r[3][4]     HZ6_RO = {
        { 76U, 108U, 48U,  24U },    /* Strict (P0 fitted, smooth decay) */
        { 58U,  92U, 58U,  48U },    /* Phoenix II */
        { 56U,  88U, 68U,  44U },    /* Aura (monotonic exponential ~1.45x skirt, zero flat fog) */
    };
    static const hz6_u8 s_w_tir[3]      HZ6_RO = { 20U, 12U, 24U };
    static const hz6_u8 s_w_g[3][2]     HZ6_RO = {
        { 216U, 40U },
        { 200U, 56U },
        { 208U, 48U },
    };

    ws->s1_cfg.knee_lo_r     = 6500U;
    ws->s1_cfg.slope_cont_r  = s_slope_r[level];
    ws->s1_cfg.knee_hi_r     = 38000U;
    ws->s1_cfg.inv_span_hi_r = 2440U;
    ws->s1_cfg.bquad_hi_r    = s_bquad_r[level];
    ws->s1_cfg.knee_sup_r    = 53000U;
    ws->s1_cfg.sup_boost_r   = s_sup_r[level];
    ws->s1_cfg.knee_lo_g     = 15000U;
    ws->s1_cfg.slope_cont_g  = s_slope_g[level];
    ws->s1_cfg.knee_hi_g     = 47000U;
    ws->s1_cfg.inv_span_hi_g = 3620U;
    ws->s1_cfg.bquad_hi_g    = s_bquad_g[level];

    hz6_u32 kg = s_klvl[profile][level];
    hz6_u32 kg_g = (kg * 88U + 128U) >> 8;

    /* Exposure-domain composite config */
    if (profile == 0U) {
        ws->comp_cfg.comp_gain_q8 = 368U;
        ws->comp_cfg.g_ratio_q8   = 200U;
        ws->comp_cfg.spill_thr    = 8000U;
        ws->comp_cfg.spill_q8     = 48U;
        ws->comp_cfg.dir_b_q8     = 220U;
        ws->comp_cfg.dir_g_q8     = 76U;
        ws->comp_cfg.rg_bleed_q8  = 22U;
    } else if (profile == 1U) {
        ws->comp_cfg.comp_gain_q8 = 368U;
        ws->comp_cfg.g_ratio_q8   = 244U;
        ws->comp_cfg.spill_thr    = 7000U;
        ws->comp_cfg.spill_q8     = 56U;
        ws->comp_cfg.dir_b_q8     = 128U;
        ws->comp_cfg.dir_g_q8     = 36U;
        ws->comp_cfg.rg_bleed_q8  = 40U;
    } else {
        ws->comp_cfg.comp_gain_q8 = 416U;
        ws->comp_cfg.g_ratio_q8   = 212U;
        ws->comp_cfg.spill_thr    = 7200U;
        ws->comp_cfg.spill_q8     = 56U;
        ws->comp_cfg.dir_b_q8     = 224U;
        ws->comp_cfg.dir_g_q8     = 80U;
        ws->comp_cfg.rg_bleed_q8  = 24U;
    }
    ws->comp_cfg.k_r_q12   = kg;
    ws->comp_cfg.k_g_q12   = kg_g;
    ws->comp_cfg.dither_en = 1U;
    ws->comp_cfg.s1        = ws->s1_cfg;

    /* ---- Stage 1: Radiance Extraction + Luma Background Map ----
     *   use_smp == 1U : LiveView Rear 2-Core SMP (FX_Z8_LUT_HELPER_REAR, hb=99 caller-managed),
     *                   sub-batched in <= 24-row chunks so CPU2+CPU1 release FX_Z8_LUT_HELPER_REAR
     *                   every ~2-4 ms and can yield deterministically via SLEEP_MS(1U).
     *   use_smp == 2U : Still JPEG 3-Core SMP    (FX_Z8_LUT_HELPER_JPEG, hb=0, full single-batch).
     *   On nonzero SMP return (helper quarantined), return 4 (Z8_HDF_HUNG_SMP)
     *   instead of running synchronously on a potentially aliased workspace. */
    hz6_u32 is_lv = (is_nv12 && width <= 1280U) ? 1U : 0U;
    Hz6SmpJob sjob = { ws, 0U, 0U };
    __atomic_store_n(&ws->units_done, 0U, __ATOMIC_RELAXED);
    {
        hz6_u32 s1_batch = (is_lv && use_smp == 1U && gh1 > 24U) ? 24U : gh1;
        for (hz6_u32 b0 = 0U; b0 < gh1; b0 += s1_batch) {
            if (b0 > 0U && hz6_is_cancelled(cancelled, cancel_ctx)) {
                return 2;
            }
            hz6_u32 bn = (gh1 - b0 < s1_batch) ? (gh1 - b0) : s1_batch;
            sjob.base_unit = b0;
#ifdef HZ6_HAVE_SMP
            if (use_smp) {
                hz6_u64 smp_owner = (use_smp >= 2U) ? UINT64_C(0x01000000) : UINT64_C(0x02000000);
                unsigned smp_hb   = (use_smp >= 2U) ? 0U : 99U;
                hz6_u32 s1_stripe = (use_smp >= 2U) ? 2U : 8U;
                if (b0 == 0U) {
                    (void)v71r7_smp_ensure_started();
                }
                if (v71r7_smp_run_stripes_copy(smp_owner, bn, s1_stripe,
                                               hz6_s1_stripe_cb, &sjob, sizeof(sjob), smp_hb) != 0) {
                    return 4;
                }
            } else {
                hz6_s1_stripe_cb(&sjob, 0U, bn, 0U);
            }
#else
            (void)use_smp;
            hz6_s1_stripe_cb(&sjob, 0U, bn, 0U);
#endif
            if (__atomic_load_n(&ws->cancel_flag, __ATOMIC_ACQUIRE) != 0U ||
                __atomic_load_n(&ws->units_done, __ATOMIC_ACQUIRE) < b0 + bn) {
                return 2;
            }
        }
    }
    if (hz6_is_cancelled(cancelled, cancel_ctx)) {
        return 2;
    }

    /* ---- Stage 2A: Local-Contrast Source Limiter (inplace blur of grid_bg -> fold sup_r) ---- */
    hz6_u32 r_bg = (gw1 >= 192U) ? 5U : 3U;
    hz6_box_blur_u8_1pass_v6(ws->bg_or_lut.grid_bg, ws->u.s2.tmp_row, gw1, gh1, gws1, r_bg);

    for (hz6_u32 gy1 = 0U; gy1 < gh1; ++gy1) {
        const hz6_u8  *bg_row  = ws->bg_or_lut.grid_bg + (hz6_usize)gy1 * gws1;
        const hz6_u16 *sup_row = ws->u.s1.sup_r + (hz6_usize)gy1 * gws1;
        for (hz6_u32 gx1 = 0U; gx1 < gw1; ++gx1) {
            hz6_u32 sup = sup_row[gx1];
            if (sup == 0U) continue;
            hz6_u32 bg = bg_row[gx1];
            hz6_u32 gate_q8 = 256U;
            if (bg > 180U) {
                gate_q8 = (bg >= 250U) ? 28U : (256U - (((bg - 180U) * 228U) / 70U));
            }
            hz6_u32 add = (sup * gate_q8 + 128U) >> 8;
            for (hz6_u32 sy = 0U; sy < 2U; ++sy) {
                hz6_u32 gy = gy1 * 2U + sy;
                if (gy >= gh) break;
                hz6_u16 *gr = ws->grid_r + (hz6_usize)gy * gws;
                for (hz6_u32 sx = 0U; sx < 2U; ++sx) {
                    hz6_u32 gx = gx1 * 2U + sx;
                    if (gx >= gw) break;
                    hz6_u32 v = (hz6_u32)gr[gx] + add;
                    gr[gx] = (hz6_u16)(v > 65535U ? 65535U : v);
                }
            }
        }
    }
    for (hz6_u32 gy = 0U; gy < gh; ++gy) {
        hz6_u16 *gr = ws->grid_r + (hz6_usize)gy * gws;
        for (hz6_u32 gx = gw; gx < gws; ++gx) gr[gx] = gr[gw - 1U];
    }

    if (hz6_is_cancelled(cancelled, cancel_ctx)) return 2;

    /* ---- Stage 2B: 4-Scale Isotropic SoG + Non-Negative Fresnel TIR Pyramid ---- */
    hz6_u32 is_still = (gw >= 384U) ? 1U : 0U;
    hz6_u32 r0 = is_still ? 2U : 1U;
    hz6_u32 r1 = is_still ? 2U : 1U;
    hz6_u32 r2 = is_still ? ((profile == 2U) ? 3U : 2U) : ((profile == 2U) ? 2U : 1U);
    hz6_u32 r3 = is_still ? ((profile == 2U) ? 3U : (profile == 1U ? 3U : 2U))
                          : ((profile == 2U) ? 2U : (profile == 1U ? 2U : 1U));

    hz6_ds2x_u16_v6(ws->grid_r, gw, gh, gws, ws->u.s2.lvl1, gw1, gh1, gws1);
    hz6_ds2x_u16_v6(ws->u.s2.lvl1, gw1, gh1, gws1, ws->u.s2.lvl2, ws->gw2, ws->gh2, ws->gws2);
    hz6_ds2x_u16_v6(ws->u.s2.lvl2, ws->gw2, ws->gh2, ws->gws2, ws->u.s2.lvl3, ws->gw3, ws->gh3, ws->gws3);

    hz6_box_blur_3pass_v6(ws->grid_r,    ws->u.s2.tmp_row, gw,      gh,      gws,      r0);
    hz6_box_blur_3pass_v6(ws->u.s2.lvl1, ws->u.s2.tmp_row, gw1,     gh1,     gws1,     r1);
    hz6_box_blur_3pass_v6(ws->u.s2.lvl2, ws->u.s2.tmp_row, ws->gw2, ws->gh2, ws->gws2, r2);
    hz6_box_blur_3pass_v6(ws->u.s2.lvl3, ws->u.s2.tmp_row, ws->gw3, ws->gh3, ws->gws3, r3);

    hz6_build_upsample_map(gw, gw1,     ws->u.s2.gx1, ws->u.s2.fx1);
    hz6_build_upsample_map(gw, ws->gw2, ws->u.s2.gx2, ws->u.s2.fx2);
    hz6_build_upsample_map(gw, ws->gw3, ws->u.s2.gx3, ws->u.s2.fx3);

    for (hz6_u32 y = 0U; y < gh; ++y) {
        hz6_u16 y1, y2, y3;
        hz6_u8  fy1, fy2, fy3;
        hz6_upsample_coord_q8(y, gh, gh1,     &y1, &fy1);
        hz6_upsample_coord_q8(y, gh, ws->gh2, &y2, &fy2);
        hz6_upsample_coord_q8(y, gh, ws->gh3, &y3, &fy3);
        hz6_u32 y1n = ((hz6_u32)y1 + 1U < gh1)     ? ((hz6_u32)y1 + 1U) : (hz6_u32)y1;
        hz6_u32 y2n = ((hz6_u32)y2 + 1U < ws->gh2) ? ((hz6_u32)y2 + 1U) : (hz6_u32)y2;
        hz6_u32 y3n = ((hz6_u32)y3 + 1U < ws->gh3) ? ((hz6_u32)y3 + 1U) : (hz6_u32)y3;

        hz6_mix_4scale_tir_row_v6(
            ws->grid_r + (hz6_usize)y * gws,
            ws->u.s2.lvl1 + (hz6_usize)y1 * gws1,    ws->u.s2.lvl1 + (hz6_usize)y1n * gws1,    fy1,
            ws->u.s2.lvl2 + (hz6_usize)y2 * ws->gws2, ws->u.s2.lvl2 + (hz6_usize)y2n * ws->gws2, fy2,
            ws->u.s2.lvl3 + (hz6_usize)y3 * ws->gws3, ws->u.s2.lvl3 + (hz6_usize)y3n * ws->gws3, fy3,
            ws->u.s2.gx1, ws->u.s2.fx1, gw1,
            ws->u.s2.gx2, ws->u.s2.fx2, ws->gw2,
            ws->u.s2.gx3, ws->u.s2.fx3, ws->gw3,
            gw, s_w_r[profile], s_w_tir[profile], kg);
    }

    /* Green 2-scale pyramid on half-res grid_g */
    hz6_u32 r0g = 1U;
    hz6_u32 r1g = is_still ? 2U : 1U;
    hz6_ds2x_u16_v6(ws->grid_g, gw1, gh1, gws1, ws->u.s2.lvl2, ws->gw2, ws->gh2, ws->gws2);
    hz6_box_blur_3pass_v6(ws->grid_g,    ws->u.s2.tmp_row, gw1,     gh1,     gws1,     r0g);
    hz6_box_blur_3pass_v6(ws->u.s2.lvl2, ws->u.s2.tmp_row, ws->gw2, ws->gh2, ws->gws2, r1g);
    hz6_build_upsample_map(gw1, ws->gw2, ws->u.s2.gx2, ws->u.s2.fx2);
    for (hz6_u32 y = 0U; y < gh1; ++y) {
        hz6_u16 y2; hz6_u8 fy2;
        hz6_upsample_coord_q8(y, gh1, ws->gh2, &y2, &fy2);
        hz6_u32 y2n = ((hz6_u32)y2 + 1U < ws->gh2) ? ((hz6_u32)y2 + 1U) : (hz6_u32)y2;
        hz6_mix_2scale_g_row_v6(
            ws->grid_g + (hz6_usize)y * gws1,
            ws->u.s2.lvl2 + (hz6_usize)y2 * ws->gws2,
            ws->u.s2.lvl2 + (hz6_usize)y2n * ws->gws2, fy2,
            ws->u.s2.gx2, ws->u.s2.fx2, ws->gw2, gw1, s_w_g[profile], kg_g);
    }

    if (hz6_is_cancelled(cancelled, cancel_ctx)) return 2;

    /* ---- Stage 3: Exposure-Domain Superposition + Chroma-Safe Composite (SMP 2-Core when active) ---- */
    hz6_u32 map_w = (is_nv12 && width <= 1280U) ? (width >> 1) : width;
    hz6_build_upsample_map(map_w, gw,  ws->u.s3.gx_arr_r, ws->u.s3.fx_arr_r);
    hz6_build_upsample_map(map_w, gw1, ws->u.s3.gx_arr_g, ws->u.s3.fx_arr_g);
    if (!is_lv) {
        hz6_build_exp_lut_v6(&ws->bg_or_lut.exp_lut, ws->comp_cfg.dither_en,
                             ws->comp_cfg.dir_b_q8, ws->comp_cfg.dir_g_q8);
        ws->comp_cfg.exp_lut = &ws->bg_or_lut.exp_lut;
    } else {
        ws->comp_cfg.exp_lut = (const Hz6ExpLut *)0;
    }
    if (is_lv && hz6_is_cancelled(cancelled, cancel_ctx)) {
        return 2;
    }

    hz6_u32 units = is_nv12 ? ((height + 1U) >> 1) : height;
    __atomic_store_n(&ws->units_done, 0U, __ATOMIC_RELAXED);
    {
        hz6_u32 s3_batch = (is_lv && use_smp == 1U && units > 64U) ? 64U : units;
        for (hz6_u32 u0 = 0U; u0 < units; u0 += s3_batch) {
            if (u0 > 0U && hz6_is_cancelled(cancelled, cancel_ctx)) {
                return 3;
            }
            hz6_u32 un = (units - u0 < s3_batch) ? (units - u0) : s3_batch;
            sjob.base_unit = u0;
#ifdef HZ6_HAVE_SMP
            if (use_smp) {
                hz6_u64 smp_owner = (use_smp >= 2U) ? UINT64_C(0x01000000) : UINT64_C(0x02000000);
                unsigned smp_hb   = (use_smp >= 2U) ? 0U : 99U;
                hz6_u32 s3_stripe = (use_smp >= 2U) ? 32U : 16U;
                if (v71r7_smp_run_stripes_copy(smp_owner, un, s3_stripe,
                                               hz6_s3_stripe_cb, &sjob, sizeof(sjob), smp_hb) != 0) {
                    return 4;
                }
            } else {
                hz6_s3_stripe_cb(&sjob, 0U, un, 0U);
            }
#else
            hz6_s3_stripe_cb(&sjob, 0U, un, 0U);
#endif
            if (__atomic_load_n(&ws->cancel_flag, __ATOMIC_ACQUIRE) != 0U ||
                __atomic_load_n(&ws->units_done, __ATOMIC_ACQUIRE) < u0 + un) {
                return 3;
            }
        }
    }
    if (hz6_is_cancelled(cancelled, cancel_ctx)) {
        return 3;
    }

    return 0;
}

static __attribute__((unused)) int HZ6_FN z8_halation_v6_apply(
    hz6_u8 *y_plane, hz6_u8 *uv_plane,
    hz6_u32 width, hz6_u32 height,
    hz6_u32 profile, hz6_u32 level,
    HdfV6Workspace *ws)
{
    return z8_halation_v6_apply_strided(y_plane, width, uv_plane, width,
                                        width, height, 0U, profile, level, 0U,
                                        (hz6_cancel_fn)0, (void *)0, ws);
}

#ifdef __cplusplus
}
#endif

#endif /* Z8_HALATION_V6_H */
