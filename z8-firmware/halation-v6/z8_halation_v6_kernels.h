/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Clean-Room V6 Physical Optical Halation — Scalar & AArch64 NEON Bit-Exact Kernels.
 * Freestanding C11, zero floating-point instructions, zero .data/.bss,
 * SCTLR_EL1.A (-mstrict-align) safe via ld1/st1 helpers.
 *
 * Compilation modes:
 *   - HZ6_STANDALONE : single-TU standalone host/ARM64 binary (static defs + tables)
 *   - HZ6_KERNELS_IMPL (inside z8_hdf_kernels.c): emits .ext_menu.halv6* NEON defs + LUTs
 *   - header-only (inside z8_hdf.c): extern declarations only (-mgeneral-regs-only safe)
 */
#ifndef Z8_HALATION_V6_KERNELS_H
#define Z8_HALATION_V6_KERNELS_H

#ifdef __cplusplus
extern "C" {
#endif

typedef signed char        hz6_s8;
typedef unsigned char      hz6_u8;
typedef signed short       hz6_s16;
typedef unsigned short     hz6_u16;
typedef signed int         hz6_s32;
typedef unsigned int       hz6_u32;
typedef unsigned long long hz6_u64;
typedef unsigned long      hz6_usize;

#define HZ6_FN    __attribute__((section(".ext_menu.halv6")))
#define HZ6_NOINL __attribute__((noinline, section(".ext_menu.halv6")))
#if defined(__clang__) && defined(__aarch64__)
#define HZ6_COLD_PA __attribute__((noinline, cold, minsize, preserve_all, section(".ext_menu.halv6")))
#elif defined(__clang__)
#define HZ6_COLD_PA __attribute__((noinline, cold, minsize, section(".ext_menu.halv6")))
#else
#define HZ6_COLD_PA __attribute__((noinline, cold, section(".ext_menu.halv6")))
#endif
#define HZ6_RO    __attribute__((section(".ext_menu.halv6_ro")))
#define HZ6_LV_FN    __attribute__((section(".v71r7_lut_core.halv6")))
#define HZ6_LV_NOINL __attribute__((noinline, section(".v71r7_lut_core.halv6")))
#define HZ6_LV_RO    __attribute__((section(".v71r7_lut_core.halv6_ro")))
#define HZ6_MENU_NOINL __attribute__((noinline, section(".v71r7_lut_menu.halv6")))
#if defined(__clang__)
#define HZ6_MINSIZE_MENU __attribute__((noinline, minsize, section(".v71r7_lut_menu.halv6")))
#define HZ6_MINSIZE_EXT  __attribute__((noinline, minsize, section(".ext_menu.halv6")))
#define HZ6_MINSIZE_LV   __attribute__((noinline, minsize, section(".v71r7_lut_core.halv6")))
#else
#define HZ6_MINSIZE_MENU HZ6_MENU_NOINL
#define HZ6_MINSIZE_EXT  HZ6_NOINL
#define HZ6_MINSIZE_LV   HZ6_LV_NOINL
#endif
#define HZ6_FS_FN    __attribute__((section(".filmsim.halv6")))
#define HZ6_FS_NOINL __attribute__((noinline, section(".filmsim.halv6")))

#if defined(__aarch64__) && defined(__ARM_NEON) && !defined(HDF_SCALAR)
#define HZ6_NEON 1
#else
#define HZ6_NEON 0
#endif

#if defined(HZ6_STANDALONE)
#define HZ6_LINK static __attribute__((unused))
#define HZ6_RO_LINK static const __attribute__((unused))
#else
#define HZ6_LINK
#define HZ6_RO_LINK const
#endif

typedef struct {
    hz6_u32 knee_lo_r;
    hz6_u32 slope_cont_r;
    hz6_u32 knee_hi_r;
    hz6_u32 inv_span_hi_r;
    hz6_u32 bquad_hi_r;
    hz6_u32 knee_sup_r;
    hz6_u32 sup_boost_r;
    hz6_u32 knee_lo_g;
    hz6_u32 slope_cont_g;
    hz6_u32 knee_hi_g;
    hz6_u32 inv_span_hi_g;
    hz6_u32 bquad_hi_g;
} Hz6S1Cfg;

typedef struct {
    hz6_u8  _Alignas(16) exp_min[8192];
    hz6_u16 _Alignas(16) hmax[16][256];
    hz6_u8  _Alignas(16) dh_unch[16][96];
    hz6_u8  _Alignas(16) cw0_lo[2048];
    hz6_u8  _Alignas(16) cw0_hi[256];
    hz6_u16 _Alignas(16) cw0_hmax[16];
    hz6_u8  _Alignas(16) fb_min[1040];
    hz6_u16 _Alignas(16) fb_hmax[224];
    hz6_u8  _Alignas(16) fg_min[960];
    hz6_u16 _Alignas(16) fg_hmax[128];
    hz6_u16 _Alignas(16) veil_blo[256];
    hz6_u8  _Alignas(16) veil_tab[196][40];
} Hz6ExpLut;

typedef struct {
    hz6_u32 comp_gain_q8;
    hz6_u32 g_ratio_q8;
    hz6_u32 spill_thr;
    hz6_u32 spill_q8;
    hz6_u32 dir_b_q8;
    hz6_u32 dir_g_q8;
    hz6_u32 rg_bleed_q8;
    hz6_u32 k_r_q12;
    hz6_u32 k_g_q12;
    hz6_u32 dither_en;
    const Hz6ExpLut *exp_lut;
    Hz6S1Cfg s1;
} Hz6CompCfg;

#if !defined(HZ6_STANDALONE) && !defined(HZ6_KERNELS_IMPL)
extern const hz6_u16 g_v6_srgb_to_lin_q16[256] HZ6_LV_RO;
extern const hz6_u16 g_v6_srgb_to_exp_q16[256] HZ6_LV_RO;
extern const hz6_u16 g_v6_exp_to_lin_pwl[66] HZ6_LV_RO;
extern const hz6_u8  g_v6_lin_toe_lo[64] HZ6_LV_RO;
extern const hz6_u8  g_v6_lin_hi_lo[1024] HZ6_RO;
extern const hz6_s8  g_v6_bayer4[4][4] HZ6_RO;
extern const hz6_u16 g_v6_exp_to_srgb_toe_q8[65] HZ6_LV_RO;
extern const hz6_u16 g_v6_exp_to_srgb_hi_q8[257] HZ6_LV_RO;
extern const hz6_u8  g_v6_dir_b_q8[257] HZ6_LV_RO;
extern const hz6_u8  g_v6_dir_g_q8[257] HZ6_LV_RO;
extern const hz6_u16 g_v6_recip_u16[128] HZ6_LV_RO;
#endif

HZ6_LINK void HZ6_NOINL hz6_s1_accum_row_v6(
    const hz6_u8 *y_row, const hz6_u8 *c_row,
    hz6_u32 width, hz6_u32 block_size, hz6_u32 gw, hz6_u32 gw1,
    const Hz6S1Cfg *cfg,
    hz6_u32 *acc_r, hz6_u16 *max_r, hz6_u16 *hicnt_r,
    hz6_u32 *acc_sup, hz6_u32 *acc_g, hz6_u32 *acc_y);

HZ6_LINK void HZ6_MENU_NOINL hz6_ds2x_u16_v6(
    const hz6_u16 *src, hz6_u32 sw, hz6_u32 sh, hz6_u32 sstride,
    hz6_u16 *dst, hz6_u32 dw, hz6_u32 dh, hz6_u32 dstride);

HZ6_LINK void HZ6_NOINL hz6_box_blur_3pass_v6(
    hz6_u16 *grid, hz6_u16 *tmp_row,
    hz6_u32 w, hz6_u32 h, hz6_u32 stride, hz6_u32 rad);

HZ6_LINK void HZ6_NOINL hz6_box_blur_u8_1pass_v6(
    hz6_u8 *grid, hz6_u16 *tmp_row,
    hz6_u32 w, hz6_u32 h, hz6_u32 stride, hz6_u32 rad);

HZ6_LINK void HZ6_NOINL hz6_mix_4scale_tir_row_v6(
    hz6_u16 *row0,
    const hz6_u16 *r1a, const hz6_u16 *r1b, hz6_u32 fy1,
    const hz6_u16 *r2a, const hz6_u16 *r2b, hz6_u32 fy2,
    const hz6_u16 *r3a, const hz6_u16 *r3b, hz6_u32 fy3,
    const hz6_u16 *gx1, const hz6_u8 *fx1, hz6_u32 gw1,
    const hz6_u16 *gx2, const hz6_u8 *fx2, hz6_u32 gw2,
    const hz6_u16 *gx3, const hz6_u8 *fx3, hz6_u32 gw3,
    hz6_u32 gw, const hz6_u8 w_scales[4], hz6_u32 w_tir_q8, hz6_u32 kg_q12);

HZ6_LINK void HZ6_NOINL hz6_mix_2scale_g_row_v6(
    hz6_u16 *row1,
    const hz6_u16 *r2a, const hz6_u16 *r2b, hz6_u32 fy2,
    const hz6_u16 *gx2, const hz6_u8 *fx2, hz6_u32 gw2,
    hz6_u32 gw1, const hz6_u8 w_scales[2], hz6_u32 kg_q12);

HZ6_LINK void HZ6_MINSIZE_MENU hz6_build_exp_lut_v6(
    Hz6ExpLut *lut, hz6_u32 dither_en, hz6_u32 dir_b_q8, hz6_u32 dir_g_q8);

#if defined(HZ6_STANDALONE)
HZ6_LINK void HZ6_MINSIZE_EXT hz6_build_lv_dhu_v6(
    Hz6ExpLut *lut, hz6_u32 dither_en);
#endif

HZ6_LINK void HZ6_NOINL hz6_composite_row_v6(
    hz6_u8 *y_row, hz6_u8 *c_row,
    const hz6_u16 *vr_q15, const hz6_u16 *vg_q15,
    const hz6_u16 *gx_r, const hz6_u8 *fx_r,
    const hz6_u16 *gx_g, const hz6_u8 *fx_g,
    hz6_u16 *tile_sr, hz6_u16 *tile_sg,
    hz6_s8 *dcb_stash, hz6_s8 *dcr_stash,
    hz6_u32 width, hz6_u32 y_idx,
    hz6_u32 chroma_mode, const Hz6CompCfg *cfg);

HZ6_LINK void HZ6_MENU_NOINL hz6_vlerp_row_u16_v6(
    const hz6_u16 *ra, const hz6_u16 *rb, hz6_u32 fy,
    hz6_u16 *dst, hz6_u32 n);

HZ6_LINK void HZ6_LV_NOINL hz6_s1_accum_rowpair_nv12_v6(
    const hz6_u8 *y_row0, const hz6_u8 *y_row1, const hz6_u8 *c_row,
    hz6_u32 width, hz6_u32 block_size, hz6_u32 gw, hz6_u32 gw1,
    const Hz6S1Cfg *cfg,
    hz6_u32 *acc_r, hz6_u16 *max_r, hz6_u16 *hicnt_r,
    hz6_u32 *acc_sup, hz6_u32 *acc_g, hz6_u32 *acc_y);

HZ6_LINK void HZ6_LV_NOINL hz6_composite_nv12_pair_v6(
    hz6_u8 *y_row0, hz6_u8 *y_row1, hz6_u8 *c_row,
    const hz6_u16 *vr_q15, const hz6_u16 *vg_q15,
    const hz6_u16 *gx_r, const hz6_u8 *fx_r,
    const hz6_u16 *gx_g, const hz6_u8 *fx_g,
    hz6_u16 *tile_sr, hz6_u16 *tile_sg,
    hz6_u32 width, hz6_u32 u_idx,
    const Hz6CompCfg *cfg);

#if defined(HZ6_KERNELS_IMPL) || defined(HZ6_STANDALONE)

#if HZ6_NEON
#include <arm_neon.h>

static inline __attribute__((always_inline)) uint8x16_t hz6_ld1_u8(const hz6_u8 *p) {
    uint8x16_t v;
    __asm__ volatile("ld1 {%0.16b}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_u8(hz6_u8 *p, uint8x16_t v) {
    __asm__ volatile("st1 {%0.16b}, [%1]" : : "w"(v), "r"(p) : "memory");
}
static inline __attribute__((always_inline)) uint16x8_t hz6_ld1_u16(const hz6_u16 *p) {
    uint16x8_t v;
    __asm__ volatile("ld1 {%0.8h}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_u16(hz6_u16 *p, uint16x8_t v) {
    __asm__ volatile("st1 {%0.8h}, [%1]" : : "w"(v), "r"(p) : "memory");
}
static inline __attribute__((always_inline)) uint8x8_t hz6_ld1_8b(const hz6_u8 *p) {
    uint8x8_t v;
    __asm__ volatile("ld1 {%0.8b}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_8b(hz6_u8 *p, uint8x8_t v) {
    __asm__ volatile("st1 {%0.8b}, [%1]" : : "w"(v), "r"(p) : "memory");
}
static inline __attribute__((always_inline)) uint16x4_t hz6_ld1_4h(const hz6_u16 *p) {
    uint16x4_t v;
    __asm__ volatile("ld1 {%0.4h}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_4h(hz6_u16 *p, uint16x4_t v) {
    __asm__ volatile("st1 {%0.4h}, [%1]" : : "w"(v), "r"(p) : "memory");
}
static inline __attribute__((always_inline)) uint32x4_t hz6_ld1_u32(const hz6_u32 *p) {
    uint32x4_t v;
    __asm__ volatile("ld1 {%0.4s}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_u32(hz6_u32 *p, uint32x4_t v) {
    __asm__ volatile("st1 {%0.4s}, [%1]" : : "w"(v), "r"(p) : "memory");
}
/* Non-global-clobbering stack helpers: emit ld1/st1 (0 Q-spills, SCTLR_EL1.A=1 safe)
 * while scoping alias effects strictly to the target stack array so cfg/LUT stay in GPRs! */
static inline __attribute__((always_inline)) uint16x8_t hz6_ld1_u16_s(const hz6_u16 p[8]) {
    uint16x8_t v;
    __asm__("ld1 {%0.8h}, [%1]" : "=w"(v) : "r"(p), "m"(*(const hz6_u16 (*)[8])p));
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_u16_s(hz6_u16 p[8], uint16x8_t v) {
    __asm__("st1 {%1.8h}, [%2]" : "=m"(*(hz6_u16 (*)[8])p) : "w"(v), "r"(p));
}
static inline __attribute__((always_inline)) uint32x4_t hz6_ld1_u32_s(const hz6_u32 p[4]) {
    uint32x4_t v;
    __asm__("ld1 {%0.4s}, [%1]" : "=w"(v) : "r"(p), "m"(*(const hz6_u32 (*)[4])p));
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_u32_s(hz6_u32 p[4], uint32x4_t v) {
    __asm__("st1 {%1.4s}, [%2]" : "=m"(*(hz6_u32 (*)[4])p) : "w"(v), "r"(p));
}
static inline __attribute__((always_inline)) uint8x8_t hz6_ld1_8b_s(const hz6_u8 p[8]) {
    uint8x8_t v;
    __asm__("ld1 {%0.8b}, [%1]" : "=w"(v) : "r"(p), "m"(*(const hz6_u8 (*)[8])p));
    return v;
}
static inline __attribute__((always_inline)) void hz6_st1_8b_s(hz6_u8 p[8], uint8x8_t v) {
    __asm__("st1 {%1.8b}, [%2]" : "=m"(*(hz6_u8 (*)[8])p) : "w"(v), "r"(p));
}
/* Zero-helper SIMD primitives (0 umaxv/uaddlv/rshrn/urhadd: fast on Cortex-A55 AND native SIMD in QEMU TCG!). */
#define HZ6_RSHRN_U32(VAL, SHIFT) \
    vshrn_n_u32(vaddq_u32((VAL), vdupq_n_u32(1U << ((SHIFT) - 1))), (SHIFT))

static inline __attribute__((always_inline)) hz6_u32 hz6_nz_q128(uint64x2_t v) {
    return ((vgetq_lane_u64(v, 0) | vgetq_lane_u64(v, 1)) != 0ULL) ? 1U : 0U;
}
static inline __attribute__((always_inline)) hz6_u32 hz6_nz_d64(uint8x8_t v) {
    return (vget_lane_u64(vreinterpret_u64_u8(v), 0) != 0ULL) ? 1U : 0U;
}
static inline __attribute__((always_inline)) hz6_u32 hz6_any_gt_u8(uint8x8_t v, hz6_u8 thr) {
    return (vget_lane_u64(vreinterpret_u64_u8(vcgt_u8(v, vdup_n_u8(thr))), 0) != 0ULL) ? 1U : 0U;
}
static inline __attribute__((always_inline)) hz6_u32 hz6_any_le_u8(uint8x8_t v, hz6_u8 thr) {
    return (vget_lane_u64(vreinterpret_u64_u8(vcle_u8(v, vdup_n_u8(thr))), 0) != 0ULL) ? 1U : 0U;
}
static inline __attribute__((always_inline)) hz6_u32 hz6_any_gt_u16q(uint16x8_t v, hz6_u16 thr) {
    return hz6_nz_q128(vreinterpretq_u64_u16(vcgtq_u16(v, vdupq_n_u16(thr))));
}
static inline __attribute__((always_inline)) hz6_u32 hz6_any_gt_u32q(uint32x4_t v, hz6_u32 thr) {
    return hz6_nz_q128(vreinterpretq_u64_u32(vcgtq_u32(v, vdupq_n_u32(thr))));
}
static inline __attribute__((always_inline)) uint16x8_t hz6_yavg16_from_uzp(uint8x16x2_t u) {
    uint8x8_t one8 = vdup_n_u8(1U);
    uint16x8_t h0 = vshrq_n_u16(vaddw_u8(vaddl_u8(vget_low_u8(u.val[0]),  vget_low_u8(u.val[1])),  one8), 1);
    uint16x8_t h1 = vshrq_n_u16(vaddw_u8(vaddl_u8(vget_high_u8(u.val[0]), vget_high_u8(u.val[1])), one8), 1);
    return vshrq_n_u16(vaddq_u16(vaddq_u16(h0, h1), vdupq_n_u16(1U)), 1);
}
static inline __attribute__((always_inline)) uint8x8_t hz6_rhadd_u8(uint8x8_t a, uint8x8_t b) {
    return vmovn_u16(vshrq_n_u16(vaddw_u8(vaddl_u8(a, b), vdup_n_u8(1U)), 1));
}
#endif /* HZ6_NEON */

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_srgb_to_lin_q16[256] HZ6_LV_RO = {
        0U,    20U,    40U,    60U,    80U,    99U,   119U,   139U,   159U,   179U,   199U,   219U,   241U,   264U,   288U,   313U,
      340U,   367U,   396U,   427U,   458U,   491U,   526U,   562U,   599U,   637U,   677U,   718U,   761U,   805U,   851U,   898U,
      947U,   997U,  1048U,  1101U,  1156U,  1212U,  1270U,  1330U,  1391U,  1453U,  1517U,  1583U,  1651U,  1720U,  1790U,  1863U,
     1937U,  2013U,  2090U,  2170U,  2250U,  2333U,  2418U,  2504U,  2592U,  2681U,  2773U,  2866U,  2961U,  3058U,  3157U,  3258U,
     3360U,  3464U,  3570U,  3678U,  3788U,  3900U,  4014U,  4129U,  4247U,  4366U,  4488U,  4611U,  4736U,  4864U,  4993U,  5124U,
     5257U,  5392U,  5530U,  5669U,  5810U,  5953U,  6099U,  6246U,  6395U,  6547U,  6700U,  6856U,  7014U,  7174U,  7335U,  7500U,
     7666U,  7834U,  8004U,  8177U,  8352U,  8528U,  8708U,  8889U,  9072U,  9258U,  9445U,  9635U,  9828U, 10022U, 10219U, 10417U,
    10619U, 10822U, 11028U, 11235U, 11446U, 11658U, 11873U, 12090U, 12309U, 12530U, 12754U, 12980U, 13209U, 13440U, 13673U, 13909U,
    14146U, 14387U, 14629U, 14874U, 15122U, 15371U, 15623U, 15878U, 16135U, 16394U, 16656U, 16920U, 17187U, 17456U, 17727U, 18001U,
    18277U, 18556U, 18837U, 19121U, 19407U, 19696U, 19987U, 20281U, 20577U, 20876U, 21177U, 21481U, 21787U, 22096U, 22407U, 22721U,
    23038U, 23357U, 23678U, 24002U, 24329U, 24658U, 24990U, 25325U, 25662U, 26001U, 26344U, 26688U, 27036U, 27386U, 27739U, 28094U,
    28452U, 28813U, 29176U, 29542U, 29911U, 30282U, 30656U, 31033U, 31412U, 31794U, 32179U, 32567U, 32957U, 33350U, 33745U, 34143U,
    34544U, 34948U, 35355U, 35764U, 36176U, 36591U, 37008U, 37429U, 37852U, 38278U, 38706U, 39138U, 39572U, 40009U, 40449U, 40891U,
    41337U, 41785U, 42236U, 42690U, 43147U, 43606U, 44069U, 44534U, 45002U, 45473U, 45947U, 46423U, 46903U, 47385U, 47871U, 48359U,
    48850U, 49344U, 49841U, 50341U, 50844U, 51349U, 51858U, 52369U, 52884U, 53401U, 53921U, 54445U, 54971U, 55500U, 56032U, 56567U,
    57105U, 57646U, 58190U, 58737U, 59287U, 59840U, 60396U, 60955U, 61517U, 62082U, 62650U, 63221U, 63795U, 64372U, 64952U, 65535U,
};

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_srgb_to_exp_q16[256] HZ6_LV_RO = {
        0U,     8U,    15U,    23U,    30U,    37U,    45U,    52U,    60U,    67U,    75U,    82U,    91U,    99U,   108U,   118U,
      128U,   138U,   149U,   161U,   173U,   185U,   198U,   212U,   226U,   240U,   256U,   271U,   287U,   304U,   322U,   340U,
      358U,   377U,   397U,   417U,   438U,   460U,   482U,   505U,   529U,   553U,   577U,   603U,   629U,   656U,   683U,   711U,
      740U,   770U,   800U,   831U,   862U,   895U,   928U,   962U,   997U,  1032U,  1068U,  1105U,  1143U,  1181U,  1221U,  1261U,
     1302U,  1343U,  1386U,  1429U,  1474U,  1519U,  1565U,  1612U,  1660U,  1708U,  1758U,  1809U,  1860U,  1913U,  1966U,  2020U,
     2075U,  2132U,  2189U,  2247U,  2307U,  2367U,  2428U,  2491U,  2554U,  2619U,  2684U,  2751U,  2819U,  2888U,  2958U,  3029U,
     3101U,  3175U,  3250U,  3326U,  3403U,  3481U,  3561U,  3642U,  3724U,  3808U,  3892U,  3979U,  4067U,  4155U,  4246U,  4337U,
     4431U,  4525U,  4622U,  4719U,  4818U,  4919U,  5021U,  5125U,  5230U,  5336U,  5445U,  5555U,  5667U,  5781U,  5896U,  6014U,
     6132U,  6253U,  6375U,  6500U,  6626U,  6754U,  6884U,  7017U,  7151U,  7287U,  7425U,  7566U,  7709U,  7853U,  8000U,  8149U,
     8301U,  8455U,  8611U,  8770U,  8930U,  9094U,  9260U,  9429U,  9600U,  9774U,  9951U, 10131U, 10313U, 10498U, 10686U, 10877U,
    11072U, 11269U, 11469U, 11673U, 11880U, 12090U, 12303U, 12521U, 12742U, 12965U, 13194U, 13425U, 13661U, 13900U, 14144U, 14391U,
    14643U, 14899U, 15159U, 15424U, 15693U, 15967U, 16246U, 16529U, 16817U, 17111U, 17410U, 17714U, 18024U, 18339U, 18659U, 18986U,
    19318U, 19657U, 20002U, 20354U, 20711U, 21076U, 21448U, 21827U, 22213U, 22607U, 23007U, 23417U, 23834U, 24260U, 24694U, 25137U,
    25589U, 26050U, 26521U, 27002U, 27493U, 27994U, 28506U, 29029U, 29564U, 30110U, 30669U, 31239U, 31823U, 32420U, 33032U, 33657U,
    34296U, 34952U, 35622U, 36310U, 37014U, 37735U, 38475U, 39232U, 40010U, 40807U, 41625U, 42467U, 43329U, 44215U, 45125U, 46061U,
    47023U, 48012U, 49030U, 50078U, 51157U, 52269U, 53414U, 54595U, 55812U, 57069U, 58366U, 59706U, 61090U, 62521U, 64001U, 65533U,
};

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_exp_to_lin_pwl[66] HZ6_LV_RO = {
        0U,  2661U,  5191U,  7598U,  9892U, 12080U, 14170U, 16167U, 18079U, 19910U, 21665U,
    23349U, 24966U, 26520U, 28015U, 29454U, 30840U, 32177U, 33465U, 34709U, 35910U, 37071U,
    38193U, 39279U, 40330U, 41348U, 42334U, 43290U, 44217U, 45117U, 45990U, 46838U, 47663U,
    48464U, 49243U, 50000U, 50738U, 51455U, 52154U, 52835U, 53499U, 54146U, 54776U, 55392U,
    55992U, 56578U, 57150U, 57709U, 58254U, 58787U, 59309U, 59818U, 60316U, 60804U, 61280U,
    61747U, 62204U, 62651U, 63089U, 63517U, 63938U, 64349U, 64753U, 65148U, 65535U, 65535U,
};

HZ6_RO_LINK hz6_u8 _Alignas(16) g_v6_lin_toe_lo[64] HZ6_LV_RO = {
        0U,     1U,     2U,     2U,     3U,     4U,     5U,     6U,     6U,     7U,     8U,     9U,    10U,    10U,    11U,    12U,
       13U,    13U,    14U,    15U,    15U,    16U,    16U,    17U,    18U,    18U,    19U,    19U,    20U,    20U,    21U,    21U,
       22U,    22U,    23U,    23U,    23U,    24U,    24U,    25U,    25U,    25U,    26U,    26U,    27U,    27U,    27U,    28U,
       28U,    29U,    29U,    29U,    30U,    30U,    30U,    31U,    31U,    31U,    32U,    32U,    32U,    33U,    33U,    33U,
};

HZ6_RO_LINK hz6_u8 _Alignas(16) g_v6_lin_hi_lo[1024] HZ6_RO = {
        0U,     3U,     6U,    10U,    13U,    15U,    18U,    20U,    22U,    23U,    25U,    27U,    28U,    30U,    31U,    32U,
       34U,    35U,    36U,    37U,    38U,    39U,    40U,    41U,    42U,    43U,    44U,    45U,    46U,    47U,    48U,    49U,
       49U,    50U,    51U,    52U,    53U,    53U,    54U,    55U,    56U,    56U,    57U,    58U,    58U,    59U,    60U,    60U,
       61U,    62U,    62U,    63U,    64U,    64U,    65U,    66U,    66U,    67U,    67U,    68U,    68U,    69U,    70U,    70U,
       71U,    71U,    72U,    72U,    73U,    73U,    74U,    74U,    75U,    75U,    76U,    77U,    77U,    77U,    78U,    78U,
       79U,    79U,    80U,    80U,    81U,    81U,    82U,    82U,    83U,    83U,    84U,    84U,    85U,    85U,    85U,    86U,
       86U,    87U,    87U,    88U,    88U,    88U,    89U,    89U,    90U,    90U,    91U,    91U,    91U,    92U,    92U,    93U,
       93U,    93U,    94U,    94U,    95U,    95U,    95U,    96U,    96U,    96U,    97U,    97U,    98U,    98U,    98U,    99U,
       99U,    99U,   100U,   100U,   101U,   101U,   101U,   102U,   102U,   102U,   103U,   103U,   103U,   104U,   104U,   104U,
      105U,   105U,   105U,   106U,   106U,   106U,   107U,   107U,   107U,   108U,   108U,   108U,   109U,   109U,   109U,   110U,
      110U,   110U,   111U,   111U,   111U,   112U,   112U,   112U,   113U,   113U,   113U,   114U,   114U,   114U,   115U,   115U,
      115U,   115U,   116U,   116U,   116U,   117U,   117U,   117U,   118U,   118U,   118U,   118U,   119U,   119U,   119U,   120U,
      120U,   120U,   120U,   121U,   121U,   121U,   122U,   122U,   122U,   122U,   123U,   123U,   123U,   124U,   124U,   124U,
      124U,   125U,   125U,   125U,   126U,   126U,   126U,   126U,   127U,   127U,   127U,   127U,   128U,   128U,   128U,   129U,
      129U,   129U,   129U,   130U,   130U,   130U,   130U,   131U,   131U,   131U,   131U,   132U,   132U,   132U,   132U,   133U,
      133U,   133U,   133U,   134U,   134U,   134U,   134U,   135U,   135U,   135U,   135U,   136U,   136U,   136U,   136U,   137U,
      137U,   137U,   137U,   138U,   138U,   138U,   138U,   139U,   139U,   139U,   139U,   140U,   140U,   140U,   140U,   141U,
      141U,   141U,   141U,   142U,   142U,   142U,   142U,   142U,   143U,   143U,   143U,   143U,   144U,   144U,   144U,   144U,
      145U,   145U,   145U,   145U,   145U,   146U,   146U,   146U,   146U,   147U,   147U,   147U,   147U,   148U,   148U,   148U,
      148U,   148U,   149U,   149U,   149U,   149U,   149U,   150U,   150U,   150U,   150U,   151U,   151U,   151U,   151U,   151U,
      152U,   152U,   152U,   152U,   153U,   153U,   153U,   153U,   153U,   154U,   154U,   154U,   154U,   154U,   155U,   155U,
      155U,   155U,   155U,   156U,   156U,   156U,   156U,   157U,   157U,   157U,   157U,   157U,   158U,   158U,   158U,   158U,
      158U,   159U,   159U,   159U,   159U,   159U,   160U,   160U,   160U,   160U,   160U,   161U,   161U,   161U,   161U,   161U,
      162U,   162U,   162U,   162U,   162U,   163U,   163U,   163U,   163U,   163U,   164U,   164U,   164U,   164U,   164U,   165U,
      165U,   165U,   165U,   165U,   166U,   166U,   166U,   166U,   166U,   166U,   167U,   167U,   167U,   167U,   167U,   168U,
      168U,   168U,   168U,   168U,   169U,   169U,   169U,   169U,   169U,   170U,   170U,   170U,   170U,   170U,   170U,   171U,
      171U,   171U,   171U,   171U,   172U,   172U,   172U,   172U,   172U,   172U,   173U,   173U,   173U,   173U,   173U,   174U,
      174U,   174U,   174U,   174U,   174U,   175U,   175U,   175U,   175U,   175U,   176U,   176U,   176U,   176U,   176U,   176U,
      177U,   177U,   177U,   177U,   177U,   177U,   178U,   178U,   178U,   178U,   178U,   179U,   179U,   179U,   179U,   179U,
      179U,   180U,   180U,   180U,   180U,   180U,   180U,   181U,   181U,   181U,   181U,   181U,   181U,   182U,   182U,   182U,
      182U,   182U,   183U,   183U,   183U,   183U,   183U,   183U,   184U,   184U,   184U,   184U,   184U,   184U,   185U,   185U,
      185U,   185U,   185U,   185U,   186U,   186U,   186U,   186U,   186U,   186U,   187U,   187U,   187U,   187U,   187U,   187U,
      188U,   188U,   188U,   188U,   188U,   188U,   188U,   189U,   189U,   189U,   189U,   189U,   189U,   190U,   190U,   190U,
      190U,   190U,   190U,   191U,   191U,   191U,   191U,   191U,   191U,   192U,   192U,   192U,   192U,   192U,   192U,   193U,
      193U,   193U,   193U,   193U,   193U,   193U,   194U,   194U,   194U,   194U,   194U,   194U,   195U,   195U,   195U,   195U,
      195U,   195U,   195U,   196U,   196U,   196U,   196U,   196U,   196U,   197U,   197U,   197U,   197U,   197U,   197U,   198U,
      198U,   198U,   198U,   198U,   198U,   198U,   199U,   199U,   199U,   199U,   199U,   199U,   199U,   200U,   200U,   200U,
      200U,   200U,   200U,   201U,   201U,   201U,   201U,   201U,   201U,   201U,   202U,   202U,   202U,   202U,   202U,   202U,
      202U,   203U,   203U,   203U,   203U,   203U,   203U,   204U,   204U,   204U,   204U,   204U,   204U,   204U,   205U,   205U,
      205U,   205U,   205U,   205U,   205U,   206U,   206U,   206U,   206U,   206U,   206U,   206U,   207U,   207U,   207U,   207U,
      207U,   207U,   207U,   208U,   208U,   208U,   208U,   208U,   208U,   208U,   209U,   209U,   209U,   209U,   209U,   209U,
      209U,   210U,   210U,   210U,   210U,   210U,   210U,   210U,   211U,   211U,   211U,   211U,   211U,   211U,   211U,   212U,
      212U,   212U,   212U,   212U,   212U,   212U,   213U,   213U,   213U,   213U,   213U,   213U,   213U,   214U,   214U,   214U,
      214U,   214U,   214U,   214U,   214U,   215U,   215U,   215U,   215U,   215U,   215U,   215U,   216U,   216U,   216U,   216U,
      216U,   216U,   216U,   217U,   217U,   217U,   217U,   217U,   217U,   217U,   217U,   218U,   218U,   218U,   218U,   218U,
      218U,   218U,   219U,   219U,   219U,   219U,   219U,   219U,   219U,   219U,   220U,   220U,   220U,   220U,   220U,   220U,
      220U,   221U,   221U,   221U,   221U,   221U,   221U,   221U,   221U,   222U,   222U,   222U,   222U,   222U,   222U,   222U,
      223U,   223U,   223U,   223U,   223U,   223U,   223U,   223U,   224U,   224U,   224U,   224U,   224U,   224U,   224U,   224U,
      225U,   225U,   225U,   225U,   225U,   225U,   225U,   226U,   226U,   226U,   226U,   226U,   226U,   226U,   226U,   227U,
      227U,   227U,   227U,   227U,   227U,   227U,   227U,   228U,   228U,   228U,   228U,   228U,   228U,   228U,   228U,   229U,
      229U,   229U,   229U,   229U,   229U,   229U,   229U,   230U,   230U,   230U,   230U,   230U,   230U,   230U,   230U,   231U,
      231U,   231U,   231U,   231U,   231U,   231U,   231U,   232U,   232U,   232U,   232U,   232U,   232U,   232U,   232U,   233U,
      233U,   233U,   233U,   233U,   233U,   233U,   233U,   234U,   234U,   234U,   234U,   234U,   234U,   234U,   234U,   235U,
      235U,   235U,   235U,   235U,   235U,   235U,   235U,   236U,   236U,   236U,   236U,   236U,   236U,   236U,   236U,   236U,
      237U,   237U,   237U,   237U,   237U,   237U,   237U,   237U,   238U,   238U,   238U,   238U,   238U,   238U,   238U,   238U,
      239U,   239U,   239U,   239U,   239U,   239U,   239U,   239U,   239U,   240U,   240U,   240U,   240U,   240U,   240U,   240U,
      240U,   241U,   241U,   241U,   241U,   241U,   241U,   241U,   241U,   242U,   242U,   242U,   242U,   242U,   242U,   242U,
      242U,   242U,   243U,   243U,   243U,   243U,   243U,   243U,   243U,   243U,   243U,   244U,   244U,   244U,   244U,   244U,
      244U,   244U,   244U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   246U,   246U,   246U,   246U,
      246U,   246U,   246U,   246U,   246U,   247U,   247U,   247U,   247U,   247U,   247U,   247U,   247U,   248U,   248U,   248U,
      248U,   248U,   248U,   248U,   248U,   248U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   250U,
      250U,   250U,   250U,   250U,   250U,   250U,   250U,   250U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,
      251U,   252U,   252U,   252U,   252U,   252U,   252U,   252U,   252U,   252U,   253U,   253U,   253U,   253U,   253U,   253U,
      253U,   253U,   253U,   254U,   254U,   254U,   254U,   254U,   254U,   254U,   254U,   254U,   255U,   255U,   255U,   255U,
};

HZ6_RO_LINK hz6_s8 _Alignas(16) g_v6_bayer4[4][4] HZ6_RO = {
    { -15,   1, -11,   5 },
    {   9,  -7,  13,  -3 },
    {  -9,   7, -13,   3 },
    {  15,  -1,  11,  -5 }
};

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_exp_to_srgb_toe_q8[65] HZ6_LV_RO = {
        0U,   270U,   541U,   798U,  1068U,  1338U,  1609U,  1879U,  2136U,  2407U,  2676U,  2932U,  3164U,
     3396U,  3617U,  3830U,  4034U,  4221U,  4412U,  4596U,  4774U,  4948U,  5109U,  5273U,  5433U,  5589U,
     5742U,  5884U,  6031U,  6174U,  6314U,  6445U,  6580U,  6713U,  6843U,  6971U,  7091U,  7215U,  7337U,
     7457U,  7575U,  7686U,  7801U,  7915U,  8027U,  8137U,  8241U,  8348U,  8455U,  8560U,  8658U,  8761U,
     8862U,  8963U,  9062U,  9155U,  9252U,  9348U,  9443U,  9537U,  9626U,  9718U,  9810U,  9900U,  9990U,
};

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_exp_to_srgb_hi_q8[257] HZ6_LV_RO = {
        0U,  6580U,  9990U, 12488U, 14534U, 16220U, 17723U, 19092U, 20353U, 21473U, 22527U, 23523U, 24472U,
    25337U, 26165U, 26964U, 27733U, 28444U, 29133U, 29802U, 30453U, 31059U, 31650U, 32229U, 32793U, 33322U,
    33841U, 34349U, 34848U, 35317U, 35779U, 36233U, 36681U, 37102U, 37518U, 37928U, 38332U, 38715U, 39093U,
    39465U, 39834U, 40184U, 40529U, 40871U, 41210U, 41531U, 41850U, 42165U, 42477U, 42775U, 43069U, 43362U,
    43651U, 43928U, 44202U, 44473U, 44743U, 45001U, 45257U, 45510U, 45762U, 46004U, 46243U, 46481U, 46717U,
    46943U, 47169U, 47393U, 47615U, 47828U, 48039U, 48250U, 48459U, 48660U, 48860U, 49059U, 49257U, 49446U,
    49636U, 49824U, 50011U, 50191U, 50371U, 50549U, 50726U, 50897U, 51067U, 51237U, 51405U, 51568U, 51730U,
    51891U, 52052U, 52206U, 52361U, 52514U, 52667U, 52815U, 52962U, 53109U, 53254U, 53396U, 53536U, 53676U,
    53815U, 53950U, 54085U, 54219U, 54352U, 54481U, 54610U, 54738U, 54866U, 54990U, 55113U, 55236U, 55359U,
    55477U, 55596U, 55714U, 55831U, 55945U, 56059U, 56172U, 56285U, 56395U, 56505U, 56614U, 56723U, 56828U,
    56934U, 57038U, 57143U, 57245U, 57346U, 57447U, 57548U, 57645U, 57743U, 57841U, 57938U, 58032U, 58126U,
    58221U, 58314U, 58405U, 58497U, 58587U, 58677U, 58766U, 58854U, 58941U, 59028U, 59113U, 59199U, 59283U,
    59368U, 59450U, 59532U, 59614U, 59696U, 59776U, 59856U, 59935U, 60014U, 60091U, 60168U, 60245U, 60321U,
    60396U, 60471U, 60546U, 60620U, 60692U, 60765U, 60837U, 60909U, 60979U, 61049U, 61120U, 61189U, 61257U,
    61325U, 61393U, 61461U, 61528U, 61594U, 61660U, 61726U, 61790U, 61854U, 61918U, 61982U, 62044U, 62107U,
    62169U, 62231U, 62292U, 62353U, 62414U, 62474U, 62533U, 62592U, 62651U, 62710U, 62768U, 62825U, 62882U,
    62939U, 62995U, 63051U, 63107U, 63163U, 63217U, 63272U, 63326U, 63380U, 63434U, 63487U, 63539U, 63592U,
    63644U, 63696U, 63748U, 63799U, 63850U, 63900U, 63950U, 64001U, 64050U, 64099U, 64148U, 64197U, 64245U,
    64293U, 64341U, 64388U, 64435U, 64482U, 64529U, 64576U, 64621U, 64667U, 64712U, 64758U, 64803U, 64847U,
    64892U, 64936U, 64980U, 65024U, 65067U, 65110U, 65153U, 65195U, 65238U, 65280U,
};

HZ6_RO_LINK hz6_u8 _Alignas(16) g_v6_dir_b_q8[257] HZ6_LV_RO = {
        0U,     0U,     1U,     2U,     3U,     5U,     7U,    10U,    13U,    16U,    20U,    23U,    27U,    32U,    36U,    40U,
       45U,    50U,    54U,    59U,    64U,    69U,    74U,    78U,    83U,    88U,    92U,    97U,   101U,   105U,   110U,   114U,
      118U,   122U,   126U,   129U,   133U,   136U,   140U,   143U,   146U,   149U,   152U,   155U,   158U,   161U,   163U,   166U,
      168U,   171U,   173U,   175U,   177U,   179U,   181U,   183U,   185U,   187U,   189U,   190U,   192U,   194U,   195U,   197U,
      198U,   199U,   201U,   202U,   203U,   204U,   206U,   207U,   208U,   209U,   210U,   211U,   212U,   213U,   214U,   215U,
      216U,   216U,   217U,   218U,   219U,   220U,   220U,   221U,   222U,   222U,   223U,   224U,   224U,   225U,   225U,   226U,
      227U,   227U,   228U,   228U,   229U,   229U,   230U,   230U,   230U,   231U,   231U,   232U,   232U,   233U,   233U,   233U,
      234U,   234U,   234U,   235U,   235U,   235U,   236U,   236U,   236U,   237U,   237U,   237U,   237U,   238U,   238U,   238U,
      239U,   239U,   239U,   239U,   240U,   240U,   240U,   240U,   240U,   241U,   241U,   241U,   241U,   241U,   242U,   242U,
      242U,   242U,   242U,   243U,   243U,   243U,   243U,   243U,   243U,   244U,   244U,   244U,   244U,   244U,   244U,   244U,
      245U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   246U,   246U,   246U,   246U,   246U,   246U,   246U,   246U,
      246U,   247U,   247U,   247U,   247U,   247U,   247U,   247U,   247U,   247U,   247U,   248U,   248U,   248U,   248U,   248U,
      248U,   248U,   248U,   248U,   248U,   248U,   248U,   248U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,
      249U,   249U,   249U,   249U,   249U,   249U,   249U,   250U,   250U,   250U,   250U,   250U,   250U,   250U,   250U,   250U,
      250U,   250U,   250U,   250U,   250U,   250U,   250U,   250U,   250U,   250U,   251U,   251U,   251U,   251U,   251U,   251U,
      251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,   251U,
      251U,
};

HZ6_RO_LINK hz6_u8 _Alignas(16) g_v6_dir_g_q8[257] HZ6_LV_RO = {
        0U,     0U,     1U,     1U,     2U,     4U,     5U,     7U,     9U,    11U,    13U,    16U,    19U,    22U,    25U,    28U,
       32U,    35U,    39U,    43U,    47U,    50U,    54U,    58U,    62U,    66U,    70U,    74U,    78U,    82U,    85U,    89U,
       93U,    96U,   100U,   104U,   107U,   111U,   114U,   117U,   120U,   124U,   127U,   130U,   133U,   136U,   138U,   141U,
      144U,   146U,   149U,   151U,   154U,   156U,   158U,   160U,   163U,   165U,   167U,   169U,   171U,   173U,   174U,   176U,
      178U,   180U,   181U,   183U,   184U,   186U,   187U,   189U,   190U,   191U,   193U,   194U,   195U,   196U,   198U,   199U,
      200U,   201U,   202U,   203U,   204U,   205U,   206U,   207U,   208U,   209U,   209U,   210U,   211U,   212U,   213U,   213U,
      214U,   215U,   216U,   216U,   217U,   218U,   218U,   219U,   219U,   220U,   221U,   221U,   222U,   222U,   223U,   223U,
      224U,   224U,   225U,   225U,   226U,   226U,   227U,   227U,   228U,   228U,   228U,   229U,   229U,   230U,   230U,   230U,
      231U,   231U,   231U,   232U,   232U,   232U,   233U,   233U,   233U,   234U,   234U,   234U,   234U,   235U,   235U,   235U,
      236U,   236U,   236U,   236U,   237U,   237U,   237U,   237U,   237U,   238U,   238U,   238U,   238U,   239U,   239U,   239U,
      239U,   239U,   240U,   240U,   240U,   240U,   240U,   240U,   241U,   241U,   241U,   241U,   241U,   241U,   242U,   242U,
      242U,   242U,   242U,   242U,   243U,   243U,   243U,   243U,   243U,   243U,   243U,   243U,   244U,   244U,   244U,   244U,
      244U,   244U,   244U,   244U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   245U,   246U,   246U,
      246U,   246U,   246U,   246U,   246U,   246U,   246U,   246U,   246U,   247U,   247U,   247U,   247U,   247U,   247U,   247U,
      247U,   247U,   247U,   247U,   247U,   248U,   248U,   248U,   248U,   248U,   248U,   248U,   248U,   248U,   248U,   248U,
      248U,   248U,   248U,   248U,   248U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,   249U,
      249U,
};

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_recip_u16[128] HZ6_LV_RO = {
    32768U, 32514U, 32264U, 32018U, 31775U, 31536U, 31301U, 31069U, 30840U, 30615U, 30394U, 30175U, 29959U, 29747U, 29537U, 29331U,
    29127U, 28926U, 28728U, 28533U, 28340U, 28150U, 27962U, 27777U, 27594U, 27414U, 27236U, 27060U, 26887U, 26715U, 26546U, 26379U,
    26214U, 26052U, 25891U, 25732U, 25575U, 25420U, 25267U, 25116U, 24966U, 24818U, 24672U, 24528U, 24385U, 24245U, 24105U, 23967U,
    23831U, 23697U, 23564U, 23432U, 23302U, 23173U, 23046U, 22920U, 22795U, 22672U, 22550U, 22429U, 22310U, 22192U, 22075U, 21960U,
    21845U, 21732U, 21620U, 21509U, 21400U, 21291U, 21183U, 21077U, 20972U, 20867U, 20764U, 20662U, 20560U, 20460U, 20361U, 20262U,
    20165U, 20068U, 19973U, 19878U, 19784U, 19692U, 19600U, 19508U, 19418U, 19329U, 19240U, 19152U, 19065U, 18979U, 18893U, 18809U,
    18725U, 18641U, 18559U, 18477U, 18396U, 18316U, 18236U, 18157U, 18079U, 18001U, 17924U, 17848U, 17772U, 17697U, 17623U, 17549U,
    17476U, 17404U, 17332U, 17261U, 17190U, 17120U, 17050U, 16981U, 16913U, 16845U, 16777U, 16710U, 16644U, 16578U, 16513U, 16448U,
};

static inline hz6_u8 HZ6_FN hz6_clamp_u8(hz6_s32 v) {
    return (hz6_u8)(v < 0 ? 0 : (v > 255 ? 255 : v));
}

static inline hz6_s8 HZ6_FN hz6_clamp_s8(hz6_s32 v) {
    return (hz6_s8)(v < -128 ? -128 : (v > 127 ? 127 : v));
}

static inline hz6_u16 HZ6_FN hz6_exp_to_lin_q16(hz6_u32 hq) {
    if (hq >= 65536U) return 65535U;
    hz6_u32 idx = hq >> 10;
    hz6_u32 frac = hq & 1023U;
    hz6_u32 v0 = g_v6_exp_to_lin_pwl[idx];
    hz6_u32 v1 = g_v6_exp_to_lin_pwl[idx + 1U];
    hz6_u32 out = v0 + ((frac * (v1 - v0) + 512U) >> 10);
    return (hz6_u16)(out > 65535U ? 65535U : out);
}

static inline __attribute__((always_inline)) hz6_u8 HZ6_FN hz6_srgb_u8_dither_inl(
    hz6_u32 lq16, hz6_s32 bayer_val, hz6_u32 dither_en)
{
    if (lq16 == 0U) return 0U;
    if (lq16 >= 65535U) return 255U;

    hz6_u32 lo = (lq16 < 1024U) ? (hz6_u32)g_v6_lin_toe_lo[lq16 >> 4]
                                : (hz6_u32)g_v6_lin_hi_lo[lq16 >> 6];
    if (lo >= 255U) return 255U;

    hz6_s32 bin_lo = (hz6_s32)g_v6_srgb_to_lin_q16[lo];
    hz6_s32 bin_hi = (hz6_s32)g_v6_srgb_to_lin_q16[lo + 1U];
    hz6_s32 thresh = (bin_lo + bin_hi + 1) >> 1;
    hz6_s32 thresh_lo_cached = -1;
    if ((hz6_s32)lq16 >= thresh) {
        lo += 1U;
        if (lo >= 255U) return 255U;
        thresh_lo_cached = thresh;
        bin_lo = bin_hi;
        bin_hi = (hz6_s32)g_v6_srgb_to_lin_q16[lo + 1U];
        thresh = (bin_lo + bin_hi + 1) >> 1;
    }

    if (dither_en) {
        hz6_s32 step = bin_hi - bin_lo;
        hz6_s32 l_adj = (hz6_s32)lq16 + ((step * bayer_val) >> 5);
        if (l_adj >= thresh) return (hz6_u8)(lo + 1U);
        if (lo > 0U && l_adj < bin_lo) {
            hz6_s32 tlo = (thresh_lo_cached >= 0)
                ? thresh_lo_cached
                : (((hz6_s32)g_v6_srgb_to_lin_q16[lo - 1U] + bin_lo + 1) >> 1);
            if (l_adj < tlo) return (hz6_u8)(lo - 1U);
        }
    }
    return (hz6_u8)lo;
}

static inline hz6_u8 HZ6_FN hz6_srgb_u8_dither(hz6_u32 lq16, hz6_s32 bayer_val, hz6_u32 dither_en) {
    return hz6_srgb_u8_dither_inl(lq16, bayer_val, dither_en);
}

static hz6_u8 HZ6_COLD_PA hz6_exp_to_srgb_exact_cold(hz6_u32 hq, hz6_s32 bayer_val, hz6_u32 dither_en) {
    return hz6_srgb_u8_dither_inl(hz6_exp_to_lin_q16(hq), bayer_val, dither_en);
}

/* Builds the exact 22.4 KiB monotone exposure->sRGB + DIR zero-udiv LUT once per still frame
 * (0-diff proven across all 1,114,112 exp->sRGB inputs and all cw0/fb/fg inputs). */
HZ6_LINK void HZ6_MINSIZE_MENU hz6_build_exp_lut_v6(
    Hz6ExpLut *lut, hz6_u32 dither_en, hz6_u32 dir_b_q8, hz6_u32 dir_g_q8)
{
    hz6_u32 n_rows = dither_en ? 16U : 1U;
    for (hz6_u32 bi = 0U; bi < n_rows; ++bi) {
        hz6_s32 bv = dither_en ? ((hz6_s32)(bi * 2U) - 15) : 0;
        hz6_u32 lo = 0U;
        for (hz6_u32 v = 0U; v < 255U; ++v) {
            hz6_u32 l = lo;
            hz6_u32 r;
            if (bi > 0U) {
                r = (hz6_u32)lut->hmax[bi - 1U][v];
                hz6_u32 step = 8U;
                l = (r > step && r - step > lo) ? (r - step) : lo;
                while (l > lo && hz6_exp_to_srgb_exact_cold(l, bv, dither_en) > v) {
                    r = l;
                    step <<= 1;
                    l = (r > step && r - step > lo) ? (r - step) : lo;
                }
            } else {
                r = (lo + 1024U < 65535U) ? (lo + 1024U) : 65535U;
                while (r < 65535U &&
                       hz6_exp_to_srgb_exact_cold(r, bv, dither_en) <= v) {
                    l = r;
                    r = (r + 1024U < 65535U) ? (r + 1024U) : 65535U;
                }
            }
            while (l < r) {
                hz6_u32 mid = (l + r + 1U) >> 1;
                if (hz6_exp_to_srgb_exact_cold(mid, bv, dither_en) <= v) {
                    l = mid;
                } else {
                    r = mid - 1U;
                }
            }
            lut->hmax[bi][v] = (hz6_u16)l;
            lo = l;
        }
        lut->hmax[bi][255] = 65535U;
        for (hz6_u32 c = 0U; c < 96U; ++c) {
            hz6_u32 hr = (hz6_u32)g_v6_srgb_to_exp_q16[c];
            hz6_u32 hm = (hz6_u32)lut->hmax[bi][c];
            hz6_u32 d = (hm >= hr) ? (hm - hr) : 0U;
            lut->dh_unch[bi][c] = (hz6_u8)(d > 255U ? 255U : d);
        }
    }
    hz6_u32 k = 0U;
    for (hz6_u32 v = 0U; v < 255U; ++v) {
        hz6_u32 kend = ((hz6_u32)lut->hmax[0][v] >> 3) + 1U;
        if (kend > 8192U) kend = 8192U;
        for (; k < kend; ++k) lut->exp_min[k] = (hz6_u8)v;
    }
    for (; k < 8192U; ++k) lut->exp_min[k] = 255U;

    /* Zero-udiv DIR contrast_w (amb_r == 0) table */
    for (hz6_u32 x = 0U; x < 2048U; ++x) {
        lut->cw0_lo[x] = (hz6_u8)((x * 256U) / (x + 128U));
    }
    for (hz6_u32 k = 0U; k < 15U; ++k) {
        hz6_u32 cv = 240U + k;
        lut->cw0_hmax[k] = (hz6_u16)((128U * (cv + 1U) - 1U) / (255U - cv));
    }
    lut->cw0_hmax[15] = 65535U;
    hz6_u32 cv = 240U;
    for (hz6_u32 k = 0U; k < 256U; ++k) {
        hz6_u32 x = k << 7;
        if (x < 2048U) {
            lut->cw0_hi[k] = 240U;
            continue;
        }
        while (cv < 255U && x > (hz6_u32)lut->cw0_hmax[cv - 240U]) ++cv;
        lut->cw0_hi[k] = (hz6_u8)cv;
    }

    /* Zero-udiv DIR fb(dh_r) table (exact for dir_b_q8 <= 224, stride 16 -> 1,040 B) */
    if (dir_b_q8 > 0U && dir_b_q8 <= 224U) {
        hz6_u32 lo = 0U;
        for (hz6_u32 fv = 0U; fv < dir_b_q8 - 1U; ++fv) {
            hz6_u32 l = lo, r = 16639U;
            while (l < r) {
                hz6_u32 mid = (l + r + 1U) >> 1;
                hz6_u64 dh2 = ((hz6_u64)mid * (hz6_u64)mid) >> 10;
                hz6_u32 f = (dh2 >= (hz6_u64)1200U * (hz6_u64)(dir_b_q8 - 1U))
                    ? (dir_b_q8 - 1U)
                    : (hz6_u32)((dh2 * (hz6_u64)dir_b_q8) / (dh2 + 1200ULL));
                if (f <= fv) l = mid;
                else r = mid - 1U;
            }
            lut->fb_hmax[fv] = (hz6_u16)l;
            lo = l;
        }
        lut->fb_hmax[dir_b_q8 - 1U] = 65535U;
        hz6_u32 fv = 0U;
        for (hz6_u32 k = 0U; k < 1040U; ++k) {
            hz6_u32 x = k << 4;
            while (fv < dir_b_q8 - 1U && x > (hz6_u32)lut->fb_hmax[fv]) ++fv;
            lut->fb_min[k] = (hz6_u8)fv;
        }
    }

    /* Zero-udiv DIR fg(dh_r) table (exact for dir_g_q8 <= 127, stride 16 -> 960 B) */
    if (dir_g_q8 > 0U && dir_g_q8 <= 127U) {
        hz6_u32 lo = 0U;
        for (hz6_u32 fv = 0U; fv < dir_g_q8 - 1U; ++fv) {
            hz6_u32 l = lo, r = 15359U;
            while (l < r) {
                hz6_u32 mid = (l + r + 1U) >> 1;
                hz6_u64 dh2 = ((hz6_u64)mid * (hz6_u64)mid) >> 10;
                hz6_u32 f = (dh2 >= (hz6_u64)1800U * (hz6_u64)(dir_g_q8 - 1U))
                    ? (dir_g_q8 - 1U)
                    : (hz6_u32)((dh2 * (hz6_u64)dir_g_q8) / (dh2 + 1800ULL));
                if (f <= fv) l = mid;
                else r = mid - 1U;
            }
            lut->fg_hmax[fv] = (hz6_u16)l;
            lo = l;
        }
        lut->fg_hmax[dir_g_q8 - 1U] = 65535U;
        hz6_u32 fv = 0U;
        for (hz6_u32 k = 0U; k < 960U; ++k) {
            hz6_u32 x = k << 4;
            while (fv < dir_g_q8 - 1U && x > (hz6_u32)lut->fg_hmax[fv]) ++fv;
            lut->fg_min[k] = (hz6_u8)fv;
        }
    }

    /* Zero-udiv DIR blue/cyan veil_w(G, B) table (exact across ALL 65,536 (G,B) pairs in [0,255]^2) */
    for (hz6_u32 g = 0U; g < 196U; ++g) {
        hz6_u32 lg = (hz6_u32)g_v6_srgb_to_lin_q16[g];
        hz6_u32 lg_reg = lg + 1536U;
        hz6_u32 lg_lo = lg_reg + ((lg_reg * 3U) >> 2);
        hz6_u32 lg_hi = (lg_reg << 1) + (lg_reg >> 1);
        hz6_u32 span = lg_hi - lg_lo;
        hz6_u32 blo = g + 1U;
        while (blo < 256U) {
            hz6_u32 lb = (hz6_u32)g_v6_srgb_to_lin_q16[blo];
            if (lb > lg_lo) {
                hz6_u32 vw = (lb >= lg_hi) ? 0U : (((lg_hi - lb) * 256U + (span >> 1)) / span);
                if (vw < 256U) break;
            }
            ++blo;
        }
        lut->veil_blo[g] = (hz6_u16)blo;
        for (hz6_u32 d = 0U; d < 40U; ++d) {
            hz6_u32 b = blo + d;
            if (b >= 256U) {
                lut->veil_tab[g][d] = 0U;
            } else {
                hz6_u32 lb = (hz6_u32)g_v6_srgb_to_lin_q16[b];
                lut->veil_tab[g][d] = (lb >= lg_hi)
                    ? 0U
                    : (hz6_u8)(((lg_hi - lb) * 256U + (span >> 1)) / span);
            }
        }
    }
    for (hz6_u32 g = 196U; g < 256U; ++g) {
        lut->veil_blo[g] = 256U;
    }
}

static inline __attribute__((always_inline)) hz6_u8 hz6_exp_to_srgb_lut(
    hz6_u32 hq, const hz6_u8 *exp_min, const hz6_u16 *hmax_row)
{
    hz6_u32 v = (hz6_u32)exp_min[hq >> 3];
    v += (hq > (hz6_u32)hmax_row[v]);
    v += (hq > (hz6_u32)hmax_row[v]);
    return (hz6_u8)v;
}

static inline __attribute__((always_inline)) hz6_u32 hz6_eval_driver_inl(
    hz6_u32 drv_q16, hz6_u32 knee_lo, hz6_u32 slope_cont,
    hz6_u32 knee_hi, hz6_u32 inv_span_hi, hz6_u32 bquad_hi,
    hz6_u32 knee_sup, hz6_u32 sup_boost, hz6_u32 *sup_out)
{
    hz6_u32 cont = (drv_q16 > knee_lo) ? (((drv_q16 - knee_lo) * slope_cont + 32768U) >> 16) : 0U;
    hz6_u32 extra = 0U;
    if (drv_q16 > knee_hi) {
        hz6_u32 t = ((drv_q16 - knee_hi) * inv_span_hi) >> 16;
        hz6_u32 quad = (t * t) >> 10;
        hz6_u32 boost = (quad * bquad_hi) >> 10;
        if (boost > 65535U) boost = 65535U;
        extra = (boost * drv_q16 + 32768U) >> 16;
    }
    hz6_u32 sup = 0U;
    if (sup_out && drv_q16 > knee_sup && sup_boost > 0U) {
        hz6_u32 u = (knee_sup == 53000U)
                        ? (hz6_u32)(((hz6_u64)(drv_q16 - 53000U) * 87708331ULL) >> 32)
                        : (((drv_q16 - knee_sup) * 256U) / (65535U - knee_sup + 1U));
        if (u > 256U) u = 256U;
        hz6_u32 u3 = (u * u * u) >> 16;
        sup = (u3 * sup_boost) >> 8;
        if (sup > 520000U) sup = 520000U;
    }
    if (sup_out) *sup_out = sup;
    hz6_u32 base = cont + extra;
    return (base > 520000U) ? 520000U : base;
}

static hz6_u32 HZ6_COLD_PA hz6_eval_driver(
    hz6_u32 drv_q16, hz6_u32 knee_lo, hz6_u32 slope_cont,
    hz6_u32 knee_hi, hz6_u32 inv_span_hi, hz6_u32 bquad_hi,
    hz6_u32 knee_sup, hz6_u32 sup_boost, hz6_u32 *sup_out)
{
    return hz6_eval_driver_inl(drv_q16, knee_lo, slope_cont, knee_hi, inv_span_hi,
                               bquad_hi, knee_sup, sup_boost, sup_out);
}

#if HZ6_NEON
static const hz6_u8 _Alignas(8) k_s1_bmask[8] HZ6_RO = { 1U, 2U, 4U, 8U, 16U, 32U, 64U, 128U };
#endif

static inline void HZ6_FN hz6_s1_min_knees(
    const Hz6S1Cfg *cfg, hz6_u32 *min_r_out, hz6_u32 *min_g_out)
{
    hz6_u32 mr = cfg->knee_lo_r;
    if (cfg->knee_hi_r < mr) mr = cfg->knee_hi_r;
    if (cfg->knee_sup_r < mr) mr = cfg->knee_sup_r;
    *min_r_out = mr;
    *min_g_out = (cfg->knee_hi_g < cfg->knee_lo_g) ? cfg->knee_hi_g : cfg->knee_lo_g;
}

HZ6_LINK void HZ6_NOINL hz6_s1_accum_row_v6(
    const hz6_u8 *y_row, const hz6_u8 *c_row,
    hz6_u32 width, hz6_u32 block_size, hz6_u32 gw, hz6_u32 gw1,
    const Hz6S1Cfg *cfg,
    hz6_u32 *acc_r, hz6_u16 *max_r, hz6_u16 *hicnt_r,
    hz6_u32 *acc_sup, hz6_u32 *acc_g, hz6_u32 *acc_y)
{
    hz6_u32 gx = 0U, b_rem = block_size;
    hz6_u32 x = 0U;
    hz6_u32 min_r, min_g;
    hz6_s1_min_knees(cfg, &min_r, &min_g);
    hz6_u32 min_r_s1 = (min_r < 47999U) ? min_r : 47999U;

    const hz6_u32 slope_r  = cfg->slope_cont_r;
    const hz6_u32 slope_g  = cfg->slope_cont_g;
    const hz6_u32 linear_200_ok =
        (min_r == cfg->knee_lo_r && min_g == cfg->knee_lo_g &&
         cfg->knee_hi_r >= 37852U && cfg->knee_sup_r >= 37852U &&
         cfg->knee_hi_g >= 37852U &&
         slope_r <= 520000U && slope_g <= 520000U) ? 1U : 0U;
    (void)linear_200_ok;

#if HZ6_NEON
    hz6_u32 prev_rgb = 0xFFFFFFFFU;
    hz6_u32 prev_wnz = 0U, prev_fr = 0U, prev_supr = 0U, prev_fg = 0U, prev_hi = 0U;

    for (; x + 16U <= width; x += 16U) {
        uint8x16_t vy8 = hz6_ld1_u8(y_row + x);
        uint16x8_t yp  = vpaddlq_u8(vy8);
        uint32x4_t yp4 = vpaddlq_u16(yp);
        uint64x2_t yp2 = vpaddlq_u32(yp4);
        hz6_u32 tot_y  = (hz6_u32)(vgetq_lane_u64(yp2, 0) + vgetq_lane_u64(yp2, 1));

        /* Vectorized acc_y accumulation (0-diff exact for all block_size >= 1, 0 helpers, 0 Q-spills) */
        hz6_u32 rem1 = b_rem + ((gx & 1U) ? 0U : block_size);
        hz6_u32 gx1_cur = gx >> 1;
        if (rem1 >= 16U) {
            if (gx1_cur < gw1) acc_y[gx1_cur] += tot_y;
        } else if (block_size == 4U && rem1 == 8U) {
            if (gx1_cur < gw1)      acc_y[gx1_cur]      += vgetq_lane_u32(yp4, 0) + vgetq_lane_u32(yp4, 1);
            if (gx1_cur + 1U < gw1) acc_y[gx1_cur + 1U] += vgetq_lane_u32(yp4, 2) + vgetq_lane_u32(yp4, 3);
        } else if (block_size >= 8U) {
            hz6_u32 s0 = 0U;
            if (rem1 <= 8U) {
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 k = 0U; k < rem1; ++k) s0 += y_row[x + k];
            } else {
                hz6_u32 s1 = 0U;
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 k = rem1; k < 16U; ++k) s1 += y_row[x + k];
                s0 = tot_y - s1;
            }
            if (gx1_cur < gw1) acc_y[gx1_cur] += s0;
            if (gx1_cur + 1U < gw1) acc_y[gx1_cur + 1U] += (tot_y - s0);
        } else if ((rem1 & 1U) == 0U) {
            hz6_u16 _Alignas(16) ys2[8];
            hz6_st1_u16_s(ys2, yp);
            hz6_u32 rp = rem1 >> 1;
            hz6_u32 g1 = gx1_cur;
            hz6_u32 q = 0U;
            while (q < 8U) {
                hz6_u32 take = (8U - q < rp) ? (8U - q) : rp;
                if (g1 < gw1) {
                    hz6_u32 s = 0U;
#if defined(__clang__)
                    #pragma clang loop vectorize(disable) unroll(disable)
#endif
                    for (hz6_u32 i = 0U; i < take; ++i) s += ys2[q + i];
                    acc_y[g1] += s;
                }
                q += take;
                if (take == rp) { ++g1; rp = block_size; }
            }
        } else {
            hz6_u32 tg = gx, tr = b_rem;
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (hz6_u32 k = 0U; k < 16U; ++k) {
                hz6_u32 tg1 = tg >> 1;
                if (tg1 < gw1) acc_y[tg1] += y_row[x + k];
                if (--tr == 0U) { ++tg; tr = block_size; }
            }
        }

        uint8x16_t vc8 = hz6_ld1_u8(c_row + x);
        {
            uint8x16_t duv = vabdq_u8(vc8, vdupq_n_u8(128U));
            uint8x16_t dp  = vmaxq_u8(duv, vrev16q_u8(duv));
            uint8x16_t ub  = vqaddq_u8(vy8, vqaddq_u8(dp, vshrq_n_u8(vqaddq_u8(dp, vdupq_n_u8(1U)), 1)));
            if (!hz6_nz_q128(vreinterpretq_u64_u8(vcgeq_u8(ub, vdupq_n_u8(89U))))) {
                if (b_rem > 16U) {
                    b_rem -= 16U;
                } else {
                    hz6_u32 adv = 16U - b_rem;
                    ++gx;
                    if (__builtin_expect(adv < block_size, 1)) {
                        b_rem = block_size - adv;
                    } else {
                        hz6_u32 q = (block_size == 5U) ? ((adv * 205U) >> 10) : (adv / block_size);
                        gx += q;
                        b_rem = block_size - (adv - q * block_size);
                    }
                }
                continue;
            }
        }

        const int16x4_t  v359    = vdup_n_s16(359);
        const int16x4_t  v88     = vdup_n_s16(88);
        const int16x4_t  v183    = vdup_n_s16(183);
        const int16x4_t  v454    = vdup_n_s16(454);
        const int32x4_t  v128_32 = vdupq_n_s32(128);
        const int16x8_t  v128    = vdupq_n_s16(128);
        const uint8x16_t v89     = vdupq_n_u8(89U);
        uint8x16x2_t vcc = vuzpq_u8(vc8, vc8);
        uint8x8_t cb8_u = vget_low_u8(vcc.val[0]);
        uint8x8_t cr8_u = vget_low_u8(vcc.val[1]);

        int16x8_t cb = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(cb8_u)), v128);
        int16x8_t cr = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(cr8_u)), v128);

        int16x8_t dr8 = vcombine_s16(
            vshrn_n_s32(vmlal_s16(v128_32, vget_low_s16(cr), v359), 8),
            vshrn_n_s32(vmlal_s16(v128_32, vget_high_s16(cr), v359), 8));
        int16x8_t dg8 = vnegq_s16(vcombine_s16(
            vshrn_n_s32(vmlal_s16(vmlal_s16(v128_32, vget_low_s16(cb), v88), vget_low_s16(cr), v183), 8),
            vshrn_n_s32(vmlal_s16(vmlal_s16(v128_32, vget_high_s16(cb), v88), vget_high_s16(cr), v183), 8)));

        int16x8x2_t drp = vzipq_s16(dr8, dr8);
        int16x8x2_t dgp = vzipq_s16(dg8, dg8);
        int16x8_t ylo = vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(vy8)));
        int16x8_t yhi = vreinterpretq_s16_u16(vmovl_u8(vget_high_u8(vy8)));

        uint8x16_t vr = vcombine_u8(vqmovun_s16(vaddq_s16(ylo, drp.val[0])),
                                    vqmovun_s16(vaddq_s16(yhi, drp.val[1])));
        uint8x16_t vg = vcombine_u8(vqmovun_s16(vaddq_s16(ylo, dgp.val[0])),
                                    vqmovun_s16(vaddq_s16(yhi, dgp.val[1])));

        uint8x16_t vact = vcgeq_u8(vmaxq_u8(vr, vg), v89);
        hz6_u64 mask64 = vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(vreinterpretq_u16_u8(vact), 4)), 0)
                       & UINT64_C(0x1111111111111111);
        if (mask64 != 0ULL) {
            int16x8_t db8 = vcombine_s16(
                vshrn_n_s32(vmlal_s16(v128_32, vget_low_s16(cb), v454), 8),
                vshrn_n_s32(vmlal_s16(v128_32, vget_high_s16(cb), v454), 8));
            int16x8x2_t dbp = vzipq_s16(db8, db8);
            uint8x16_t vb = vcombine_u8(vqmovun_s16(vaddq_s16(ylo, dbp.val[0])),
                                        vqmovun_s16(vaddq_s16(yhi, dbp.val[1])));

            hz6_u8 _Alignas(16) rb[16], gb[16], bb[16];
            hz6_st1_u8(rb, vr);
            hz6_st1_u8(gb, vg);
            hz6_st1_u8(bb, vb);

            while (mask64 != 0ULL) {
                hz6_u32 k = (hz6_u32)__builtin_ctzll(mask64) >> 2;
                mask64 &= mask64 - 1ULL;
                hz6_u32 r8 = rb[k], g8 = gb[k], b8 = bb[k];
                hz6_u32 rgb24 = (r8 << 16) | (g8 << 8) | b8;
                hz6_u32 wnz, fr, sup_r, fg, hi_inc;

                if (rgb24 == prev_rgb) {
                    wnz = prev_wnz;
                    fr = prev_fr;
                    sup_r = prev_supr;
                    fg = prev_fg;
                    hi_inc = prev_hi;
                } else {
                    hz6_u32 lr = g_v6_srgb_to_lin_q16[r8];
                    hz6_u32 lg = g_v6_srgb_to_lin_q16[g8];
                    hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
                    hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
                    wnz = 0U; fr = 0U; sup_r = 0U; fg = 0U; hi_inc = 0U;
                    if (l_red_drv > min_r_s1 || l_grn_drv > min_g) {
                        hz6_u32 warm_q8 = 256U;
                        if (__builtin_expect(b8 > r8, 0)) {
                            hz6_u32 lb = g_v6_srgb_to_lin_q16[b8];
                            if (lr * 4U < lb * 3U) {
                                if (lb == 0U || lr * 64U < lb * 3U) {
                                    warm_q8 = 0U;
                                } else {
                                    hz6_u32 t = (lr * 256U) / lb;
                                    warm_q8 = (t * t + 128U) >> 8;
                                }
                            }
                        }
                        if (warm_q8 > 0U) {
                            wnz = 1U;
                            if (__builtin_expect(r8 <= 200U && g8 <= 200U && linear_200_ok, 1)) {
                                fr = (l_red_drv > min_r) ? (((l_red_drv - min_r) * slope_r + 32768U) >> 16) : 0U;
                                fg = (l_grn_drv > min_g) ? (((l_grn_drv - min_g) * slope_g + 32768U) >> 16) : 0U;
                            } else {
                                hi_inc = (l_red_drv >= 48000U) ? 1U : 0U;
                                if (l_red_drv > min_r) {
                                    fr = hz6_eval_driver(l_red_drv, cfg->knee_lo_r, cfg->slope_cont_r,
                                                         cfg->knee_hi_r, cfg->inv_span_hi_r, cfg->bquad_hi_r,
                                                         cfg->knee_sup_r, cfg->sup_boost_r, &sup_r);
                                }
                                if (l_grn_drv > min_g) {
                                    fg = hz6_eval_driver(l_grn_drv, cfg->knee_lo_g, cfg->slope_cont_g,
                                                         cfg->knee_hi_g, cfg->inv_span_hi_g, cfg->bquad_hi_g,
                                                         65535U, 0U, (hz6_u32 *)0);
                                }
                            }
                            if (__builtin_expect(warm_q8 < 256U, 0)) {
                                fr = (fr * warm_q8 + 128U) >> 8;
                                sup_r = (sup_r * warm_q8 + 128U) >> 8;
                                fg = (fg * warm_q8 + 128U) >> 8;
                            }
                        }
                    }
                    prev_rgb = rgb24;
                    prev_wnz = wnz;
                    prev_fr = fr;
                    prev_supr = sup_r;
                    prev_fg = fg;
                    prev_hi = hi_inc;
                }

                if (wnz) {
                    hz6_u32 gx_k;
                    if (k < b_rem) {
                        gx_k = gx;
                    } else {
                        hz6_u32 dk = k - b_rem;
                        hz6_u32 dq = (__builtin_expect(dk < block_size, 1)) ? 0U
                                   : ((block_size == 5U) ? ((dk * 205U) >> 10) : (dk / block_size));
                        gx_k = gx + 1U + dq;
                    }
                    hz6_u32 gx1_k = gx_k >> 1;
                    if (gx_k < gw) {
                        acc_r[gx_k] += fr;
                        hz6_u32 tot_q12 = (fr + sup_r) >> 4;
                        if (tot_q12 > 65535U) tot_q12 = 65535U;
                        if ((hz6_u16)tot_q12 > max_r[gx_k]) max_r[gx_k] = (hz6_u16)tot_q12;
                        if (hi_inc) hicnt_r[gx_k]++;
                    }
                    if (gx1_k < gw1) {
                        acc_sup[gx1_k] += sup_r;
                        acc_g[gx1_k] += fg;
                    }
                }
            }
        }

        if (b_rem > 16U) {
            b_rem -= 16U;
        } else {
            hz6_u32 adv = 16U - b_rem;
            ++gx;
            if (__builtin_expect(adv < block_size, 1)) {
                b_rem = block_size - adv;
            } else {
                hz6_u32 q = (block_size == 5U) ? ((adv * 205U) >> 10) : (adv / block_size);
                gx += q;
                b_rem = block_size - (adv - q * block_size);
            }
        }
    }
