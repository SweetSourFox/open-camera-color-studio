/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Host & CLI wrapper around z8_halation_v5.h
 */
#include <stdio.h>
#include <stdlib.h>
#include "z8_halation_v5.h"

int main(int argc, char **argv) {
    if (argc != 9) {
        fprintf(stderr, "usage: %s in.y in.uv out.y out.uv w h profile level\n", argv[0]);
        return 1;
    }
    const char *in_y_p = argv[1], *in_uv_p = argv[2];
    const char *out_y_p = argv[3], *out_uv_p = argv[4];
    hz5_u32 w = (hz5_u32)strtoul(argv[5], NULL, 10);
    hz5_u32 h = (hz5_u32)strtoul(argv[6], NULL, 10);
    hz5_u32 profile = (hz5_u32)strtoul(argv[7], NULL, 10);
    hz5_u32 level = (hz5_u32)strtoul(argv[8], NULL, 10);

    size_t n = (size_t)w * (size_t)h;
    hz5_u8 *y = (hz5_u8 *)malloc(n);
    hz5_u8 *uv = (hz5_u8 *)malloc(n);
    HdfV5Workspace *ws = (HdfV5Workspace *)malloc(sizeof(HdfV5Workspace));
    if (!y || !uv || !ws) return 2;

    FILE *fy = fopen(in_y_p, "rb");
    FILE *fuv = fopen(in_uv_p, "rb");
    if (!fy || !fuv || fread(y, 1, n, fy) != n || fread(uv, 1, n, fuv) != n) return 3;
    fclose(fy); fclose(fuv);

    int rc = z8_halation_v5_apply(y, uv, w, h, profile, level, ws);
    if (rc != 0) return 4;

    FILE *oy = fopen(out_y_p, "wb");
    FILE *ouv = fopen(out_uv_p, "wb");
    if (!oy || !ouv || fwrite(y, 1, n, oy) != n || fwrite(uv, 1, n, ouv) != n) return 5;
    fclose(oy); fclose(ouv);

    free(y); free(uv); free(ws);
    return 0;
}
