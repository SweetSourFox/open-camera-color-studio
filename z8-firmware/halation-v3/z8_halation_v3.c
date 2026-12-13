/* SPDX-License-Identifier: CC-BY-NC-SA-4.0
 * Licensed under CC BY-NC-SA 4.0 + EXCEPTIONS.md (commercial photography/grading permitted).
 * Host CLI wrapper for V3 Physical Dual-Channel Spectral Red Halation Kernel.
 */
#include <stdio.h>
#include <stdlib.h>
#include "z8_halation_v3.h"

int main(int argc, char **argv) {
    if (argc != 9) {
        fprintf(stderr, "Usage: %s in.y in.uv out.y out.uv w h profile level\n", argv[0]);
        return 1;
    }
    const char *in_y_p = argv[1], *in_uv_p = argv[2];
    const char *out_y_p = argv[3], *out_uv_p = argv[4];
    hz3_u32 w = (hz3_u32)atoi(argv[5]);
    hz3_u32 h = (hz3_u32)atoi(argv[6]);
    hz3_u32 profile = (hz3_u32)atoi(argv[7]);
    hz3_u32 level = (hz3_u32)atoi(argv[8]);

    size_t sz = (size_t)w * h;
    hz3_u8 *yp = (hz3_u8 *)malloc(sz);
    hz3_u8 *uvp = (hz3_u8 *)malloc(sz);
    HdfV3Workspace *ws = (HdfV3Workspace *)malloc(sizeof(HdfV3Workspace));
    if (!yp || !uvp || !ws) return 2;

    FILE *fy = fopen(in_y_p, "rb");
    FILE *fuv = fopen(in_uv_p, "rb");
    if (!fy || !fuv || fread(yp, 1, sz, fy) != sz || fread(uvp, 1, sz, fuv) != sz) return 3;
    fclose(fy);
    fclose(fuv);

    int rc = z8_halation_v3_apply(yp, uvp, w, h, profile, level, ws);
    if (rc != 0) return 4;

    FILE *oy = fopen(out_y_p, "wb");
    FILE *ouv = fopen(out_uv_p, "wb");
    if (!oy || !ouv || fwrite(yp, 1, sz, oy) != sz || fwrite(uvp, 1, sz, ouv) != sz) return 5;
    fclose(oy);
    fclose(ouv);

    printf("{\"ok\":true,\"w\":%u,\"h\":%u,\"profile\":%u,\"level\":%u,\"ws_bytes\":%zu}\n",
           w, h, profile, level, sizeof(HdfV3Workspace));
    free(yp);
    free(uvp);
    free(ws);
    return 0;
}