#endif

#if defined(__clang__)
    #pragma clang loop vectorize(disable) unroll(disable)
#endif
    for (; x < width; x += 2U) {
        hz6_s32 cb = (hz6_s32)c_row[x] - 128;
        hz6_s32 cr = (hz6_s32)c_row[x + 1U] - 128;
        hz6_s32 dr = (359 * cr + 128) >> 8;
        hz6_s32 dg = -((88 * cb + 183 * cr + 128) >> 8);
        hz6_s32 db = (454 * cb + 128) >> 8;

#if defined(__clang__)
        #pragma clang loop vectorize(disable) unroll(disable)
#endif
        for (hz6_u32 k = 0U; k < 2U; ++k) {
            hz6_s32 Y = (hz6_s32)y_row[x + k];
            hz6_u8 r8 = hz6_clamp_u8(Y + dr);
            hz6_u8 g8 = hz6_clamp_u8(Y + dg);
            hz6_u8 b8 = hz6_clamp_u8(Y + db);
            hz6_u32 gx1 = gx >> 1;
            if (gx1 < gw1) acc_y[gx1] += (hz6_u32)Y;
            if (r8 >= 89U || g8 >= 89U) {
                hz6_u32 lr = g_v6_srgb_to_lin_q16[r8];
                hz6_u32 lg = g_v6_srgb_to_lin_q16[g8];
                hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
                hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
                if (l_red_drv > min_r_s1 || l_grn_drv > min_g) {
                    hz6_u32 lb = g_v6_srgb_to_lin_q16[b8];
                    hz6_u32 warm_q8 = 256U;
                    if (lr * 4U < lb * 3U) {
                        if (lb == 0U || lr * 64U < lb * 3U) {
                            warm_q8 = 0U;
                        } else {
                            hz6_u32 t = (lr * 256U) / lb;
                            warm_q8 = (t * t + 128U) >> 8;
                        }
                    }
                    if (warm_q8 > 0U) {
                        hz6_u32 sup_r = 0U;
                        hz6_u32 fr = (l_red_drv > min_r)
                            ? hz6_eval_driver(l_red_drv, cfg->knee_lo_r, cfg->slope_cont_r,
                                              cfg->knee_hi_r, cfg->inv_span_hi_r, cfg->bquad_hi_r,
                                              cfg->knee_sup_r, cfg->sup_boost_r, &sup_r)
                            : 0U;
                        hz6_u32 fg = (l_grn_drv > min_g)
                            ? hz6_eval_driver(l_grn_drv, cfg->knee_lo_g, cfg->slope_cont_g,
                                              cfg->knee_hi_g, cfg->inv_span_hi_g, cfg->bquad_hi_g,
                                              65535U, 0U, (hz6_u32 *)0)
                            : 0U;
                        if (warm_q8 < 256U) {
                            fr = (fr * warm_q8 + 128U) >> 8;
                            sup_r = (sup_r * warm_q8 + 128U) >> 8;
                            fg = (fg * warm_q8 + 128U) >> 8;
                        }
                        if (gx < gw) {
                            acc_r[gx] += fr;
                            hz6_u32 tot_q12 = (fr + sup_r) >> 4;
                            if (tot_q12 > 65535U) tot_q12 = 65535U;
                            if ((hz6_u16)tot_q12 > max_r[gx]) max_r[gx] = (hz6_u16)tot_q12;
                            if (l_red_drv >= 48000U) hicnt_r[gx]++;
                        }
                        if (gx1 < gw1) {
                            acc_sup[gx1] += sup_r;
                            acc_g[gx1] += fg;
                        }
                    }
                }
            }
            if (--b_rem == 0U) {
                ++gx;
                b_rem = block_size;
            }
        }
    }
}

