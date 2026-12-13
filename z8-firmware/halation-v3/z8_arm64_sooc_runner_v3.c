/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Fast, freestanding AArch64 Linux user-mode runner for Nikon Z8 C 3.11 patched
 * firmware (main.main, build_id=0xd1a513f8) + V3 Physical Spectral Halation Kernel
 * executed under qemu-aarch64 (QEMU 11.1.1).
 *
 * Stage A halation dispatch by hdf_style (when hdf_level > 0):
 *   - hdf_style == 3: calls V1 ARM64 z8_hdf_apply_styled inside R-X main.main
 *   - hdf_style == 4: runs V3 CS800T 5219 (profile=0) natively in AArch64
 *   - hdf_style == 5: runs V3 Harman Phoenix II (profile=1) natively in AArch64
 * Stage B (3D LUT) & Stage C (ZFG1 Grain) execute compiled ARM64 NEON machine code
 * inside R-X mapped main.main at 0x40160000.
 *
 * Zero libc required; compiled with:
 *   clang-21 --target=aarch64-linux-gnu -O2 -ffreestanding -nostdlib -static \
 *            -fuse-ld=lld-21 -Wl,-Ttext=0x10000000 -Wall -Wextra -Werror \
 *            -o z8_arm64_sooc_runner_v3 z8_arm64_sooc_runner_v3.c
 */

#include "z8_halation_v3.h"

typedef unsigned char      uint8_t;
typedef signed short       int16_t;
typedef unsigned short     uint16_t;
typedef signed int         int32_t;
typedef unsigned int       uint32_t;
typedef signed long        int64_t;
typedef unsigned long      uint64_t;
typedef unsigned long      size_t;
typedef unsigned long      uintptr_t;

#define NULL ((void *)0)

/* Linux AArch64 syscall numbers */
#define SYS_openat      56L
#define SYS_close       57L
#define SYS_read        63L
#define SYS_write       64L
#define SYS_exit_group  94L
#define SYS_mmap        222L
#define SYS_mprotect    226L

#define AT_FDCWD            (-100L)
#define O_RDONLY            0L
#define O_WRONLY_CREAT_TR   (1L | 0100L | 01000L)

#define PROT_NONE           0L
#define PROT_READ           1L
#define PROT_WRITE          2L
#define PROT_EXEC           4L
#define MAP_PRIVATE         0x02L
#define MAP_ANONYMOUS       0x20L
#define MAP_FIXED_NOREPLACE 0x100000L

#define FW_BASE_VA          0x40160000UL
#define FW_ROM_LEN          0x00C00000UL /* 12 MiB strict R-X */
#define HDF_WS_BYTES        524288UL     /* 512 KiB */
#define GRAIN_WS_BYTES      81920UL      /* 80 KiB */
#define CUBE_STRUCT_BYTES   262144UL     /* 256 KiB (> sizeof(JpegCube) = 216660) */
#define CUBE_CACHE_BYTES    (4UL * 1024UL * 1024UL) /* 4 MiB */

static inline long sc6(long n, long a0, long a1, long a2, long a3, long a4, long a5) {
    register long x8 __asm__("x8") = n;
    register long x0 __asm__("x0") = a0;
    register long x1 __asm__("x1") = a1;
    register long x2 __asm__("x2") = a2;
    register long x3 __asm__("x3") = a3;
    register long x4 __asm__("x4") = a4;
    register long x5 __asm__("x5") = a5;
    __asm__ volatile("svc #0"
                     : "+r"(x0)
                     : "r"(x8), "r"(x1), "r"(x2), "r"(x3), "r"(x4), "r"(x5)
                     : "memory");
    return x0;
}

__attribute__((noreturn)) static void sys_exit(int code) {
    sc6(SYS_exit_group, code, 0, 0, 0, 0, 0);
    __builtin_unreachable();
}

static size_t c_strlen(const char *s) {
    size_t n = 0;
    while (s[n]) n++;
    return n;
}

