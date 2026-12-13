# Clean-Room V3 Dual-Channel Spectral Red Halation Reference (`z8_halation_v3`)

This directory contains **100% clean-room C source (`CC BY-NC-SA 4.0 + EXCEPTIONS.md`)** (`z8_halation_v3.h`,
`z8_halation_v3.c`, and freestanding AArch64 test runner `z8_arm64_sooc_runner_v3.c`).
**Zero** Nikon firmware code, `.bin`/`.main` blobs, or `GPL-3.0-only` sources are present here.

## Physical Features
- **Independent Red-Emulsion (`0.922*R + 0.078*G`, knee `36000`) & Green-Emulsion (`0.180*R + 0.820*G`, knee `46000`) Drivers**:
  - Restores full deep-crimson halation around pure red neon (`+33.68 ADU`, `15.5×` over V2).
  - Blocks pure blue (`0.00 ADU`, `100%` suppression vs V1) and pure cyan red-false-halo (`99.77%` suppression).
  - Confines green turbidity strictly to bright green/broadband sources (`+4.54 ADU`, zero wide red skirt).
- **Center-Aligned Bilinear Upsampling on Both X & Y**: eliminates ~24 px block-height vertical banding at 45.7 MP.
- **Dual-Profile Calibrated PSF & Log-Exposure Highlight Shoulder**:
  - `profile = 0`: **CineStill 800T (5219)** — wide crimson TIR skirt (`r = 1, 4, 7`), tight orange core (`6.3%` R→G bleed).
  - `profile = 1`: **Harman Phoenix II (200)** — warmer amber-orange halo (`r = 1, 3, 5`, `13.3%` R→G bleed).
- **Zero floating-point instructions**, **`<= 512 KiB` workspace** (`_Static_assert` enforced), **NV16 4:2:2 in/out**.

## Quick Compile & Host Smoke Test

```bash
clang-21 -O2 -Wall -Wextra -Werror z8_halation_v3.c -o /tmp/z8_halation_v3_host
# Or cross-compile freestanding AArch64 runner:
clang-21 --target=aarch64-linux-gnu -O2 -ffreestanding -nostdlib -static \
  -fuse-ld=lld-21 -Wl,-Ttext=0x10000000 -Wall -Wextra -Werror \
  z8_arm64_sooc_runner_v3.c -o /tmp/z8_arm64_sooc_runner_v3
```

Firmware integration into Nikon Z8 C 3.11 lives separately in
[`SweetSourFox/fenestra-z8` (`feat/red-halation-per-np3`)](https://github.com/SweetSourFox/fenestra-z8/tree/feat/red-halation-per-np3).