HZ6_LINK void HZ6_MENU_NOINL hz6_ds2x_u16_v6(
    const hz6_u16 *src, hz6_u32 sw, hz6_u32 sh, hz6_u32 sstride,
    hz6_u16 *dst, hz6_u32 dw, hz6_u32 dh, hz6_u32 dstride)
{
    for (hz6_u32 y = 0U; y < dh; ++y) {
        hz6_u32 y0 = y * 2U;
        hz6_u32 y1 = (y0 + 1U < sh) ? (y0 + 1U) : y0;
        const hz6_u16 *r0 = src + (hz6_usize)y0 * sstride;
        const hz6_u16 *r1 = src + (hz6_usize)y1 * sstride;
        hz6_u16 *dr = dst + (hz6_usize)y * dstride;
        hz6_u32 x = 0U;
#if HZ6_NEON
        for (; x + 8U <= dw && (x * 2U + 16U) <= sw; x += 8U) {
            uint16x8x2_t a = vuzpq_u16(hz6_ld1_u16(r0 + x * 2U), hz6_ld1_u16(r0 + x * 2U + 8U));
            uint16x8x2_t b = vuzpq_u16(hz6_ld1_u16(r1 + x * 2U), hz6_ld1_u16(r1 + x * 2U + 8U));
            uint32x4_t lo = vaddq_u32(vaddl_u16(vget_low_u16(a.val[0]), vget_low_u16(a.val[1])),
                                      vaddl_u16(vget_low_u16(b.val[0]), vget_low_u16(b.val[1])));
            uint32x4_t hi = vaddq_u32(vaddl_u16(vget_high_u16(a.val[0]), vget_high_u16(a.val[1])),
                                      vaddl_u16(vget_high_u16(b.val[0]), vget_high_u16(b.val[1])));
            uint16x8_t avg = vcombine_u16(HZ6_RSHRN_U32(lo, 2), HZ6_RSHRN_U32(hi, 2));
            hz6_st1_u16(dr + x, avg);
        }
#endif
        for (; x < dw; ++x) {
            hz6_u32 x0 = x * 2U;
            hz6_u32 x1 = (x0 + 1U < sw) ? (x0 + 1U) : x0;
            dr[x] = (hz6_u16)(((hz6_u32)r0[x0] + r0[x1] + r1[x0] + r1[x1] + 2U) >> 2);
        }
        for (hz6_u32 p = dw; p < dstride; ++p) dr[p] = dr[dw - 1U];
    }
}

HZ6_LINK void HZ6_NOINL hz6_box_blur_3pass_v6(
    hz6_u16 *grid, hz6_u16 *tmp_row,
    hz6_u32 w, hz6_u32 h, hz6_u32 stride, hz6_u32 rad)
{
    if (rad == 0U || w == 0U || h == 0U) return;
    hz6_u32 win = 2U * rad + 1U;
    hz6_u64 inv_q16 = (65536ULL + (win >> 1)) / win;
    const hz6_u32 inv32 = (hz6_u32)inv_q16;
    (void)inv32;

#if defined(__clang__)
    #pragma clang loop vectorize(disable) unroll(disable)
#endif
    for (int pass = 0; pass < 3; ++pass) {
        for (hz6_u32 y = 0U; y < h; ++y) {
            hz6_u16 *row = grid + (hz6_usize)y * stride;
            hz6_u32 acc = 0U;
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (hz6_s32 dx = -(hz6_s32)rad; dx <= (hz6_s32)rad; ++dx) {
                hz6_s32 sx = dx < 0 ? 0 : (dx >= (hz6_s32)w ? (hz6_s32)w - 1 : dx);
                acc += row[sx];
            }
            tmp_row[0] = (hz6_u16)(((hz6_u64)acc * inv_q16 + 32768ULL) >> 16);
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (hz6_u32 x = 1U; x < w; ++x) {
                hz6_s32 x_sub = (hz6_s32)x - 1 - (hz6_s32)rad;
                hz6_s32 x_add = (hz6_s32)x + (hz6_s32)rad;
                if (x_sub < 0) x_sub = 0;
                if (x_add >= (hz6_s32)w) x_add = (hz6_s32)w - 1;
                acc = acc + row[x_add] - row[x_sub];
                tmp_row[x] = (hz6_u16)(((hz6_u64)acc * inv_q16 + 32768ULL) >> 16);
            }
            hz6_u32 cx = 0U;
#if HZ6_NEON
            for (; cx + 8U <= w; cx += 8U) {
                hz6_st1_u16(row + cx, hz6_ld1_u16(tmp_row + cx));
            }
#endif
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (; cx < w; ++cx) row[cx] = tmp_row[cx];
        }

        hz6_u32 x = 0U;
#if HZ6_NEON
        if (rad == 1U && h >= 2U) {
            const uint32x4_t vhalf32 = vdupq_n_u32(32768U);
            for (; x + 8U <= w; x += 8U) {
                uint16x8_t vp = hz6_ld1_u16(grid + x);
                uint16x8_t vc = vp;
                for (hz6_u32 y = 0U; y < h; ++y) {
                    uint16x8_t vn = (y + 1U < h) ? hz6_ld1_u16(grid + (hz6_usize)(y + 1U) * stride + x) : vc;
                    uint32x4_t slo = vaddw_u16(vaddl_u16(vget_low_u16(vp),  vget_low_u16(vc)),  vget_low_u16(vn));
                    uint32x4_t shi = vaddw_u16(vaddl_u16(vget_high_u16(vp), vget_high_u16(vc)), vget_high_u16(vn));
                    hz6_st1_u16(grid + (hz6_usize)y * stride + x, vcombine_u16(
                        vshrn_n_u32(vaddq_u32(vmulq_n_u32(slo, inv32), vhalf32), 16),
                        vshrn_n_u32(vaddq_u32(vmulq_n_u32(shi, inv32), vhalf32), 16)));
                    vp = vc;
                    vc = vn;
                }
            }
        } else if (rad == 2U && h >= 3U) {
            const uint32x4_t vhalf32 = vdupq_n_u32(32768U);
            for (; x + 8U <= w; x += 8U) {
                uint16x8_t vm2 = hz6_ld1_u16(grid + x);
                uint16x8_t vm1 = vm2, v0 = vm2;
                uint16x8_t vp1 = hz6_ld1_u16(grid + stride + x);
                for (hz6_u32 y = 0U; y < h; ++y) {
                    uint16x8_t vp2 = (y + 2U < h) ? hz6_ld1_u16(grid + (hz6_usize)(y + 2U) * stride + x) : vp1;
                    uint32x4_t slo = vaddq_u32(vaddw_u16(vaddl_u16(vget_low_u16(vm2),  vget_low_u16(vm1)),  vget_low_u16(v0)),
                                               vaddl_u16(vget_low_u16(vp1),  vget_low_u16(vp2)));
                    uint32x4_t shi = vaddq_u32(vaddw_u16(vaddl_u16(vget_high_u16(vm2), vget_high_u16(vm1)), vget_high_u16(v0)),
                                               vaddl_u16(vget_high_u16(vp1), vget_high_u16(vp2)));
                    hz6_st1_u16(grid + (hz6_usize)y * stride + x, vcombine_u16(
                        vshrn_n_u32(vaddq_u32(vmulq_n_u32(slo, inv32), vhalf32), 16),
                        vshrn_n_u32(vaddq_u32(vmulq_n_u32(shi, inv32), vhalf32), 16)));
                    vm2 = vm1; vm1 = v0; v0 = vp1; vp1 = vp2;
                }
            }
        } else if (rad == 3U && h >= 4U) {
            const uint32x4_t vhalf32 = vdupq_n_u32(32768U);
            hz6_u16 _Alignas(16) ring4[4][8];
            for (; x + 8U <= w; x += 8U) {
                uint32x4_t acc_lo = vdupq_n_u32(0U), acc_hi = vdupq_n_u32(0U);
                for (hz6_s32 dy = -3; dy <= 3; ++dy) {
                    hz6_s32 sy = dy < 0 ? 0 : (dy >= (hz6_s32)h ? (hz6_s32)h - 1 : dy);
                    uint16x8_t v0 = hz6_ld1_u16(grid + (hz6_usize)sy * stride + x);
                    acc_lo = vaddw_u16(acc_lo, vget_low_u16(v0));
                    acc_hi = vaddw_u16(acc_hi, vget_high_u16(v0));
                }
                hz6_st1_u16_s(ring4[0], vcombine_u16(
                    vshrn_n_u32(vaddq_u32(vmulq_n_u32(acc_lo, inv32), vhalf32), 16),
                    vshrn_n_u32(vaddq_u32(vmulq_n_u32(acc_hi, inv32), vhalf32), 16)));
                for (hz6_u32 y = 1U; y < h; ++y) {
                    hz6_s32 y_sub = (hz6_s32)y - 4;
                    hz6_s32 y_add = (hz6_s32)y + 3;
                    if (y_sub < 0) y_sub = 0;
                    if (y_add >= (hz6_s32)h) y_add = (hz6_s32)h - 1;
                    uint16x8_t va = hz6_ld1_u16(grid + (hz6_usize)y_add * stride + x);
                    uint16x8_t vs = hz6_ld1_u16(grid + (hz6_usize)y_sub * stride + x);
                    acc_lo = vsubw_u16(vaddw_u16(acc_lo, vget_low_u16(va)), vget_low_u16(vs));
                    acc_hi = vsubw_u16(vaddw_u16(acc_hi, vget_high_u16(va)), vget_high_u16(vs));
                    uint16x8_t r8 = vcombine_u16(
                        vshrn_n_u32(vaddq_u32(vmulq_n_u32(acc_lo, inv32), vhalf32), 16),
                        vshrn_n_u32(vaddq_u32(vmulq_n_u32(acc_hi, inv32), vhalf32), 16));
                    if (y >= 4U) {
                        hz6_u32 wy = y - 4U;
                        hz6_st1_u16(grid + (hz6_usize)wy * stride + x, hz6_ld1_u16_s(ring4[wy & 3U]));
                    }
                    hz6_st1_u16_s(ring4[y & 3U], r8);
                }
                for (hz6_u32 yf = h - 4U; yf < h; ++yf) {
                    hz6_st1_u16(grid + (hz6_usize)yf * stride + x, hz6_ld1_u16_s(ring4[yf & 3U]));
                }
            }
        }
#endif
#if defined(__clang__)
        #pragma clang loop vectorize(disable) unroll(disable)
#endif
        for (; x < w; ++x) {
            hz6_u32 acc = 0U;
            for (hz6_s32 dy = -(hz6_s32)rad; dy <= (hz6_s32)rad; ++dy) {
                hz6_s32 sy = dy < 0 ? 0 : (dy >= (hz6_s32)h ? (hz6_s32)h - 1 : dy);
                acc += grid[(hz6_usize)sy * stride + x];
            }
            tmp_row[0] = (hz6_u16)(((hz6_u64)acc * inv_q16 + 32768ULL) >> 16);
            for (hz6_u32 y = 1U; y < h; ++y) {
                hz6_s32 y_sub = (hz6_s32)y - 1 - (hz6_s32)rad;
                hz6_s32 y_add = (hz6_s32)y + (hz6_s32)rad;
                if (y_sub < 0) y_sub = 0;
                if (y_add >= (hz6_s32)h) y_add = (hz6_s32)h - 1;
                acc = acc + grid[(hz6_usize)y_add * stride + x] - grid[(hz6_usize)y_sub * stride + x];
                tmp_row[y] = (hz6_u16)(((hz6_u64)acc * inv_q16 + 32768ULL) >> 16);
            }
            for (hz6_u32 y = 0U; y < h; ++y) {
                grid[(hz6_usize)y * stride + x] = tmp_row[y];
            }
        }
    }
}

HZ6_LINK void HZ6_NOINL hz6_box_blur_u8_1pass_v6(
    hz6_u8 *grid, hz6_u16 *tmp_row,
    hz6_u32 w, hz6_u32 h, hz6_u32 stride, hz6_u32 rad)
{
    if (rad == 0U || w == 0U || h == 0U) return;
    hz6_u32 win = 2U * rad + 1U;
    hz6_u32 inv_q16 = (65536U + (win >> 1)) / win;
#if defined(__clang__)
    #pragma clang loop vectorize(disable) unroll(disable)
#endif
    for (hz6_u32 y = 0U; y < h; ++y) {
        hz6_u8 *row = grid + (hz6_usize)y * stride;
        hz6_u32 acc = 0U;
        for (hz6_s32 dx = -(hz6_s32)rad; dx <= (hz6_s32)rad; ++dx) {
            hz6_s32 sx = dx < 0 ? 0 : (dx >= (hz6_s32)w ? (hz6_s32)w - 1 : dx);
            acc += row[sx];
        }
        tmp_row[0] = (hz6_u16)((acc * inv_q16 + 32768U) >> 16);
        for (hz6_u32 x = 1U; x < w; ++x) {
            hz6_s32 x_sub = (hz6_s32)x - 1 - (hz6_s32)rad;
            hz6_s32 x_add = (hz6_s32)x + (hz6_s32)rad;
            if (x_sub < 0) x_sub = 0;
            if (x_add >= (hz6_s32)w) x_add = (hz6_s32)w - 1;
            acc = acc + row[x_add] - row[x_sub];
            tmp_row[x] = (hz6_u16)((acc * inv_q16 + 32768U) >> 16);
        }
        for (hz6_u32 x = 0U; x < w; ++x) row[x] = (hz6_u8)tmp_row[x];
    }
#if defined(__clang__)
    #pragma clang loop vectorize(disable) unroll(disable)
#endif
    for (hz6_u32 x = 0U; x < w; ++x) {
        hz6_u32 acc = 0U;
        for (hz6_s32 dy = -(hz6_s32)rad; dy <= (hz6_s32)rad; ++dy) {
            hz6_s32 sy = dy < 0 ? 0 : (dy >= (hz6_s32)h ? (hz6_s32)h - 1 : dy);
            acc += grid[(hz6_usize)sy * stride + x];
        }
        tmp_row[0] = (hz6_u16)((acc * inv_q16 + 32768U) >> 16);
        for (hz6_u32 y = 1U; y < h; ++y) {
            hz6_s32 y_sub = (hz6_s32)y - 1 - (hz6_s32)rad;
            hz6_s32 y_add = (hz6_s32)y + (hz6_s32)rad;
            if (y_sub < 0) y_sub = 0;
            if (y_add >= (hz6_s32)h) y_add = (hz6_s32)h - 1;
            acc = acc + grid[(hz6_usize)y_add * stride + x] - grid[(hz6_usize)y_sub * stride + x];
            tmp_row[y] = (hz6_u16)((acc * inv_q16 + 32768U) >> 16);
        }
        for (hz6_u32 y = 0U; y < h; ++y) {
            grid[(hz6_usize)y * stride + x] = (hz6_u8)tmp_row[y];
        }
    }
}

static inline hz6_u32 HZ6_FN hz6_bilerp_pt(
    const hz6_u16 *ra, const hz6_u16 *rb, hz6_u32 fy,
    hz6_u16 i0, hz6_u32 f0, hz6_u32 gmax)
{
    hz6_u16 i1 = ((hz6_u32)i0 + 1U < gmax) ? (hz6_u16)(i0 + 1U) : i0;
    hz6_u32 sa = ((256U - f0) * (hz6_u32)ra[i0] + f0 * (hz6_u32)ra[i1] + 128U) >> 8;
    hz6_u32 sb = ((256U - f0) * (hz6_u32)rb[i0] + f0 * (hz6_u32)rb[i1] + 128U) >> 8;
    return ((256U - fy) * sa + fy * sb + 128U) >> 8;
}