static int c_streq(const char *a, const char *b) {
    while (*a && *b) {
        if (*a != *b) return 0;
        a++; b++;
    }
    return *a == *b;
}

static void write_all(long fd, const void *buf, size_t len) {
    const uint8_t *p = (const uint8_t *)buf;
    size_t done = 0;
    while (done < len) {
        long r = sc6(SYS_write, fd, (long)(p + done), (long)(len - done), 0, 0, 0);
        if (r <= 0) sys_exit(91);
        done += (size_t)r;
    }
}

static void print_str(long fd, const char *s) {
    write_all(fd, s, c_strlen(s));
}

static void print_i64(long fd, int64_t v) {
    char buf[32];
    int i = 31;
    buf[i] = '\0';
    int neg = 0;
    uint64_t u;
    if (v < 0) { neg = 1; u = (uint64_t)(-(v + 1)) + 1ULL; }
    else u = (uint64_t)v;
    if (u == 0) { buf[--i] = '0'; }
    else {
        while (u > 0) {
            buf[--i] = (char)('0' + (u % 10ULL));
            u /= 10ULL;
        }
    }
    if (neg) buf[--i] = '-';
    print_str(fd, &buf[i]);
}

__attribute__((noreturn)) static void die(const char *msg, int code) {
    print_str(2, "ERR: ");
    print_str(2, msg);
    print_str(2, "\n");
    sys_exit(code);
}

static uint64_t parse_u64(const char *s) {
    uint64_t v = 0;
    if (s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) {
        s += 2;
        while (*s) {
            uint64_t d;
            if (*s >= '0' && *s <= '9') d = (uint64_t)(*s - '0');
            else if (*s >= 'a' && *s <= 'f') d = (uint64_t)(*s - 'a' + 10);
            else if (*s >= 'A' && *s <= 'F') d = (uint64_t)(*s - 'A' + 10);
            else die("bad hex arg", 2);
            v = (v << 4) | d;
            s++;
        }
        return v;
    }
    while (*s) {
        if (*s < '0' || *s > '9') die("bad dec arg", 2);
        v = v * 10ULL + (uint64_t)(*s - '0');
        s++;
    }
    return v;
}

static void zero_mem(void *p, size_t n) {
    uint8_t *b = (uint8_t *)p;
    for (size_t i = 0; i < n; i++) b[i] = 0;
}

static void *alloc_guarded(size_t bytes) {
    size_t pg = 4096UL;
    size_t aligned = (bytes + pg - 1UL) & ~(pg - 1UL);
    size_t total = aligned + 2UL * pg;
    long p = sc6(SYS_mmap, 0, (long)total, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p < 0 && p > -4096) die("mmap alloc failed", 3);
    sc6(SYS_mprotect, p, (long)pg, PROT_NONE, 0, 0, 0);
    sc6(SYS_mprotect, p + (long)(pg + aligned), (long)pg, PROT_NONE, 0, 0, 0);
    return (void *)(p + (long)pg);
}

static size_t read_file_into(const char *path, void *dst, size_t max_bytes, int exact) {
    long fd = sc6(SYS_openat, AT_FDCWD, (long)path, O_RDONLY, 0, 0, 0);
    if (fd < 0) die(path, 4);
    uint8_t *p = (uint8_t *)dst;
    size_t total = 0;
    while (total < max_bytes) {
        long r = sc6(SYS_read, fd, (long)(p + total), (long)(max_bytes - total), 0, 0, 0);
        if (r < 0) die("read failed", 5);
        if (r == 0) break;
        total += (size_t)r;
    }
    sc6(SYS_close, fd, 0, 0, 0, 0, 0);
    if (exact && total != max_bytes) die("short read on plane", 6);
    return total;
}

static void write_file_from(const char *path, const void *src, size_t bytes) {
    long fd = sc6(SYS_openat, AT_FDCWD, (long)path, O_WRONLY_CREAT_TR, 0644, 0, 0);
    if (fd < 0) die("open write failed", 7);
    write_all(fd, src, bytes);
    sc6(SYS_close, fd, 0, 0, 0, 0, 0);
}

