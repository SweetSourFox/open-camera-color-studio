/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Host & CLI wrapper around z8_film_grain_v2.h
 */
#include <stdio.h>
#include <stdlib.h>
#include "z8_film_grain_v2.h"

int main(int argc, char **argv) {
    if (argc != 10) {
        fprintf(stderr, "usage: %s in.y in.uv out.y out.uv w h grain.bin strength size_mode\n", argv[0]);
        return 1;
    }
    const char *in_y_p = argv[1], *in_uv_p = argv[2];
    const char *out_y_p = argv[3], *out_uv_p = argv[4];
    fg2_u32 w = (fg2_u32)strtoul(argv[5], NULL, 10);
    fg2_u32 h = (fg2_u32)strtoul(argv[6], NULL, 10);
    const char *grain_p = argv[7];
    fg2_u32 str_v = (fg2_u32)strtoul(argv[8], NULL, 10);
    fg2_u32 sz_v = (fg2_u32)strtoul(argv[9], NULL, 10);

    size_t n = (size_t)w * (size_t)h;
    fg2_u8 *y = (fg2_u8 *)malloc(n);
    fg2_u8 *uv = (fg2_u8 *)malloc(n);
    fg2_u8 *gbuf = (fg2_u8 *)malloc(ZFG1_TOTAL_BYTES + 64U);
    if (!y || !uv || !gbuf) return 2;

    FILE *fy = fopen(in_y_p, "rb");
    FILE *fuv = fopen(in_uv_p, "rb");
    FILE *fg = fopen(grain_p, "rb");
    if (!fy || !fuv || !fg) return 3;
    if (fread(y, 1, n, fy) != n || fread(uv, 1, n, fuv) != n) return 4;
    size_t glen = fread(gbuf, 1, ZFG1_TOTAL_BYTES + 64U, fg);
    fclose(fy); fclose(fuv); fclose(fg);

    Zfg2Maps maps;
    if (z8_film_grain_v2_parse(gbuf, glen, &maps) != 0) return 5;
    if (z8_film_grain_v2_apply(y, uv, w, h, &maps, str_v, sz_v, 1ULL) != 0) return 6;

    FILE *oy = fopen(out_y_p, "wb");
    FILE *ouv = fopen(out_uv_p, "wb");
    if (!oy || !ouv || fwrite(y, 1, n, oy) != n || fwrite(uv, 1, n, ouv) != n) return 7;
    fclose(oy); fclose(ouv);

    free(y); free(uv); free(gbuf);
    return 0;
}