HZ6_LINK void HZ6_NOINL hz6_mix_4scale_tir_row_v6(
    hz6_u16 *row0,
    const hz6_u16 *r1a, const hz6_u16 *r1b, hz6_u32 fy1,
    const hz6_u16 *r2a, const hz6_u16 *r2b, hz6_u32 fy2,
    const hz6_u16 *r3a, const hz6_u16 *r3b, hz6_u32 fy3,
    const hz6_u16 *gx1, const hz6_u8 *fx1, hz6_u32 gw1,
    const hz6_u16 *gx2, const hz6_u8 *fx2, hz6_u32 gw2,
    const hz6_u16 *gx3, const hz6_u8 *fx3, hz6_u32 gw3,
    hz6_u32 gw, const hz6_u8 w_scales[4], hz6_u32 w_tir_q8, hz6_u32 kg_q12)
{
    hz6_u32 x = 0U;
    hz6_u32 w0 = w_scales[0], w1 = w_scales[1], w2 = w_scales[2], w3 = w_scales[3];
#if HZ6_NEON
    uint32x4_t half8  = vdupq_n_u32(128U);
    uint32x4_t half12 = vdupq_n_u32(2048U);
    for (; x + 8U <= gw; x += 8U) {
        hz6_u16 _Alignas(16) s1a[8], s2a[8], s3a[8];
        for (hz6_u32 k = 0U; k < 8U; ++k) {
            hz6_u32 xx = x + k;
            s1a[k] = (hz6_u16)hz6_bilerp_pt(r1a, r1b, fy1, gx1[xx], fx1[xx], gw1);
            s2a[k] = (hz6_u16)hz6_bilerp_pt(r2a, r2b, fy2, gx2[xx], fx2[xx], gw2);
            s3a[k] = (hz6_u16)hz6_bilerp_pt(r3a, r3b, fy3, gx3[xx], fx3[xx], gw3);
        }
        uint16x8_t vs0 = hz6_ld1_u16(row0 + x);
        uint16x8_t vs1 = hz6_ld1_u16_s(s1a);
        uint16x8_t vs2 = hz6_ld1_u16_s(s2a);
        uint16x8_t vs3 = hz6_ld1_u16_s(s3a);
        uint32x4_t mlo = vaddq_u32(vmulq_n_u32(vmovl_u16(vget_low_u16(vs0)),  w0),
                                   vmulq_n_u32(vmovl_u16(vget_low_u16(vs1)),  w1));
        uint32x4_t mhi = vaddq_u32(vmulq_n_u32(vmovl_u16(vget_high_u16(vs0)), w0),
                                   vmulq_n_u32(vmovl_u16(vget_high_u16(vs1)), w1));
        mlo = vmlaq_n_u32(mlo, vmovl_u16(vget_low_u16(vs2)),  w2);
        mhi = vmlaq_n_u32(mhi, vmovl_u16(vget_high_u16(vs2)), w2);
        mlo = vmlaq_n_u32(mlo, vmovl_u16(vget_low_u16(vs3)),  w3);
        mhi = vmlaq_n_u32(mhi, vmovl_u16(vget_high_u16(vs3)), w3);
        mlo = vshrq_n_u32(vaddq_u32(mlo, half8), 8);
        mhi = vshrq_n_u32(vaddq_u32(mhi, half8), 8);

        uint16x8_t vtir = vqsubq_u16(vs1, vs0);
        uint32x4_t tlo = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vmovl_u16(vget_low_u16(vtir)),  w_tir_q8), half8), 8);
        uint32x4_t thi = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vmovl_u16(vget_high_u16(vtir)), w_tir_q8), half8), 8);

        uint32x4_t olo = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vaddq_u32(mlo, tlo), kg_q12), half12), 12);
        uint32x4_t ohi = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vaddq_u32(mhi, thi), kg_q12), half12), 12);

        hz6_st1_u16(row0 + x, vcombine_u16(vqmovn_u32(olo), vqmovn_u32(ohi)));
    }
#endif
    for (; x < gw; ++x) {
        hz6_u32 s0 = row0[x];
        hz6_u32 s1 = hz6_bilerp_pt(r1a, r1b, fy1, gx1[x], fx1[x], gw1);
        hz6_u32 s2 = hz6_bilerp_pt(r2a, r2b, fy2, gx2[x], fx2[x], gw2);
        hz6_u32 s3 = hz6_bilerp_pt(r3a, r3b, fy3, gx3[x], fx3[x], gw3);
        hz6_u32 mix = (w0 * s0 + w1 * s1 + w2 * s2 + w3 * s3 + 128U) >> 8;
        hz6_u32 tir = (s1 > s0) ? (((s1 - s0) * w_tir_q8 + 128U) >> 8) : 0U;
        hz6_u32 out = ((mix + tir) * kg_q12 + 2048U) >> 12;
        row0[x] = (hz6_u16)(out > 65535U ? 65535U : out);
    }
}

HZ6_LINK void HZ6_NOINL hz6_mix_2scale_g_row_v6(
    hz6_u16 *row1,
    const hz6_u16 *r2a, const hz6_u16 *r2b, hz6_u32 fy2,
    const hz6_u16 *gx2, const hz6_u8 *fx2, hz6_u32 gw2,
    hz6_u32 gw1, const hz6_u8 w_scales[2], hz6_u32 kg_q12)
{
    hz6_u32 x = 0U;
    hz6_u32 w0 = w_scales[0], w1 = w_scales[1];
#if HZ6_NEON
    uint32x4_t half8  = vdupq_n_u32(128U);
    uint32x4_t half12 = vdupq_n_u32(2048U);
    for (; x + 8U <= gw1; x += 8U) {
        hz6_u16 _Alignas(16) s2a[8];
        for (hz6_u32 k = 0U; k < 8U; ++k) {
            hz6_u32 xx = x + k;
            s2a[k] = (hz6_u16)hz6_bilerp_pt(r2a, r2b, fy2, gx2[xx], fx2[xx], gw2);
        }
        uint16x8_t vs1 = hz6_ld1_u16(row1 + x);
        uint16x8_t vs2 = hz6_ld1_u16_s(s2a);
        uint32x4_t mlo = vshrq_n_u32(vaddq_u32(
            vmlaq_n_u32(vmulq_n_u32(vmovl_u16(vget_low_u16(vs1)), w0), vmovl_u16(vget_low_u16(vs2)), w1), half8), 8);
        uint32x4_t mhi = vshrq_n_u32(vaddq_u32(
            vmlaq_n_u32(vmulq_n_u32(vmovl_u16(vget_high_u16(vs1)), w0), vmovl_u16(vget_high_u16(vs2)), w1), half8), 8);
        uint32x4_t olo = vshrq_n_u32(vaddq_u32(vmulq_n_u32(mlo, kg_q12), half12), 12);
        uint32x4_t ohi = vshrq_n_u32(vaddq_u32(vmulq_n_u32(mhi, kg_q12), half12), 12);
        hz6_st1_u16(row1 + x, vcombine_u16(vqmovn_u32(olo), vqmovn_u32(ohi)));
    }
#endif
    for (; x < gw1; ++x) {
        hz6_u32 s2 = hz6_bilerp_pt(r2a, r2b, fy2, gx2[x], fx2[x], gw2);
        hz6_u32 mix = (w0 * (hz6_u32)row1[x] + w1 * s2 + 128U) >> 8;
        hz6_u32 out = (mix * kg_q12 + 2048U) >> 12;
        row1[x] = (hz6_u16)(out > 65535U ? 65535U : out);
    }
}

static void HZ6_COLD_PA hz6_eval_amb_v6(
    hz6_u8 R, hz6_u8 G, hz6_u8 B,
    hz6_u32 min_r, hz6_u32 min_g,
    const Hz6CompCfg *cfg,
    hz6_u32 *amb_r_out, hz6_u32 *amb_g_out,
    hz6_u32 *lg_out, hz6_u32 *lb_out, hz6_u32 *l_cached_out)
{
    hz6_u32 lr = g_v6_srgb_to_lin_q16[R];
    hz6_u32 lg = g_v6_srgb_to_lin_q16[G];
    *amb_r_out = 0U;
    *amb_g_out = 0U;
    *lg_out = lg;
    *lb_out = 0U;
    *l_cached_out = 0U;

    hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
    hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
    if (l_red_drv <= min_r && l_grn_drv <= min_g) return;

    hz6_u32 lb = g_v6_srgb_to_lin_q16[B];
    *lb_out = lb;
    *l_cached_out = 1U;

    hz6_u32 warm_q8 = 256U;
    if (lr * 4U < lb * 3U) {
        if (lb == 0U || lr * 64U < lb * 3U) return;
        hz6_u32 t = (lr * 256U) / lb;
        warm_q8 = (t * t + 128U) >> 8;
        if (warm_q8 == 0U) return;
    }

    if (l_red_drv > min_r) {
        hz6_u32 sup_px = 0U;
        hz6_u32 fr_px = hz6_eval_driver_inl(l_red_drv, cfg->s1.knee_lo_r, cfg->s1.slope_cont_r,
                                            cfg->s1.knee_hi_r, cfg->s1.inv_span_hi_r, cfg->s1.bquad_hi_r,
                                            cfg->s1.knee_sup_r, cfg->s1.sup_boost_r, &sup_px);
        if (warm_q8 < 256U) {
            fr_px  = (fr_px  * warm_q8 + 128U) >> 8;
            sup_px = (sup_px * warm_q8 + 128U) >> 8;
        }
        hz6_u32 flat_tot_r = (fr_px + ((sup_px * 28U + 128U) >> 8)) >> 4;
        hz6_u32 amb_r = (flat_tot_r * cfg->k_r_q12 + 2048U) >> 12;
        *amb_r_out = (amb_r * cfg->comp_gain_q8 + 32U) >> 6;
    }
    if (l_grn_drv > min_g) {
        hz6_u32 fg_px = hz6_eval_driver_inl(l_grn_drv, cfg->s1.knee_lo_g, cfg->s1.slope_cont_g,
                                            cfg->s1.knee_hi_g, cfg->s1.inv_span_hi_g, cfg->s1.bquad_hi_g,
                                            65535U, 0U, (hz6_u32 *)0);
        if (warm_q8 < 256U) {
            fg_px = (fg_px * warm_q8 + 128U) >> 8;
        }
        hz6_u32 flat_tot_g = fg_px >> 4;
        hz6_u32 amb_g = (flat_tot_g * cfg->k_g_q12 + 2048U) >> 12;
        *amb_g_out = (amb_g * cfg->comp_gain_q8 + 128U) >> 8;
    }
}

static void HZ6_MENU_NOINL hz6_hlerp_tile_v6(
    const hz6_u16 *vrow, const hz6_u16 *gx_arr, const hz6_u8 *fx_arr,
    hz6_u16 *dst, hz6_u32 tn)
{
    hz6_u32 k = 0U;
#if HZ6_NEON
    const uint16x8_t v256 = vdupq_n_u16(256U);
    const uint32x4_t v128 = vdupq_n_u32(128U);
#endif
    while (k < tn) {
        hz6_u16 idx = gx_arr[k];
        hz6_u32 a0 = vrow[idx];
        hz6_u32 a1 = vrow[idx + 1U];
#if HZ6_NEON
        if (a0 == a1) {
            uint16x8_t vv = vdupq_n_u16((hz6_u16)a0);
            while (k + 8U <= tn && gx_arr[k + 7U] == idx) {
                hz6_st1_u16(dst + k, vv);
                k += 8U;
            }
            hz6_u16 v = (hz6_u16)a0;
            while (k < tn && gx_arr[k] == idx) {
                dst[k++] = v;
            }
            continue;
        }
        if (k + 8U <= tn && gx_arr[k + 7U] == idx) {
            uint16x4_t va0 = vdup_n_u16((hz6_u16)a0);
            uint16x4_t va1 = vdup_n_u16((hz6_u16)a1);
            do {
                uint16x8_t vf = vmovl_u8(hz6_ld1_8b(fx_arr + k));
                uint16x8_t vinv = vsubq_u16(v256, vf);
                uint32x4_t lo = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_low_u16(vinv), va0),
                                                          vget_low_u16(vf), va1));
                uint32x4_t hi = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_high_u16(vinv), va0),
                                                          vget_high_u16(vf), va1));
                hz6_st1_u16(dst + k, vcombine_u16(vshrn_n_u32(lo, 8), vshrn_n_u32(hi, 8)));
                k += 8U;
            } while (k + 8U <= tn && gx_arr[k + 7U] == idx);
            while (k < tn && gx_arr[k] == idx) {
                hz6_u32 f = fx_arr[k];
                dst[k++] = (hz6_u16)(((256U - f) * a0 + f * a1 + 128U) >> 8);
            }
            continue;
        }
#endif
        if (a0 == a1) {
            hz6_u16 v = (hz6_u16)a0;
            do {
                dst[k++] = v;
            } while (k < tn && gx_arr[k] == idx);
        } else {
            do {
                hz6_u32 f = fx_arr[k];
                dst[k++] = (hz6_u16)(((256U - f) * a0 + f * a1 + 128U) >> 8);
            } while (k < tn && gx_arr[k] == idx);
        }
    }
}

static void HZ6_COLD_PA hz6_eval_dir_v6(
    hz6_u8 R, hz6_u8 G, hz6_u8 B,
    hz6_u32 ex_r, hz6_u32 amb_r, hz6_u32 dh_r,
    hz6_u32 lg, hz6_u32 lb, hz6_u32 l_cached,
    hz6_u32 hg, hz6_u32 hb, const Hz6CompCfg *cfg,
    const Hz6ExpLut *elut,
    hz6_u32 *sub_b_out, hz6_u32 *sub_g_out)
{
    *sub_b_out = 0U;
    *sub_g_out = 0U;
    hz6_u8 max_rg = (R > G) ? R : G;
    if (!l_cached && B > G) {
        lg = g_v6_srgb_to_lin_q16[G];
        lb = g_v6_srgb_to_lin_q16[B];
    }
    hz6_u32 contrast_w;
    if (elut && amb_r == 0U) {
        if (ex_r < 2048U) {
            contrast_w = (hz6_u32)elut->cw0_lo[ex_r];
        } else if (ex_r >= 32640U) {
            contrast_w = 255U;
        } else {
            hz6_u32 cv = (hz6_u32)elut->cw0_hi[ex_r >> 7];
            cv += (ex_r > (hz6_u32)elut->cw0_hmax[cv - 240U]);
            contrast_w = cv;
        }
    } else {
        contrast_w = (hz6_u32)(((hz6_u64)ex_r * 256ULL) /
                               ((hz6_u64)ex_r + ((hz6_u64)amb_r << 1) + 128ULL));
    }
    hz6_u32 gate_q8 = contrast_w;
    if (__builtin_expect(B > G || (hz6_u32)B > (hz6_u32)R + 60U || max_rg > 216U, 0)) {
        hz6_u32 core_w = (max_rg <= 216U) ? 256U : (((248U - (hz6_u32)max_rg) * 256U) >> 5);
        hz6_u32 veil_w = 256U;
        if (B > G) {
            if (elut) {
                hz6_u32 blo = elut->veil_blo[G];
                veil_w = ((hz6_u32)B < blo) ? 256U
                       : (((hz6_u32)B >= blo + 40U) ? 0U : (hz6_u32)elut->veil_tab[G][(hz6_u32)B - blo]);
            } else if (lb > lg) {
                hz6_u32 lg_reg = lg + 1536U;
                hz6_u32 lg_lo = lg_reg + ((lg_reg * 3U) >> 2);
                hz6_u32 lg_hi = (lg_reg << 1) + (lg_reg >> 1);
                if (lb >= lg_hi) {
                    veil_w = 0U;
                } else if (lb > lg_lo) {
                    hz6_u32 span = lg_hi - lg_lo;
                    veil_w = ((lg_hi - lb) * 256U + (span >> 1)) / span;
                }
            }
        }
        if (B > R) {
            hz6_u32 sb = (hz6_u32)(B - R);
            if (sb >= 92U) veil_w = 0U;
            else if (sb > 60U) veil_w = (veil_w * (92U - sb) * 8U + 128U) >> 8;
        }
        gate_q8 = (((veil_w * contrast_w + 128U) >> 8) * core_w + 128U) >> 8;
    }
    if (gate_q8 == 0U) return;

    hz6_u32 dir_b = cfg->dir_b_q8;
    if (hb > 0U && dir_b > 0U) {
        hz6_u32 fb;
        if (elut && dir_b <= 224U) {
            if (dh_r >= 16640U) {
                fb = dir_b - 1U;
            } else {
                fb = (hz6_u32)elut->fb_min[dh_r >> 4];
                fb += (dh_r > (hz6_u32)elut->fb_hmax[fb]);
                fb += (dh_r > (hz6_u32)elut->fb_hmax[fb]);
            }
        } else {
            hz6_u64 dh2 = ((hz6_u64)dh_r * (hz6_u64)dh_r) >> 10;
            fb = (dh2 >= (hz6_u64)1200U * (hz6_u64)(dir_b - 1U))
                ? (dir_b - 1U)
                : (hz6_u32)((dh2 * (hz6_u64)dir_b) / (dh2 + 1200ULL));
        }
        fb = (fb * gate_q8 + 128U) >> 8;
        if (fb > 204U) fb = 204U;
        *sub_b_out = (hb * fb + 128U) >> 8;
    }
    hz6_u32 dir_g = cfg->dir_g_q8;
    if (hg > 0U && dir_g > 0U) {
        hz6_u32 fg;
        if (elut && dir_g <= 127U) {
            if (dh_r >= 15360U) {
                fg = dir_g - 1U;
            } else {
                fg = (hz6_u32)elut->fg_min[dh_r >> 4];
                fg += (dh_r > (hz6_u32)elut->fg_hmax[fg]);
            }
        } else {
            hz6_u64 dh2 = ((hz6_u64)dh_r * (hz6_u64)dh_r) >> 10;
            fg = (dh2 >= (hz6_u64)1800U * (hz6_u64)(dir_g - 1U))
                ? (dir_g - 1U)
                : (hz6_u32)((dh2 * (hz6_u64)dir_g) / (dh2 + 1800ULL));
        }
        fg = (fg * gate_q8 + 128U) >> 8;
        if (fg > 96U) fg = 96U;
        *sub_g_out = (hg * fg + 128U) >> 8;
    }
}

#if HZ6_NEON
/* Exact 8-pixel NEON NV16 RGB->YCbCr delta writeback (0-diff for all 16.7M RGB triples). */
static inline __attribute__((always_inline)) void hz6_comp_writeback8_nv16_neon(
    hz6_u8 *y_dst, hz6_u8 *c_dst,
    uint8x8_t vy8, uint8x8_t vc8,
    uint8x8_t vr8, uint8x8_t vg8, uint8x8_t vb8,
    uint8x8_t vr_n, uint8x8_t vg_n, uint8x8_t vb_n)
{
    uint16x8_t v128u = vdupq_n_u16(128U);
    int16x8_t  v128s = vdupq_n_s16(128);
    uint8x8_t  v77   = vdup_n_u8(77U);
    uint8x8_t  v150  = vdup_n_u8(150U);
    uint8x8_t  v29   = vdup_n_u8(29U);
    uint16x8_t y_old = vshrq_n_u16(vaddq_u16(vmlal_u8(vmlal_u8(vmull_u8(vr8, v77), vg8, v150), vb8, v29), v128u), 8);
    uint16x8_t y_new = vshrq_n_u16(vaddq_u16(vmlal_u8(vmlal_u8(vmull_u8(vr_n, v77), vg_n, v150), vb_n, v29), v128u), 8);
    int16x8_t  dy    = vsubq_s16(vreinterpretq_s16_u16(y_new), vreinterpretq_s16_u16(y_old));
    hz6_st1_8b(y_dst, vqmovun_s16(vaddq_s16(vreinterpretq_s16_u16(vmovl_u8(vy8)), dy)));

    /* Exact int16 split: (-43*R - 85*G + 128*B + 128)>>8 == (B>>1) + ((-43*R - 85*G + 128 + 128*(B&1))>>8) */
    uint8x8_t v43  = vdup_n_u8(43U);
    uint8x8_t v85  = vdup_n_u8(85U);
    uint8x8_t v107 = vdup_n_u8(107U);
    uint8x8_t v21  = vdup_n_u8(21U);
    uint8x8_t v1u  = vdup_n_u8(1U);

    int16x8_t b_odd_o = vreinterpretq_s16_u16(vshlq_n_u16(vmovl_u8(vand_u8(vb8, v1u)), 7));
    int16x8_t b_odd_n = vreinterpretq_s16_u16(vshlq_n_u16(vmovl_u8(vand_u8(vb_n, v1u)), 7));
    int16x8_t cb_o = vaddq_s16(vreinterpretq_s16_u16(vmovl_u8(vshr_n_u8(vb8, 1))),
        vshrq_n_s16(vsubq_s16(vaddq_s16(v128s, b_odd_o),
                              vreinterpretq_s16_u16(vmlal_u8(vmull_u8(vr8, v43), vg8, v85))), 8));
    int16x8_t cb_n = vaddq_s16(vreinterpretq_s16_u16(vmovl_u8(vshr_n_u8(vb_n, 1))),
        vshrq_n_s16(vsubq_s16(vaddq_s16(v128s, b_odd_n),
                              vreinterpretq_s16_u16(vmlal_u8(vmull_u8(vr_n, v43), vg_n, v85))), 8));
    int16x8_t dcb_px = vsubq_s16(cb_n, cb_o);

    int16x8_t r_odd_o = vreinterpretq_s16_u16(vshlq_n_u16(vmovl_u8(vand_u8(vr8, v1u)), 7));
    int16x8_t r_odd_n = vreinterpretq_s16_u16(vshlq_n_u16(vmovl_u8(vand_u8(vr_n, v1u)), 7));
    int16x8_t cr_o = vaddq_s16(vreinterpretq_s16_u16(vmovl_u8(vshr_n_u8(vr8, 1))),
        vshrq_n_s16(vsubq_s16(vaddq_s16(v128s, r_odd_o),
                              vreinterpretq_s16_u16(vmlal_u8(vmull_u8(vg8, v107), vb8, v21))), 8));
    int16x8_t cr_n = vaddq_s16(vreinterpretq_s16_u16(vmovl_u8(vshr_n_u8(vr_n, 1))),
        vshrq_n_s16(vsubq_s16(vaddq_s16(v128s, r_odd_n),
                              vreinterpretq_s16_u16(vmlal_u8(vmull_u8(vg_n, v107), vb_n, v21))), 8));
    int16x8_t dcr_px = vsubq_s16(cr_n, cr_o);

    int16x4_t dcb_acc = vmovn_s32(vpaddlq_s16(dcb_px));
    int16x4_t dcr_acc = vmovn_s32(vpaddlq_s16(dcr_px));
    int16x4x2_t dc_z  = vzip_s16(dcb_acc, dcr_acc);
    int16x8_t dc_acc  = vcombine_s16(dc_z.val[0], dc_z.val[1]);
    int16x8_t sgn     = vshrq_n_s16(dc_acc, 15);
    int16x8_t absv    = veorq_s16(vaddq_s16(dc_acc, sgn), sgn);
    int16x8_t mag     = vshrq_n_s16(vaddq_s16(absv, vdupq_n_s16(1)), 1);
    int16x8_t dc_del  = vsubq_s16(veorq_s16(mag, sgn), sgn);
    hz6_st1_8b(c_dst, vqmovun_s16(vaddq_s16(vreinterpretq_s16_u16(vmovl_u8(vc8)), dc_del)));
}

/* 100%-LEAF run-hoisted 8-pixel NEON fast path for NV16 zero + dark + midtone chunks
 * (max(R,G) <= 200: ~94.3% of the entire 45.7 MP image!):
 *   - Outer skirt (max(R,G) < 89, dh_r <= 73)
 *   - Inner DIR halo (max(R,G) < 89, dh_r > 73, blue/cyan dual safety gates via zero-udiv veil_tab)
 *   - Linear midtone region (89 <= max(R,G) <= 200: 8-wide NEON amb_r/amb_g + ex_r==0 8px skip + DIR)
 * 0 Q-register spills, strict 100% bit-exact 0-diff. */