/* ---- Exact Firmware ABI Structs (verified against z8_hdf.h & z8_zf_grain.h) ---- */

typedef struct {
    uint8_t *y, *c;
    size_t   y_bytes, c_bytes;
    uint32_t width, height, y_stride, c_stride, format;
    uint64_t shot_id;
} z8_hdf_plane;

typedef struct {
    uint32_t     abi, level, count, analysis_index;
    uint64_t     shot_id;
    z8_hdf_plane planes[7];
    uint32_t     monochrome, exposure_known;
    int32_t      scene_ev256;
    uint8_t      white[3];
    int        (*cancelled)(void *);
    void        *cancel_context;
} z8_hdf_job;

_Static_assert(sizeof(z8_hdf_plane) == 64, "z8_hdf_plane must be 64 bytes");
_Static_assert(sizeof(z8_hdf_job) == 504, "z8_hdf_job must be 504 bytes");

typedef struct {
    const int16_t *map0;
    const int16_t *map1;
} z8_zf_grain_maps;

typedef struct {
    uint8_t intensity, size, blur_mode, reduced_res;
} z8_zf_grain_preset;

typedef struct {
    uint8_t *y;
    size_t   y_bytes;
    uint32_t width, height, y_stride;
    uint8_t  res_mode;
    uint8_t  reserved[3];
} z8_zf_grain_plane;

typedef struct {
    uint32_t                abi, count;
    uint64_t                shot_id;
    const z8_zf_grain_maps *maps;
    z8_zf_grain_preset      preset;
    z8_zf_grain_plane       planes[7];
    int                   (*cancelled)(void *);
    void                   *cancel_context;
} z8_zf_grain_group_job;

_Static_assert(sizeof(z8_zf_grain_plane) == 32, "z8_zf_grain_plane must be 32 bytes");
_Static_assert(sizeof(z8_zf_grain_group_job) == 272, "z8_zf_grain_group_job must be 272 bytes");

typedef void     (*fn_cube_init_t)(void *cube);
typedef int      (*fn_cube_line_t)(void *cube, char *line);
typedef int      (*fn_cube_finish_t)(void *cube);
typedef uint32_t (*fn_cube_row_neon_t)(const void *cube, uint32_t *cache,
                                       const uint8_t *sy, const uint8_t *sc,
                                       uint8_t *dy, uint8_t *dc, uint32_t width);
typedef int      (*fn_hdf_styled_t)(const z8_hdf_job *job, uint32_t style,
                                    const void *optics, void *ws, size_t ws_bytes);
typedef int      (*fn_grain_val_t)(const void *buf, size_t bytes, z8_zf_grain_maps *out);
typedef int      (*fn_grain_apply_t)(const z8_zf_grain_group_job *job, void *ws, size_t ws_bytes);

