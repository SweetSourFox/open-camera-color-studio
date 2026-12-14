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

#if defined(__aarch64__) && defined(__ARM_NEON) && !defined(HDF_SCALAR)
#define HZ6_NEON 1
#else
#define HZ6_NEON 0
#endif

#if defined(HZ6_STANDALONE)
#define HZ6_LINK static
#define HZ6_RO_LINK static const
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
extern const hz6_u16 g_v6_srgb_to_lin_q16[256] HZ6_RO;
extern const hz6_u16 g_v6_srgb_to_exp_q16[256] HZ6_RO;
extern const hz6_u16 g_v6_exp_to_lin_pwl[66] HZ6_RO;
extern const hz6_u8  g_v6_lin_toe_lo[64] HZ6_RO;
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

HZ6_LINK void HZ6_NOINL hz6_ds2x_u16_v6(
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

HZ6_LINK void HZ6_NOINL hz6_build_exp_lut_v6(
    Hz6ExpLut *lut, hz6_u32 dither_en, hz6_u32 dir_b_q8, hz6_u32 dir_g_q8);

HZ6_LINK void HZ6_NOINL hz6_composite_row_v6(
    hz6_u8 *y_row, hz6_u8 *c_row,
    const hz6_u16 *vr_q15, const hz6_u16 *vg_q15,
    const hz6_u16 *gx_r, const hz6_u8 *fx_r,
    const hz6_u16 *gx_g, const hz6_u8 *fx_g,
    hz6_u16 *tile_sr, hz6_u16 *tile_sg,
    hz6_s8 *dcb_stash, hz6_s8 *dcr_stash,
    hz6_u32 width, hz6_u32 y_idx,
    hz6_u32 chroma_mode, const Hz6CompCfg *cfg);

HZ6_LINK void HZ6_LV_NOINL hz6_vlerp_row_u16_v6(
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

static inline uint8x16_t HZ6_FN hz6_ld1_u8(const hz6_u8 *p) {
    uint8x16_t v;
    __asm__ volatile("ld1 {%0.16b}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline void HZ6_FN hz6_st1_u8(hz6_u8 *p, uint8x16_t v) {
    __asm__ volatile("st1 {%0.16b}, [%1]" : : "w"(v), "r"(p) : "memory");
}
static inline uint16x8_t HZ6_FN hz6_ld1_u16(const hz6_u16 *p) {
    uint16x8_t v;
    __asm__ volatile("ld1 {%0.8h}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline void HZ6_FN hz6_st1_u16(hz6_u16 *p, uint16x8_t v) {
    __asm__ volatile("st1 {%0.8h}, [%1]" : : "w"(v), "r"(p) : "memory");
}
static inline uint8x8_t HZ6_FN hz6_ld1_8b(const hz6_u8 *p) {
    uint8x8_t v;
    __asm__ volatile("ld1 {%0.8b}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline void HZ6_FN hz6_st1_8b(hz6_u8 *p, uint8x8_t v) {
    __asm__ volatile("st1 {%0.8b}, [%1]" : : "w"(v), "r"(p) : "memory");
}
static inline uint16x4_t HZ6_FN hz6_ld1_4h(const hz6_u16 *p) {
    uint16x4_t v;
    __asm__ volatile("ld1 {%0.4h}, [%1]" : "=w"(v) : "r"(p) : "memory");
    return v;
}
static inline void HZ6_FN hz6_st1_4h(hz6_u16 *p, uint16x4_t v) {
    __asm__ volatile("st1 {%0.4h}, [%1]" : : "w"(v), "r"(p) : "memory");
}
#endif /* HZ6_NEON */

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_srgb_to_lin_q16[256] HZ6_RO = {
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

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_srgb_to_exp_q16[256] HZ6_RO = {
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

HZ6_RO_LINK hz6_u16 _Alignas(16) g_v6_exp_to_lin_pwl[66] HZ6_RO = {
        0U,  2661U,  5191U,  7598U,  9892U, 12080U, 14170U, 16167U, 18079U, 19910U, 21665U,
    23349U, 24966U, 26520U, 28015U, 29454U, 30840U, 32177U, 33465U, 34709U, 35910U, 37071U,
    38193U, 39279U, 40330U, 41348U, 42334U, 43290U, 44217U, 45117U, 45990U, 46838U, 47663U,
    48464U, 49243U, 50000U, 50738U, 51455U, 52154U, 52835U, 53499U, 54146U, 54776U, 55392U,
    55992U, 56578U, 57150U, 57709U, 58254U, 58787U, 59309U, 59818U, 60316U, 60804U, 61280U,
    61747U, 62204U, 62651U, 63089U, 63517U, 63938U, 64349U, 64753U, 65148U, 65535U, 65535U,
};

HZ6_RO_LINK hz6_u8 _Alignas(16) g_v6_lin_toe_lo[64] HZ6_RO = {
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
HZ6_LINK void HZ6_NOINL hz6_build_exp_lut_v6(
    Hz6ExpLut *lut, hz6_u32 dither_en, hz6_u32 dir_b_q8, hz6_u32 dir_g_q8)
{
    hz6_u32 n_rows = dither_en ? 16U : 1U;
    for (hz6_u32 bi = 0U; bi < n_rows; ++bi) {
        hz6_s32 bv = dither_en ? ((hz6_s32)(bi * 2U) - 15) : 0;
        hz6_u32 lo = 0U;
        for (hz6_u32 v = 0U; v < 255U; ++v) {
            hz6_u32 l = lo;
            hz6_u32 r = (lo + 1024U < 65535U) ? (lo + 1024U) : 65535U;
            while (r < 65535U &&
                   hz6_exp_to_srgb_exact_cold(r, bv, dither_en) <= v) {
                l = r;
                r = (r + 1024U < 65535U) ? (r + 1024U) : 65535U;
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
    hz6_u32 v = 0U;
    for (hz6_u32 k = 0U; k < 8192U; ++k) {
        hz6_u32 hq = k << 3;
        while (v < 255U && hq > (hz6_u32)lut->hmax[0][v]) ++v;
        lut->exp_min[k] = (hz6_u8)v;
    }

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
}

static inline __attribute__((always_inline)) hz6_u8 HZ6_FN hz6_exp_to_srgb_lut(
    hz6_u32 hq, const hz6_u8 *exp_min, const hz6_u16 *hmax_row)
{
    hz6_u32 v = (hz6_u32)exp_min[hq >> 3];
    v += (hq > (hz6_u32)hmax_row[v]);
    v += (hq > (hz6_u32)hmax_row[v]);
    return (hz6_u8)v;
}

static inline hz6_u32 HZ6_FN hz6_eval_driver(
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

#if HZ6_NEON
static const hz6_u8 _Alignas(8) k_s1_bmask[8] HZ6_RO = { 1U, 2U, 4U, 8U, 16U, 32U, 64U, 128U };
#endif

HZ6_LINK void HZ6_NOINL hz6_s1_accum_row_v6(
    const hz6_u8 *y_row, const hz6_u8 *c_row,
    hz6_u32 width, hz6_u32 block_size, hz6_u32 gw, hz6_u32 gw1,
    const Hz6S1Cfg *cfg,
    hz6_u32 *acc_r, hz6_u16 *max_r, hz6_u16 *hicnt_r,
    hz6_u32 *acc_sup, hz6_u32 *acc_g, hz6_u32 *acc_y)
{
    hz6_u32 gx = 0U, b_rem = block_size;
    hz6_u32 x = 0U;

#if HZ6_NEON
    const int16x4_t  v359    = vdup_n_s16(359);
    const int16x4_t  v88     = vdup_n_s16(88);
    const int16x4_t  v183    = vdup_n_s16(183);
    const int16x4_t  v454    = vdup_n_s16(454);
    const int32x4_t  v128_32 = vdupq_n_s32(128);
    const int16x8_t  v128    = vdupq_n_s16(128);
    const uint8x16_t v89     = vdupq_n_u8(89U);
    const uint8x8_t  vbm     = vld1_u8(k_s1_bmask);

    for (; x + 16U <= width; x += 16U) {
        uint8x16_t vy8 = hz6_ld1_u8(y_row + x);
        uint8x16_t vc8 = hz6_ld1_u8(c_row + x);
        uint8x16x2_t vcc = vuzpq_u8(vc8, vc8);
        int16x8_t cb = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(vcc.val[0]))), v128);
        int16x8_t cr = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(vcc.val[1]))), v128);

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

        /* Vectorized acc_y accumulation (0-diff exact for all block_size >= 1) */
        hz6_u32 rem1 = b_rem + ((gx & 1U) ? 0U : block_size);
        hz6_u32 gx1_cur = gx >> 1;
        if (rem1 >= 16U) {
            if (gx1_cur < gw1) acc_y[gx1_cur] += (hz6_u32)vaddlvq_u8(vy8);
        } else if (block_size >= 8U) {
            hz6_u32 tot_y = (hz6_u32)vaddlvq_u8(vy8);
            hz6_u32 s0 = 0U;
            if (rem1 <= 8U) {
                for (hz6_u32 k = 0U; k < rem1; ++k) s0 += y_row[x + k];
            } else {
                hz6_u32 s1 = 0U;
                for (hz6_u32 k = rem1; k < 16U; ++k) s1 += y_row[x + k];
                s0 = tot_y - s1;
            }
            if (gx1_cur < gw1) acc_y[gx1_cur] += s0;
            if (gx1_cur + 1U < gw1) acc_y[gx1_cur + 1U] += (tot_y - s0);
        } else {
            hz6_u32 tg = gx, tr = b_rem;
            for (hz6_u32 k = 0U; k < 16U; ++k) {
                hz6_u32 tg1 = tg >> 1;
                if (tg1 < gw1) acc_y[tg1] += y_row[x + k];
                if (--tr == 0U) { ++tg; tr = block_size; }
            }
        }

        uint8x16_t vact = vcgeq_u8(vmaxq_u8(vr, vg), v89);
        if (vmaxvq_u8(vact) != 0U) {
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

            hz6_u32 mlo = (hz6_u32)vaddv_u8(vand_u8(vget_low_u8(vact), vbm));
            hz6_u32 mhi = (hz6_u32)vaddv_u8(vand_u8(vget_high_u8(vact), vbm));
            hz6_u32 mask = mlo | (mhi << 8);

            while (mask != 0U) {
                hz6_u32 k = (hz6_u32)__builtin_ctz(mask);
                mask &= mask - 1U;
                hz6_u32 gx_k;
                if (k < b_rem) {
                    gx_k = gx;
                } else {
                    hz6_u32 dk = k - b_rem;
                    gx_k = gx + 1U + ((dk < block_size) ? 0U : (dk / block_size));
                }
                hz6_u32 gx1_k = gx_k >> 1;

                hz6_u32 lr = g_v6_srgb_to_lin_q16[rb[k]];
                hz6_u32 lg = g_v6_srgb_to_lin_q16[gb[k]];
                hz6_u32 lb = g_v6_srgb_to_lin_q16[bb[k]];
                hz6_u32 warm_q8 = 256U;
                if (lr * 4U < lb * 3U) {
                    if (lb > 0U) {
                        hz6_u32 t = (lr * 256U) / lb;
                        warm_q8 = (t * t + 128U) >> 8;
                    } else {
                        warm_q8 = 0U;
                    }
                }
                if (warm_q8 > 0U) {
                    hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
                    hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
                    hz6_u32 sup_r = 0U;
                    hz6_u32 fr = hz6_eval_driver(l_red_drv, cfg->knee_lo_r, cfg->slope_cont_r,
                                                 cfg->knee_hi_r, cfg->inv_span_hi_r, cfg->bquad_hi_r,
                                                 cfg->knee_sup_r, cfg->sup_boost_r, &sup_r);
                    hz6_u32 fg = hz6_eval_driver(l_grn_drv, cfg->knee_lo_g, cfg->slope_cont_g,
                                                 cfg->knee_hi_g, cfg->inv_span_hi_g, cfg->bquad_hi_g,
                                                 65535U, 0U, (hz6_u32 *)0);
                    if (warm_q8 < 256U) {
                        fr = (fr * warm_q8 + 128U) >> 8;
                        sup_r = (sup_r * warm_q8 + 128U) >> 8;
                        fg = (fg * warm_q8 + 128U) >> 8;
                    }
                    if (gx_k < gw) {
                        acc_r[gx_k] += fr;
                        hz6_u32 tot_q12 = (fr + sup_r) >> 4;
                        if (tot_q12 > 65535U) tot_q12 = 65535U;
                        if ((hz6_u16)tot_q12 > max_r[gx_k]) max_r[gx_k] = (hz6_u16)tot_q12;
                        if (l_red_drv >= 48000U) hicnt_r[gx_k]++;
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
            if (adv < block_size) {
                b_rem = block_size - adv;
            } else {
                hz6_u32 q = adv / block_size;
                gx += q;
                b_rem = block_size - (adv - q * block_size);
            }
        }
    }
#endif

    for (; x < width; x += 2U) {
        hz6_s32 cb = (hz6_s32)c_row[x] - 128;
        hz6_s32 cr = (hz6_s32)c_row[x + 1U] - 128;
        hz6_s32 dr = (359 * cr + 128) >> 8;
        hz6_s32 dg = -((88 * cb + 183 * cr + 128) >> 8);
        hz6_s32 db = (454 * cb + 128) >> 8;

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
                hz6_u32 lb = g_v6_srgb_to_lin_q16[b8];
                hz6_u32 warm_q8 = 256U;
                if (lr * 4U < lb * 3U) {
                    if (lb > 0U) {
                        hz6_u32 t = (lr * 256U) / lb;
                        warm_q8 = (t * t + 128U) >> 8;
                    } else {
                        warm_q8 = 0U;
                    }
                }
                if (warm_q8 > 0U) {
                    hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
                    hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
                    hz6_u32 sup_r = 0U;
                    hz6_u32 fr = hz6_eval_driver(l_red_drv, cfg->knee_lo_r, cfg->slope_cont_r,
                                                 cfg->knee_hi_r, cfg->inv_span_hi_r, cfg->bquad_hi_r,
                                                 cfg->knee_sup_r, cfg->sup_boost_r, &sup_r);
                    hz6_u32 fg = hz6_eval_driver(l_grn_drv, cfg->knee_lo_g, cfg->slope_cont_g,
                                                 cfg->knee_hi_g, cfg->inv_span_hi_g, cfg->bquad_hi_g,
                                                 65535U, 0U, (hz6_u32 *)0);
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
            if (--b_rem == 0U) {
                ++gx;
                b_rem = block_size;
            }
        }
    }
}

HZ6_LINK void HZ6_NOINL hz6_ds2x_u16_v6(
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
            uint16x8_t avg = vcombine_u16(vrshrn_n_u32(lo, 2), vrshrn_n_u32(hi, 2));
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

    for (int pass = 0; pass < 3; ++pass) {
        for (hz6_u32 y = 0U; y < h; ++y) {
            hz6_u16 *row = grid + (hz6_usize)y * stride;
            hz6_u32 acc = 0U;
            for (hz6_s32 dx = -(hz6_s32)rad; dx <= (hz6_s32)rad; ++dx) {
                hz6_s32 sx = dx < 0 ? 0 : (dx >= (hz6_s32)w ? (hz6_s32)w - 1 : dx);
                acc += row[sx];
            }
            tmp_row[0] = (hz6_u16)(((hz6_u64)acc * inv_q16 + 32768ULL) >> 16);
            for (hz6_u32 x = 1U; x < w; ++x) {
                hz6_s32 x_sub = (hz6_s32)x - 1 - (hz6_s32)rad;
                hz6_s32 x_add = (hz6_s32)x + (hz6_s32)rad;
                if (x_sub < 0) x_sub = 0;
                if (x_add >= (hz6_s32)w) x_add = (hz6_s32)w - 1;
                acc = acc + row[x_add] - row[x_sub];
                tmp_row[x] = (hz6_u16)(((hz6_u64)acc * inv_q16 + 32768ULL) >> 16);
            }
            for (hz6_u32 x = 0U; x < w; ++x) row[x] = tmp_row[x];
        }

        hz6_u32 x = 0U;
#if HZ6_NEON
        /* Process 8 columns in parallel while storing transposed into grid?
         * Keep temporary strip [h * 8] inside a single column-strip? Instead accumulate
         * 4 columns per iteration using u64 exact multiply-shift when h <= 480.
         */
        uint32x2_t vinv2 = vdup_n_u32((hz6_u32)inv_q16);
        for (; x + 4U <= w; x += 4U) {
            uint32x4_t acc4 = vdupq_n_u32(0U);
            hz6_u16 _Alignas(16) vout[480 * 4];
            if (h <= 480U) {
                for (hz6_s32 dy = -(hz6_s32)rad; dy <= (hz6_s32)rad; ++dy) {
                    hz6_s32 sy = dy < 0 ? 0 : (dy >= (hz6_s32)h ? (hz6_s32)h - 1 : dy);
                    uint16x4_t v0 = hz6_ld1_4h(grid + (hz6_usize)sy * stride + x);
                    acc4 = vaddq_u32(acc4, vmovl_u16(v0));
                }
                uint64x2_t p0 = vaddq_u64(vmull_u32(vget_low_u32(acc4), vinv2), vdupq_n_u64(32768ULL));
                uint64x2_t p1 = vaddq_u64(vmull_u32(vget_high_u32(acc4), vinv2), vdupq_n_u64(32768ULL));
                uint16x4_t r0 = vmovn_u32(vcombine_u32(vshrn_n_u64(p0, 16), vshrn_n_u64(p1, 16)));
                vst1_u16(vout, r0);
                for (hz6_u32 y = 1U; y < h; ++y) {
                    hz6_s32 y_sub = (hz6_s32)y - 1 - (hz6_s32)rad;
                    hz6_s32 y_add = (hz6_s32)y + (hz6_s32)rad;
                    if (y_sub < 0) y_sub = 0;
                    if (y_add >= (hz6_s32)h) y_add = (hz6_s32)h - 1;
                    uint16x4_t va = hz6_ld1_4h(grid + (hz6_usize)y_add * stride + x);
                    uint16x4_t vs = hz6_ld1_4h(grid + (hz6_usize)y_sub * stride + x);
                    acc4 = vsubq_u32(vaddq_u32(acc4, vmovl_u16(va)), vmovl_u16(vs));
                    p0 = vaddq_u64(vmull_u32(vget_low_u32(acc4), vinv2), vdupq_n_u64(32768ULL));
                    p1 = vaddq_u64(vmull_u32(vget_high_u32(acc4), vinv2), vdupq_n_u64(32768ULL));
                    vst1_u16(vout + (hz6_usize)y * 4U, vmovn_u32(vcombine_u32(vshrn_n_u64(p0, 16), vshrn_n_u64(p1, 16))));
                }
                for (hz6_u32 y = 0U; y < h; ++y) {
                    hz6_st1_4h(grid + (hz6_usize)y * stride + x, vld1_u16(vout + (hz6_usize)y * 4U));
                }
            } else {
                break;
            }
        }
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
    for (; x + 8U <= gw; x += 8U) {
        hz6_u16 _Alignas(16) s1a[8], s2a[8], s3a[8];
        for (hz6_u32 k = 0U; k < 8U; ++k) {
            hz6_u32 xx = x + k;
            s1a[k] = (hz6_u16)hz6_bilerp_pt(r1a, r1b, fy1, gx1[xx], fx1[xx], gw1);
            s2a[k] = (hz6_u16)hz6_bilerp_pt(r2a, r2b, fy2, gx2[xx], fx2[xx], gw2);
            s3a[k] = (hz6_u16)hz6_bilerp_pt(r3a, r3b, fy3, gx3[xx], fx3[xx], gw3);
        }
        uint16x8_t vs0 = hz6_ld1_u16(row0 + x);
        uint16x8_t vs1 = hz6_ld1_u16(s1a);
        uint32x4_t mlo = vaddq_u32(vmulq_n_u32(vmovl_u16(vget_low_u16(vs0)), w0),
                                   vmulq_n_u32(vmovl_u16(vget_low_u16(vs1)), w1));
        uint32x4_t mhi = vaddq_u32(vmulq_n_u32(vmovl_u16(vget_high_u16(vs0)), w0),
                                   vmulq_n_u32(vmovl_u16(vget_high_u16(vs1)), w1));
        uint16x8_t vs2 = hz6_ld1_u16(s2a);
        uint16x8_t vs3 = hz6_ld1_u16(s3a);
        mlo = vmlaq_n_u32(mlo, vmovl_u16(vget_low_u16(vs2)), w2);
        mhi = vmlaq_n_u32(mhi, vmovl_u16(vget_high_u16(vs2)), w2);
        mlo = vmlaq_n_u32(mlo, vmovl_u16(vget_low_u16(vs3)), w3);
        mhi = vmlaq_n_u32(mhi, vmovl_u16(vget_high_u16(vs3)), w3);

        uint32x4_t half8 = vdupq_n_u32(128U);
        mlo = vshrq_n_u32(vaddq_u32(mlo, half8), 8);
        mhi = vshrq_n_u32(vaddq_u32(mhi, half8), 8);

        uint16x8_t vtir = vqsubq_u16(vs1, vs0);
        uint32x4_t tlo = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vmovl_u16(vget_low_u16(vtir)), w_tir_q8), half8), 8);
        uint32x4_t thi = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vmovl_u16(vget_high_u16(vtir)), w_tir_q8), half8), 8);

        uint32x4_t half12 = vdupq_n_u32(2048U);
        uint32x4_t olo = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vaddq_u32(mlo, tlo), kg_q12), half12), 12);
        uint32x4_t ohi = vshrq_n_u32(vaddq_u32(vmulq_n_u32(vaddq_u32(mhi, thi), kg_q12), half12), 12);

        uint16x8_t vout = vcombine_u16(vqmovn_u32(olo), vqmovn_u32(ohi));
        hz6_st1_u16(row0 + x, vout);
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
    hz6_u32 w0 = w_scales[0], w1 = w_scales[1];
    for (hz6_u32 x = 0U; x < gw1; ++x) {
        hz6_u32 s2 = hz6_bilerp_pt(r2a, r2b, fy2, gx2[x], fx2[x], gw2);
        hz6_u32 mix = (w0 * (hz6_u32)row1[x] + w1 * s2 + 128U) >> 8;
        hz6_u32 out = (mix * kg_q12 + 2048U) >> 12;
        row1[x] = (hz6_u16)(out > 65535U ? 65535U : out);
    }
}

static inline __attribute__((always_inline)) void HZ6_FN hz6_eval_amb_v6(
    hz6_u8 R, hz6_u8 G, hz6_u8 B,
    hz6_u32 add_r, hz6_u32 add_g,
    const Hz6CompCfg *cfg,
    hz6_u32 *amb_r_out, hz6_u32 *amb_g_out,
    hz6_u32 *lg_out, hz6_u32 *lb_out)
{
    hz6_u32 lr = g_v6_srgb_to_lin_q16[R];
    hz6_u32 lg = g_v6_srgb_to_lin_q16[G];
    hz6_u32 lb = g_v6_srgb_to_lin_q16[B];
    *lg_out = lg;
    *lb_out = lb;
    *amb_r_out = 0U;
    *amb_g_out = 0U;

    hz6_u32 warm_q8 = 256U;
    if (lr * 4U < lb * 3U) {
        if (lb > 0U) {
            hz6_u32 t = (lr * 256U) / lb;
            warm_q8 = (t * t + 128U) >> 8;
        } else {
            return;
        }
    }
    if (warm_q8 == 0U) return;

    if (add_r > 0U) {
        hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
        hz6_u32 sup_px = 0U;
        hz6_u32 fr_px = hz6_eval_driver(l_red_drv, cfg->s1.knee_lo_r, cfg->s1.slope_cont_r,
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
    if (add_g > 0U) {
        hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
        hz6_u32 fg_px = hz6_eval_driver(l_grn_drv, cfg->s1.knee_lo_g, cfg->s1.slope_cont_g,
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

static void HZ6_NOINL hz6_hlerp_tile_v6(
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
        hz6_u32 end = k + 1U;
        while (end < tn && gx_arr[end] == idx) ++end;
        if (a0 == a1) {
            hz6_u16 v = (hz6_u16)a0;
#if HZ6_NEON
            uint16x8_t vv = vdupq_n_u16(v);
            for (; k + 8U <= end; k += 8U) {
                hz6_st1_u16(dst + k, vv);
            }
#endif
#if defined(__clang__)
            #pragma clang loop vectorize(disable)
#endif
            for (; k < end; ++k) dst[k] = v;
        } else {
#if HZ6_NEON
            uint16x4_t va0 = vdup_n_u16((hz6_u16)a0);
            uint16x4_t va1 = vdup_n_u16((hz6_u16)a1);
            for (; k + 8U <= end; k += 8U) {
                uint16x8_t vf = vmovl_u8(hz6_ld1_8b(fx_arr + k));
                uint16x8_t vinv = vsubq_u16(v256, vf);
                uint32x4_t lo = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_low_u16(vinv), va0),
                                                          vget_low_u16(vf), va1));
                uint32x4_t hi = vaddq_u32(v128, vmlal_u16(vmull_u16(vget_high_u16(vinv), va0),
                                                          vget_high_u16(vf), va1));
                hz6_st1_u16(dst + k, vcombine_u16(vshrn_n_u32(lo, 8), vshrn_n_u32(hi, 8)));
            }
#endif
#if defined(__clang__)
            #pragma clang loop vectorize(disable)
#endif
            for (; k < end; ++k) {
                hz6_u32 f = fx_arr[k];
                dst[k] = (hz6_u16)(((256U - f) * a0 + f * a1 + 128U) >> 8);
            }
        }
    }
}

static inline __attribute__((always_inline)) void HZ6_FN hz6_eval_dir_v6(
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
        if (B > G && lb > lg) {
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
static inline __attribute__((always_inline)) void HZ6_FN hz6_comp_writeback8_nv16_neon(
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

/* 100%-LEAF run-hoisted 8-pixel NEON fast path for NV16 zero + dark/no-DIR/no-G chunks
 * (33-42% of all 8px chunks). Uses max(Y)<118 exact bright reject (proven max(dr,dg)>=-29),
 * hoisted dhu0..3/hmax0..3 pointers, 1-byte dh_unch threshold check, and lazy B decode. */
static hz6_u32 HZ6_NOINL hz6_comp_dark_nodir_run_neon(
    hz6_u8 *y_tile, hz6_u8 *c_tile,
    const hz6_u16 *tile_sr, const hz6_u16 *tile_sg,
    hz6_u32 k, hz6_u32 tn,
    const hz6_u8 *exp_min,
    const hz6_u16 * const hmax_r4[4],
    const hz6_u8  * const dhu_r4[4],
    const Hz6CompCfg *cfg)
{
    const hz6_u16 *hm0 = hmax_r4[0], *hm1 = hmax_r4[1], *hm2 = hmax_r4[2], *hm3 = hmax_r4[3];
    const hz6_u8  *du0 = dhu_r4[0],  *du1 = dhu_r4[1],  *du2 = dhu_r4[2],  *du3 = dhu_r4[3];
    const hz6_u32 cg      = cfg->comp_gain_q8;
    const hz6_u16 cg16    = (hz6_u16)cg;
    const hz6_u16 bleed16 = (hz6_u16)cfg->rg_bleed_q8;
    const hz6_u32 has_g   = (tile_sg != (const hz6_u16 *)0) ? 1U : 0U;

    const int16x4_t c128 = vdup_n_s16(128);
    const int32x4_t v128 = vdupq_n_s32(128);
    const int16x4_t v359 = vdup_n_s16(359);
    const int16x4_t v88  = vdup_n_s16(88);
    const int16x4_t v183 = vdup_n_s16(183);
    const int16x4_t v454 = vdup_n_s16(454);

    while (k + 8U <= tn) {
        uint16x8_t vsr = hz6_ld1_u16(tile_sr + k);
        hz6_u32 max_sr = (hz6_u32)vmaxvq_u16(vsr);
        hz6_u32 max_sg = has_g ? (hz6_u32)vmaxvq_u16(hz6_ld1_u16(tile_sg + k)) : 0U;
        if ((max_sr | max_sg) == 0U) {
            k += 8U;
            continue;
        }
        if (max_sg != 0U || (((max_sr * cg + 32U) >> 6) >> 1) > 73U) {
            break;
        }

        hz6_u8 *y_p = y_tile + k;
        uint8x8_t vy8 = hz6_ld1_8b(y_p);
        if (vmaxv_u8(vy8) >= 118U) {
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
        if (vmaxv_u8(vmax_u8(vr8, vg8)) >= 89U) {
            break;
        }

        uint16x8_t vdhr = vshrq_n_u16(
            vshrq_n_u16(vaddq_u16(vmulq_n_u16(vsr, cg16), vdupq_n_u16(32U)), 6), 1);
        uint16x8_t vdhg = vshrq_n_u16(
            vaddq_u16(vmulq_n_u16(vdhr, bleed16), vdupq_n_u16(128U)), 8);
        hz6_u32 has_dhg = (vmaxvq_u16(vdhg) != 0U) ? 1U : 0U;

        hz6_u8 _Alignas(8) rb[8], gb[8], rn[8], gn[8];
        hz6_u16 _Alignas(16) dhr_a[8], dhg_a[8];
        hz6_st1_8b(rb, vr8);
        hz6_st1_u16(dhr_a, vdhr);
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
        for (hz6_u32 j = 0U; j < 8U; j += 4U) {
            HZ6_DARK_STEP_CH(rb, dhr_a, rn, j + 0U, du0, hm0, chg);
            HZ6_DARK_STEP_CH(rb, dhr_a, rn, j + 1U, du1, hm1, chg);
            HZ6_DARK_STEP_CH(rb, dhr_a, rn, j + 2U, du2, hm2, chg);
            HZ6_DARK_STEP_CH(rb, dhr_a, rn, j + 3U, du3, hm3, chg);
        }
        uint8x8_t vg_n = vg8;
        if (has_dhg) {
            hz6_st1_8b(gb, vg8);
            hz6_st1_u16(dhg_a, vdhg);
            hz6_u32 gchg = 0U;
#if defined(__clang__)
            #pragma clang loop unroll(disable)
#endif
            for (hz6_u32 j = 0U; j < 8U; ++j) {
                hz6_u32 bj = j & 3U;
                HZ6_DARK_STEP_CH(gb, dhg_a, gn, j, dhu_r4[bj], hmax_r4[bj], gchg);
            }
            if (gchg) {
                vg_n = hz6_ld1_8b(gn);
                chg = 1U;
            }
        }
#undef HZ6_DARK_STEP_CH
        if (chg) {
            uint8x8_t vr_n = hz6_ld1_8b(rn);
            int16x4_t db4 = vshrn_n_s32(vmlal_s16(v128, cb4, v454), 8);
            int16x4x2_t dbp = vzip_s16(db4, db4);
            uint8x8_t vb8 = vqmovun_s16(vaddq_s16(y16, vcombine_s16(dbp.val[0], dbp.val[1])));
            hz6_comp_writeback8_nv16_neon(y_p, c_p, vy8, vc8, vr8, vg8, vb8, vr_n, vg_n, vb8);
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
#if HZ6_NEON
    const hz6_u32 fast_dark_ok = (elut != (const Hz6ExpLut *)0 && chroma_mode == 0U &&
                                  cfg->spill_thr >= 73U && cfg->comp_gain_q8 <= 65535U &&
                                  cfg->rg_bleed_q8 <= 255U) ? 1U : 0U;
#endif
    hz6_u32 k = 0U;

    while (k < tn) {
#if HZ6_NEON
        if ((k & 7U) == 0U && k + 8U <= tn) {
            uint16x8_t vsr = hz6_ld1_u16(tile_sr + k);
            hz6_u32 max_sr = (hz6_u32)vmaxvq_u16(vsr);
            hz6_u32 max_sg = has_g ? (hz6_u32)vmaxvq_u16(hz6_ld1_u16(tile_sg + k)) : 0U;
            if ((max_sr | max_sg) == 0U) {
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
            if (__builtin_expect(fast_dark_ok, 1) && max_sg == 0U &&
                (((max_sr * cfg->comp_gain_q8 + 32U) >> 6) >> 1) <= 73U &&
                vmaxv_u8(hz6_ld1_8b(y_tile + k)) < 118U) {
                hz6_u32 kn = hz6_comp_dark_nodir_run_neon(y_tile, c_tile, tile_sr, tile_sg,
                                                          k, tn, exp_min, hmax_r4, dhu_r4, cfg);
                if (kn > k) {
                    k = kn;
                    continue;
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
        for (hz6_u32 p = 0U; p < 2U; ++p) {
            hz6_u32 pk = k + p;
            hz6_u32 cg = cfg->comp_gain_q8;
            hz6_u32 add_r = ((hz6_u32)tile_sr[pk] * cg + 32U) >> 6;
            hz6_u32 add_g = has_g ? (((hz6_u32)tile_sg[pk] * cg + 128U) >> 8) : 0U;
            if ((add_r | add_g) == 0U) continue;

            hz6_s32 Y0 = (hz6_s32)y_tile[pk];
            hz6_u8 R = hz6_clamp_u8(Y0 + dr);
            hz6_u8 G = hz6_clamp_u8(Y0 + dg);
            hz6_u8 B = hz6_clamp_u8(Y0 + db);

            hz6_u32 amb_r = 0U, amb_g = 0U, lg = 0U, lb = 0U, l_cached = 0U;
            if (R >= 89U || G >= 89U) {
                hz6_eval_amb_v6(R, G, B, add_r, add_g, cfg, &amb_r, &amb_g, &lg, &lb);
                l_cached = 1U;
            }

            hz6_u32 amb_r_thr = amb_r + (amb_r >> 2);
            hz6_u32 amb_g_thr = amb_g + (amb_g >> 2);
            hz6_u32 ex_r = (add_r > amb_r_thr) ? (add_r - amb_r_thr) : 0U;
            hz6_u32 ex_g = (add_g > amb_g_thr) ? (add_g - amb_g_thr) : 0U;
            if ((ex_r | ex_g) == 0U) continue;

            hz6_u32 hr = g_v6_srgb_to_exp_q16[R];
            hz6_u32 hg = g_v6_srgb_to_exp_q16[G];
            hz6_u32 hb = g_v6_srgb_to_exp_q16[B];

            hz6_u32 dh_r = ex_r >> 1;
            hz6_u32 sthr = cfg->spill_thr;
            hz6_u32 spill = (dh_r > sthr) ? (((dh_r - sthr) * cfg->spill_q8 + 128U) >> 8) : 0U;
            hz6_u32 dh_g = ((ex_g * cfg->g_ratio_q8 + 128U) >> 8) + ((dh_r * cfg->rg_bleed_q8 + 128U) >> 8) + spill;

            hz6_u32 hr_out = hr + dh_r;
            hz6_u32 hg_out = hg + dh_g;

            hz6_u32 sub_b = 0U, sub_g = 0U;
            if (dh_r > 73U && (R < 248U && G < 248U) && (B | G) != 0U) {
                hz6_eval_dir_v6(R, G, B, ex_r, amb_r, dh_r, lg, lb, l_cached,
                                hg, hb, cfg, elut, &sub_b, &sub_g);
            }
            hg_out = (hg_out > sub_g) ? (hg_out - sub_g) : 0U;
            hz6_u32 hb_out = (hb > sub_b) ? (hb - sub_b) : 0U;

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

                if (hb_out == hb) {
                    B_new = B;
                } else if (B == 0U) {
                    B_new = 0U;
                } else if (hb_out > (hz6_u32)hmax_row[B - 1U]) {
                    B_new = B;
                } else {
                    B_new = hz6_exp_to_srgb_lut(hb_out, exp_min, hmax_row);
                }
            } else {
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

static inline hz6_u32 HZ6_LV_FN hz6_div256_fast(hz6_u32 num, hz6_u32 denom) {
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

static inline hz6_u8 HZ6_LV_FN hz6_exp_to_srgb_fast(hz6_u32 hq, hz6_s32 bayer_val, hz6_u32 dither_en) {
    if (hq == 0U) return 0U;
    if (hq >= 65536U) return 255U;
    hz6_s32 q8;
    if (hq < 512U) {
        hz6_u32 idx = hq >> 3;
        hz6_u32 f = hq & 7U;
        hz6_u32 v0 = g_v6_exp_to_srgb_toe_q8[idx];
        hz6_u32 v1 = g_v6_exp_to_srgb_toe_q8[idx + 1U];
        q8 = (hz6_s32)(v0 + ((f * (v1 - v0) + 4U) >> 3));
    } else {
        hz6_u32 idx = hq >> 8;
        hz6_u32 f = hq & 255U;
        hz6_u32 v0 = g_v6_exp_to_srgb_hi_q8[idx];
        hz6_u32 v1 = g_v6_exp_to_srgb_hi_q8[idx + 1U];
        q8 = (hz6_s32)(v0 + ((f * (v1 - v0) + 128U) >> 8));
    }
    if (dither_en) q8 += (bayer_val * 8);
    hz6_s32 v = (q8 + 128) >> 8;
    return hz6_clamp_u8(v);
}

static inline void HZ6_LV_FN hz6_s1_eval_pixel_fast(
    hz6_u8 r8, hz6_u8 g8, hz6_u8 b8, const Hz6S1Cfg *cfg,
    hz6_u32 weight, hz6_u32 gx, hz6_u32 gw, hz6_u32 gx1, hz6_u32 gw1,
    hz6_u32 *acc_r, hz6_u16 *max_r, hz6_u16 *hicnt_r,
    hz6_u32 *acc_sup, hz6_u32 *acc_g)
{
    hz6_u32 lr = g_v6_srgb_to_lin_q16[r8];
    hz6_u32 lg = g_v6_srgb_to_lin_q16[g8];
    hz6_u32 lb = g_v6_srgb_to_lin_q16[b8];
    hz6_u32 warm_q8 = 256U;
    if (lr * 4U < lb * 3U) {
        if (lb > 0U) {
            hz6_u32 t = hz6_div256_fast(lr, lb);
            warm_q8 = (t * t + 128U) >> 8;
        } else {
            warm_q8 = 0U;
        }
    }
    if (warm_q8 == 0U) return;
    hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
    hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
    hz6_u32 sup_r = 0U;
    hz6_u32 fr = hz6_eval_driver(l_red_drv, cfg->knee_lo_r, cfg->slope_cont_r,
                                 cfg->knee_hi_r, cfg->inv_span_hi_r, cfg->bquad_hi_r,
                                 cfg->knee_sup_r, cfg->sup_boost_r, &sup_r);
    hz6_u32 fg = hz6_eval_driver(l_grn_drv, cfg->knee_lo_g, cfg->slope_cont_g,
                                 cfg->knee_hi_g, cfg->inv_span_hi_g, cfg->bquad_hi_g,
                                 65535U, 0U, (hz6_u32 *)0);
    if (warm_q8 < 256U) {
        fr = (fr * warm_q8 + 128U) >> 8;
        sup_r = (sup_r * warm_q8 + 128U) >> 8;
        fg = (fg * warm_q8 + 128U) >> 8;
    }
    if (gx < gw) {
        acc_r[gx] += fr * weight;
        hz6_u32 tot_q12 = (fr + sup_r) >> 4;
        if (tot_q12 > 65535U) tot_q12 = 65535U;
        if ((hz6_u16)tot_q12 > max_r[gx]) max_r[gx] = (hz6_u16)tot_q12;
        if (l_red_drv >= 48000U) hicnt_r[gx] += (hz6_u16)weight;
    }
    if (gx1 < gw1) {
        acc_sup[gx1] += sup_r * weight;
        acc_g[gx1] += fg * weight;
    }
}

#if HZ6_NEON
static void HZ6_LV_NOINL hz6_s1_nv12_quad16_neon(
    const hz6_u8 *y_row0, const hz6_u8 *y_row1, const hz6_u8 *c_row,
    hz6_u8 *y_avg_out, hz6_u8 *y_span_out, hz6_u16 *y_sum4_out,
    hz6_s16 *dr_out, hz6_s16 *dg_out, hz6_s16 *db_out,
    hz6_u8 *max_rg_out)
{
    uint8x16_t a0 = hz6_ld1_u8(y_row0);
    uint8x16_t a1 = hz6_ld1_u8(y_row0 + 16U);
    uint8x16x2_t ua = vuzpq_u8(a0, a1);

    uint8x16_t b0 = hz6_ld1_u8(y_row1);
    uint8x16_t b1 = hz6_ld1_u8(y_row1 + 16U);
    uint8x16x2_t ub = vuzpq_u8(b0, b1);

    uint8x16_t ha = vrhaddq_u8(ua.val[0], ua.val[1]);
    uint8x16_t hb = vrhaddq_u8(ub.val[0], ub.val[1]);
    uint8x16_t yavg = vrhaddq_u8(ha, hb);

    uint8x16_t mx = vmaxq_u8(vmaxq_u8(ua.val[0], ua.val[1]), vmaxq_u8(ub.val[0], ub.val[1]));
    uint8x16_t mn = vminq_u8(vminq_u8(ua.val[0], ua.val[1]), vminq_u8(ub.val[0], ub.val[1]));
    hz6_st1_u8(y_avg_out, yavg);
    hz6_st1_u8(y_span_out, vsubq_u8(mx, mn));

    uint16x8_t sa_lo = vaddl_u8(vget_low_u8(ua.val[0]), vget_low_u8(ua.val[1]));
    uint16x8_t sb_lo = vaddl_u8(vget_low_u8(ub.val[0]), vget_low_u8(ub.val[1]));
    hz6_st1_u16(y_sum4_out, vaddq_u16(sa_lo, sb_lo));
    uint16x8_t sa_hi = vaddl_u8(vget_high_u8(ua.val[0]), vget_high_u8(ua.val[1]));
    uint16x8_t sb_hi = vaddl_u8(vget_high_u8(ub.val[0]), vget_high_u8(ub.val[1]));
    hz6_st1_u16(y_sum4_out + 8U, vaddq_u16(sa_hi, sb_hi));

    uint8x16x2_t uc = vuzpq_u8(hz6_ld1_u8(c_row), hz6_ld1_u8(c_row + 16U));
    int16x8_t c128 = vdupq_n_s16(128);
    int32x4_t v128 = vdupq_n_s32(128);
    int16x4_t v359 = vdup_n_s16(359);
    int16x4_t v88  = vdup_n_s16(88);
    int16x4_t v183 = vdup_n_s16(183);
    int16x4_t v454 = vdup_n_s16(454);

    int16x8_t cb_lo = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(uc.val[0]))), c128);
    int16x8_t cr_lo = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(uc.val[1]))), c128);
    int16x8_t dr_lo = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cr_lo), v359), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cr_lo), v359), 8));
    int16x8_t dg_lo = vnegq_s16(vcombine_s16(
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_low_s16(cb_lo), v88), vget_low_s16(cr_lo), v183), 8),
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_high_s16(cb_lo), v88), vget_high_s16(cr_lo), v183), 8)));
    int16x8_t db_lo = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cb_lo), v454), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cb_lo), v454), 8));

    int16x8_t cb_hi = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_high_u8(uc.val[0]))), c128);
    int16x8_t cr_hi = vsubq_s16(vreinterpretq_s16_u16(vmovl_u8(vget_high_u8(uc.val[1]))), c128);
    int16x8_t dr_hi = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cr_hi), v359), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cr_hi), v359), 8));
    int16x8_t dg_hi = vnegq_s16(vcombine_s16(
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_low_s16(cb_hi), v88), vget_low_s16(cr_hi), v183), 8),
        vshrn_n_s32(vmlal_s16(vmlal_s16(v128, vget_high_s16(cb_hi), v88), vget_high_s16(cr_hi), v183), 8)));
    int16x8_t db_hi = vcombine_s16(
        vshrn_n_s32(vmlal_s16(v128, vget_low_s16(cb_hi), v454), 8),
        vshrn_n_s32(vmlal_s16(v128, vget_high_s16(cb_hi), v454), 8));

    hz6_st1_u16((hz6_u16 *)dr_out, vreinterpretq_u16_s16(dr_lo));
    hz6_st1_u16((hz6_u16 *)(dr_out + 8U), vreinterpretq_u16_s16(dr_hi));
    hz6_st1_u16((hz6_u16 *)dg_out, vreinterpretq_u16_s16(dg_lo));
    hz6_st1_u16((hz6_u16 *)(dg_out + 8U), vreinterpretq_u16_s16(dg_hi));
    hz6_st1_u16((hz6_u16 *)db_out, vreinterpretq_u16_s16(db_lo));
    hz6_st1_u16((hz6_u16 *)(db_out + 8U), vreinterpretq_u16_s16(db_hi));

    int16x8_t mx_lo = vreinterpretq_s16_u16(vmovl_u8(vget_low_u8(mx)));
    int16x8_t mx_hi = vreinterpretq_s16_u16(vmovl_u8(vget_high_u8(mx)));
    uint8x16_t vr = vcombine_u8(vqmovun_s16(vaddq_s16(mx_lo, dr_lo)),
                                vqmovun_s16(vaddq_s16(mx_hi, dr_hi)));
    uint8x16_t vg = vcombine_u8(vqmovun_s16(vaddq_s16(mx_lo, dg_lo)),
                                vqmovun_s16(vaddq_s16(mx_hi, dg_hi)));
    *max_rg_out = vmaxvq_u8(vmaxq_u8(vr, vg));
}