static hz6_u32 HZ6_LV_NOINL hz6_comp_dark_nodir_run_neon(
    hz6_u8 *y_tile, hz6_u8 *c_tile,
    const hz6_u16 *tile_sr, const hz6_u16 *tile_sg,
    hz6_u32 k, hz6_u32 tn,
    const Hz6ExpLut *elut,
    const hz6_u8 *exp_min,
    const hz6_u16 * const hmax_r4[4],
    const hz6_u8  * const dhu_r4[4],
    hz6_u32 max_rg_lim,
    const Hz6CompCfg *cfg)
{
    (void)dhu_r4; (void)hmax_r4;
    const hz6_u32 cg       = cfg->comp_gain_q8;
    const hz6_u32 gratio   = cfg->g_ratio_q8;
    const hz6_u32 dir_b    = cfg->dir_b_q8;
    const hz6_u32 dir_g    = cfg->dir_g_q8;
    const hz6_u32 sthr     = cfg->spill_thr;
    const hz6_u32 spq8     = cfg->spill_q8;
    const hz6_u32 blq8     = cfg->rg_bleed_q8;
    const hz6_u32 has_g    = (tile_sg != (const hz6_u16 *)0) ? 1U : 0U;

    while (k + 8U <= tn) {
        const hz6_u16 cg16    = (hz6_u16)cg;
        const int16x4_t c128  = vdup_n_s16(128);
        const int32x4_t v128  = vdupq_n_s32(128);
        const int16x4_t v359  = vdup_n_s16(359);
        const int16x4_t v88   = vdup_n_s16(88);
        const int16x4_t v183  = vdup_n_s16(183);
        const int16x4_t v454  = vdup_n_s16(454);
        uint16x8_t vsr = hz6_ld1_u16(tile_sr + k);
        hz6_u32 max_sr = (hz6_u32)vmaxvq_u16(vsr);
        uint16x8_t vsg = vdupq_n_u16(0U);
        hz6_u32 max_sg = 0U;
        if (has_g) {
            vsg = hz6_ld1_u16(tile_sg + k);
            max_sg = (hz6_u32)vmaxvq_u16(vsg);
        }
        if ((max_sr * cg + 32U) < 128U && (max_sg == 0U || (max_sg * cg + 128U) < 256U)) {
            k += 8U;
            continue;
        }

        hz6_u8 *y_p = y_tile + k;
        uint8x8_t vy8 = hz6_ld1_8b(y_p);
        if (max_rg_lim < 89U && hz6_any_gt_u8(vy8, 117U)) {
            break;
        }
        hz6_u8 *c_p = c_tile + k;
        uint8x8_t vc8 = hz6_ld1_8b(c_p);
        uint8x8x2_t vcc = vuzp_u8(vc8, vc8);
        int16x4_t cb4 = vsub_s16(vreinterpret_s16_u16(vget_low_u16(vmovl_u8(vcc.val[0]))), c128);
        int16x4_t cr4 = vsub_s16(vreinterpret_s16_u16(vget_low_u16(vmovl_u8(vcc.val[1]))), c128);
        int16x4_t dr4 = vshrn_n_s32(vmlal_s16(v128, cr4, v359), 8);
        int16x4_t dg4 = vneg_s16(vshrn_n_s32(vmlal_s16(vmlal_s16(v128, cb4, v88), cr4, v183), 8));
        int16x4x2_t drp = vzip_s16(dr4, dr4);
        int16x4x2_t dgp = vzip_s16(dg4, dg4);
        int16x8_t y16 = vreinterpretq_s16_u16(vmovl_u8(vy8));
        uint8x8_t vr8 = vqmovun_s16(vaddq_s16(y16, vcombine_s16(drp.val[0], drp.val[1])));
        uint8x8_t vg8 = vqmovun_s16(vaddq_s16(y16, vcombine_s16(dgp.val[0], dgp.val[1])));
        uint8x8_t vrg = vmax_u8(vr8, vg8);
        if (hz6_any_gt_u8(vrg, (hz6_u8)max_rg_lim)) {
            break;
        }
        hz6_u32 is_dark89 = !hz6_any_gt_u8(vrg, 88U);
        hz6_u32 sg_nz = (max_sg != 0U) ? 1U : 0U;
        hz6_u32 max_dhr = ((max_sr * cg + 32U) >> 6) >> 1;

        if (is_dark89 && max_dhr <= 73U && max_dhr <= sthr && max_sg <= 30000U) {
            const Hz6CompCfg *cfg_s = cfg;
            __asm__("" : "+r"(cfg_s));
            const hz6_u16 bleed16 = (hz6_u16)cfg_s->rg_bleed_q8;
            uint16x8_t vh8u = vdupq_n_u16(128U);
            uint16x8_t vdhr = vshrq_n_u16(
                vshrq_n_u16(vaddq_u16(vmulq_n_u16(vsr, cg16), vdupq_n_u16(32U)), 6), 1);
            uint16x8_t vdhg = vshrq_n_u16(vaddq_u16(vmulq_n_u16(vdhr, bleed16), vh8u), 8);
            if (sg_nz) {
                uint32x4_t vh32 = vdupq_n_u32(128U);
                uint32x4_t eg_lo = vshrq_n_u32(vaddq_u32(vmull_n_u16(vget_low_u16(vsg), cg16), vh32), 8);
                uint32x4_t eg_hi = vshrq_n_u32(vaddq_u32(vmull_n_u16(vget_high_u16(vsg), cg16), vh32), 8);
                uint16x8_t vdg_ex = vcombine_u16(
                    vshrn_n_u32(vaddq_u32(vmulq_n_u32(eg_lo, gratio), vh32), 8),
                    vshrn_n_u32(vaddq_u32(vmulq_n_u32(eg_hi, gratio), vh32), 8));
                vdhg = vaddq_u16(vdhg, vdg_ex);
            }

            hz6_u32 has_dhg = hz6_nz_q128(vreinterpretq_u64_u16(vdhg));
            hz6_u8 _Alignas(8) rb[8], gb[8], rn[8], gn[8];
            hz6_u16 _Alignas(16) dhr_a[8], dhg_a[8];
            hz6_st1_8b_s(rb, vr8);
            hz6_st1_u16_s(dhr_a, vdhr);
            hz6_u32 chg = 0U;
#define HZ6_DARK_STEP_CH(SRC, DEL, DST, IDX, DUP, HMP, FLAG) do { \
    hz6_u32 _c = (SRC)[IDX]; hz6_u32 _d = (DEL)[IDX]; \
    if (_d > (hz6_u32)(DUP)[_c]) { \
        (DST)[IDX] = hz6_exp_to_srgb_lut((hz6_u32)g_v6_srgb_to_exp_q16[_c] + _d, exp_min, (HMP)); \
        (FLAG) = 1U; \
    } else { \
        (DST)[IDX] = (hz6_u8)_c; \
    } \
} while (0)
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (hz6_u32 j = 0U; j < 8U; ++j) {
                HZ6_DARK_STEP_CH(rb, dhr_a, rn, j, dhu_r4[j & 3U], hmax_r4[j & 3U], chg);
            }
            uint8x8_t vg_n = vg8;
            if (has_dhg) {
                hz6_st1_8b_s(gb, vg8);
                hz6_st1_u16_s(dhg_a, vdhg);
                hz6_u32 gchg = 0U;
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 j = 0U; j < 8U; ++j) {
                    HZ6_DARK_STEP_CH(gb, dhg_a, gn, j, dhu_r4[j & 3U], hmax_r4[j & 3U], gchg);
                }
                if (gchg) {
                    vg_n = hz6_ld1_8b_s(gn);
                    chg = 1U;
                }
            }
#undef HZ6_DARK_STEP_CH
            if (chg) {
                uint8x8_t vr_n = hz6_ld1_8b_s(rn);
                int16x4_t db4 = vshrn_n_s32(vmlal_s16(v128, cb4, v454), 8);
                int16x4x2_t dbp = vzip_s16(db4, db4);
                uint8x8_t vb8 = vqmovun_s16(vaddq_s16(y16, vcombine_s16(dbp.val[0], dbp.val[1])));
                hz6_comp_writeback8_nv16_neon(y_p, c_p, vy8, vc8, vr8, vg8, vb8, vr_n, vg_n, vb8);
            }
        } else {
            int16x4_t db4 = vshrn_n_s32(vmlal_s16(v128, cb4, v454), 8);
            int16x4x2_t dbp = vzip_s16(db4, db4);
            uint8x8_t vb8 = vqmovun_s16(vaddq_s16(y16, vcombine_s16(dbp.val[0], dbp.val[1])));

            hz6_u32 any_b_gt_g  = hz6_nz_d64(vcgt_u8(vb8, vg8));
            hz6_u32 any_b_gt_r  = hz6_nz_d64(vcgt_u8(vb8, vr8));
            hz6_u32 any_sb_gt60 = hz6_any_gt_u8(vqsub_u8(vb8, vr8), 60U);
            hz6_u32 any_bg_nz   = hz6_nz_d64(vorr_u8(vb8, vg8));

            hz6_u8  _Alignas(8)  rb[8], gb[8], bb[8], rn[8], gn[8], bn[8];
            hz6_u16 _Alignas(16) ambr_a[8];
            hz6_u32 _Alignas(16) exr_a[8], dhr_a[8], dhg_a[8];
            hz6_st1_8b_s(rb, vr8);
            hz6_st1_8b_s(gb, vg8);
            hz6_st1_8b_s(bb, vb8);

            uint32x4_t v32   = vdupq_n_u32(32U);
            uint32x4_t vh32  = vdupq_n_u32(128U);
            uint32x4_t exr_lo = vshrq_n_u32(vaddq_u32(vmull_n_u16(vget_low_u16(vsr), cg16), v32), 6);
            uint32x4_t exr_hi = vshrq_n_u32(vaddq_u32(vmull_n_u16(vget_high_u16(vsr), cg16), v32), 6);
            uint32x4_t exg_lo = vdupq_n_u32(0U);
            uint32x4_t exg_hi = vdupq_n_u32(0U);
            if (sg_nz) {
                exg_lo = vshrq_n_u32(vaddq_u32(vmull_n_u16(vget_low_u16(vsg), cg16), vh32), 8);
                exg_hi = vshrq_n_u32(vaddq_u32(vmull_n_u16(vget_high_u16(vsg), cg16), vh32), 8);
            }

            if (!is_dark89) {
                const Hz6CompCfg *cfg_m = cfg;
                __asm__("" : "+r"(cfg_m));
                const hz6_u16 klo_r = (hz6_u16)cfg_m->s1.knee_lo_r;
                const hz6_u16 klo_g = (hz6_u16)cfg_m->s1.knee_lo_g;
                const hz6_u16 slp_r = (hz6_u16)cfg_m->s1.slope_cont_r;
                const hz6_u16 slp_g = (hz6_u16)cfg_m->s1.slope_cont_g;
                const hz6_u16 kr12  = (hz6_u16)cfg_m->k_r_q12;
                const hz6_u16 kg12  = (hz6_u16)cfg_m->k_g_q12;
                hz6_u16 _Alignas(16) lr_a[8], lg_a[8], warm_a[8];
                hz6_u32 _Alignas(16) ar_s[8], ag_s[8];
                hz6_st1_u32_s(ar_s,      exr_lo);
                hz6_st1_u32_s(ar_s + 4U, exr_hi);
                hz6_st1_u32_s(ag_s,      exg_lo);
                hz6_st1_u32_s(ag_s + 4U, exg_hi);
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 j = 0U; j < 8U; ++j) {
                    hz6_u32 lr = g_v6_srgb_to_lin_q16[rb[j]];
                    hz6_u32 lg = g_v6_srgb_to_lin_q16[gb[j]];
                    lr_a[j] = (hz6_u16)lr;
                    lg_a[j] = (hz6_u16)lg;
                    if (any_b_gt_r != 0U) {
                        hz6_u32 wq = 256U;
                        if (bb[j] > rb[j]) {
                            hz6_u32 lb = g_v6_srgb_to_lin_q16[bb[j]];
                            if (lr * 4U < lb * 3U) {
                                if (lb == 0U || lr * 64U < lb * 3U) {
                                    wq = 0U;
                                } else {
                                    hz6_u32 t = (lr * 256U) / lb;
                                    wq = (t * t + 128U) >> 8;
                                }
                            }
                        }
                        warm_a[j] = (hz6_u16)wq;
                    }
                }
                uint16x8_t vlr = hz6_ld1_u16_s(lr_a);
                uint16x8_t vlg = hz6_ld1_u16_s(lg_a);
                uint16x8_t vdrv_r = vcombine_u16(
                    HZ6_RSHRN_U32(vmlal_n_u16(vmull_n_u16(vget_low_u16(vlr),  232U), vget_low_u16(vlg),  24U), 8),
                    HZ6_RSHRN_U32(vmlal_n_u16(vmull_n_u16(vget_high_u16(vlr), 232U), vget_high_u16(vlg), 24U), 8));
                uint16x8_t vdrv_g = vcombine_u16(
                    HZ6_RSHRN_U32(vmlal_n_u16(vmull_n_u16(vget_low_u16(vlr),  54U), vget_low_u16(vlg),  202U), 8),
                    HZ6_RSHRN_U32(vmlal_n_u16(vmull_n_u16(vget_high_u16(vlr), 54U), vget_high_u16(vlg), 202U), 8));
                uint16x8_t vdr_ex = vqsubq_u16(vdrv_r, vdupq_n_u16(klo_r));
                uint16x8_t vdg_ex = vqsubq_u16(vdrv_g, vdupq_n_u16(klo_g));
                uint16x8_t vfr = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_n_u16(vget_low_u16(vdr_ex),  slp_r), 16),
                    HZ6_RSHRN_U32(vmull_n_u16(vget_high_u16(vdr_ex), slp_r), 16));
                uint16x8_t vfg_px = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_n_u16(vget_low_u16(vdg_ex),  slp_g), 16),
                    HZ6_RSHRN_U32(vmull_n_u16(vget_high_u16(vdg_ex), slp_g), 16));
                if (any_b_gt_r != 0U) {
                    uint16x8_t vw = hz6_ld1_u16_s(warm_a);
                    vfr = vcombine_u16(
                        HZ6_RSHRN_U32(vmull_u16(vget_low_u16(vfr),  vget_low_u16(vw)),  8),
                        HZ6_RSHRN_U32(vmull_u16(vget_high_u16(vfr), vget_high_u16(vw)), 8));
                    vfg_px = vcombine_u16(
                        HZ6_RSHRN_U32(vmull_u16(vget_low_u16(vfg_px),  vget_low_u16(vw)),  8),
                        HZ6_RSHRN_U32(vmull_u16(vget_high_u16(vfg_px), vget_high_u16(vw)), 8));
                }
                uint16x8_t vflat_r = vshrq_n_u16(vfr, 4);
                uint16x8_t vambr0  = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_n_u16(vget_low_u16(vflat_r),  kr12), 12),
                    HZ6_RSHRN_U32(vmull_n_u16(vget_high_u16(vflat_r), kr12), 12));
                uint16x8_t vambr = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_n_u16(vget_low_u16(vambr0),  cg16), 6),
                    HZ6_RSHRN_U32(vmull_n_u16(vget_high_u16(vambr0), cg16), 6));
                hz6_st1_u16_s(ambr_a, vambr);
                uint16x8_t vambr_t = vaddq_u16(vambr, vshrq_n_u16(vambr, 2));

                uint16x8_t vflat_g = vshrq_n_u16(vfg_px, 4);
                uint16x8_t vambg0  = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_n_u16(vget_low_u16(vflat_g),  kg12), 12),
                    HZ6_RSHRN_U32(vmull_n_u16(vget_high_u16(vflat_g), kg12), 12));
                uint16x8_t vambg = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_n_u16(vget_low_u16(vambg0),  cg16), 8),
                    HZ6_RSHRN_U32(vmull_n_u16(vget_high_u16(vambg0), cg16), 8));
                uint16x8_t vambg_t = vaddq_u16(vambg, vshrq_n_u16(vambg, 2));

                exr_lo = vqsubq_u32(hz6_ld1_u32_s(ar_s),      vmovl_u16(vget_low_u16(vambr_t)));
                exr_hi = vqsubq_u32(hz6_ld1_u32_s(ar_s + 4U), vmovl_u16(vget_high_u16(vambr_t)));
                exg_lo = vqsubq_u32(hz6_ld1_u32_s(ag_s),      vmovl_u16(vget_low_u16(vambg_t)));
                exg_hi = vqsubq_u32(hz6_ld1_u32_s(ag_s + 4U), vmovl_u16(vget_high_u16(vambg_t)));
                if (!hz6_nz_q128(vreinterpretq_u64_u32(vorrq_u32(vorrq_u32(exr_lo, exr_hi), vorrq_u32(exg_lo, exg_hi))))) {
                    k += 8U;
                    continue;
                }
            }

            vh32 = vdupq_n_u32(128U);
            uint32x4_t dhr_lo = vshrq_n_u32(exr_lo, 1);
            uint32x4_t dhr_hi = vshrq_n_u32(exr_hi, 1);
            uint32x4_t vsthr  = vdupq_n_u32(sthr);
            uint32x4_t sp_lo  = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vqsubq_u32(dhr_lo, vsthr), spq8), vh32), 8);
            uint32x4_t sp_hi  = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vqsubq_u32(dhr_hi, vsthr), spq8), vh32), 8);

            uint32x4_t dhg_lo = vaddq_u32(vshrq_n_u32(vaddq_u32(vmulq_n_u32(dhr_lo, blq8), vh32), 8), sp_lo);
            uint32x4_t dhg_hi = vaddq_u32(vshrq_n_u32(vaddq_u32(vmulq_n_u32(dhr_hi, blq8), vh32), 8), sp_hi);
            if (sg_nz) {
                dhg_lo = vaddq_u32(dhg_lo, vshrq_n_u32(vaddq_u32(vmulq_n_u32(exg_lo, gratio), vh32), 8));
                dhg_hi = vaddq_u32(dhg_hi, vshrq_n_u32(vaddq_u32(vmulq_n_u32(exg_hi, gratio), vh32), 8));
            }
            hz6_u32 any_dhr_gt73 = hz6_any_gt_u32q(vmaxq_u32(dhr_lo, dhr_hi), 73U);
            hz6_st1_u32_s(exr_a,      exr_lo);
            hz6_st1_u32_s(exr_a + 4U, exr_hi);
            hz6_st1_u32_s(dhr_a,      dhr_lo);
            hz6_st1_u32_s(dhr_a + 4U, dhr_hi);
            hz6_st1_u32_s(dhg_a,      dhg_lo);
            hz6_st1_u32_s(dhg_a + 4U, dhg_hi);

            const hz6_u32 has_dir = (any_dhr_gt73 != 0U && any_bg_nz != 0U) ? 1U : 0U;
            hz6_u16 _Alignas(16) hg_a[8], hb_a[8], subb_a[8], subg_a[8], hbout_a[8];

            if (has_dir) {
                hz6_u16 _Alignas(16) cw_a[8], fb0_a[8], fg0_a[8], veil_a[8];
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 j = 0U; j < 8U; ++j) {
                    hz6_u32 g_j = gb[j], b_j = bb[j];
                    hg_a[j] = g_v6_srgb_to_exp_q16[g_j];
                    hb_a[j] = g_v6_srgb_to_exp_q16[b_j];
                    hz6_u32 dhr = dhr_a[j];
                    if (dhr <= 73U || (b_j | g_j) == 0U) {
                        cw_a[j]  = 0U;
                        fb0_a[j] = 0U;
                        fg0_a[j] = 0U;
                    } else {
                        hz6_u32 exr  = exr_a[j];
                        hz6_u32 ambr = (!is_dark89) ? (hz6_u32)ambr_a[j] : 0U;
                        hz6_u32 cw;
                        if (ambr == 0U) {
                            if (exr < 2048U) {
                                cw = elut->cw0_lo[exr];
                            } else if (exr >= 32640U) {
                                cw = 255U;
                            } else {
                                cw = elut->cw0_hi[exr >> 7];
                                cw += (exr > (hz6_u32)elut->cw0_hmax[cw - 240U]);
                            }
                        } else {
                            cw = (exr * 256U) / (exr + (ambr << 1) + 128U);
                        }
                        cw_a[j] = (hz6_u16)cw;

                        hz6_u32 fb0 = 0U;
                        if (dir_b > 0U) {
                            if (dhr >= 16640U) {
                                fb0 = dir_b - 1U;
                            } else {
                                fb0 = elut->fb_min[dhr >> 4];
                                fb0 += (dhr > (hz6_u32)elut->fb_hmax[fb0]);
                                fb0 += (dhr > (hz6_u32)elut->fb_hmax[fb0]);
                            }
                        }
                        fb0_a[j] = (hz6_u16)fb0;

                        hz6_u32 fg0 = 0U;
                        if (dir_g > 0U) {
                            if (dhr >= 15360U) {
                                fg0 = dir_g - 1U;
                            } else {
                                fg0 = elut->fg_min[dhr >> 4];
                                fg0 += (dhr > (hz6_u32)elut->fg_hmax[fg0]);
                            }
                        }
                        fg0_a[j] = (hz6_u16)fg0;
                    }
                    if (any_b_gt_g != 0U) {
                        hz6_u32 blo = elut->veil_blo[g_j];
                        veil_a[j] = (b_j < blo) ? 256U
                                  : ((b_j >= blo + 40U) ? 0U : (hz6_u16)elut->veil_tab[g_j][b_j - blo]);
                    }
                }

                uint16x8_t vcw   = hz6_ld1_u16_s(cw_a);
                uint16x8_t vgate = vcw;
                if (any_b_gt_g != 0U || any_sb_gt60 != 0U) {
                    uint16x8_t vveil = (any_b_gt_g != 0U) ? hz6_ld1_u16_s(veil_a) : vdupq_n_u16(256U);
                    if (any_sb_gt60 != 0U) {
                        uint8x8_t vsb = vqsub_u8(hz6_ld1_8b_s(bb), hz6_ld1_8b_s(rb));
                        uint16x8_t vw_br = vminq_u16(
                            vshlq_n_u16(vmovl_u8(vqsub_u8(vdup_n_u8(92U), vsb)), 3),
                            vdupq_n_u16(256U));
                        vveil = vcombine_u16(
                            HZ6_RSHRN_U32(vmull_u16(vget_low_u16(vveil),  vget_low_u16(vw_br)),  8),
                            HZ6_RSHRN_U32(vmull_u16(vget_high_u16(vveil), vget_high_u16(vw_br)), 8));
                    }
                    vgate = vcombine_u16(
                        HZ6_RSHRN_U32(vmull_u16(vget_low_u16(vveil),  vget_low_u16(vcw)),  8),
                        HZ6_RSHRN_U32(vmull_u16(vget_high_u16(vveil), vget_high_u16(vcw)), 8));
                }

                uint16x8_t vh8_16 = vdupq_n_u16(128U);
                uint16x8_t vfb = vminq_u16(vshrq_n_u16(vaddq_u16(vmulq_u16(hz6_ld1_u16_s(fb0_a), vgate), vh8_16), 8), vdupq_n_u16(204U));
                uint16x8_t vfg = vminq_u16(vshrq_n_u16(vaddq_u16(vmulq_u16(hz6_ld1_u16_s(fg0_a), vgate), vh8_16), 8), vdupq_n_u16(96U));
                uint16x8_t vhb = hz6_ld1_u16_s(hb_a);
                uint16x8_t vhg = hz6_ld1_u16_s(hg_a);
                uint16x8_t vsub_b = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_u16(vget_low_u16(vhb),  vget_low_u16(vfb)),  8),
                    HZ6_RSHRN_U32(vmull_u16(vget_high_u16(vhb), vget_high_u16(vfb)), 8));
                uint16x8_t vsub_g = vcombine_u16(
                    HZ6_RSHRN_U32(vmull_u16(vget_low_u16(vhg),  vget_low_u16(vfg)),  8),
                    HZ6_RSHRN_U32(vmull_u16(vget_high_u16(vhg), vget_high_u16(vfg)), 8));
                hz6_st1_u16_s(subb_a, vsub_b);
                hz6_st1_u16_s(hbout_a, vqsubq_u16(vhb, vsub_b));
                hz6_st1_u16_s(subg_a, vsub_g);
            }

            hz6_u32 chg = 0U;
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (hz6_u32 j = 0U; j < 8U; ++j) {
                hz6_u8 R = rb[j], G = gb[j], B = bb[j];
                const hz6_u16 *hmax_row = hmax_r4[j & 3U];
                hz6_u32 hr = g_v6_srgb_to_exp_q16[R];
                hz6_u32 hg = has_dir ? (hz6_u32)hg_a[j] : (hz6_u32)g_v6_srgb_to_exp_q16[G];
                hz6_u32 dhr = dhr_a[j];
                hz6_u32 hr_out = hr + dhr;
                hz6_u32 hg_add = hg + dhg_a[j];
                hz6_u32 sub_g = has_dir ? (hz6_u32)subg_a[j] : 0U;
                hz6_u32 hg_out = (hg_add > sub_g) ? (hg_add - sub_g) : 0U;

                hz6_u8 R_new = (dhr == 0U) ? R
                             : ((hr_out >= 65536U) ? 255U
                             : ((hr_out <= (hz6_u32)hmax_row[R]) ? R : hz6_exp_to_srgb_lut(hr_out, exp_min, hmax_row)));
                hz6_u8 G_new;
                if (hg_out == hg) {
                    G_new = G;
                } else if (hg_out >= 65536U) {
                    G_new = 255U;
                } else if (hg_out > hg) {
                    G_new = (hg_out <= (hz6_u32)hmax_row[G]) ? G : hz6_exp_to_srgb_lut(hg_out, exp_min, hmax_row);
                } else {
                    G_new = hz6_exp_to_srgb_lut(hg_out, exp_min, hmax_row);
                }
                hz6_u8 B_new = B;
                if (has_dir && subb_a[j] != 0U && B != 0U) {
                    hz6_u32 hb_out = hbout_a[j];
                    if (hb_out <= (hz6_u32)hmax_row[B - 1U]) {
                        B_new = hz6_exp_to_srgb_lut(hb_out, exp_min, hmax_row);
                    }
                }
                rn[j] = R_new; gn[j] = G_new; bn[j] = B_new;
                chg |= (hz6_u32)((R_new ^ R) | (G_new ^ G) | (B_new ^ B));
            }
            if (chg) {
                hz6_comp_writeback8_nv16_neon(
                    y_p, c_p, hz6_ld1_8b(y_p), hz6_ld1_8b(c_p),
                    hz6_ld1_8b_s(rb), hz6_ld1_8b_s(gb), hz6_ld1_8b_s(bb),
                    hz6_ld1_8b_s(rn), hz6_ld1_8b_s(gn), hz6_ld1_8b_s(bn));
            }
        }
        k += 8U;
    }
    return k;
}
#endif

/* Cold exact scalar exp->sRGB helper when direct caller passes cfg->exp_lut == NULL.
 * Both this helper and hz6_exp_to_srgb_exact_cold use preserve_all on AArch64 (both pure
 * scalar, touching zero Q-regs) so hz6_comp_tile_v6 suffers zero GPR/Q spills on hot path. */
static void HZ6_COLD_PA hz6_exp3_nolut_cold(
    hz6_u8 R, hz6_u8 G, hz6_u8 B,
    hz6_u32 hr, hz6_u32 hg, hz6_u32 hb,
    hz6_u32 hr_out, hz6_u32 hg_out, hz6_u32 hb_out,
    hz6_s32 bv, hz6_u32 dither_en,
    hz6_u8 *rn_out, hz6_u8 *gn_out, hz6_u8 *bn_out)
{
    hz6_u8 rn = (R >= 255U || hr_out == hr) ? R : hz6_exp_to_srgb_exact_cold(hr_out, bv, dither_en);
    hz6_u8 gn = (hg_out == hg) ? G : hz6_exp_to_srgb_exact_cold(hg_out, bv, dither_en);
    hz6_u8 bn = (hb_out == hb) ? B : hz6_exp_to_srgb_exact_cold(hb_out, bv, dither_en);
    if (hr_out >= hr && rn < R) rn = R;
    if (hg_out >= hg && gn < G) gn = G;
    if (hb_out <= hb && bn > B) bn = B;
    *rn_out = rn;
    *gn_out = gn;
    *bn_out = bn;
}

/* NV16 + unified chroma_mode tile composite with run-hoisted NEON dark fast path,
 * 22.4 KiB monotone exposure->sRGB + zero-udiv DIR LUT, and exact NULL-LUT fallback. */
static void HZ6_NOINL hz6_comp_tile_v6(
    hz6_u8 *y_tile, hz6_u8 *c_tile,
    const hz6_u16 *tile_sr, const hz6_u16 *tile_sg,
    hz6_s8 *dcb_stash, hz6_s8 *dcr_stash,
    hz6_u32 tn_and_mode, const hz6_s8 *bayer_row, const Hz6CompCfg *cfg)
{
    const Hz6ExpLut *elut = cfg->exp_lut;
    const hz6_u8 *exp_min = (const hz6_u8 *)0;
    const hz6_u16 *hmax_r4[4];
#if HZ6_NEON
    const hz6_u8  *dhu_r4[4];
#endif
    if (__builtin_expect(elut != (const Hz6ExpLut *)0, 1)) {
        exp_min = elut->exp_min;
        if (cfg->dither_en) {
            for (hz6_u32 i = 0U; i < 4U; ++i) {
                hz6_u32 bi = ((hz6_u32)((hz6_s32)bayer_row[i] + 15)) >> 1;
                hmax_r4[i] = elut->hmax[bi];
#if HZ6_NEON
                dhu_r4[i]  = elut->dh_unch[bi];
#endif
            }
        } else {
            hmax_r4[0] = hmax_r4[1] = hmax_r4[2] = hmax_r4[3] = elut->hmax[0];
#if HZ6_NEON
            dhu_r4[0]  = dhu_r4[1]  = dhu_r4[2]  = dhu_r4[3]  = elut->dh_unch[0];
#endif
        }
    }

    const hz6_u32 tn = tn_and_mode & 0xFFFFU;
    const hz6_u32 chroma_mode = tn_and_mode >> 16;
    const hz6_u32 has_g = (tile_sg != (const hz6_u16 *)0) ? 1U : 0U;
    hz6_u32 min_r, min_g;
    hz6_s1_min_knees(&cfg->s1, &min_r, &min_g);
    hz6_u32 prev_amb_tag = 0xFFFFFFFFU;
    hz6_u32 prev_amb_r = 0U, prev_amb_g = 0U, prev_lg = 0U, prev_lb = 0U, prev_lc = 0U;
#if HZ6_NEON
    const hz6_u32 fast_dark_ok = (elut != (const Hz6ExpLut *)0 && chroma_mode == 0U &&
                                  cfg->comp_gain_q8 <= 510U &&
                                  cfg->g_ratio_q8 <= 255U && cfg->rg_bleed_q8 <= 255U &&
                                  cfg->spill_q8 <= 256U &&
                                  cfg->dir_b_q8 <= 224U && cfg->dir_g_q8 <= 127U) ? 1U : 0U;
    const hz6_u32 max_rg_lim = (fast_dark_ok &&
                                min_r == cfg->s1.knee_lo_r && min_g == cfg->s1.knee_lo_g &&
                                cfg->s1.knee_lo_r >= 6395U && cfg->s1.knee_lo_g >= 6395U &&
                                cfg->s1.knee_hi_r >= 37852U && cfg->s1.knee_sup_r >= 37852U &&
                                cfg->s1.knee_hi_g >= 37852U &&
                                cfg->s1.slope_cont_r <= 32768U && cfg->s1.slope_cont_g <= 32768U &&
                                cfg->k_r_q12 <= 8192U && cfg->k_g_q12 <= 8192U) ? 200U : 88U;
#endif
    hz6_u32 k = 0U;

    while (k < tn) {
#if HZ6_NEON
        if ((k & 7U) == 0U && k + 8U <= tn) {
            uint16x8_t vsr = hz6_ld1_u16(tile_sr + k);
            hz6_u32 sr_nz = hz6_nz_q128(vreinterpretq_u64_u16(vsr));
            uint16x8_t vsg = vsr;
            hz6_u32 sg_nz = 0U;
            if (has_g) {
                vsg = hz6_ld1_u16(tile_sg + k);
                sg_nz = hz6_nz_q128(vreinterpretq_u64_u16(vsg));
            }
            if ((sr_nz | sg_nz) == 0U) {
                if (__builtin_expect(chroma_mode != 0U, 0)) {
                    if (chroma_mode == 1U) {
                        hz6_u32 half = k >> 1;
                        dcb_stash[half] = 0; dcb_stash[half + 1U] = 0; dcb_stash[half + 2U] = 0; dcb_stash[half + 3U] = 0;
                        dcr_stash[half] = 0; dcr_stash[half + 1U] = 0; dcr_stash[half + 2U] = 0; dcr_stash[half + 3U] = 0;
                    } else {
                        for (hz6_u32 p = 0U; p < 8U; p += 2U) {
                            hz6_u32 pk = k + p;
                            hz6_s32 dcb = dcb_stash[pk >> 1], dcr = dcr_stash[pk >> 1];
                            if (dcb != 0 || dcr != 0) {
                                c_tile[pk]      = hz6_clamp_u8((hz6_s32)c_tile[pk] + (dcb >> 1));
                                c_tile[pk + 1U] = hz6_clamp_u8((hz6_s32)c_tile[pk + 1U] + (dcr >> 1));
                            }
                        }
                    }
                }
                k += 8U;
                continue;
            }
            if (__builtin_expect(fast_dark_ok, 1)) {
                hz6_u32 cg = cfg->comp_gain_q8;
                hz6_u16 sr_nt = (cg > 0U) ? (hz6_u16)(95U / cg) : 65535U;
                hz6_u16 sg_nt = (cg > 0U) ? (hz6_u16)(127U / cg) : 65535U;
                if (!hz6_any_gt_u16q(vsr, sr_nt) && (!sg_nz || !hz6_any_gt_u16q(vsg, sg_nt))) {
                    k += 8U;
                    continue;
                }
                uint8x8_t vy_chk = hz6_ld1_8b(y_tile + k);
                if (max_rg_lim == 200U ? hz6_any_le_u8(vy_chk, 225U)
                                       : !hz6_any_gt_u8(vy_chk, 117U)) {
                    hz6_u32 kn = hz6_comp_dark_nodir_run_neon(
                        y_tile, c_tile, tile_sr, tile_sg,
                        k, tn, elut, exp_min, hmax_r4, dhu_r4, max_rg_lim, cfg);
                    if (kn > k) {
                        k = kn;
                        continue;
                    }
                }
            }
        }
#endif
        if (((hz6_u32)tile_sr[k] | (hz6_u32)tile_sr[k + 1U] |
             (has_g ? ((hz6_u32)tile_sg[k] | (hz6_u32)tile_sg[k + 1U]) : 0U)) == 0U) {
            if (__builtin_expect(chroma_mode != 0U, 0)) {
                if (chroma_mode == 1U) {
                    dcb_stash[k >> 1] = 0;
                    dcr_stash[k >> 1] = 0;
                } else {
                    hz6_s32 dcb = dcb_stash[k >> 1], dcr = dcr_stash[k >> 1];
                    if (dcb != 0 || dcr != 0) {
                        c_tile[k]      = hz6_clamp_u8((hz6_s32)c_tile[k] + (dcb >> 1));
                        c_tile[k + 1U] = hz6_clamp_u8((hz6_s32)c_tile[k + 1U] + (dcr >> 1));
                    }
                }
            }
            k += 2U;
            continue;
        }

        hz6_s32 cbin = (hz6_s32)c_tile[k] - 128;
        hz6_s32 crin = (hz6_s32)c_tile[k + 1U] - 128;
        hz6_s32 dr = (359 * crin + 128) >> 8;
        hz6_s32 dg = -((88 * cbin + 183 * crin + 128) >> 8);
        hz6_s32 db = (454 * cbin + 128) >> 8;

        hz6_s32 dcb_acc = 0, dcr_acc = 0;
        __asm__("" : "+r"(dcb_acc));
#if defined(__clang__)
        #pragma clang loop vectorize(disable) unroll(disable)
#endif
        for (hz6_u32 p = 0U; p < 2U; ++p) {
            hz6_u32 pk = k + p;
            hz6_u32 cg = cfg->comp_gain_q8;
            hz6_u32 add_r = ((hz6_u32)tile_sr[pk] * cg + 32U) >> 6;
            hz6_u32 add_g = has_g ? (((hz6_u32)tile_sg[pk] * cg + 128U) >> 8) : 0U;
            if ((add_r | add_g) == 0U) continue;

            hz6_s32 Y0 = (hz6_s32)y_tile[pk];
            hz6_u8 R = hz6_clamp_u8(Y0 + dr);
            hz6_u8 G = hz6_clamp_u8(Y0 + dg);
            if ((R & G) == 255U) continue;
            hz6_u8 B = hz6_clamp_u8(Y0 + db);

            hz6_u32 amb_r = 0U, amb_g = 0U, lg = 0U, lb = 0U, l_cached = 0U;
            if (R >= 89U || G >= 89U) {
                hz6_u32 tag = ((hz6_u32)R << 16) | ((hz6_u32)G << 8) | (hz6_u32)B;
                if (tag == prev_amb_tag) {
                    amb_r = prev_amb_r;
                    amb_g = prev_amb_g;
                    lg = prev_lg;
                    lb = prev_lb;
                    l_cached = prev_lc;
                } else {
                    hz6_eval_amb_v6(R, G, B, min_r, min_g, cfg, &amb_r, &amb_g, &lg, &lb, &l_cached);
                    prev_amb_tag = tag;
                    prev_amb_r = amb_r;
                    prev_amb_g = amb_g;
                    prev_lg = lg;
                    prev_lb = lb;
                    prev_lc = l_cached;
                }
            }

            hz6_u32 amb_r_thr = amb_r + (amb_r >> 2);
            hz6_u32 amb_g_thr = amb_g + (amb_g >> 2);
            hz6_u32 ex_r = (add_r > amb_r_thr) ? (add_r - amb_r_thr) : 0U;
            hz6_u32 ex_g = (add_g > amb_g_thr) ? (add_g - amb_g_thr) : 0U;
            if ((ex_r | ex_g) == 0U) continue;

            hz6_u32 hr = g_v6_srgb_to_exp_q16[R];
            hz6_u32 hg = g_v6_srgb_to_exp_q16[G];

            hz6_u32 dh_r = ex_r >> 1;
            hz6_u32 sthr = cfg->spill_thr;
            hz6_u32 spill = (dh_r > sthr) ? (((dh_r - sthr) * cfg->spill_q8 + 128U) >> 8) : 0U;
            hz6_u32 dh_g = ((ex_g * cfg->g_ratio_q8 + 128U) >> 8) + ((dh_r * cfg->rg_bleed_q8 + 128U) >> 8) + spill;

            hz6_u32 hr_out = hr + dh_r;
            hz6_u32 hg_out = hg + dh_g;

            hz6_u32 hb = 0U, hb_out = 0U;
            hz6_u32 sub_b = 0U, sub_g = 0U;
            if (dh_r > 73U && (R < 248U && G < 248U) && (B | G) != 0U) {
                hb = g_v6_srgb_to_exp_q16[B];
                hz6_eval_dir_v6(R, G, B, ex_r, amb_r, dh_r, lg, lb, l_cached,
                                hg, hb, cfg, elut, &sub_b, &sub_g);
                hg_out = (hg_out > sub_g) ? (hg_out - sub_g) : 0U;
                hb_out = (hb > sub_b) ? (hb - sub_b) : 0U;
            }

            hz6_u8 R_new, G_new, B_new;
            if (__builtin_expect(elut != (const Hz6ExpLut *)0, 1)) {
                const hz6_u16 *hmax_row = hmax_r4[pk & 3U];
                if (R >= 255U || hr_out == hr) {
                    R_new = R;
                } else if (hr_out >= 65536U) {
                    R_new = 255U;
                } else if (hr_out <= (hz6_u32)hmax_row[R]) {
                    R_new = R;
                } else {
                    R_new = hz6_exp_to_srgb_lut(hr_out, exp_min, hmax_row);
                }

                if (hg_out == hg || (G >= 255U && hg_out >= hg)) {
                    G_new = G;
                } else if (hg_out >= 65536U) {
                    G_new = 255U;
                } else if (hg_out > hg) {
                    G_new = (hg_out <= (hz6_u32)hmax_row[G]) ? G
                          : hz6_exp_to_srgb_lut(hg_out, exp_min, hmax_row);
                } else {
                    G_new = hz6_exp_to_srgb_lut(hg_out, exp_min, hmax_row);
                }

                if (sub_b == 0U || B == 0U) {
                    B_new = B;
                } else if (hb_out > (hz6_u32)hmax_row[B - 1U]) {
                    B_new = B;
                } else {
                    B_new = hz6_exp_to_srgb_lut(hb_out, exp_min, hmax_row);
                }
            } else {
                hb = g_v6_srgb_to_exp_q16[B];
                hb_out = (hb > sub_b) ? (hb - sub_b) : 0U;
                hz6_exp3_nolut_cold(R, G, B, hr, hg, hb, hr_out, hg_out, hb_out,
                                    (hz6_s32)bayer_row[pk & 3U], cfg->dither_en,
                                    &R_new, &G_new, &B_new);
            }

            if (R_new == R && G_new == G && B_new == B) continue;

            hz6_s32 dY   = ((77 * (hz6_s32)R_new + 150 * (hz6_s32)G_new + 29 * (hz6_s32)B_new + 128) >> 8)
                         - ((77 * (hz6_s32)R     + 150 * (hz6_s32)G     + 29 * (hz6_s32)B     + 128) >> 8);
            hz6_s32 cb_n = ((-43 * (hz6_s32)R_new - 85 * (hz6_s32)G_new + 128 * (hz6_s32)B_new + 128) >> 8)
                         - ((-43 * (hz6_s32)R     - 85 * (hz6_s32)G     + 128 * (hz6_s32)B     + 128) >> 8);
            hz6_s32 cr_n = ((128 * (hz6_s32)R_new - 107 * (hz6_s32)G_new - 21 * (hz6_s32)B_new + 128) >> 8)
                         - ((128 * (hz6_s32)R     - 107 * (hz6_s32)G     - 21 * (hz6_s32)B     + 128) >> 8);

            if (dY != 0) y_tile[pk] = hz6_clamp_u8(Y0 + dY);
            dcb_acc += cb_n;
            dcr_acc += cr_n;
        }

        if (__builtin_expect(chroma_mode == 0U, 1)) {
            if ((dcb_acc | dcr_acc) != 0) {
                hz6_s32 dcb = (dcb_acc >= 0) ? ((dcb_acc + 1) >> 1) : -(((-dcb_acc) + 1) >> 1);
                hz6_s32 dcr = (dcr_acc >= 0) ? ((dcr_acc + 1) >> 1) : -(((-dcr_acc) + 1) >> 1);
                if (dcb != 0 || dcr != 0) {
                    c_tile[k]      = hz6_clamp_u8((hz6_s32)c_tile[k] + dcb);
                    c_tile[k + 1U] = hz6_clamp_u8((hz6_s32)c_tile[k + 1U] + dcr);
                }
            }
        } else {
            hz6_s32 dcb = (dcb_acc >= 0) ? ((dcb_acc + 1) >> 1) : -(((-dcb_acc) + 1) >> 1);
            hz6_s32 dcr = (dcr_acc >= 0) ? ((dcr_acc + 1) >> 1) : -(((-dcr_acc) + 1) >> 1);
            if (chroma_mode == 1U) {
                dcb_stash[k >> 1] = hz6_clamp_s8(dcb);
                dcr_stash[k >> 1] = hz6_clamp_s8(dcr);
            } else {
                hz6_s32 avg_cb = ((hz6_s32)dcb_stash[k >> 1] + dcb) >> 1;
                hz6_s32 avg_cr = ((hz6_s32)dcr_stash[k >> 1] + dcr) >> 1;
                if (avg_cb != 0 || avg_cr != 0) {
                    c_tile[k]      = hz6_clamp_u8((hz6_s32)c_tile[k] + avg_cb);
                    c_tile[k + 1U] = hz6_clamp_u8((hz6_s32)c_tile[k + 1U] + avg_cr);
                }
            }
        }
        k += 2U;
    }
}