int c_main(int argc, char **argv) {
    if (argc != 23) die("usage: 22 args required", 1);

    const char *main_path   = argv[1];
    const char *in_y_path   = argv[2];
    const char *in_uv_path  = argv[3];
    const char *out_y_path  = argv[4];
    const char *out_uv_path = argv[5];
    uint32_t w              = (uint32_t)parse_u64(argv[6]);
    uint32_t h              = (uint32_t)parse_u64(argv[7]);
    uint32_t hdf_level      = (uint32_t)parse_u64(argv[8]);
    uint32_t hdf_style      = (uint32_t)parse_u64(argv[9]);
    const char *cube_path   = argv[10];
    const char *grain_path  = argv[11];
    uint8_t grain_int       = (uint8_t)parse_u64(argv[12]);
    uint8_t grain_sz        = (uint8_t)parse_u64(argv[13]);
    uint8_t grain_blur      = (uint8_t)parse_u64(argv[14]);
    uint64_t shot_id        = parse_u64(argv[15]);

    fn_cube_init_t     fn_cube_init     = (fn_cube_init_t)(uintptr_t)parse_u64(argv[16]);
    fn_cube_line_t     fn_cube_line     = (fn_cube_line_t)(uintptr_t)parse_u64(argv[17]);
    fn_cube_finish_t   fn_cube_finish   = (fn_cube_finish_t)(uintptr_t)parse_u64(argv[18]);
    fn_cube_row_neon_t fn_cube_row_neon = (fn_cube_row_neon_t)(uintptr_t)parse_u64(argv[19]);
    fn_hdf_styled_t    fn_hdf_styled    = (fn_hdf_styled_t)(uintptr_t)parse_u64(argv[20]);
    fn_grain_val_t     fn_grain_val     = (fn_grain_val_t)(uintptr_t)parse_u64(argv[21]);
    fn_grain_apply_t   fn_grain_apply   = (fn_grain_apply_t)(uintptr_t)parse_u64(argv[22]);

    /* 1. Map main.main strictly R-X at 0x40160000 */
    long fw_fd = sc6(SYS_openat, AT_FDCWD, (long)main_path, O_RDONLY, 0, 0, 0);
    if (fw_fd < 0) die("cannot open main.main", 10);
    long fw_va = sc6(SYS_mmap, (long)FW_BASE_VA, (long)FW_ROM_LEN,
                     PROT_READ | PROT_EXEC, MAP_PRIVATE | MAP_FIXED_NOREPLACE, fw_fd, 0);
    sc6(SYS_close, fw_fd, 0, 0, 0, 0, 0);
    if ((uint64_t)fw_va != FW_BASE_VA) die("mmap main.main R-X at 0x40160000 failed", 11);

    /* 2. Allocate guard-paged NV16 planes & 512 KiB workspace */
    size_t plane_bytes = (size_t)w * (size_t)h;
    uint8_t *y_plane  = (uint8_t *)alloc_guarded(plane_bytes);
    uint8_t *uv_plane = (uint8_t *)alloc_guarded(plane_bytes);
    void    *ws       = alloc_guarded(HDF_WS_BYTES);

    read_file_into(in_y_path, y_plane, plane_bytes, 1);
    read_file_into(in_uv_path, uv_plane, plane_bytes, 1);

    /* 3. Stage A: Optical Red Halation */
    int hdf_rc = 1; /* DISABLED */
    if (hdf_level > 0) {
        if (hdf_style == 4U || hdf_style == 5U) {
            uint32_t prof = (hdf_style == 5U) ? 1U : 0U;
            hdf_rc = z8_halation_v3_apply(y_plane, uv_plane, w, h, prof, hdf_level, (HdfV3Workspace *)ws);
            if (hdf_rc != 0) die("z8_halation_v3_apply failed", 21);
        } else {
            z8_hdf_job job;
            zero_mem(&job, sizeof(job));
            job.abi = 1U;
            job.level = hdf_level;
            job.count = 1U;
            job.analysis_index = 0U;
            job.shot_id = 1ULL;
            job.planes[0].y = y_plane;
            job.planes[0].c = uv_plane;
            job.planes[0].y_bytes = plane_bytes;
            job.planes[0].c_bytes = plane_bytes;
            job.planes[0].width = w;
            job.planes[0].height = h;
            job.planes[0].y_stride = w;
            job.planes[0].c_stride = w;
            job.planes[0].format = 0U;
            job.planes[0].shot_id = 1ULL;
            job.white[0] = 255U;
            job.white[1] = 255U;
            job.white[2] = 255U;

            hdf_rc = fn_hdf_styled(&job, hdf_style, NULL, ws, HDF_WS_BYTES);
            if (hdf_rc != 0) die("z8_hdf_apply_styled failed", 20);
        }
    }

    /* 4. Stage B: Compiled ARM64 NEON 33^3 .cube 3D LUT inside main.main */
    uint64_t total_misses = 0;
    int cube_applied = 0;
    if (!c_streq(cube_path, "none")) {
        void     *cube  = alloc_guarded(CUBE_STRUCT_BYTES);
        uint32_t *cache = (uint32_t *)alloc_guarded(CUBE_CACHE_BYTES);
        char     *ctext = (char *)alloc_guarded(2UL * 1024UL * 1024UL);
        size_t clen = read_file_into(cube_path, ctext, 2UL * 1024UL * 1024UL - 1UL, 0);
        ctext[clen] = '\0';

        fn_cube_init(cube);
        char linebuf[512];
        size_t pos = 0;
        while (pos < clen) {
            size_t lp = 0;
            while (pos < clen && ctext[pos] != '\n') {
                char ch = ctext[pos++];
                if (ch != '\r' && lp < sizeof(linebuf) - 1) linebuf[lp++] = ch;
            }
            if (pos < clen && ctext[pos] == '\n') pos++;
            linebuf[lp] = '\0';
            int rc = fn_cube_line(cube, linebuf);
            if (rc == 0) die("jpeg_cube_line rejected line", 30);
        }
        if (fn_cube_finish(cube) == 0) die("jpeg_cube_finish rejected cube", 31);

        for (uint32_t row = 0; row < h; row++) {
            size_t off = (size_t)row * (size_t)w;
            total_misses += (uint64_t)fn_cube_row_neon(
                cube, cache,
                y_plane + off, uv_plane + off,
                y_plane + off, uv_plane + off,
                w
            );
        }
        cube_applied = 1;
    }

    /* 5. Stage C: Compiled ARM64 ZFG1 Grain inside main.main */
    int grain_rc = 1; /* DISABLED */
    if (grain_int > 0 && !c_streq(grain_path, "none")) {
        void *gbuf = alloc_guarded(65536UL);
        size_t glen = read_file_into(grain_path, gbuf, 65536UL, 0);
        z8_zf_grain_maps gmaps;
        zero_mem(&gmaps, sizeof(gmaps));
        int vrc = fn_grain_val(gbuf, glen, &gmaps);
        if (vrc != 0) die("z8_zf_grain_validate_bin failed", 40);

        z8_zf_grain_group_job gjob;
        zero_mem(&gjob, sizeof(gjob));
        gjob.abi = 1U;
        gjob.count = 1U;
        gjob.shot_id = shot_id;
        gjob.maps = &gmaps;
        gjob.preset.intensity = grain_int;
        gjob.preset.size = grain_sz;
        gjob.preset.blur_mode = grain_blur;
        gjob.preset.reduced_res = 0U;
        gjob.planes[0].y = y_plane;
        gjob.planes[0].y_bytes = plane_bytes;
        gjob.planes[0].width = w;
        gjob.planes[0].height = h;
        gjob.planes[0].y_stride = w;
        gjob.planes[0].res_mode = 1U;

        grain_rc = fn_grain_apply(&gjob, ws, GRAIN_WS_BYTES);
        if (grain_rc != 0) die("z8_zf_grain_apply_group failed", 41);
    }

    /* 6. Write output NV16 planes */
    write_file_from(out_y_path, y_plane, plane_bytes);
    write_file_from(out_uv_path, uv_plane, plane_bytes);

    print_str(1, "{\"ok\":true,\"w\":"); print_i64(1, (int64_t)w);
    print_str(1, ",\"h\":"); print_i64(1, (int64_t)h);
    print_str(1, ",\"hdf_style\":"); print_i64(1, (int64_t)hdf_style);
    print_str(1, ",\"hdf_rc\":"); print_i64(1, hdf_rc);
    print_str(1, ",\"cube_applied\":"); print_i64(1, cube_applied);
    print_str(1, ",\"cube_misses\":"); print_i64(1, (int64_t)total_misses);
    print_str(1, ",\"grain_rc\":"); print_i64(1, grain_rc);
    print_str(1, "}\n");
    return 0;
}

__attribute__((naked)) void _start(void) {
    __asm__ volatile(
        "ldr x0, [sp]\n"
        "add x1, sp, #8\n"
        "mov x2, sp\n"
        "and x2, x2, #-16\n"
        "mov sp, x2\n"
        "bl c_main\n"
        "mov x8, #94\n"
        "svc #0\n"
    );
}