static void HZ6_LV_NOINL hz6_s3_nv12_quad8_neon(
    const hz6_u8 *y_row0, const hz6_u8 *y_row1, const hz6_u8 *c_row,
    hz6_u8 *y_avg_out, hz6_u8 *y_span_out,
    hz6_s16 *dr_out, hz6_s16 *dg_out, hz6_s16 *db_out)
{
    uint8x16x2_t u = vuzpq_u8(hz6_ld1_u8(y_row0), hz6_ld1_u8(y_row1));
    uint8x16_t h01 = vrhaddq_u8(u.val[0], u.val[1]);
    uint8x8_t yavg = vrhadd_u8(vget_low_u8(h01), vget_high_u8(h01));
    uint8x16_t mx01 = vmaxq_u8(u.val[0], u.val[1]);
    uint8x16_t mn01 = vminq_u8(u.val[0], u.val[1]);
    uint8x8_t ymax = vmax_u8(vget_low_u8(mx01), vget_high_u8(mx01));
    uint8x8_t ymin = vmin_u8(vget_low_u8(mn01), vget_high_u8(mn01));
    vst1_u8(y_avg_out, yavg);
    vst1_u8(y_span_out, vsub_u8(ymax, ymin));

    uint8x16x2_t uc = vuzpq_u8(hz6_ld1_u8(c_row), hz6_ld1_u8(c_row));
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

    hz6_st1_u16((hz6_u16 *)dr_out, vreinterpretq_u16_s16(dr));
    hz6_st1_u16((hz6_u16 *)dg_out, vreinterpretq_u16_s16(dg));
    hz6_st1_u16((hz6_u16 *)db_out, vreinterpretq_u16_s16(db));
}
#endif /* HZ6_NEON */