HZ6_LINK void HZ6_NOINL hz6_composite_row_v6(
    hz6_u8 *y_row, hz6_u8 *c_row,
    const hz6_u16 *vr_q15, const hz6_u16 *vg_q15,
    const hz6_u16 *gx_r, const hz6_u8 *fx_r,
    const hz6_u16 *gx_g, const hz6_u8 *fx_g,
    hz6_u16 *tile_sr, hz6_u16 *tile_sg,
    hz6_s8 *dcb_stash, hz6_s8 *dcr_stash,
    hz6_u32 width, hz6_u32 y_idx,
    hz6_u32 chroma_mode, const Hz6CompCfg *cfg)
{
    const hz6_s8 *bayer_row = g_v6_bayer4[y_idx & 3U];

    for (hz6_u32 t0 = 0U; t0 < width; t0 += 512U) {
        hz6_u32 tn = (width - t0 < 512U) ? (width - t0) : 512U;

        hz6_u32 ir0 = gx_r[t0], ir1 = (hz6_u32)gx_r[t0 + tn - 1U] + 1U;
        hz6_u32 ig0 = gx_g[t0], ig1 = (hz6_u32)gx_g[t0 + tn - 1U] + 1U;
        hz6_u32 tor_r = 0U, tor_g = 0U;
        for (hz6_u32 i = ir0; i <= ir1; ++i) tor_r |= vr_q15[i];
        for (hz6_u32 i = ig0; i <= ig1; ++i) tor_g |= vg_q15[i];

        if ((tor_r | tor_g) == 0U) {
            if (chroma_mode == 1U) {
                hz6_u32 h0 = t0 >> 1, hn = tn >> 1;
                for (hz6_u32 j = 0U; j < hn; ++j) {
                    dcb_stash[h0 + j] = 0;
                    dcr_stash[h0 + j] = 0;
                }
            } else if (chroma_mode == 2U) {
                for (hz6_u32 p = 0U; p < tn; p += 2U) {
                    hz6_u32 px = t0 + p;
                    hz6_s32 dcb = dcb_stash[px >> 1];
                    hz6_s32 dcr = dcr_stash[px >> 1];
                    if (dcb != 0 || dcr != 0) {
                        c_row[px]      = hz6_clamp_u8((hz6_s32)c_row[px] + (dcb >> 1));
                        c_row[px + 1U] = hz6_clamp_u8((hz6_s32)c_row[px + 1U] + (dcr >> 1));
                    }
                }
            }
            continue;
        }

        if (tor_r != 0U) {
            hz6_hlerp_tile_v6(vr_q15, gx_r + t0, fx_r + t0, tile_sr, tn);
        } else {
            for (hz6_u32 z = 0U; z < tn; ++z) tile_sr[z] = 0U;
        }
        if (tor_g != 0U) {
            hz6_hlerp_tile_v6(vg_q15, gx_g + t0, fx_g + t0, tile_sg, tn);
        }

        hz6_comp_tile_v6(y_row + t0, c_row + t0,
                         tile_sr, tor_g ? tile_sg : (const hz6_u16 *)0,
                         dcb_stash + (t0 >> 1), dcr_stash + (t0 >> 1),
                         tn | (chroma_mode << 16), bayer_row, cfg);
    }
}


/* ---- V6.2 LiveView NV12 Zero-Division & 2x2-Quad NEON+Scalar Kernels ---- */

static hz6_u32 HZ6_LV_NOINL hz6_div256_fast(hz6_u32 num, hz6_u32 denom) {
    if (denom == 0U) return 0U;
    if (num >= denom) return 256U;
    hz6_u32 bl = 32U - (hz6_u32)__builtin_clz(denom);
    if (bl <= 8U) {
        hz6_u32 d8 = denom << (8U - bl);
        hz6_u32 r = (hz6_u32)g_v6_recip_u16[d8 - 128U];
        hz6_u64 res = (((hz6_u64)num * (hz6_u64)r) << (16U - bl)) + (1ULL << 21);
        hz6_u32 v = (hz6_u32)(res >> 22);
        return (v > 256U) ? 256U : v;
    } else {
        hz6_u32 sh = bl - 8U;
        hz6_u32 d8 = denom >> sh;
        hz6_u32 r = (hz6_u32)g_v6_recip_u16[d8 - 128U];
        hz6_u64 res = ((hz6_u64)num * (hz6_u64)r) + (1ULL << (13U + sh));
        hz6_u32 v = (hz6_u32)(res >> (14U + sh));
        return (v > 256U) ? 256U : v;
    }
}

static hz6_u8 HZ6_MINSIZE_LV hz6_exp_toe_bias_cold(hz6_u32 hq, hz6_u32 bias) {
    if (hq == 0U) return 0U;
    hz6_u32 idx = hq >> 3;
    hz6_u32 v0  = g_v6_exp_to_srgb_toe_q8[idx];
    hz6_u32 q8  = v0 + (((hq & 7U) * (g_v6_exp_to_srgb_toe_q8[idx + 1U] - v0) + 4U) >> 3);
    return (hz6_u8)((q8 + bias) >> 8);
}

/* Zero-stack O(256) closed-form monotone exposure->sRGB + unchanged-dh LUT builder for LiveView NV12 (< 0.02 ms):
 *   - lut->hmax[bi][0..255]   : exact last hq in [0..65535] with hz6_exp_to_srgb_fast(hq, bv, dither_en) <= v
 *   - lut->exp_min[0..8191]   : min_bi srgb_fast(k << 3) -> 3-insn branchless hz6_exp_to_srgb_lut across ALL 0..65535!
 *   - lut->dh_unch[bi][0..95] : exact uncapped [0..255] unchanged dh threshold for dark pixels c < 96
 *   - lut->cw0_hmax[bi]       : exact global min unchanged dh threshold over c = 0..254 */
#if defined(HZ6_STANDALONE)
HZ6_LINK void HZ6_MINSIZE_EXT hz6_build_lv_dhu_v6(
    Hz6ExpLut *lut, hz6_u32 dither_en)
{
    hz6_u32 n_rows = dither_en ? 16U : 1U;
    for (hz6_u32 bi = 0U; bi < n_rows; ++bi) {
        hz6_u32 bias = dither_en ? (8U + (bi << 4)) : 128U;
        hz6_u32 hq_t = 0U;
        hz6_u32 idx  = 2U;
        for (hz6_u32 v = 0U; v < 255U; ++v) {
            hz6_u32 th = ((v + 1U) << 8) - bias;
            hz6_u32 hm;
            if (th <= 9990U) {
                while (hq_t < 511U) {
                    hz6_u32 nh  = hq_t + 1U;
                    hz6_u32 ti  = nh >> 3;
                    hz6_u32 tv0 = g_v6_exp_to_srgb_toe_q8[ti];
                    hz6_u32 tq8 = tv0 + (((nh & 7U) * (g_v6_exp_to_srgb_toe_q8[ti + 1U] - tv0) + 4U) >> 3);
                    if (tq8 >= th) break;
                    hq_t = nh;
                }
                hm = hq_t;
            } else {
                while (idx < 255U && (hz6_u32)g_v6_exp_to_srgb_hi_q8[idx + 1U] < th) {
                    ++idx;
                }
                if (th > (hz6_u32)g_v6_exp_to_srgb_hi_q8[256]) {
                    hm = 65535U;
                } else {
                    hz6_u32 v0  = g_v6_exp_to_srgb_hi_q8[idx];
                    hz6_u32 dv  = (hz6_u32)g_v6_exp_to_srgb_hi_q8[idx + 1U] - v0;
                    hz6_u32 f   = (((th - v0) << 8) - 129U) / dv;
                    if (f > 255U) f = 255U;
                    hm = (idx << 8) + f;
                }
            }
            lut->hmax[bi][v] = (hz6_u16)hm;
        }
        lut->hmax[bi][255] = 65535U;

        hz6_u32 gmin = 255U;
        for (hz6_u32 c = 0U; c < 255U; ++c) {
            hz6_u32 hr = (hz6_u32)g_v6_srgb_to_exp_q16[c];
            hz6_u32 hm = (hz6_u32)lut->hmax[bi][c];
            hz6_u32 d  = (hm >= hr) ? (hm - hr) : 0U;
            if (d < gmin) gmin = d;
            if (c < 96U) lut->dh_unch[bi][c] = (hz6_u8)(d > 255U ? 255U : d);
        }
        lut->cw0_hmax[bi] = (hz6_u16)gmin;
    }

    hz6_u32 k = 0U;
    for (hz6_u32 v = 0U; v < 255U; ++v) {
        hz6_u32 kend = ((hz6_u32)lut->hmax[0][v] >> 3) + 1U;
        if (kend > 8192U) kend = 8192U;
        for (; k < kend; ++k) lut->exp_min[k] = (hz6_u8)v;
    }
    for (; k < 8192U; ++k) lut->exp_min[k] = 255U;
}
#endif /* HZ6_STANDALONE */

#if HZ6_NEON
static hz6_u64 HZ6_LV_NOINL hz6_s1_nv12_quad16_neon(
    const hz6_u8 *y_row0, const hz6_u8 *y_row1, const hz6_u8 *c_row,
    hz6_u8 *y_avg_out, hz6_u8 *y_span_out, hz6_u16 *y_sum4_out,
    hz6_s16 *dr_out, hz6_s16 *dg_out, hz6_s16 *db_out)
{
    uint8x16_t a0 = hz6_ld1_u8(y_row0);
    uint8x16_t a1 = hz6_ld1_u8(y_row0 + 16U);
    uint8x16_t b0 = hz6_ld1_u8(y_row1);
    uint8x16_t b1 = hz6_ld1_u8(y_row1 + 16U);

    hz6_st1_u16(y_sum4_out, vaddq_u16(vpaddlq_u8(a0), vpaddlq_u8(b0)));
    hz6_st1_u16(y_sum4_out + 8U, vaddq_u16(vpaddlq_u8(a1), vpaddlq_u8(b1)));

    uint8x16x2_t ua = vuzpq_u8(a0, a1);
    uint8x16x2_t ub = vuzpq_u8(b0, b1);
    uint8x16_t mx = vmaxq_u8(vmaxq_u8(ua.val[0], ua.val[1]), vmaxq_u8(ub.val[0], ub.val[1]));

    uint8x16x2_t uc = vuzpq_u8(hz6_ld1_u8(c_row), hz6_ld1_u8(c_row + 16U));
    {
        /* Exact 7-instruction byte-wise UV upper-bound skip across all 65,536 CbCr pairs */
        uint8x16_t v128u = vdupq_n_u8(128U);
        uint8x16_t dp = vmaxq_u8(vabdq_u8(uc.val[0], v128u), vabdq_u8(uc.val[1], v128u));
        uint8x16_t ub_rg = vqaddq_u8(mx, vqaddq_u8(dp, vshrq_n_u8(vqaddq_u8(dp, vdupq_n_u8(1U)), 1)));
        if (!hz6_nz_q128(vreinterpretq_u64_u8(vcgeq_u8(ub_rg, vdupq_n_u8(89U))))) {
            return 0ULL;
        }
    }
    int16x8_t c128 = vdupq_n_s16(128);
    int32x4_t v128 = vdupq_n_s32(128);
    int16x4_t v359 = vdup_n_s16(359);
    int16x4_t v88  = vdup_n_s16(88);
    int16x4_t v183 = vdup_n_s16(183);

    int16x8_t cb_lo = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(uc.val[0]))), c128);
    int16x8_t cr_lo = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(uc.val[1]))), c128);
    int16x8_t dr_lo = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cr_lo), v359), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cr_lo), v359), 8));
    int16x8_t dg_lo = vnegq_s16(vcombine_s16(
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_low_s16(cb_lo), v88), vget_low_s16(cr_lo), v183), 8),
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_high_s16(cb_lo), v88), vget_high_s16(cr_lo), v183), 8)));

    int16x8_t cb_hi = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_high_u8(uc.val[0]))), c128);
    int16x8_t cr_hi = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_high_u8(uc.val[1]))), c128);
    int16x8_t dr_hi = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cr_hi), v359), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cr_hi), v359), 8));
    int16x8_t dg_hi = vnegq_s16(vcombine_s16(
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_low_s16(cb_hi), v88), vget_low_s16(cr_hi), v183), 8),
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_high_s16(cb_hi), v88), vget_high_s16(cr_hi), v183), 8)));

    int16x8_t mx_lo = vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(mx)));
    int16x8_t mx_hi = vreinterpretq_s16_u16(vmovl_u8(vget_high_u8(mx)));
    uint8x16_t vr = vcombine_u8(vqmovun_s16(vaddq_s16(mx_lo, dr_lo)),
                                vqmovun_s16(vaddq_s16(mx_hi, dr_hi)));
    uint8x16_t vg = vcombine_u8(vqmovun_s16(vaddq_s16(mx_lo, dg_lo)),
                                vqmovun_s16(vaddq_s16(mx_hi, dg_hi)));
    uint8x16_t vact = vcgeq_u8(vmaxq_u8(vr, vg), vdupq_n_u8(89U));
    hz6_u64 act64 = vget_lane_u64(vreinterpret_u64_u8(vshrn_n_u16(vreinterpretq_u16_u8(vact), 4)), 0)
                  & UINT64_C(0x1111111111111111);
    if (act64 == 0ULL) {
        return 0ULL;
    }

    uint8x8_t ha_lo = hz6_rhadd_u8(vget_low_u8(ua.val[0]),  vget_low_u8(ua.val[1]));
    uint8x8_t ha_hi = hz6_rhadd_u8(vget_high_u8(ua.val[0]), vget_high_u8(ua.val[1]));
    uint8x8_t hb_lo = hz6_rhadd_u8(vget_low_u8(ub.val[0]),  vget_low_u8(ub.val[1]));
    uint8x8_t hb_hi = hz6_rhadd_u8(vget_high_u8(ub.val[0]), vget_high_u8(ub.val[1]));
    uint8x16_t mn = vminq_u8(vminq_u8(ua.val[0], ua.val[1]), vminq_u8(ub.val[0], ub.val[1]));
    hz6_st1_u8(y_avg_out, vcombine_u8(hz6_rhadd_u8(ha_lo, hb_lo), hz6_rhadd_u8(ha_hi, hb_hi)));
    hz6_st1_u8(y_span_out, vsubq_u8(mx, mn));

    int16x4_t v454 = vdup_n_s16(454);
    int16x8_t db_lo = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cb_lo), v454), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cb_lo), v454), 8));
    int16x8_t db_hi = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cb_hi), v454), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cb_hi), v454), 8));

    hz6_st1_u16((hz6_u16 *)dr_out, vreinterpretq_u16_s16(dr_lo));
    hz6_st1_u16((hz6_u16 *)(dr_out + 8U), vreinterpretq_u16_s16(dr_hi));
    hz6_st1_u16((hz6_u16 *)dg_out, vreinterpretq_u16_s16(dg_lo));
    hz6_st1_u16((hz6_u16 *)(dg_out + 8U), vreinterpretq_u16_s16(dg_hi));
    hz6_st1_u16((hz6_u16 *)db_out, vreinterpretq_u16_s16(db_lo));
    hz6_st1_u16((hz6_u16 *)(db_out + 8U), vreinterpretq_u16_s16(db_hi));
    return act64;
}

#define HZ6_LV_YSPAN_THR 56U

/* Decodes 8 NV12 2x2 quads in 7 register args (x0..x6, zero stack args, zero Q-spills, zero umaxv helpers).
 * Returns 64-bit byte mask sp_gt_mask64 where byte j is 0x01 iff y_span[j] > HZ6_LV_YSPAN_THR (0x00 otherwise).
 *   - Smooth quads (byte j == 0x00): pre-clamped (R,G,B) stored in rgb_s_out[0..7, 8..15, 16..23]
 *   - Edge   quads (byte j == 0x01): dr_out[j], dg_out[j], db_out[j] populated */
static hz6_u64 HZ6_MENU_NOINL hz6_s3_nv12_quad8_neon(
    const hz6_u8 *y_row0, const hz6_u8 *y_row1, const hz6_u8 *c_row,
    hz6_u8 *rgb_s_out,
    hz6_s16 *dr_out, hz6_s16 *dg_out, hz6_s16 *db_out)
{
    uint8x16x2_t u = vuzpq_u8(hz6_ld1_u8(y_row0), hz6_ld1_u8(y_row1));
    uint8x16_t mx01 = vmaxq_u8(u.val[0], u.val[1]);
    uint8x16_t mn01 = vminq_u8(u.val[0], u.val[1]);
    uint8x8_t ymax = vmax_u8(vget_low_u8(mx01), vget_high_u8(mx01));
    uint8x8_t ymin = vmin_u8(vget_low_u8(mn01), vget_high_u8(mn01));
    hz6_u64 sp_gt_mask64 = vget_lane_u64(
        vreinterpret_u64_u8(vcgt_u8(vsub_u8(ymax, ymin), vdup_n_u8(HZ6_LV_YSPAN_THR))), 0);

    uint8x16_t raw_c = hz6_ld1_u8(c_row);
    uint8x16x2_t uc = vuzpq_u8(raw_c, raw_c);
    int16x8_t c128 = vdupq_n_s16(128);
    int16x8_t cb = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(uc.val[0]))), c128);
    int16x8_t cr = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(uc.val[1]))), c128);
    int32x4_t v128 = vdupq_n_s32(128);
    int16x4_t v359 = vdup_n_s16(359);
    int16x4_t v88  = vdup_n_s16(88);
    int16x4_t v183 = vdup_n_s16(183);
    int16x4_t v454 = vdup_n_s16(454);

    int16x8_t dr = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cr), v359), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cr), v359), 8));
    int16x8_t dg = vnegq_s16(vcombine_s16(
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_low_s16(cb), v88), vget_low_s16(cr), v183), 8),
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_high_s16(cb), v88), vget_high_s16(cr), v183), 8)));
    int16x8_t db = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cb), v454), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cb), v454), 8));

    if (sp_gt_mask64 != ~0ULL) {
        int16x8_t ya16 = vreinterpretq_s16_u16(hz6_yavg16_from_uzp(u));
        hz6_st1_8b(rgb_s_out,       vqmovun_s16(vaddq_s16(ya16, dr)));
        hz6_st1_8b(rgb_s_out + 8U,  vqmovun_s16(vaddq_s16(ya16, dg)));
        hz6_st1_8b(rgb_s_out + 16U, vqmovun_s16(vaddq_s16(ya16, db)));
    }
    if (sp_gt_mask64 != 0ULL) {
        hz6_st1_u16((hz6_u16 *)dr_out, vreinterpretq_u16_s16(dr));
        hz6_st1_u16((hz6_u16 *)dg_out, vreinterpretq_u16_s16(dg));
        hz6_st1_u16((hz6_u16 *)db_out, vreinterpretq_u16_s16(db));
    }
    return sp_gt_mask64 & UINT64_C(0x0101010101010101);
}
#else
#define HZ6_LV_YSPAN_THR 56U
#endif /* HZ6_NEON */

HZ6_LINK void HZ6_MENU_NOINL hz6_vlerp_row_u16_v6(
    const hz6_u16 *ra, const hz6_u16 *rb, hz6_u32 fy,
    hz6_u16 *dst, hz6_u32 n)
{
    hz6_u32 gx = 0U;
    hz6_u32 inv_fy = 256U - fy;
#if HZ6_NEON
    uint16x4_t vinv = vdup_n_u16((hz6_u16)inv_fy);
    uint16x4_t vfy  = vdup_n_u16((hz6_u16)fy);
    uint32x4_t v128 = vdupq_n_u32(128U);
    for (; gx + 8U <= n; gx += 8U) {
        uint16x8_t va = hz6_ld1_u16(ra + gx);
        uint16x8_t vb = hz6_ld1_u16(rb + gx);
        uint32x4_t lo = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_low_u16(va), vinv), vget_low_u16(vb), vfy));
        uint32x4_t hi = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_high_u16(va), vinv), vget_high_u16(vb), vfy));
        hz6_st1_u16(dst + gx, vcombine_u16(vshrn_n_u32(lo, 8), vshrn_n_u32(hi, 8)));
    }
#endif
#if defined(__clang__)
    #pragma clang loop vectorize(disable)
#endif
    for (; gx < n; ++gx) {
        dst[gx] = (hz6_u16)((inv_fy * (hz6_u32)ra[gx] + fy * (hz6_u32)rb[gx] + 128U) >> 8);
    }
}

/* Accumulate 16 whole 2x2 quad luma sums into acc_y[gx >> 1] and advance (gx, b_rem) by 32 px.
 * Proven exact for ALL integer block_size >= 1 because every gx1 cell spans 2*block_size (even!)
 * horizontal pixels = block_size whole 2x2 quads, NEVER splitting a quad across gx1! */
static inline void HZ6_LV_FN hz6_s1_nv12_accum_dark16_y(
    const hz6_u16 y_sum4[16], hz6_u32 block_size, hz6_u32 gw1,
    hz6_u32 *gx_io, hz6_u32 *b_rem_io, hz6_u32 *acc_y)
{
    hz6_u32 gx = *gx_io;
    hz6_u32 b_rem = *b_rem_io;
    if (block_size == 4U && b_rem == 4U && (gx & 1U) == 0U) {
        hz6_u32 gx1 = gx >> 1;
#if HZ6_NEON
        uint32x4_t s4 = vpaddlq_u16(vpaddq_u16(hz6_ld1_u16(y_sum4), hz6_ld1_u16(y_sum4 + 8U)));
        if (__builtin_expect(gx1 + 4U <= gw1, 1)) {
            hz6_st1_u32(acc_y + gx1, vaddq_u32(hz6_ld1_u32(acc_y + gx1), s4));
        } else {
            hz6_u32 _Alignas(16) t4[4];
            hz6_st1_u32(t4, s4);
            for (hz6_u32 i = 0U; i < 4U && gx1 + i < gw1; ++i) acc_y[gx1 + i] += t4[i];
        }
#else
        for (hz6_u32 q = 0U; q < 16U; q += 4U, ++gx1) {
            if (gx1 < gw1) {
                acc_y[gx1] += (hz6_u32)y_sum4[q] + y_sum4[q + 1U] + y_sum4[q + 2U] + y_sum4[q + 3U];
            }
        }
#endif
        *gx_io = gx + 8U;
        return;
    }

    hz6_u32 gx1 = gx >> 1;
    hz6_u32 rem1_q = (((gx & 1U) ? 0U : block_size) + b_rem) >> 1;
    hz6_u32 q = 0U;
    while (q < 16U) {
        hz6_u32 take = (16U - q < rem1_q) ? (16U - q) : rem1_q;
        if (gx1 < gw1) {
            hz6_u32 s = 0U;
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (hz6_u32 i = 0U; i < take; ++i) s += y_sum4[q + i];
            acc_y[gx1] += s;
        }
        q += take;
        if (take == rem1_q) {
            ++gx1;
            rem1_q = block_size;
        }
    }
    if (block_size == 6U) {
        hz6_u32 used = (6U - b_rem) + 32U;
        hz6_u32 q_adv = (used * 171U) >> 10;
        *gx_io = gx + q_adv;
        *b_rem_io = 6U - (used - q_adv * 6U);
        return;
    }
    hz6_u32 adv = 32U;
    while (adv >= b_rem) {
        adv -= b_rem;
        ++gx;
        b_rem = block_size;
    }
    *gx_io = gx;
    *b_rem_io = b_rem - adv;
}

static void HZ6_MINSIZE_EXT hz6_lv_s1_eval_hi_cold(
    hz6_u32 l_red_drv, hz6_u32 l_grn_drv,
    hz6_u32 min_r, hz6_u32 min_g, const Hz6S1Cfg *cfg,
    hz6_u32 *fr_out, hz6_u32 *sup_out, hz6_u32 *fg_out)
{
    hz6_u32 sup_r = 0U;
    *fr_out = (l_red_drv > min_r)
        ? hz6_eval_driver_inl(l_red_drv, cfg->knee_lo_r, cfg->slope_cont_r,
                              cfg->knee_hi_r, cfg->inv_span_hi_r, cfg->bquad_hi_r,
                              cfg->knee_sup_r, cfg->sup_boost_r, &sup_r) : 0U;
    *fg_out = (l_grn_drv > min_g)
        ? hz6_eval_driver_inl(l_grn_drv, cfg->knee_lo_g, cfg->slope_cont_g,
                              cfg->knee_hi_g, cfg->inv_span_hi_g, cfg->bquad_hi_g,
                              65535U, 0U, (hz6_u32 *)0) : 0U;
    *sup_out = sup_r;
}

