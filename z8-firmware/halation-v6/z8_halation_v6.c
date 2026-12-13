/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Clean-room standalone CLI wrapper for z8_halation_v6 (Host & ARM64 Scalar/NEON).
 * Usage:
 *   z8_halation_v6 <in.y> <in.uv> <out.y> <out.uv> <w> <h> <profile:0|1|2> <level:1|2|3> [is_nv12:0|1]
 */
#define HZ6_STANDALONE 1
#include "z8_halation_v6.h"

#include <stdio.h>
#include <stdlib.h>

static hz6_u8 *read_bin(const char *path, size_t n) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    hz6_u8 *buf = (hz6_u8 *)malloc(n);
    if (!buf || fread(buf, 1, n, f) != n) {
        free(buf);
        fclose(f);
        return NULL;
    }
    fclose(f);
    return buf;
}

static int write_bin(const char *path, const hz6_u8 *buf, size_t n) {
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    int ok = (fwrite(buf, 1, n, f) == n) ? 0 : -1;
    fclose(f);
    return ok;
}

int main(int argc, char **argv) {
    if (argc < 9) {
        fprintf(stderr, "Usage: %s <in.y> <in.uv> <out.y> <out.uv> <w> <h> <profile> <level> [is_nv12]\n", argv[0]);
        return 2;
    }
    hz6_u32 w = (hz6_u32)strtoul(argv[5], NULL, 10);
    hz6_u32 h = (hz6_u32)strtoul(argv[6], NULL, 10);
    hz6_u32 profile = (hz6_u32)strtoul(argv[7], NULL, 10);
    hz6_u32 level = (hz6_u32)strtoul(argv[8], NULL, 10);
    hz6_u32 is_nv12 = (argc >= 10) ? (hz6_u32)strtoul(argv[9], NULL, 10) : 0U;

    size_t y_n = (size_t)w * h;
    size_t uv_h = is_nv12 ? ((h + 1U) >> 1) : h;
    size_t uv_n = (size_t)w * uv_h;

    hz6_u8 *yp = read_bin(argv[1], y_n);
    hz6_u8 *uv = read_bin(argv[2], uv_n);
    hz6_usize ws_sz = (sizeof(HdfV6Workspace) + 15U) & ~(hz6_usize)15U;
    HdfV6Workspace *ws = (HdfV6Workspace *)aligned_alloc(16, ws_sz);
    if (!ws || !yp || !uv) {
        fprintf(stderr, "alloc/read failed\n");
        free(yp); free(uv); free(ws);
        return 3;
    }

    int rc = z8_halation_v6_apply_strided(yp, w, uv, w, w, h, is_nv12, profile, level, 0U, NULL, NULL, ws);
    if (rc != 0) {
        fprintf(stderr, "z8_halation_v6_apply_strided rc=%d\n", rc);
        free(yp); free(uv); free(ws);
        return 4;
    }
    if (write_bin(argv[3], yp, y_n) != 0 || write_bin(argv[4], uv, uv_n) != 0) {
        fprintf(stderr, "write failed\n");
        free(yp); free(uv); free(ws);
        return 5;
    }
    free(yp); free(uv); free(ws);
    return 0;
}