HZ6_LINK void HZ6_LV_NOINL hz6_vlerp_row_u16_v6(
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

HZ6_LINK void HZ6_LV_NOINL hz6_s1_accum_rowpair_nv12_v6(
    const hz6_u8 *y_row0, const hz6_u8 *y_row1, const hz6_u8 *c_row,
    hz6_u32 width, hz6_u32 block_size, hz6_u32 gw, hz6_u32 gw1,
    const Hz6S1Cfg *cfg,
    hz6_u32 *acc_r, hz6_u16 *max_r, hz6_u16 *hicnt_r,
    hz6_u32 *acc_sup, hz6_u32 *acc_g, hz6_u32 *acc_y)
{
    hz6_u32 gx = 0U, b_rem = block_size;
    hz6_u32 x = 0U;

    for (; x + 32U <= width; x += 32U) {
        hz6_u8 _Alignas(16) y_avg[16], y_span[16];
        hz6_u16 _Alignas(16) y_sum4[16];
        hz6_s16 _Alignas(16) dr[16], dg[16], db[16];
        hz6_u8 max_rg = 0U;

#if HZ6_NEON
        hz6_s1_nv12_quad16_neon(y_row0 + x, y_row1 + x, c_row + x,
                                y_avg, y_span, y_sum4, dr, dg, db, &max_rg);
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
            if (rmx > max_rg) max_rg = rmx;
            if (gmx > max_rg) max_rg = gmx;
        }
#endif

        if (max_rg < 89U) {
            if (block_size == 4U && b_rem == 4U) {
                for (hz6_u32 q = 0U; q < 16U; q += 4U) {
                    hz6_u32 gx1 = gx >> 1;
                    if (gx1 < gw1) {
                        acc_y[gx1] += (hz6_u32)y_sum4[q] + y_sum4[q + 1U];
                    }
                    ++gx;
                    gx1 = gx >> 1;
                    if (gx1 < gw1) {
                        acc_y[gx1] += (hz6_u32)y_sum4[q + 2U] + y_sum4[q + 3U];
                    }
                    ++gx;
                }
            } else {
                for (hz6_u32 q = 0U; q < 16U; ++q) {
                    if (b_rem >= 2U) {
                        hz6_u32 gx1 = gx >> 1;
                        if (gx1 < gw1) acc_y[gx1] += (hz6_u32)y_sum4[q];
                        b_rem -= 2U;
                        if (b_rem == 0U) { ++gx; b_rem = block_size; }
                    } else {
                        hz6_u32 px = x + q * 2U;
                        hz6_u32 gx1a = gx >> 1;
                        if (gx1a < gw1) acc_y[gx1a] += (hz6_u32)y_row0[px] + y_row1[px];
                        ++gx; b_rem = block_size - 1U;
                        hz6_u32 gx1b = gx >> 1;
                        if (gx1b < gw1) acc_y[gx1b] += (hz6_u32)y_row0[px + 1U] + y_row1[px + 1U];
                        if (b_rem == 0U) { ++gx; b_rem = block_size; }
                    }
                }
            }
            continue;
        }

        for (hz6_u32 q = 0U; q < 16U; ++q) {
            hz6_u32 px = x + q * 2U;
            if (b_rem >= 2U) {
                hz6_u32 gx_cur = gx;
                hz6_u32 gx1_cur = gx_cur >> 1;
                if (gx1_cur < gw1) acc_y[gx1_cur] += (hz6_u32)y_sum4[q];
                hz6_u8 ra = hz6_clamp_u8((hz6_s32)y_avg[q] + dr[q]);
                hz6_u8 ga = hz6_clamp_u8((hz6_s32)y_avg[q] + dg[q]);
                if (y_span[q] <= 24U) {
                    if (ra >= 89U || ga >= 89U) {
                        hz6_u8 ba = hz6_clamp_u8((hz6_s32)y_avg[q] + db[q]);
                        hz6_s1_eval_pixel_fast(ra, ga, ba, cfg, 4U,
                                               gx_cur, gw, gx1_cur, gw1,
                                               acc_r, max_r, hicnt_r, acc_sup, acc_g);
                    }
                } else {
                    const hz6_u8 *rows[2] = { y_row0, y_row1 };
                    for (hz6_u32 r = 0U; r < 2U; ++r) {
                        for (hz6_u32 k = 0U; k < 2U; ++k) {
                            hz6_s32 Y = (hz6_s32)rows[r][px + k];
                            hz6_u8 r8 = hz6_clamp_u8(Y + dr[q]);
                            hz6_u8 g8 = hz6_clamp_u8(Y + dg[q]);
                            if (r8 >= 89U || g8 >= 89U) {
                                hz6_u8 b8 = hz6_clamp_u8(Y + db[q]);
                                hz6_s1_eval_pixel_fast(r8, g8, b8, cfg, 1U,
                                                       gx_cur, gw, gx1_cur, gw1,
                                                       acc_r, max_r, hicnt_r, acc_sup, acc_g);
                            }
                        }
                    }
                }
                b_rem -= 2U;
                if (b_rem == 0U) { ++gx; b_rem = block_size; }
            } else {
                const hz6_u8 *rows[2] = { y_row0, y_row1 };
                for (hz6_u32 k = 0U; k < 2U; ++k) {
                    hz6_u32 gx1 = gx >> 1;
                    for (hz6_u32 r = 0U; r < 2U; ++r) {
                        hz6_s32 Y = (hz6_s32)rows[r][px + k];
                        if (gx1 < gw1) acc_y[gx1] += (hz6_u32)Y;
                        hz6_u8 r8 = hz6_clamp_u8(Y + dr[q]);
                        hz6_u8 g8 = hz6_clamp_u8(Y + dg[q]);
                        if (r8 >= 89U || g8 >= 89U) {
                            hz6_u8 b8 = hz6_clamp_u8(Y + db[q]);
                            hz6_s1_eval_pixel_fast(r8, g8, b8, cfg, 1U,
                                                   gx, gw, gx1, gw1,
                                                   acc_r, max_r, hicnt_r, acc_sup, acc_g);
                        }
                    }
                    if (--b_rem == 0U) { ++gx; b_rem = block_size; }
                }
            }
        }
    }

    for (; x < width; x += 2U) {
        hz6_s32 cb = (hz6_s32)c_row[x] - 128;
        hz6_s32 cr = (hz6_s32)c_row[x + 1U] - 128;
        hz6_s32 dr = (359 * cr + 128) >> 8;
        hz6_s32 dg = -((88 * cb + 183 * cr + 128) >> 8);
        hz6_s32 db = (454 * cb + 128) >> 8;
        const hz6_u8 *rows[2] = { y_row0, y_row1 };
        for (hz6_u32 k = 0U; k < 2U; ++k) {
            hz6_u32 gx1 = gx >> 1;
            for (hz6_u32 r = 0U; r < 2U; ++r) {
                hz6_s32 Y = (hz6_s32)rows[r][x + k];
                if (gx1 < gw1) acc_y[gx1] += (hz6_u32)Y;
                hz6_u8 r8 = hz6_clamp_u8(Y + dr);
                hz6_u8 g8 = hz6_clamp_u8(Y + dg);
                if (r8 >= 89U || g8 >= 89U) {
                    hz6_u8 b8 = hz6_clamp_u8(Y + db);
                    hz6_s1_eval_pixel_fast(r8, g8, b8, cfg, 1U,
                                           gx, gw, gx1, gw1,
                                           acc_r, max_r, hicnt_r, acc_sup, acc_g);
                }
            }
            if (--b_rem == 0U) { ++gx; b_rem = block_size; }
        }
    }
}