HZ6_LINK void HZ6_LV_NOINL hz6_s1_accum_rowpair_nv12_v6(
    const hz6_u8 *y_row0, const hz6_u8 *y_row1, const hz6_u8 *c_row,
    hz6_u32 width, hz6_u32 block_size, hz6_u32 gw, hz6_u32 gw1,
    const Hz6S1Cfg *cfg,
    hz6_u32 *acc_r, hz6_u16 *max_r, hz6_u16 *hicnt_r,
    hz6_u32 *acc_sup, hz6_u32 *acc_g, hz6_u32 *acc_y)
{
    hz6_u32 gx = 0U, b_rem = block_size;
    hz6_u32 x = 0U;
    hz6_u32 min_r, min_g;
    hz6_s1_min_knees(cfg, &min_r, &min_g);
    const hz6_u32 min_r_s1 = (min_r < 47999U) ? min_r : 47999U;
    const hz6_u32 slope_r  = cfg->slope_cont_r;
    const hz6_u32 slope_g  = cfg->slope_cont_g;
    const hz6_u32 linear_200_ok =
        (min_r == cfg->knee_lo_r && min_g == cfg->knee_lo_g &&
         cfg->knee_hi_r >= 37852U && cfg->knee_sup_r >= 37852U &&
         cfg->knee_hi_g >= 37852U &&
         slope_r <= 520000U && slope_g <= 520000U) ? 1U : 0U;
    (void)linear_200_ok;
    hz6_u32 memo_tag = 0xFFFFFFFFU, memo_act = 0U;
    hz6_u32 memo_fr = 0U, memo_supr = 0U, memo_fg = 0U;
    hz6_u16 memo_tq = 0U, memo_hi = 0U;

    while (x < width) {
        hz6_u8 _Alignas(16) y_avg[16], y_span[16];
        hz6_u16 _Alignas(16) y_sum4[16];
        hz6_s16 _Alignas(16) dr[16], dg[16], db[16];
        hz6_u64 qmask64 = 0ULL;
        hz6_u32 gx0 = gx, b_rem0 = b_rem;
        hz6_u32 is_chunk32 = (x + 32U <= width) ? 1U : 0U;

        if (__builtin_expect(is_chunk32, 1)) {
#if HZ6_NEON
            qmask64 = hz6_s1_nv12_quad16_neon(y_row0 + x, y_row1 + x, c_row + x,
                                              y_avg, y_span, y_sum4, dr, dg, db);
#else
            for (hz6_u32 q = 0U; q < 16U; ++q) {
                hz6_u32 px = x + q * 2U;
                hz6_u32 y0e = y_row0[px], y0o = y_row0[px + 1U];
                hz6_u32 y1e = y_row1[px], y1o = y_row1[px + 1U];
                hz6_u32 h0 = (y0e + y0o + 1U) >> 1;
                hz6_u32 h1 = (y1e + y1o + 1U) >> 1;
                y_avg[q] = (hz6_u8)((h0 + h1 + 1U) >> 1);
                hz6_u32 mx = y0e > y0o ? y0e : y0o;
                hz6_u32 mx2 = y1e > y1o ? y1e : y1o;
                if (mx2 > mx) mx = mx2;
                hz6_u32 mn = y0e < y0o ? y0e : y0o;
                hz6_u32 mn2 = y1e < y1o ? y1e : y1o;
                if (mn2 < mn) mn = mn2;
                y_span[q] = (hz6_u8)(mx - mn);
                y_sum4[q] = (hz6_u16)(y0e + y0o + y1e + y1o);

                hz6_s32 cb = (hz6_s32)c_row[px] - 128;
                hz6_s32 cr = (hz6_s32)c_row[px + 1U] - 128;
                dr[q] = (hz6_s16)((359 * cr + 128) >> 8);
                dg[q] = (hz6_s16)(-((88 * cb + 183 * cr + 128) >> 8));
                db[q] = (hz6_s16)((454 * cb + 128) >> 8);
                hz6_u8 rmx = hz6_clamp_u8((hz6_s32)mx + dr[q]);
                hz6_u8 gmx = hz6_clamp_u8((hz6_s32)mx + dg[q]);
                if (rmx >= 89U || gmx >= 89U) qmask64 |= (1ULL << (q << 2));
            }
#endif
            hz6_s1_nv12_accum_dark16_y(y_sum4, block_size, gw1, &gx, &b_rem, acc_y);
            if (qmask64 == 0ULL) {
                x += 32U;
                continue;
            }
        } else {
            hz6_u32 nq = (width - x) >> 1;
#if defined(__clang__)
            #pragma clang loop vectorize(disable) unroll(disable)
#endif
            for (hz6_u32 q = 0U; q < nq; ++q) {
                hz6_u32 px = x + (q << 1);
                hz6_u32 y0e = y_row0[px], y0o = y_row0[px + 1U];
                hz6_u32 y1e = y_row1[px], y1o = y_row1[px + 1U];
                hz6_u32 h0 = (y0e + y0o + 1U) >> 1;
                hz6_u32 h1 = (y1e + y1o + 1U) >> 1;
                y_avg[q] = (hz6_u8)((h0 + h1 + 1U) >> 1);
                hz6_u32 mx = y0e > y0o ? y0e : y0o;
                hz6_u32 mx2 = y1e > y1o ? y1e : y1o;
                if (mx2 > mx) mx = mx2;
                hz6_u32 mn = y0e < y0o ? y0e : y0o;
                hz6_u32 mn2 = y1e < y1o ? y1e : y1o;
                if (mn2 < mn) mn = mn2;
                y_span[q] = (hz6_u8)(mx - mn);

                hz6_s32 cb = (hz6_s32)c_row[px] - 128;
                hz6_s32 cr = (hz6_s32)c_row[px + 1U] - 128;
                dr[q] = (hz6_s16)((359 * cr + 128) >> 8);
                dg[q] = (hz6_s16)(-((88 * cb + 183 * cr + 128) >> 8));
                db[q] = (hz6_s16)((454 * cb + 128) >> 8);
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 k = 0U; k < 2U; ++k) {
                    hz6_u32 gx1 = gx >> 1;
                    if (gx1 < gw1) acc_y[gx1] += (hz6_u32)y_row0[px + k] + (hz6_u32)y_row1[px + k];
                    if (--b_rem == 0U) { ++gx; b_rem = block_size; }
                }
                hz6_u8 rmx = hz6_clamp_u8((hz6_s32)mx + dr[q]);
                hz6_u8 gmx = hz6_clamp_u8((hz6_s32)mx + dg[q]);
                if (rmx >= 89U || gmx >= 89U) qmask64 |= (1ULL << (q << 2));
            }
        }

        while (qmask64 != 0ULL) {
            hz6_u32 q = (hz6_u32)__builtin_ctzll(qmask64) >> 2;
            qmask64 &= qmask64 - 1ULL;
            hz6_u32 off = q << 1;
            hz6_u32 px = x + off;
            hz6_u32 gx_q, b_rem_q;
            if (off < b_rem0) {
                gx_q = gx0;
                b_rem_q = b_rem0 - off;
            } else {
                hz6_u32 d = off - b_rem0;
                hz6_u32 stp = (block_size == 4U) ? (d >> 2)
                            : ((block_size == 6U) ? ((d * 171U) >> 10) : (d / block_size));
                gx_q = gx0 + 1U + stp;
                b_rem_q = block_size - (d - stp * block_size);
            }

            const hz6_s32 dr_q = dr[q], dg_q = dg[q], db_q = db[q];
            if (b_rem_q >= 2U && y_span[q] <= HZ6_LV_YSPAN_THR) {
                hz6_s32 Y = (hz6_s32)y_avg[q];
                hz6_u8 r8 = hz6_clamp_u8(Y + dr_q);
                hz6_u8 g8 = hz6_clamp_u8(Y + dg_q);
                if (r8 < 89U && g8 < 89U) continue;
                hz6_u8 b8 = hz6_clamp_u8(Y + db_q);
                hz6_u32 fr, sup_r, fg;
                hz6_u16 tot_q12, is_hi;
                hz6_u32 rgb_tag = ((hz6_u32)r8 << 16) | ((hz6_u32)g8 << 8) | (hz6_u32)b8;
                if (rgb_tag == memo_tag) {
                    if (!memo_act) continue;
                    fr = memo_fr; sup_r = memo_supr; fg = memo_fg; tot_q12 = memo_tq; is_hi = memo_hi;
                } else {
                    hz6_u32 lr = g_v6_srgb_to_lin_q16[r8];
                    hz6_u32 lg = g_v6_srgb_to_lin_q16[g8];
                    hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
                    hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
                    if (l_red_drv <= min_r_s1 && l_grn_drv <= min_g) {
                        memo_tag = rgb_tag; memo_act = 0U;
                        continue;
                    }
                    hz6_u32 warm_q8 = 256U;
                    if (__builtin_expect(b8 > r8, 0)) {
                        hz6_u32 lb = g_v6_srgb_to_lin_q16[b8];
                        if (lr * 4U < lb * 3U) {
                            if (lb > 0U) {
                                hz6_u32 t = hz6_div256_fast(lr, lb);
                                warm_q8 = (t * t + 128U) >> 8;
                            } else {
                                warm_q8 = 0U;
                            }
                        }
                    }
                    if (warm_q8 == 0U) {
                        memo_tag = rgb_tag; memo_act = 0U;
                        continue;
                    }
                    if (__builtin_expect(r8 <= 200U && g8 <= 200U && linear_200_ok, 1)) {
                        sup_r = 0U;
                        fr = (l_red_drv > min_r) ? (((l_red_drv - min_r) * slope_r + 32768U) >> 16) : 0U;
                        fg = (l_grn_drv > min_g) ? (((l_grn_drv - min_g) * slope_g + 32768U) >> 16) : 0U;
                        is_hi = 0U;
                    } else {
                        hz6_lv_s1_eval_hi_cold(l_red_drv, l_grn_drv, min_r, min_g, cfg, &fr, &sup_r, &fg);
                        is_hi = (l_red_drv >= 48000U) ? 1U : 0U;
                    }
                    if (__builtin_expect(warm_q8 < 256U, 0)) {
                        fr    = (fr    * warm_q8 + 128U) >> 8;
                        sup_r = (sup_r * warm_q8 + 128U) >> 8;
                        fg    = (fg    * warm_q8 + 128U) >> 8;
                    }
                    hz6_u32 tq = (fr + sup_r) >> 4;
                    tot_q12 = (hz6_u16)(tq > 65535U ? 65535U : tq);
                    memo_tag = rgb_tag; memo_act = 1U;
                    memo_fr = fr; memo_supr = sup_r; memo_fg = fg; memo_tq = tot_q12; memo_hi = is_hi;
                }
                hz6_u32 gx1k = gx_q >> 1;
                if (gx_q < gw) {
                    acc_r[gx_q] += fr << 2;
                    if (tot_q12 > max_r[gx_q]) max_r[gx_q] = tot_q12;
                    if (is_hi) hicnt_r[gx_q] += 4U;
                }
                if (gx1k < gw1) {
                    acc_sup[gx1k] += sup_r << 2;
                    acc_g[gx1k] += fg << 2;
                }
            } else {
                hz6_s32 y00 = (hz6_s32)y_row0[px], y01 = (hz6_s32)y_row0[px + 1U];
                hz6_s32 y10 = (hz6_s32)y_row1[px], y11 = (hz6_s32)y_row1[px + 1U];
                hz6_s32 mx0 = (y00 > y01) ? y00 : y01;
                hz6_s32 mx1 = (y10 > y11) ? y10 : y11;
                hz6_s32 ymx = (mx0 > mx1) ? mx0 : mx1;
                hz6_u8 r_mx = hz6_clamp_u8(ymx + dr_q);
                hz6_u8 g_mx = hz6_clamp_u8(ymx + dg_q);
                if (r_mx < 89U && g_mx < 89U) continue;
                hz6_u32 lr_mx = g_v6_srgb_to_lin_q16[r_mx];
                hz6_u32 lg_mx = g_v6_srgb_to_lin_q16[g_mx];
                if (((232U * lr_mx + 24U * lg_mx + 128U) >> 8) <= min_r_s1 &&
                    ((54U  * lr_mx + 202U * lg_mx + 128U) >> 8) <= min_g) {
                    continue;
                }

                const hz6_u32 same_gx = (b_rem_q >= 2U) ? 1U : 0U;
                hz6_u32 q_fr = 0U, q_sup = 0U, q_fg = 0U, q_tq = 0U, q_hi = 0U, q_any = 0U;
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 s = 0U; s < 4U; ++s) {
                    hz6_s32 Y = (s < 2U) ? ((s == 0U) ? y00 : y10) : ((s == 2U) ? y01 : y11);
                    hz6_u8 r8 = hz6_clamp_u8(Y + dr_q);
                    hz6_u8 g8 = hz6_clamp_u8(Y + dg_q);
                    if (r8 < 89U && g8 < 89U) continue;
                    hz6_u32 lr = g_v6_srgb_to_lin_q16[r8];
                    hz6_u32 lg = g_v6_srgb_to_lin_q16[g8];
                    hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
                    hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
                    if (l_red_drv <= min_r_s1 && l_grn_drv <= min_g) continue;
                    hz6_u8 b8 = hz6_clamp_u8(Y + db_q);
                    hz6_u32 warm_q8 = 256U;
                    if (__builtin_expect(b8 > r8, 0)) {
                        hz6_u32 lb = g_v6_srgb_to_lin_q16[b8];
                        if (lr * 4U < lb * 3U) {
                            if (lb > 0U) {
                                hz6_u32 t = hz6_div256_fast(lr, lb);
                                warm_q8 = (t * t + 128U) >> 8;
                            } else {
                                warm_q8 = 0U;
                            }
                        }
                    }
                    if (warm_q8 == 0U) continue;
                    hz6_u32 fr, sup_r = 0U, fg, is_hi = 0U;
                    if (__builtin_expect(r8 <= 200U && g8 <= 200U && linear_200_ok, 1)) {
                        fr = (l_red_drv > min_r) ? (((l_red_drv - min_r) * slope_r + 32768U) >> 16) : 0U;
                        fg = (l_grn_drv > min_g) ? (((l_grn_drv - min_g) * slope_g + 32768U) >> 16) : 0U;
                    } else {
                        hz6_lv_s1_eval_hi_cold(l_red_drv, l_grn_drv, min_r, min_g, cfg, &fr, &sup_r, &fg);
                        is_hi = (l_red_drv >= 48000U) ? 1U : 0U;
                    }
                    if (__builtin_expect(warm_q8 < 256U, 0)) {
                        fr    = (fr    * warm_q8 + 128U) >> 8;
                        sup_r = (sup_r * warm_q8 + 128U) >> 8;
                        fg    = (fg    * warm_q8 + 128U) >> 8;
                    }
                    hz6_u32 tq = (fr + sup_r) >> 4;
                    if (tq > 65535U) tq = 65535U;
                    if (__builtin_expect(same_gx, 1)) {
                        q_fr += fr; q_sup += sup_r; q_fg += fg;
                        if (tq > q_tq) q_tq = tq;
                        q_hi += is_hi; q_any = 1U;
                    } else {
                        hz6_u32 gxk = (s < 2U) ? gx_q : (gx_q + 1U);
                        hz6_u32 gx1k = gxk >> 1;
                        if (gxk < gw) {
                            acc_r[gxk] += fr;
                            if ((hz6_u16)tq > max_r[gxk]) max_r[gxk] = (hz6_u16)tq;
                            if (is_hi) hicnt_r[gxk] += 1U;
                        }
                        if (gx1k < gw1) {
                            acc_sup[gx1k] += sup_r;
                            acc_g[gx1k] += fg;
                        }
                    }
                }
                if (q_any) {
                    hz6_u32 gx1k = gx_q >> 1;
                    if (gx_q < gw) {
                        acc_r[gx_q] += q_fr;
                        if ((hz6_u16)q_tq > max_r[gx_q]) max_r[gx_q] = (hz6_u16)q_tq;
                        if (q_hi) hicnt_r[gx_q] += (hz6_u16)q_hi;
                    }
                    if (gx1k < gw1) {
                        acc_sup[gx1k] += q_sup;
                        acc_g[gx1k] += q_fg;
                    }
                }
            }
        }
        x = is_chunk32 ? (x + 32U) : width;
    }
}

static inline __attribute__((always_inline)) hz6_u32 hz6_lut_dir_q8(const hz6_u8 tbl[257], hz6_u32 dh_r) {
    if (dh_r >= 8192U) return (hz6_u32)tbl[256];
    hz6_u32 idx = dh_r >> 5;
    hz6_u32 f = dh_r & 31U;
    return ((32U - f) * (hz6_u32)tbl[idx] + f * (hz6_u32)tbl[idx + 1U] + 16U) >> 5;
}

/* Highlight ambient helper for LiveView S3 (max(R,G) > 200): inline GPR driver (0 preserve_all dumps!). */
static void HZ6_NOINL hz6_lv_amb_hi_cold(
    hz6_u32 l_red_drv, hz6_u32 l_grn_drv, hz6_u32 warm_q8,
    hz6_u32 min_r, hz6_u32 min_g, const Hz6CompCfg *cfg,
    hz6_u32 *amb_r_out, hz6_u32 *amb_g_out)
{
    hz6_u32 amb_r = 0U, amb_g = 0U;
    if (l_red_drv > min_r) {
        hz6_u32 sup_px = 0U;
        hz6_u32 fr_px = hz6_eval_driver_inl(l_red_drv, cfg->s1.knee_lo_r, cfg->s1.slope_cont_r,
                                            cfg->s1.knee_hi_r, cfg->s1.inv_span_hi_r, cfg->s1.bquad_hi_r,
                                            cfg->s1.knee_sup_r, cfg->s1.sup_boost_r, &sup_px);
        if (warm_q8 < 256U) {
            fr_px  = (fr_px  * warm_q8 + 128U) >> 8;
            sup_px = (sup_px * warm_q8 + 128U) >> 8;
        }
        hz6_u32 flat_tot_r = (fr_px + ((sup_px * 28U + 128U) >> 8)) >> 4;
        amb_r = (hz6_u32)(((hz6_u64)flat_tot_r * cfg->k_r_q12 + 2048ULL) >> 12);
        amb_r = (amb_r * cfg->comp_gain_q8 + 32U) >> 6;
    }
    if (l_grn_drv > min_g) {
        hz6_u32 fg_px = hz6_eval_driver_inl(l_grn_drv, cfg->s1.knee_lo_g, cfg->s1.slope_cont_g,
                                            cfg->s1.knee_hi_g, cfg->s1.inv_span_hi_g, cfg->s1.bquad_hi_g,
                                            65535U, 0U, (hz6_u32 *)0);
        if (warm_q8 < 256U) {
            fg_px = (fg_px * warm_q8 + 128U) >> 8;
        }
        hz6_u32 flat_tot_g = fg_px >> 4;
        amb_g = (hz6_u32)(((hz6_u64)flat_tot_g * cfg->k_g_q12 + 2048ULL) >> 12);
        amb_g = (amb_g * cfg->comp_gain_q8 + 128U) >> 8;
    }
    *amb_r_out = amb_r;
    *amb_g_out = amb_g;
}

/* Cold DIR blue/cyan/highlight veil & core gate (<0.8% of pixels: dh_r > 73 && (B > G || B > R+60 || max_rg > 216))
 * outlined so the hot inline pixel loop needs zero l_cached/lg/lb registers and zero extra div256 copies! */
static hz6_u32 HZ6_MINSIZE_LV hz6_lv_dir_gate_cold(
    hz6_u32 R, hz6_u32 G, hz6_u32 B, hz6_u32 max_rg, hz6_u32 contrast_w)
{
    hz6_u32 core_w = (max_rg <= 216U) ? 256U : (((248U - max_rg) * 256U) >> 5);
    hz6_u32 veil_w = 256U;
    if (B > G) {
        hz6_u32 lg = g_v6_srgb_to_lin_q16[G];
        hz6_u32 lb = g_v6_srgb_to_lin_q16[B];
        if (lb > lg) {
            hz6_u32 lg_reg = lg + 1536U;
            hz6_u32 lg_lo = lg_reg + ((lg_reg * 3U) >> 2);
            hz6_u32 lg_hi = (lg_reg << 1) + (lg_reg >> 1);
            if (lb >= lg_hi) veil_w = 0U;
            else if (lb > lg_lo) veil_w = hz6_div256_fast(lg_hi - lb, lg_hi - lg_lo);
        }
    }
    if (B > R) {
        hz6_u32 sb = B - R;
        if (sb >= 92U) veil_w = 0U;
        else if (sb > 60U) veil_w = (veil_w * (92U - sb) * 8U + 128U) >> 8;
    }
    return (((veil_w * contrast_w + 128U) >> 8) * core_w + 128U) >> 8;
}

/* Compile-time 1.6 KiB L1-pinned unchanged-dh table for dark LiveView pixels (c < 96, 0.00 ms S3prep!):
 *   - Rows 0..15: Bayer dither phases bi = 0..15 (bias = 8 + 16*bi)
 *   - Row 16    : dither_en == 0 (bias = 128) */
static const hz6_u8 _Alignas(16) g_v6_lv_dhu_dark[17][96] HZ6_RO = {
    {  7U,  6U,  7U,  7U,  8U,  8U,  8U,  8U,  8U,  9U,  9U, 10U, 10U, 11U, 12U, 12U, 13U, 14U, 14U, 15U, 15U, 16U, 17U, 17U, 18U, 20U, 19U, 21U, 22U, 22U, 22U, 23U, 24U, 25U, 26U, 27U, 27U, 28U, 28U, 31U, 33U, 36U, 38U, 38U, 38U, 38U, 37U, 35U, 33U, 35U, 38U, 39U, 40U, 39U, 38U, 36U, 34U, 38U, 41U, 43U, 43U, 44U, 43U, 45U, 48U, 50U, 51U, 51U, 50U, 52U, 54U, 54U, 54U, 54U, 54U, 55U, 56U, 55U, 54U, 55U, 58U, 60U, 61U, 62U, 64U, 66U, 67U, 67U, 69U, 70U, 71U, 70U, 71U, 71U, 70U, 71U },
    {  6U,  6U,  7U,  6U,  7U,  8U,  7U,  8U,  8U,  8U,  8U,  9U,  9U, 10U, 11U, 11U, 12U, 13U, 14U, 14U, 14U, 15U, 16U, 16U, 17U, 19U, 18U, 20U, 21U, 21U, 21U, 22U, 23U, 24U, 24U, 26U, 26U, 26U, 27U, 30U, 32U, 34U, 36U, 37U, 37U, 36U, 35U, 33U, 31U, 33U, 36U, 37U, 38U, 37U, 36U, 34U, 32U, 35U, 38U, 40U, 41U, 42U, 41U, 42U, 45U, 47U, 48U, 49U, 47U, 49U, 51U, 51U, 51U, 51U, 50U, 51U, 52U, 51U, 50U, 51U, 54U, 56U, 57U, 58U, 60U, 62U, 64U, 63U, 65U, 66U, 67U, 66U, 67U, 67U, 66U, 66U },
    {  6U,  5U,  6U,  6U,  7U,  7U,  7U,  7U,  7U,  8U,  8U,  9U,  9U, 10U, 10U, 10U, 11U, 12U, 13U, 13U, 14U, 15U, 15U, 16U, 16U, 18U, 17U, 19U, 20U, 20U, 20U, 21U, 22U, 23U, 23U, 24U, 25U, 25U, 25U, 28U, 30U, 32U, 35U, 35U, 35U, 34U, 34U, 32U, 29U, 31U, 34U, 35U, 36U, 35U, 34U, 32U, 29U, 33U, 36U, 38U, 39U, 40U, 38U, 40U, 42U, 45U, 45U, 46U, 45U, 46U, 48U, 49U, 48U, 48U, 47U, 48U, 49U, 48U, 47U, 47U, 51U, 52U, 54U, 54U, 56U, 59U, 60U, 59U, 61U, 62U, 63U, 62U, 62U, 63U, 62U, 61U },
    {  5U,  5U,  6U,  6U,  6U,  7U,  6U,  7U,  7U,  7U,  7U,  8U,  8U,  9U, 10U, 10U, 11U, 12U, 12U, 12U, 13U, 14U, 15U, 15U, 15U, 17U, 16U, 18U, 19U, 19U, 19U, 19U, 21U, 22U, 22U, 23U, 23U, 23U, 24U, 26U, 29U, 31U, 33U, 33U, 34U, 33U, 32U, 30U, 27U, 29U, 31U, 33U, 34U, 33U, 32U, 30U, 27U, 31U, 33U, 35U, 36U, 37U, 36U, 37U, 39U, 42U, 43U, 43U, 42U, 43U, 45U, 46U, 45U, 45U, 44U, 45U, 46U, 45U, 44U, 44U, 47U, 49U, 50U, 51U, 52U, 55U, 56U, 55U, 57U, 58U, 59U, 57U, 58U, 58U, 57U, 57U },
    {  5U,  5U,  5U,  5U,  6U,  6U,  6U,  7U,  6U,  7U,  7U,  8U,  8U,  9U,  9U,  9U, 10U, 11U, 11U, 11U, 12U, 13U, 14U, 14U, 14U, 16U, 15U, 17U, 17U, 18U, 18U, 18U, 20U, 20U, 21U, 22U, 22U, 22U, 23U, 25U, 27U, 29U, 31U, 32U, 32U, 31U, 30U, 29U, 26U, 27U, 29U, 31U, 32U, 31U, 30U, 28U, 25U, 28U, 31U, 33U, 34U, 35U, 34U, 34U, 37U, 39U, 40U, 40U, 39U, 40U, 42U, 43U, 42U, 42U, 41U, 42U, 43U, 42U, 41U, 40U, 43U, 45U, 46U, 47U, 49U, 51U, 52U, 51U, 53U, 54U, 55U, 53U, 54U, 54U, 53U, 52U },
    {  4U,  4U,  5U,  5U,  5U,  6U,  5U,  6U,  6U,  6U,  6U,  7U,  7U,  8U,  9U,  8U,  9U, 10U, 11U, 11U, 11U, 12U, 13U, 13U, 13U, 15U, 14U, 16U, 16U, 17U, 17U, 17U, 18U, 19U, 19U, 20U, 20U, 21U, 21U, 23U, 25U, 28U, 30U, 30U, 30U, 29U, 29U, 27U, 24U, 25U, 27U, 29U, 30U, 29U, 28U, 26U, 23U, 26U, 29U, 30U, 31U, 32U, 31U, 31U, 34U, 37U, 37U, 38U, 36U, 37U, 39U, 40U, 39U, 39U, 37U, 38U, 39U, 38U, 37U, 36U, 40U, 41U, 43U, 43U, 45U, 47U, 48U, 47U, 49U, 50U, 50U, 49U, 50U, 50U, 49U, 47U },
    {  4U,  4U,  4U,  4U,  5U,  5U,  5U,  6U,  5U,  6U,  6U,  7U,  7U,  8U,  8U,  8U,  9U,  9U, 10U, 10U, 10U, 11U, 12U, 12U, 12U, 14U, 13U, 15U, 15U, 16U, 16U, 16U, 17U, 18U, 18U, 19U, 19U, 19U, 20U, 21U, 24U, 26U, 28U, 28U, 29U, 28U, 27U, 25U, 23U, 23U, 25U, 27U, 28U, 27U, 26U, 24U, 21U, 23U, 26U, 28U, 29U, 30U, 29U, 29U, 31U, 34U, 34U, 35U, 34U, 34U, 36U, 37U, 36U, 36U, 34U, 35U, 36U, 35U, 34U, 33U, 36U, 38U, 39U, 40U, 41U, 43U, 44U, 43U, 45U, 45U, 46U, 45U, 45U, 45U, 44U, 42U },
    {  4U,  3U,  4U,  4U,  4U,  5U,  4U,  5U,  5U,  5U,  5U,  6U,  6U,  7U,  7U,  7U,  8U,  9U,  9U,  9U, 10U, 11U, 11U, 11U, 12U, 13U, 12U, 14U, 14U, 14U, 15U, 15U, 16U, 16U, 17U, 17U, 18U, 18U, 18U, 20U, 22U, 24U, 26U, 27U, 27U, 26U, 25U, 24U, 21U, 21U, 23U, 25U, 26U, 25U, 24U, 22U, 19U, 21U, 24U, 26U, 26U, 27U, 26U, 26U, 29U, 31U, 32U, 32U, 31U, 31U, 33U, 34U, 33U, 33U, 31U, 32U, 33U, 32U, 31U, 29U, 32U, 34U, 36U, 36U, 37U, 39U, 40U, 39U, 41U, 41U, 42U, 41U, 41U, 41U, 40U, 38U },
    {  3U,  3U,  3U,  3U,  4U,  4U,  4U,  5U,  4U,  5U,  5U,  6U,  5U,  6U,  7U,  7U,  7U,  8U,  8U,  8U,  9U, 10U, 10U, 10U, 11U, 12U, 11U, 13U, 13U, 13U, 13U, 14U, 15U, 15U, 15U, 16U, 16U, 16U, 17U, 18U, 20U, 23U, 25U, 25U, 25U, 25U, 24U, 22U, 19U, 19U, 21U, 23U, 24U, 23U, 22U, 20U, 17U, 18U, 21U, 23U, 24U, 25U, 24U, 23U, 26U, 28U, 29U, 30U, 28U, 28U, 30U, 31U, 30U, 30U, 28U, 29U, 30U, 29U, 28U, 26U, 29U, 30U, 32U, 32U, 33U, 35U, 36U, 36U, 36U, 37U, 38U, 37U, 37U, 37U, 36U, 34U },
    {  3U,  2U,  3U,  3U,  3U,  4U,  3U,  4U,  4U,  5U,  4U,  5U,  5U,  6U,  6U,  6U,  7U,  7U,  8U,  7U,  8U,  9U,  9U,  9U, 10U, 11U, 10U, 11U, 12U, 12U, 12U, 12U, 14U, 14U, 14U, 15U, 15U, 15U, 15U, 16U, 19U, 21U, 23U, 23U, 24U, 23U, 22U, 20U, 18U, 17U, 19U, 21U, 22U, 21U, 20U, 18U, 15U, 16U, 19U, 21U, 22U, 23U, 21U, 20U, 23U, 26U, 26U, 27U, 25U, 25U, 27U, 28U, 27U, 27U, 25U, 25U, 26U, 25U, 24U, 22U, 25U, 27U, 28U, 29U, 29U, 31U, 33U, 32U, 32U, 33U, 34U, 33U, 32U, 32U, 31U, 29U },
    {  2U,  2U,  2U,  2U,  3U,  3U,  3U,  4U,  3U,  4U,  4U,  5U,  4U,  5U,  6U,  5U,  6U,  7U,  7U,  7U,  7U,  8U,  8U,  8U,  9U, 10U,  9U, 10U, 11U, 11U, 11U, 11U, 12U, 13U, 13U, 13U, 14U, 14U, 14U, 15U, 17U, 19U, 22U, 22U, 22U, 21U, 20U, 19U, 16U, 15U, 17U, 19U, 20U, 19U, 18U, 16U, 13U, 14U, 16U, 18U, 19U, 20U, 19U, 18U, 20U, 23U, 24U, 24U, 23U, 22U, 24U, 25U, 24U, 24U, 22U, 22U, 23U, 22U, 21U, 19U, 22U, 23U, 25U, 25U, 25U, 27U, 29U, 28U, 28U, 29U, 30U, 29U, 28U, 28U, 27U, 25U },
    {  2U,  1U,  2U,  2U,  2U,  3U,  2U,  3U,  3U,  4U,  3U,  4U,  4U,  5U,  5U,  5U,  5U,  6U,  6U,  6U,  7U,  7U,  7U,  8U,  8U,  9U,  8U,  9U, 10U, 10U, 10U, 10U, 11U, 11U, 12U, 12U, 12U, 12U, 13U, 13U, 15U, 18U, 20U, 20U, 20U, 20U, 19U, 17U, 14U, 13U, 15U, 17U, 18U, 17U, 16U, 14U, 11U, 11U, 14U, 16U, 17U, 18U, 17U, 15U, 18U, 20U, 21U, 21U, 20U, 19U, 21U, 22U, 21U, 21U, 19U, 19U, 20U, 19U, 18U, 16U, 18U, 19U, 21U, 21U, 21U, 24U, 25U, 24U, 24U, 25U, 26U, 25U, 24U, 24U, 23U, 21U },
    {  1U,  1U,  1U,  1U,  2U,  2U,  2U,  3U,  2U,  3U,  3U,  4U,  3U,  4U,  4U,  4U,  5U,  5U,  6U,  5U,  6U,  6U,  7U,  7U,  7U,  8U,  7U,  8U,  9U,  9U,  9U,  9U, 10U, 10U, 10U, 11U, 11U, 11U, 11U, 12U, 14U, 16U, 18U, 19U, 19U, 18U, 17U, 15U, 13U, 11U, 13U, 15U, 16U, 15U, 14U, 12U,  9U,  9U, 12U, 13U, 14U, 15U, 14U, 13U, 15U, 17U, 18U, 19U, 17U, 16U, 18U, 19U, 18U, 18U, 16U, 16U, 17U, 16U, 15U, 13U, 14U, 16U, 17U, 18U, 18U, 20U, 21U, 20U, 20U, 21U, 22U, 20U, 19U, 19U, 18U, 16U },
    {  1U,  0U,  1U,  1U,  1U,  2U,  2U,  2U,  2U,  3U,  2U,  3U,  3U,  4U,  4U,  3U,  4U,  5U,  5U,  4U,  5U,  6U,  6U,  6U,  6U,  7U,  6U,  7U,  8U,  8U,  8U,  8U,  9U,  9U,  9U,  9U, 10U,  9U, 10U, 10U, 12U, 14U, 17U, 17U, 17U, 16U, 16U, 14U, 11U,  9U, 11U, 13U, 14U, 13U, 12U, 10U,  7U,  6U,  9U, 11U, 12U, 13U, 12U, 11U, 12U, 15U, 15U, 16U, 15U, 13U, 15U, 16U, 15U, 15U, 13U, 12U, 13U, 12U, 11U,  9U, 11U, 12U, 14U, 14U, 14U, 16U, 17U, 16U, 16U, 17U, 18U, 16U, 15U, 15U, 14U, 12U },
    {  0U,  0U,  0U,  0U,  1U,  1U,  1U,  2U,  1U,  2U,  2U,  3U,  2U,  3U,  3U,  3U,  3U,  4U,  4U,  4U,  4U,  5U,  5U,  5U,  5U,  6U,  5U,  6U,  7U,  7U,  7U,  7U,  8U,  8U,  8U,  8U,  8U,  8U,  8U,  8U, 11U, 13U, 15U, 15U, 15U, 15U, 14U, 12U,  9U,  7U,  9U, 11U, 12U, 11U, 10U,  8U,  5U,  4U,  7U,  9U,  9U, 10U,  9U,  8U,  9U, 12U, 13U, 13U, 12U, 10U, 12U, 13U, 12U, 12U, 10U,  9U, 10U,  9U,  8U,  6U,  7U,  8U, 10U, 10U, 10U, 12U, 13U, 12U, 12U, 13U, 13U, 12U, 11U, 11U, 10U,  8U },
    {  0U,  0U,  0U,  0U,  0U,  1U,  1U,  1U,  1U,  2U,  1U,  2U,  2U,  2U,  3U,  2U,  2U,  3U,  3U,  3U,  3U,  4U,  4U,  4U,  4U,  5U,  5U,  5U,  6U,  6U,  6U,  6U,  6U,  7U,  7U,  7U,  7U,  7U,  7U,  7U,  9U, 11U, 13U, 14U, 14U, 13U, 12U, 11U,  8U,  5U,  7U,  9U, 10U,  9U,  8U,  6U,  3U,  1U,  4U,  6U,  7U,  8U,  7U,  6U,  7U,  9U, 10U, 11U,  9U,  8U,  9U, 10U,  9U,  9U,  7U,  6U,  7U,  6U,  5U,  3U,  3U,  5U,  6U,  7U,  6U,  8U,  9U,  8U,  8U,  8U,  9U,  8U,  6U,  6U,  5U,  4U },
    {  3U,  3U,  4U,  3U,  4U,  5U,  4U,  5U,  5U,  5U,  5U,  6U,  6U,  7U,  7U,  7U,  8U,  8U,  9U,  9U,  9U, 10U, 10U, 11U, 11U, 12U, 12U, 13U, 14U, 14U, 14U, 14U, 15U, 16U, 16U, 17U, 17U, 17U, 18U, 19U, 21U, 23U, 26U, 26U, 26U, 25U, 25U, 23U, 20U, 20U, 22U, 24U, 25U, 24U, 23U, 21U, 18U, 20U, 23U, 24U, 25U, 26U, 25U, 25U, 27U, 30U, 30U, 31U, 30U, 29U, 31U, 32U, 32U, 32U, 30U, 30U, 31U, 30U, 29U, 27U, 31U, 32U, 34U, 34U, 35U, 37U, 38U, 38U, 39U, 39U, 40U, 39U, 39U, 39U, 38U, 36U },
};
static const hz6_u8 _Alignas(16) g_v6_lv_gmin[17] HZ6_RO = {
    6U, 6U, 5U, 5U, 5U, 4U, 4U, 3U, 3U, 2U, 2U, 1U, 1U, 0U, 0U, 0U, 3U
};

static inline __attribute__((always_inline)) void hz6_ycc_delta_1(
    hz6_s32 R, hz6_s32 G, hz6_s32 B,
    hz6_s32 R_new, hz6_s32 G_new, hz6_s32 B_new,
    hz6_s32 *dY_out, hz6_s32 *dcb_out, hz6_s32 *dcr_out)
{
    *dY_out = ((77 * R_new + 150 * G_new + 29 * B_new + 128) >> 8)
            - ((77 * R     + 150 * G     + 29 * B     + 128) >> 8);
    hz6_s32 dcb = ((-43 * R_new - 85 * G_new + (B_new << 7) + 128) >> 8)
                - ((-43 * R     - 85 * G     + (B     << 7) + 128) >> 8);
    __asm__("" : "+r"(dcb));
    *dcb_out = dcb;
    *dcr_out = (((R_new << 7) - 107 * G_new - 21 * B_new + 128) >> 8)
             - (((R     << 7) - 107 * G     - 21 * B     + 128) >> 8);
}

/* 10-instruction inline GPR exposure->sRGB conversion out of 514-byte L1-pinned hi_q8 (< 512 outlined). */
static inline __attribute__((always_inline)) hz6_u8 hz6_exp_to_srgb_fast_bias_inl(
    hz6_u32 hq, hz6_u32 bias)
{
    if (__builtin_expect(hq >= 512U, 1)) {
        if (__builtin_expect(hq >= 65536U, 0)) return 255U;
        hz6_u32 idx = hq >> 8;
        hz6_u32 v0  = g_v6_exp_to_srgb_hi_q8[idx];
        hz6_u32 q8  = v0 + (((hq & 255U) * (g_v6_exp_to_srgb_hi_q8[idx + 1U] - v0) + 128U) >> 8);
        return (hz6_u8)((q8 + bias) >> 8);
    }
    return hz6_exp_toe_bias_cold(hq, bias);
}

static hz6_u8 HZ6_NOINL hz6_exp_to_srgb_fast_bias_fn(hz6_u32 hq, hz6_u32 bias) {
    return hz6_exp_to_srgb_fast_bias_inl(hq, bias);
}

static __attribute__((unused)) hz6_u8 HZ6_MINSIZE_EXT hz6_exp_to_srgb_fast(
    hz6_u32 hq, hz6_s32 bayer_val, hz6_u32 dither_en)
{
    return hz6_exp_to_srgb_fast_bias_inl(hq, (hz6_u32)(128 + (dither_en ? (bayer_val * 8) : 0)));
}

/* Inline 7-instruction reciprocal cw for DIR (dh_r > 73 => ex_r >= 148 => denom >= 276 >= 256 => bl > 8 always!). */
static inline __attribute__((always_inline)) hz6_u32 hz6_lv_cw_dir_inl(hz6_u32 ex_r, hz6_u32 amb_r) {
    hz6_u32 denom = ex_r + (amb_r << 1) + 128U;
    hz6_u32 sh    = 24U - (hz6_u32)__builtin_clz(denom);
    hz6_u32 rec   = g_v6_recip_u16[(denom >> sh) - 128U];
    hz6_u32 cw    = (hz6_u32)((((hz6_u64)ex_r * rec) + (1ULL << (13U + sh))) >> (14U + sh));
    return (cw > 256U) ? 256U : cw;
}

typedef struct {
    hz6_u32 min_r;
    hz6_u32 min_g;
    hz6_u32 slope_r;
    hz6_u32 slope_g;
    hz6_u32 kr_q12;
    hz6_u32 kg_q12;
    hz6_u32 comp_gain_q8;
    hz6_u32 rg_bleed_q8;
    hz6_u32 has_g;
    hz6_u32 linear_200_ok;
    hz6_u32 memo_tag;
    hz6_u32 memo_ambr;
    hz6_u32 memo_ambr_thr;
    hz6_u32 memo_ambg_thr;
    hz6_u32 flags_r[2][4];
    const hz6_u8 *dhu_r[2][4];
    const Hz6CompCfg *cfg;
} Hz6LvTileCtx;

/* Unified zero-Q-spill single-pixel LiveView halation evaluator (~850 B in .ext_menu.halv6):
 * Shared by smooth midtone/DIR quads, contrast-edge (y_span > 56) subpixels, and scalar host builds.
 * Returns 0ULL if pixel (R,G,B) is unchanged, else packed (1 | dY<<16 | dcb<<32 | dcr<<48). */
static hz6_u64 HZ6_NOINL hz6_lv_eval_px_v6(
    hz6_u32 rgb24, hz6_u32 add_r, hz6_u32 add_g,
    hz6_u32 flags, Hz6LvTileCtx *tctx)
{
    const hz6_u32 R = (rgb24 >> 16) & 255U;
    const hz6_u32 G = (rgb24 >> 8) & 255U;
    const hz6_u32 B = rgb24 & 255U;
    const hz6_u32 bias = flags & 0xFFFFU;
    const hz6_u32 bi   = (flags >> 16) & 31U;
    const hz6_u32 max_rg = (R > G) ? R : G;
    const Hz6CompCfg *cfg = tctx->cfg;
    const hz6_u32 rg_bleed_q8 = tctx->rg_bleed_q8;
    hz6_u32 amb_r = 0U, ex_r, dh_r, dh_g;
    hz6_u8 R_new, G_new, B_new;

    if (max_rg < 89U) {
        const hz6_u32 is_sk = (add_r <= 146U && add_g == 0U) ? 1U : 0U;
        ex_r = add_r;
        dh_r = add_r >> 1;
        const hz6_u32 sthr = cfg->spill_thr;
        const hz6_u32 spill = (!is_sk && __builtin_expect(dh_r > sthr, 0))
                            ? (((dh_r - sthr) * cfg->spill_q8 + 128U) >> 8) : 0U;
        dh_g = ((add_g * cfg->g_ratio_q8 + 128U) >> 8)
             + ((dh_r * rg_bleed_q8 + 128U) >> 8) + spill;
        if (dh_r <= 73U) {
            const hz6_u8 *dhu = g_v6_lv_dhu_dark[bi];
            hz6_u32 r_unch = (dh_r <= (hz6_u32)dhu[R]);
            if (is_sk && r_unch) return 0ULL;
            hz6_u32 g_unch = (dh_g <= (hz6_u32)dhu[G]);
            if (r_unch & g_unch) return 0ULL;
            R_new = r_unch ? (hz6_u8)R : hz6_exp_to_srgb_fast_bias_fn((hz6_u32)g_v6_srgb_to_exp_q16[R] + dh_r, bias);
            G_new = g_unch ? (hz6_u8)G : hz6_exp_to_srgb_fast_bias_fn((hz6_u32)g_v6_srgb_to_exp_q16[G] + dh_g, bias);
            if (G_new < G) G_new = (hz6_u8)G;
            B_new = (hz6_u8)B;
            goto pack_ycc_delta;
        }
        if ((dh_r | dh_g) == 0U) return 0ULL;
    } else {
        if ((R & G) == 255U) return 0ULL;
        hz6_u32 amb_r_thr, amb_g_thr;
        if (rgb24 == tctx->memo_tag) {
            amb_r_thr = tctx->memo_ambr_thr;
            amb_g_thr = tctx->memo_ambg_thr;
            if (add_r <= amb_r_thr && add_g <= amb_g_thr) return 0ULL;
            amb_r = tctx->memo_ambr;
        } else {
            const hz6_u32 min_r = tctx->min_r;
            const hz6_u32 min_g = tctx->min_g;
            const hz6_u32 has_g = tctx->has_g;
            const hz6_u32 cg    = tctx->comp_gain_q8;
            hz6_u32 lr = g_v6_srgb_to_lin_q16[R];
            hz6_u32 lg = g_v6_srgb_to_lin_q16[G];
            hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
            hz6_u32 l_grn_drv = has_g ? ((54U * lr + 202U * lg + 128U) >> 8) : 0U;
            hz6_u32 amb_g = 0U;
            if (l_red_drv > min_r || (has_g && l_grn_drv > min_g)) {
                hz6_u32 warm_q8 = 256U;
                if (__builtin_expect(B > R, 0)) {
                    hz6_u32 lb = g_v6_srgb_to_lin_q16[B];
                    if (lr * 4U < lb * 3U) {
                        hz6_u32 t = (lb > 0U) ? hz6_div256_fast(lr, lb) : 0U;
                        warm_q8 = (lb > 0U) ? ((t * t + 128U) >> 8) : 0U;
                    }
                }
                if (warm_q8 > 0U) {
                    if (__builtin_expect(max_rg <= 200U && tctx->linear_200_ok, 1)) {
                        if (l_red_drv > min_r) {
                            hz6_u32 fr = ((l_red_drv - min_r) * tctx->slope_r + 32768U) >> 16;
                            if (warm_q8 < 256U) fr = (fr * warm_q8 + 128U) >> 8;
                            amb_r = ((((fr >> 4) * tctx->kr_q12 + 2048U) >> 12) * cg + 32U) >> 6;
                        }
                        if (has_g && l_grn_drv > min_g) {
                            hz6_u32 fg = ((l_grn_drv - min_g) * tctx->slope_g + 32768U) >> 16;
                            if (warm_q8 < 256U) fg = (fg * warm_q8 + 128U) >> 8;
                            amb_g = ((((fg >> 4) * tctx->kg_q12 + 2048U) >> 12) * cg + 128U) >> 8;
                        }
                    } else {
                        if (!has_g) l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
                        hz6_lv_amb_hi_cold(l_red_drv, l_grn_drv, warm_q8,
                                           min_r, min_g, cfg, &amb_r, &amb_g);
                    }
                }
            }
            amb_r_thr = amb_r + (amb_r >> 2);
            amb_g_thr = amb_g + (amb_g >> 2);
            tctx->memo_tag      = rgb24;
            tctx->memo_ambr     = amb_r;
            tctx->memo_ambr_thr = amb_r_thr;
            tctx->memo_ambg_thr = amb_g_thr;
            if (add_r <= amb_r_thr && add_g <= amb_g_thr) return 0ULL;
        }
        ex_r = (add_r > amb_r_thr) ? (add_r - amb_r_thr) : 0U;
        hz6_u32 ex_g = (add_g > amb_g_thr) ? (add_g - amb_g_thr) : 0U;
        if ((ex_r | ex_g) == 0U) return 0ULL;
        dh_r = ex_r >> 1;
        hz6_u32 sthr = cfg->spill_thr;
        hz6_u32 spill = (__builtin_expect(dh_r > sthr, 0))
                      ? (((dh_r - sthr) * cfg->spill_q8 + 128U) >> 8) : 0U;
        dh_g = ((ex_g * cfg->g_ratio_q8 + 128U) >> 8)
             + ((dh_r * rg_bleed_q8 + 128U) >> 8) + spill;
        if ((dh_r | dh_g) == 0U) return 0ULL;
    }

    {
        hz6_u32 hr = g_v6_srgb_to_exp_q16[R];
        hz6_u32 hg = g_v6_srgb_to_exp_q16[G];
        hz6_u32 hb = 0U, sub_b = 0U, sub_g = 0U;
        if (dh_r > 73U && max_rg < 248U && (B | G) != 0U) {
            hz6_u32 cw = hz6_lv_cw_dir_inl(ex_r, amb_r);
            hz6_u32 gate = (__builtin_expect(B > G || B > R + 60U || max_rg > 216U, 0))
                         ? hz6_lv_dir_gate_cold(R, G, B, max_rg, cw) : cw;
            if (gate > 0U) {
                if (B > 0U && cfg->dir_b_q8 > 0U) {
                    hb = g_v6_srgb_to_exp_q16[B];
                    hz6_u32 fb = (((hz6_lut_dir_q8(g_v6_dir_b_q8, dh_r) * cfg->dir_b_q8 + 128U) >> 8) * gate + 128U) >> 8;
                    if (fb > 204U) fb = 204U;
                    sub_b = (hb * fb + 128U) >> 8;
                }
                if (G > 0U && cfg->dir_g_q8 > 0U) {
                    hz6_u32 fg = (((hz6_lut_dir_q8(g_v6_dir_g_q8, dh_r) * cfg->dir_g_q8 + 128U) >> 8) * gate + 128U) >> 8;
                    if (fg > 96U) fg = 96U;
                    sub_g = (hg * fg + 128U) >> 8;
                }
            }
        }

        R_new = (dh_r == 0U || R >= 255U) ? (hz6_u8)R : hz6_exp_to_srgb_fast_bias_fn(hr + dh_r, bias);
        if (R_new < R) R_new = (hz6_u8)R;
        hz6_u32 hg_add = hg + dh_g;
        hz6_u32 hg_out = (hg_add > sub_g) ? (hg_add - sub_g) : 0U;
        if (hg_out == hg) {
            G_new = (hz6_u8)G;
        } else if (hg_out > hg) {
            G_new = (G >= 255U) ? 255U : hz6_exp_to_srgb_fast_bias_fn(hg_out, bias);
            if (G_new < G) G_new = (hz6_u8)G;
        } else {
            G_new = hz6_exp_to_srgb_fast_bias_fn(hg_out, bias);
        }
        B_new = (hz6_u8)B;
        if (sub_b != 0U && B != 0U) {
            B_new = hz6_exp_to_srgb_fast_bias_fn((hb > sub_b) ? (hb - sub_b) : 0U, bias);
            if (B_new > B) B_new = (hz6_u8)B;
        }
        if (R_new == R && G_new == G && B_new == B) return 0ULL;
    }

pack_ycc_delta:;
    hz6_s32 dY, dcb, dcr;
    hz6_ycc_delta_1((hz6_s32)R, (hz6_s32)G, (hz6_s32)B,
                    (hz6_s32)R_new, (hz6_s32)G_new, (hz6_s32)B_new,
                    &dY, &dcb, &dcr);
    return 1ULL
         | ((hz6_u64)(hz6_u16)(hz6_s16)dY  << 16)
         | ((hz6_u64)(hz6_u16)(hz6_s16)dcb << 32)
         | ((hz6_u64)(hz6_u16)(hz6_s16)dcr << 48);
}

/* Zero-Q-spill, L1-resident LiveView NV12 tile composite loop (0.00 ms S3prep, NEON == Scalar 0-Diff!). */
static void HZ6_FS_NOINL hz6_lv_comp_tile_v6(
    hz6_u8 *y_tile0, hz6_u8 *y_tile1, hz6_u8 *c_tile,
    const hz6_u16 *tile_sr, const hz6_u16 *tile_sg,
    hz6_u32 tn, hz6_u32 u_idx, const Hz6CompCfg *cfg)
{
    const hz6_u32 comp_gain_q8 = cfg->comp_gain_q8;
    const hz6_u32 has_g        = (tile_sg != (const hz6_u16 *)0) ? 1U : 0U;
    const hz6_u32 rg_bleed_q8  = cfg->rg_bleed_q8;
    const hz6_u32 dither_en    = cfg->dither_en;
    const hz6_u32 fast_z64_ok  =
        (comp_gain_q8 >= 128U && (((hz6_usize)tile_sr | (hz6_usize)tile_sg) & 7U) == 0U) ? 1U : 0U;
    hz6_u32 min_r, min_g;
    hz6_s1_min_knees(&cfg->s1, &min_r, &min_g);

    Hz6LvTileCtx tctx;
    tctx.min_r   = min_r;
    tctx.min_g   = min_g;
    tctx.slope_r = cfg->s1.slope_cont_r;
    tctx.slope_g = cfg->s1.slope_cont_g;
    tctx.kr_q12  = cfg->k_r_q12;
    tctx.kg_q12  = cfg->k_g_q12;
    tctx.comp_gain_q8 = comp_gain_q8;
    tctx.rg_bleed_q8  = rg_bleed_q8;
    tctx.has_g        = has_g;
    tctx.memo_tag     = 0xFFFFFFFFU;
    tctx.cfg          = cfg;
    tctx.linear_200_ok =
        (min_r == cfg->s1.knee_lo_r && min_g == cfg->s1.knee_lo_g &&
         cfg->s1.knee_hi_r >= 37852U && cfg->s1.knee_sup_r >= 37852U &&
         cfg->s1.knee_hi_g >= 37852U &&
         tctx.slope_r <= 110000U && tctx.slope_g <= 110000U &&
         ((tctx.kr_q12 | tctx.kg_q12) < 8192U) && comp_gain_q8 <= 510U) ? 1U : 0U;

    const hz6_u32 y0_base  = u_idx << 1;
    const hz6_u32 brow0    = y0_base & 3U;
    const hz6_u32 brow1    = (y0_base + 1U) & 3U;
    const hz6_u32 gskip_ok = (cfg->spill_thr >= 73U && rg_bleed_q8 <= 256U) ? 1U : 0U;
    hz6_u32 noop_e = 1U, noop_o = 1U;
    for (hz6_u32 c = 0U; c < 4U; ++c) {
        hz6_s32 bv0 = (hz6_s32)g_v6_bayer4[brow0][c];
        hz6_s32 bv1 = (hz6_s32)g_v6_bayer4[brow1][c];
        hz6_u32 bi0 = dither_en ? (((hz6_u32)(bv0 + 15)) >> 1) : 16U;
        hz6_u32 bi1 = dither_en ? (((hz6_u32)(bv1 + 15)) >> 1) : 16U;
        hz6_u32 bias0 = (hz6_u32)(128 + (dither_en ? (bv0 * 8) : 0));
        hz6_u32 bias1 = (hz6_u32)(128 + (dither_en ? (bv1 * 8) : 0));
        tctx.flags_r[0][c] = bias0 | (bi0 << 16);
        tctx.flags_r[1][c] = bias1 | (bi1 << 16);
        tctx.dhu_r[0][c]   = g_v6_lv_dhu_dark[bi0];
        tctx.dhu_r[1][c]   = g_v6_lv_dhu_dark[bi1];
        if (c == 0U && gskip_ok) noop_e = ((hz6_u32)g_v6_lv_gmin[bi0] << 1) | 1U;
        if (c == 2U && gskip_ok) noop_o = ((hz6_u32)g_v6_lv_gmin[bi0] << 1) | 1U;
    }

    const hz6_u8 *dhu_e   = tctx.dhu_r[0][0];
    const hz6_u8 *dhu_o   = tctx.dhu_r[0][2];
    const hz6_u32 flags_e = tctx.flags_r[0][0];
    const hz6_u32 flags_o = tctx.flags_r[0][2];

    for (hz6_u32 k = 0U; k < tn; k += 8U) {
        const hz6_u32 nq = (tn - k >= 8U) ? 8U : (tn - k);
        hz6_u32 sg_blk_nz = has_g;
        if (__builtin_expect(nq == 8U && fast_z64_ok, 1)) {
            const hz6_u64 *sr64 = (const hz6_u64 *)(const void *)(tile_sr + k);
            hz6_u64 nz = sr64[0] | sr64[1];
            hz6_u64 sg_nz64 = 0ULL;
            if (has_g) {
                const hz6_u64 *sg64 = (const hz6_u64 *)(const void *)(tile_sg + k);
                sg_nz64 = sg64[0] | sg64[1];
                nz |= sg_nz64;
            }
            if (nz == 0ULL) continue;
            sg_blk_nz = (sg_nz64 != 0ULL) ? 1U : 0U;
        }

        const hz6_u32 px_base = k << 1;
        hz6_u8  _Alignas(16) rgb_s[24];
        hz6_s16 _Alignas(16) dr_a[8], dg_a[8], db_a[8];
        hz6_u64 sp_gt_mask64 = 0ULL;

#if HZ6_NEON
        if (__builtin_expect(nq == 8U, 1)) {
            sp_gt_mask64 = hz6_s3_nv12_quad8_neon(
                y_tile0 + px_base, y_tile1 + px_base, c_tile + px_base,
                rgb_s, dr_a, dg_a, db_a);
        } else
#endif
        {
            for (hz6_u32 j = 0U; j < nq; ++j) {
                hz6_u32 px = px_base + (j << 1);
                hz6_u32 y0e = y_tile0[px], y0o = y_tile0[px + 1U];
                hz6_u32 y1e = y_tile1[px], y1o = y_tile1[px + 1U];
                hz6_u32 mx = y0e > y0o ? y0e : y0o, mx2 = y1e > y1o ? y1e : y1o;
                if (mx2 > mx) mx = mx2;
                hz6_u32 mn = y0e < y0o ? y0e : y0o, mn2 = y1e < y1o ? y1e : y1o;
                if (mn2 < mn) mn = mn2;
                hz6_s32 cb = (hz6_s32)c_tile[px] - 128;
                hz6_s32 cr = (hz6_s32)c_tile[px + 1U] - 128;
                hz6_s32 dr_j = (359 * cr + 128) >> 8;
                hz6_s32 dg_j = -((88 * cb + 183 * cr + 128) >> 8);
                hz6_s32 db_j = (454 * cb + 128) >> 8;
                if (mx - mn > HZ6_LV_YSPAN_THR) {
                    dr_a[j] = (hz6_s16)dr_j;
                    dg_a[j] = (hz6_s16)dg_j;
                    db_a[j] = (hz6_s16)db_j;
                    sp_gt_mask64 |= (1ULL << (j * 8U));
                } else {
                    hz6_s32 y_avg = (hz6_s32)((((y0e + y0o + 1U) >> 1) + ((y1e + y1o + 1U) >> 1) + 1U) >> 1);
                    rgb_s[j]       = hz6_clamp_u8(y_avg + dr_j);
                    rgb_s[8U + j]  = hz6_clamp_u8(y_avg + dg_j);
                    rgb_s[16U + j] = hz6_clamp_u8(y_avg + db_j);
                }
            }
        }

#if defined(__clang__)
        #pragma clang loop vectorize(disable) unroll(disable)
#endif
        for (hz6_u32 j = 0U; j < nq; ++j) {
            hz6_u32 add_r = ((hz6_u32)tile_sr[k + j] * comp_gain_q8 + 32U) >> 6;
            hz6_u32 add_g = sg_blk_nz ? (((hz6_u32)tile_sg[k + j] * comp_gain_q8 + 128U) >> 8) : 0U;
            hz6_u32 px = px_base + (j << 1);

            if (__builtin_expect(((sp_gt_mask64 >> (j * 8U)) & 1ULL) != 0ULL, 0)) {
                if (add_r <= 1U && add_g == 0U) continue;
                hz6_u8 *rows[2] = { y_tile0 + px, y_tile1 + px };
                const hz6_s32 dr_j = dr_a[j], dg_j = dg_a[j], db_j = db_a[j];
                const hz6_u32 s_lim = (__builtin_expect(y_tile1 != y_tile0, 1)) ? 4U : 2U;
                hz6_s32 dcb_sum = 0, dcr_sum = 0;
#if defined(__clang__)
                #pragma clang loop vectorize(disable) unroll(disable)
#endif
                for (hz6_u32 s = 0U; s < s_lim; ++s) {
                    hz6_u32 r = s >> 1, p = s & 1U;
                    hz6_s32 Y0 = (hz6_s32)rows[r][p];
                    hz6_u8 R = hz6_clamp_u8(Y0 + dr_j);
                    hz6_u8 G = hz6_clamp_u8(Y0 + dg_j);
                    hz6_u8 B = hz6_clamp_u8(Y0 + db_j);
                    hz6_u64 yd = hz6_lv_eval_px_v6(
                        ((hz6_u32)R << 16) | ((hz6_u32)G << 8) | (hz6_u32)B,
                        add_r, add_g, tctx.flags_r[r][(px + p) & 3U], &tctx);
                    if (yd != 0ULL) {
                        hz6_s32 dY = (hz6_s16)(hz6_u16)(yd >> 16);
                        if (dY != 0) rows[r][p] = hz6_clamp_u8(Y0 + dY);
                        dcb_sum += (hz6_s16)(hz6_u16)(yd >> 32);
                        dcr_sum += (hz6_s16)(hz6_u16)(yd >> 48);
                    }
                }
                if ((dcb_sum | dcr_sum) != 0) {
                    hz6_s32 sh  = (s_lim == 4U) ? 2 : 1;
                    hz6_s32 rnd = 1 << (sh - 1);
                    hz6_s32 dcb = (dcb_sum >= 0) ? ((dcb_sum + rnd) >> sh) : -(((-dcb_sum) + rnd) >> sh);
                    hz6_s32 dcr = (dcr_sum >= 0) ? ((dcr_sum + rnd) >> sh) : -(((-dcr_sum) + rnd) >> sh);
                    if (dcb != 0 || dcr != 0) {
                        c_tile[px]      = hz6_clamp_u8((hz6_s32)c_tile[px]      + dcb);
                        c_tile[px + 1U] = hz6_clamp_u8((hz6_s32)c_tile[px + 1U] + dcr);
                    }
                }
                continue;
            }

            hz6_u32 is_odd = j & 1U;
            if (add_g == 0U && add_r <= (is_odd ? noop_o : noop_e)) continue;

            hz6_u8 R = rgb_s[j];
            hz6_u8 G = rgb_s[8U + j];
            hz6_u8 B = rgb_s[16U + j];
            hz6_u32 flags0 = is_odd ? flags_o : flags_e;
            hz6_s32 dY, dcb, dcr;

            if (R < 89U && G < 89U && add_r <= 147U) {
                hz6_u32 is_sk = (add_r <= 146U && add_g == 0U) ? 1U : 0U;
                hz6_u32 dh_r = add_r >> 1;
                hz6_u32 sthr = cfg->spill_thr;
                hz6_u32 spill = (!is_sk && __builtin_expect(dh_r > sthr, 0))
                              ? (((dh_r - sthr) * cfg->spill_q8 + 128U) >> 8) : 0U;
                hz6_u32 dh_g = (sg_blk_nz ? ((add_g * cfg->g_ratio_q8 + 128U) >> 8) : 0U)
                             + ((dh_r * rg_bleed_q8 + 128U) >> 8) + spill;
                const hz6_u8 *dhu0 = is_odd ? dhu_o : dhu_e;
                hz6_u32 r_unch = (dh_r <= (hz6_u32)dhu0[R]);
                if (is_sk && r_unch) continue;
                hz6_u32 g_unch = (dh_g <= (hz6_u32)dhu0[G]);
                if (r_unch & g_unch) continue;
                hz6_u32 bias0 = flags0 & 0xFFFFU;
                hz6_u8 R_new = r_unch ? R : hz6_exp_to_srgb_fast_bias_inl((hz6_u32)g_v6_srgb_to_exp_q16[R] + dh_r, bias0);
                hz6_u8 G_new = g_unch ? G : hz6_exp_to_srgb_fast_bias_inl((hz6_u32)g_v6_srgb_to_exp_q16[G] + dh_g, bias0);
                if (G_new < G) G_new = G;
                hz6_ycc_delta_1(R, G, B, R_new, G_new, B, &dY, &dcb, &dcr);
            } else {
                hz6_u64 yd = hz6_lv_eval_px_v6(
                    ((hz6_u32)R << 16) | ((hz6_u32)G << 8) | (hz6_u32)B,
                    add_r, add_g, flags0, &tctx);
                if (yd == 0ULL) continue;
                dY  = (hz6_s16)(hz6_u16)(yd >> 16);
                dcb = (hz6_s16)(hz6_u16)(yd >> 32);
                dcr = (hz6_s16)(hz6_u16)(yd >> 48);
            }

            if (dY != 0) {
                y_tile0[px]      = hz6_clamp_u8((hz6_s32)y_tile0[px]      + dY);
                y_tile0[px + 1U] = hz6_clamp_u8((hz6_s32)y_tile0[px + 1U] + dY);
                if (__builtin_expect(y_tile1 != y_tile0, 1)) {
                    y_tile1[px]      = hz6_clamp_u8((hz6_s32)y_tile1[px]      + dY);
                    y_tile1[px + 1U] = hz6_clamp_u8((hz6_s32)y_tile1[px + 1U] + dY);
                }
            }
            if (dcb != 0 || dcr != 0) {
                c_tile[px]      = hz6_clamp_u8((hz6_s32)c_tile[px]      + dcb);
                c_tile[px + 1U] = hz6_clamp_u8((hz6_s32)c_tile[px + 1U] + dcr);
            }
        }
    }
}

static void HZ6_LV_NOINL hz6_hlerp_lv_v6(
    const hz6_u16 *vrow, const hz6_u16 *gxr, const hz6_u8 *fxr,
    hz6_u16 *dst, hz6_u32 tn)
{
    hz6_u32 z = 0U;
#if HZ6_NEON
    const uint16x8_t v256  = vdupq_n_u16(256U);
    const uint16x8_t vzero = vdupq_n_u16(0U);
    const uint32x4_t v128  = vdupq_n_u32(128U);
    for (; z + 8U <= tn; z += 8U) {
        hz6_u32 i0 = gxr[z], i1 = (hz6_u32)gxr[z + 7U] + 1U;
        hz6_u32 zor = 0U;
        for (hz6_u32 i = i0; i <= i1; ++i) zor |= vrow[i];
        if (zor == 0U) {
            hz6_st1_u16(dst + z, vzero);
            continue;
        }
        hz6_u16 _Alignas(16) a0[8], a1[8];
        for (hz6_u32 k = 0U; k < 8U; ++k) {
            hz6_u32 idx = gxr[z + k];
            a0[k] = vrow[idx];
            a1[k] = vrow[idx + 1U];
        }
        uint16x8_t va0  = hz6_ld1_u16_s(a0);
        uint16x8_t va1  = hz6_ld1_u16_s(a1);
        uint16x8_t vf   = vmovl_u8(hz6_ld1_8b(fxr + z));
        uint16x8_t vinv = vsubq_u16(v256, vf);
        uint32x4_t lo = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_low_u16(vinv), vget_low_u16(va0)),
                                                  vget_low_u16(vf), vget_low_u16(va1)));
        uint32x4_t hi = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_high_u16(vinv), vget_high_u16(va0)),
                                                  vget_high_u16(vf), vget_high_u16(va1)));
        hz6_st1_u16(dst + z, vcombine_u16(vshrn_n_u32(lo, 8), vshrn_n_u32(hi, 8)));
    }
#endif
#if defined(__clang__)
    #pragma clang loop vectorize(disable)
#endif
    for (; z < tn; ++z) {
        hz6_u32 idx = gxr[z];
        hz6_u32 f   = fxr[z];
        dst[z] = (hz6_u16)(((256U - f) * (hz6_u32)vrow[idx] +
                            f * (hz6_u32)vrow[idx + 1U] + 128U) >> 8);
    }
}

HZ6_LINK void HZ6_LV_NOINL hz6_composite_nv12_pair_v6(
    hz6_u8 *y_row0, hz6_u8 *y_row1, hz6_u8 *c_row,
    const hz6_u16 *vr_q15, const hz6_u16 *vg_q15,
    const hz6_u16 *gx_r, const hz6_u8 *fx_r,
    const hz6_u16 *gx_g, const hz6_u8 *fx_g,
    hz6_u16 *tile_sr, hz6_u16 *tile_sg,
    hz6_u32 width, hz6_u32 u_idx,
    const Hz6CompCfg *cfg)
{
    const hz6_u32 cw = width >> 1;
    for (hz6_u32 t0 = 0U; t0 < cw; t0 += 512U) {
        hz6_u32 tn = (cw - t0 < 512U) ? (cw - t0) : 512U;
        hz6_u32 ir0 = gx_r[t0], ir1 = (hz6_u32)gx_r[t0 + tn - 1U] + 1U;
        hz6_u32 ig0 = gx_g[t0], ig1 = (hz6_u32)gx_g[t0 + tn - 1U] + 1U;
        hz6_u32 tor_r = 0U, tor_g = 0U;
        for (hz6_u32 i = ir0; i <= ir1; ++i) tor_r |= vr_q15[i];
        for (hz6_u32 i = ig0; i <= ig1; ++i) tor_g |= vg_q15[i];
        if ((tor_r | tor_g) == 0U) {
            continue;
        }
        if (tor_r != 0U) {
            hz6_hlerp_lv_v6(vr_q15, gx_r + t0, fx_r + t0, tile_sr, tn);
        } else {
#if defined(__clang__)
            #pragma clang loop vectorize(disable)
#endif
            for (hz6_u32 z = 0U; z < tn; ++z) tile_sr[z] = 0U;
        }
        if (tor_g != 0U) {
            hz6_hlerp_lv_v6(vg_q15, gx_g + t0, fx_g + t0, tile_sg, tn);
        }
        hz6_u32 px_t0 = t0 << 1;
        hz6_lv_comp_tile_v6(y_row0 + px_t0, y_row1 + px_t0, c_row + px_t0,
                            tile_sr, tor_g ? tile_sg : (const hz6_u16 *)0,
                            tn, u_idx, cfg);
    }
}

#endif /* HZ6_KERNELS_IMPL || HZ6_STANDALONE */

#ifdef __cplusplus
}
#endif

#endif /* Z8_HALATION_V6_KERNELS_H */