static inline hz6_u32 HZ6_LV_FN hz6_lut_dir_q8(const hz6_u8 tbl[257], hz6_u32 dh_r) {
    if (dh_r >= 8192U) return (hz6_u32)tbl[256];
    hz6_u32 idx = dh_r >> 5;
    hz6_u32 f = dh_r & 31U;
    return ((32U - f) * (hz6_u32)tbl[idx] + f * (hz6_u32)tbl[idx + 1U] + 16U) >> 5;
}

static inline void HZ6_LV_FN hz6_comp_fast_px(
    hz6_s32 Y0, hz6_s32 dr, hz6_s32 dg, hz6_s32 db,
    hz6_u32 add_r, hz6_u32 add_g, hz6_s32 bv, const Hz6CompCfg *cfg,
    hz6_s32 *dY_out, hz6_s32 *dcb_out, hz6_s32 *dcr_out)
{
    hz6_u8 R = hz6_clamp_u8(Y0 + dr);
    hz6_u8 G = hz6_clamp_u8(Y0 + dg);
    hz6_u8 B = hz6_clamp_u8(Y0 + db);

    if (R < 89U && G < 89U && add_r <= 146U && add_g == 0U) {
        hz6_u32 dh_r = add_r >> 1;
        hz6_u32 hr = g_v6_srgb_to_exp_q16[R];
        hz6_u8 R_new = (dh_r == 0U) ? R : hz6_exp_to_srgb_fast(hr + dh_r, bv, cfg->dither_en);
        if (R_new <= R) {
            *dY_out = 0; *dcb_out = 0; *dcr_out = 0;
            return;
        }
        hz6_u32 dh_g = (dh_r * cfg->rg_bleed_q8 + 128U) >> 8;
        hz6_u32 hg = g_v6_srgb_to_exp_q16[G];
        hz6_u8 G_new = (dh_g == 0U) ? G : hz6_exp_to_srgb_fast(hg + dh_g, bv, cfg->dither_en);
        if (G_new < G) G_new = G;
        *dY_out  = ((77 * (hz6_s32)R_new + 150 * (hz6_s32)G_new + 29 * (hz6_s32)B + 128) >> 8)
                 - ((77 * (hz6_s32)R     + 150 * (hz6_s32)G     + 29 * (hz6_s32)B + 128) >> 8);
        *dcb_out = ((-43 * (hz6_s32)R_new - 85 * (hz6_s32)G_new + 128 * (hz6_s32)B + 128) >> 8)
                 - ((-43 * (hz6_s32)R     - 85 * (hz6_s32)G     + 128 * (hz6_s32)B + 128) >> 8);
        *dcr_out = ((128 * (hz6_s32)R_new - 107 * (hz6_s32)G_new - 21 * (hz6_s32)B + 128) >> 8)
                 - ((128 * (hz6_s32)R     - 107 * (hz6_s32)G     - 21 * (hz6_s32)B + 128) >> 8);
        return;
    }

    hz6_u32 amb_r = 0U, amb_g = 0U;
    hz6_u32 lg = 0U, lb = 0U;
    hz6_s32 l_cached = 0;
    if (R >= 89U || G >= 89U) {
        hz6_u32 lr = g_v6_srgb_to_lin_q16[R];
        lg = g_v6_srgb_to_lin_q16[G];
        lb = g_v6_srgb_to_lin_q16[B];
        l_cached = 1;
        hz6_u32 warm_q8 = 256U;
        if (lr * 4U < lb * 3U) {
            if (lb > 0U) {
                hz6_u32 t = hz6_div256_fast(lr, lb);
                warm_q8 = (t * t + 128U) >> 8;
            } else {
                warm_q8 = 0U;
            }
        }
        if (warm_q8 > 0U) {
            hz6_u32 l_red_drv = (232U * lr + 24U * lg + 128U) >> 8;
            hz6_u32 l_grn_drv = (54U * lr + 202U * lg + 128U) >> 8;
            hz6_u32 sup_px = 0U;
            hz6_u32 fr_px = hz6_eval_driver(l_red_drv, cfg->s1.knee_lo_r, cfg->s1.slope_cont_r,
                                            cfg->s1.knee_hi_r, cfg->s1.inv_span_hi_r, cfg->s1.bquad_hi_r,
                                            cfg->s1.knee_sup_r, cfg->s1.sup_boost_r, &sup_px);
            hz6_u32 fg_px = hz6_eval_driver(l_grn_drv, cfg->s1.knee_lo_g, cfg->s1.slope_cont_g,
                                            cfg->s1.knee_hi_g, cfg->s1.inv_span_hi_g, cfg->s1.bquad_hi_g,
                                            65535U, 0U, (hz6_u32 *)0);
            if (warm_q8 < 256U) {
                fr_px  = (fr_px  * warm_q8 + 128U) >> 8;
                sup_px = (sup_px * warm_q8 + 128U) >> 8;
                fg_px  = (fg_px  * warm_q8 + 128U) >> 8;
            }
            hz6_u32 flat_tot_r = ((fr_px + ((sup_px * 28U + 128U) >> 8)) >> 4);
            amb_r = (((hz6_u64)flat_tot_r * cfg->k_r_q12 + 2048ULL) >> 12);
            amb_r = (amb_r * cfg->comp_gain_q8 + 32U) >> 6;
            hz6_u32 flat_tot_g = fg_px >> 4;
            amb_g = (((hz6_u64)flat_tot_g * cfg->k_g_q12 + 2048ULL) >> 12);
            amb_g = (amb_g * cfg->comp_gain_q8 + 128U) >> 8;
        }
    }

    hz6_u32 amb_r_thr = amb_r + (amb_r >> 2);
    hz6_u32 amb_g_thr = amb_g + (amb_g >> 2);
    hz6_u32 ex_r = (add_r > amb_r_thr) ? (add_r - amb_r_thr) : 0U;
    hz6_u32 ex_g = (add_g > amb_g_thr) ? (add_g - amb_g_thr) : 0U;
    if (ex_r == 0U && ex_g == 0U) {
        *dY_out = 0; *dcb_out = 0; *dcr_out = 0;
        return;
    }

    hz6_u32 hr = g_v6_srgb_to_exp_q16[R];
    hz6_u32 hg = g_v6_srgb_to_exp_q16[G];
    hz6_u32 hb = g_v6_srgb_to_exp_q16[B];

    hz6_u32 dh_r = ex_r >> 1;
    hz6_u32 spill = (dh_r > cfg->spill_thr) ? (((dh_r - cfg->spill_thr) * cfg->spill_q8 + 128U) >> 8) : 0U;
    hz6_u32 dh_g = ((ex_g * cfg->g_ratio_q8 + 128U) >> 8) + ((dh_r * cfg->rg_bleed_q8 + 128U) >> 8) + spill;

    hz6_u32 hr_out = hr + dh_r;
    hz6_u32 hg_out = hg + dh_g;

    hz6_u32 sub_b = 0U, sub_g = 0U;
    hz6_u8 max_rg = (R > G) ? R : G;
    if (dh_r > 73U && max_rg < 248U) {
        if (!l_cached && B > G) {
            lg = g_v6_srgb_to_lin_q16[G];
            lb = g_v6_srgb_to_lin_q16[B];
        }
        hz6_u32 contrast_w = hz6_div256_fast(ex_r, ex_r + (amb_r << 1) + 128U);
        hz6_u32 core_w = (max_rg <= 216U) ? 256U : (((248U - (hz6_u32)max_rg) * 256U) >> 5);
        hz6_u32 veil_w = 256U;
        if (B > G && lb > lg) {
            hz6_u32 lg_reg = lg + 1536U;
            hz6_u32 lg_lo = lg_reg + ((lg_reg * 3U) >> 2);
            hz6_u32 lg_hi = (lg_reg << 1) + (lg_reg >> 1);
            if (lb >= lg_hi) {
                veil_w = 0U;
            } else if (lb > lg_lo) {
                veil_w = hz6_div256_fast(lg_hi - lb, lg_hi - lg_lo);
            }
        }
        if (B > R) {
            hz6_u32 sb = (hz6_u32)(B - R);
            if (sb >= 92U) veil_w = 0U;
            else if (sb > 60U) veil_w = (veil_w * (92U - sb) * 8U + 128U) >> 8;
        }
        hz6_u32 gate_q8 = (((veil_w * contrast_w + 128U) >> 8) * core_w + 128U) >> 8;
        if (gate_q8 > 0U) {
            hz6_u32 db_base = hz6_lut_dir_q8(g_v6_dir_b_q8, dh_r);
            hz6_u32 frac_b_q8 = (db_base * cfg->dir_b_q8 + 128U) >> 8;
            frac_b_q8 = (frac_b_q8 * gate_q8 + 128U) >> 8;
            if (frac_b_q8 > 204U) frac_b_q8 = 204U;
            sub_b = (hz6_u32)(((hz6_u64)hb * (hz6_u64)frac_b_q8 + 128ULL) >> 8);

            hz6_u32 dg_base = hz6_lut_dir_q8(g_v6_dir_g_q8, dh_r);
            hz6_u32 frac_g_q8 = (dg_base * cfg->dir_g_q8 + 128U) >> 8;
            frac_g_q8 = (frac_g_q8 * gate_q8 + 128U) >> 8;
            if (frac_g_q8 > 96U) frac_g_q8 = 96U;
            sub_g = (hz6_u32)(((hz6_u64)hg * (hz6_u64)frac_g_q8 + 128ULL) >> 8);
        }
    }
    hg_out = (hg_out > sub_g) ? (hg_out - sub_g) : 0U;
    hz6_u32 hb_out = (hb > sub_b) ? (hb - sub_b) : 0U;

    hz6_u8 R_new = (R >= 255U || hr_out == hr) ? R : hz6_exp_to_srgb_fast(hr_out, bv, cfg->dither_en);
    hz6_u8 G_new = (hg_out == hg) ? G : hz6_exp_to_srgb_fast(hg_out, bv, cfg->dither_en);
    hz6_u8 B_new = (hb_out == hb) ? B : hz6_exp_to_srgb_fast(hb_out, bv, cfg->dither_en);
    if (hr_out >= hr && R_new < R) R_new = R;
    if (hg_out >= hg && G_new < G) G_new = G;
    if (hb_out <= hb && B_new > B) B_new = B;
    if (R_new == R && G_new == G && B_new == B) {
        *dY_out = 0; *dcb_out = 0; *dcr_out = 0;
        return;
    }

    *dY_out  = ((77 * (hz6_s32)R_new + 150 * (hz6_s32)G_new + 29 * (hz6_s32)B_new + 128) >> 8)
             - ((77 * (hz6_s32)R     + 150 * (hz6_s32)G     + 29 * (hz6_s32)B     + 128) >> 8);
    *dcb_out = ((-43 * (hz6_s32)R_new - 85 * (hz6_s32)G_new + 128 * (hz6_s32)B_new + 128) >> 8)
             - ((-43 * (hz6_s32)R     - 85 * (hz6_s32)G     + 128 * (hz6_s32)B     + 128) >> 8);
    *dcr_out = ((128 * (hz6_s32)R_new - 107 * (hz6_s32)G_new - 21 * (hz6_s32)B_new + 128) >> 8)
             - ((128 * (hz6_s32)R     - 107 * (hz6_s32)G     - 21 * (hz6_s32)B     + 128) >> 8);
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
    hz6_u32 cw = width >> 1;
    hz6_u32 comp_gain_q8 = cfg->comp_gain_q8;

    for (hz6_u32 t0 = 0U; t0 < cw; t0 += 512U) {
        hz6_u32 tn = (cw - t0 < 512U) ? (cw - t0) : 512U;
        for (hz6_u32 k = 0U; k < tn; ++k) {
            hz6_u32 q = t0 + k;
            hz6_u16 ir = gx_r[q];
            hz6_u32 fr = fx_r[q];
            tile_sr[k] = (hz6_u16)(((256U - fr) * (hz6_u32)vr_q15[ir] + fr * (hz6_u32)vr_q15[ir + 1U] + 128U) >> 8);
            hz6_u16 ig = gx_g[q];
            hz6_u32 fg = fx_g[q];
            tile_sg[k] = (hz6_u16)(((256U - fg) * (hz6_u32)vg_q15[ig] + fg * (hz6_u32)vg_q15[ig + 1U] + 128U) >> 8);
        }

        hz6_u32 k = 0U;
        for (; k + 8U <= tn; k += 8U) {
#if HZ6_NEON
            uint16x8_t vsr = hz6_ld1_u16(tile_sr + k);
            uint16x8_t vsg = hz6_ld1_u16(tile_sg + k);
            if (vmaxvq_u16(vorrq_u16(vsr, vsg)) == 0U) {
                continue;
            }
#endif
            hz6_u8 _Alignas(16) y_avg[8], y_span[8];
            hz6_s16 _Alignas(16) dr[8], dg[8], db[8];
            hz6_u32 px_base = (t0 + k) << 1;

#if HZ6_NEON
            hz6_s3_nv12_quad8_neon(y_row0 + px_base, y_row1 + px_base, c_row + px_base,
                                   y_avg, y_span, dr, dg, db);
#else
            for (hz6_u32 j = 0U; j < 8U; ++j) {
                hz6_u32 px = px_base + (j << 1);
                hz6_u32 y0e = y_row0[px], y0o = y_row0[px + 1U];
                hz6_u32 y1e = y_row1[px], y1o = y_row1[px + 1U];
                hz6_u32 h0 = (y0e + y0o + 1U) >> 1;
                hz6_u32 h1 = (y1e + y1o + 1U) >> 1;
                y_avg[j] = (hz6_u8)((h0 + h1 + 1U) >> 1);
                hz6_u32 mx = y0e > y0o ? y0e : y0o;
                hz6_u32 mx2 = y1e > y1o ? y1e : y1o;
                if (mx2 > mx) mx = mx2;
                hz6_u32 mn = y0e < y0o ? y0e : y0o;
                hz6_u32 mn2 = y1e < y1o ? y1e : y1o;
                if (mn2 < mn) mn = mn2;
                y_span[j] = (hz6_u8)(mx - mn);

                hz6_s32 cb = (hz6_s32)c_row[px] - 128;
                hz6_s32 cr = (hz6_s32)c_row[px + 1U] - 128;
                dr[j] = (hz6_s16)((359 * cr + 128) >> 8);
                dg[j] = (hz6_s16)(-((88 * cb + 183 * cr + 128) >> 8));
                db[j] = (hz6_s16)((454 * cb + 128) >> 8);
            }
#endif

            for (hz6_u32 j = 0U; j < 8U; ++j) {
                hz6_u32 add_r = ((hz6_u32)tile_sr[k + j] * comp_gain_q8 + 32U) >> 6;
                hz6_u32 add_g = ((hz6_u32)tile_sg[k + j] * comp_gain_q8 + 128U) >> 8;
                if ((add_r | add_g) == 0U) continue;

                hz6_u32 px = px_base + (j << 1);
                if (y_span[j] <= 24U) {
                    hz6_s32 bv = (hz6_s32)g_v6_bayer4[(u_idx << 1) & 3U][px & 3U];
                    hz6_s32 dY = 0, dcb = 0, dcr = 0;
                    hz6_comp_fast_px((hz6_s32)y_avg[j], dr[j], dg[j], db[j],
                                     add_r, add_g, bv, cfg, &dY, &dcb, &dcr);
                    if (dY != 0) {
                        y_row0[px]      = hz6_clamp_u8((hz6_s32)y_row0[px]      + dY);
                        y_row0[px + 1U] = hz6_clamp_u8((hz6_s32)y_row0[px + 1U] + dY);
                        y_row1[px]      = hz6_clamp_u8((hz6_s32)y_row1[px]      + dY);
                        y_row1[px + 1U] = hz6_clamp_u8((hz6_s32)y_row1[px + 1U] + dY);
                    }
                    if (dcb != 0 || dcr != 0) {
                        c_row[px]      = hz6_clamp_u8((hz6_s32)c_row[px]      + dcb);
                        c_row[px + 1U] = hz6_clamp_u8((hz6_s32)c_row[px + 1U] + dcr);
                    }
                } else {
                    hz6_u8 *rows[2] = { y_row0, y_row1 };
                    hz6_s32 dcb_sum = 0, dcr_sum = 0;
                    hz6_u32 y0_base = u_idx << 1;
                    for (hz6_u32 r = 0U; r < 2U; ++r) {
                        for (hz6_u32 p = 0U; p < 2U; ++p) {
                            hz6_u32 cur_x = px + p;
                            hz6_s32 Y0 = (hz6_s32)rows[r][cur_x];
                            hz6_s32 bv = (hz6_s32)g_v6_bayer4[(y0_base + r) & 3U][cur_x & 3U];
                            hz6_s32 dY = 0, dcb = 0, dcr = 0;
                            hz6_comp_fast_px(Y0, dr[j], dg[j], db[j],
                                             add_r, add_g, bv, cfg, &dY, &dcb, &dcr);
                            if (dY != 0) rows[r][cur_x] = hz6_clamp_u8(Y0 + dY);
                            dcb_sum += dcb;
                            dcr_sum += dcr;
                        }
                    }
                    hz6_s32 dcb = (dcb_sum >= 0) ? ((dcb_sum + 2) >> 2) : -(((-dcb_sum) + 2) >> 2);
                    hz6_s32 dcr = (dcr_sum >= 0) ? ((dcr_sum + 2) >> 2) : -(((-dcr_sum) + 2) >> 2);
                    if (dcb != 0 || dcr != 0) {
                        c_row[px]      = hz6_clamp_u8((hz6_s32)c_row[px]      + dcb);
                        c_row[px + 1U] = hz6_clamp_u8((hz6_s32)c_row[px + 1U] + dcr);
                    }
                }
            }
        }

        for (; k < tn; ++k) {
            hz6_u32 add_r = ((hz6_u32)tile_sr[k] * comp_gain_q8 + 32U) >> 6;
            hz6_u32 add_g = ((hz6_u32)tile_sg[k] * comp_gain_q8 + 128U) >> 8;
            if ((add_r | add_g) == 0U) continue;
            hz6_u32 px = (t0 + k) << 1;
            hz6_s32 cbin = (hz6_s32)c_row[px] - 128;
            hz6_s32 crin = (hz6_s32)c_row[px + 1U] - 128;
            hz6_s32 dr = (359 * crin + 128) >> 8;
            hz6_s32 dg = -((88 * cbin + 183 * crin + 128) >> 8);
            hz6_s32 db = (454 * cbin + 128) >> 8;
            hz6_u8 *rows[2] = { y_row0, y_row1 };
            hz6_s32 dcb_sum = 0, dcr_sum = 0;
            hz6_u32 y0_base = u_idx << 1;
            for (hz6_u32 r = 0U; r < 2U; ++r) {
                for (hz6_u32 p = 0U; p < 2U; ++p) {
                    hz6_u32 cur_x = px + p;
                    hz6_s32 Y0 = (hz6_s32)rows[r][cur_x];
                    hz6_s32 bv = (hz6_s32)g_v6_bayer4[(y0_base + r) & 3U][cur_x & 3U];
                    hz6_s32 dY = 0, dcb = 0, dcr = 0;
                    hz6_comp_fast_px(Y0, dr, dg, db, add_r, add_g, bv, cfg, &dY, &dcb, &dcr);
                    if (dY != 0) rows[r][cur_x] = hz6_clamp_u8(Y0 + dY);
                    dcb_sum += dcb;
                    dcr_sum += dcr;
                }
            }
            hz6_s32 dcb = (dcb_sum >= 0) ? ((dcb_sum + 2) >> 2) : -(((-dcb_sum) + 2) >> 2);
            hz6_s32 dcr = (dcr_sum >= 0) ? ((dcr_sum + 2) >> 2) : -(((-dcr_sum) + 2) >> 2);
            if (dcb != 0 || dcr != 0) {
                c_row[px]      = hz6_clamp_u8((hz6_s32)c_row[px]      + dcb);
                c_row[px + 1U] = hz6_clamp_u8((hz6_s32)c_row[px + 1U] + dcr);
            }
        }
    }
}

#endif /* HZ6_KERNELS_IMPL || HZ6_STANDALONE */

#ifdef __cplusplus
}
#endif

#endif /* Z8_HALATION_V6_KERNELS_H */
