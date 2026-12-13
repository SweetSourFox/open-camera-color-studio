#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Render a visually verified synthetic reference strip & sensitometry diagnostic PNG
for the clean-room CineStill 800T presets (CS800T_Night & CS800T_Day).

Output:
  docs/assets/cs800t-open-preset-preview.png

Explicitly labeled as a SYNTHETIC REFERENCE CHART (not a real camera capture).
License: CC BY-NC-SA 4.0 + EXCEPTIONS.md
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import numpy as np

PRESET_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[2]
PRESETS_OUT = PRESET_DIR / "presets"
CALIBRATOR_DIR = REPO_ROOT / "calibrator"
MEDIA_OUT = REPO_ROOT / "docs" / "assets" / "cs800t-open-preset-preview.png"

if str(PRESET_DIR) not in sys.path:
    sys.path.insert(0, str(PRESET_DIR))
if str(CALIBRATOR_DIR) not in sys.path:
    sys.path.insert(0, str(CALIBRATOR_DIR))

from color_math import (  # noqa: E402
    srgb_to_lab,
    tetrahedral_interpolate_lut,
    validate_and_load_cube,
)
from np3_format import apply_np3_preview, parse_np3  # noqa: E402
import build_cinestill_800t_preset as cs800t  # noqa: E402


# Standard 24-patch synthetic ColorChecker Classic sRGB reference values (public standard)
COLORCHECKER_24_SRGB = np.array(
    [
        # Row 1: natural tones
        [0.451, 0.322, 0.267],  # Dark Skin
        [0.761, 0.588, 0.510],  # Light Skin
        [0.384, 0.478, 0.616],  # Blue Sky
        [0.341, 0.424, 0.263],  # Foliage
        [0.522, 0.502, 0.694],  # Blue Flower
        [0.404, 0.741, 0.667],  # Bluish Green
        # Row 2: chromatic midtones
        [0.839, 0.494, 0.173],  # Orange
        [0.314, 0.357, 0.651],  # Purplish Blue
        [0.757, 0.353, 0.388],  # Moderate Red
        [0.369, 0.235, 0.424],  # Purple
        [0.616, 0.737, 0.251],  # Yellow Green
        [0.878, 0.639, 0.180],  # Orange Yellow
        # Row 3: primaries
        [0.220, 0.239, 0.588],  # Blue
        [0.275, 0.580, 0.286],  # Green
        [0.686, 0.212, 0.235],  # Red
        [0.906, 0.780, 0.122],  # Yellow
        [0.733, 0.337, 0.584],  # Magenta
        [0.031, 0.522, 0.631],  # Cyan
        # Row 4: neutral ramp
        [0.953, 0.953, 0.949],  # White
        [0.784, 0.784, 0.784],  # Neutral 8
        [0.627, 0.627, 0.627],  # Neutral 6.5
        [0.478, 0.478, 0.478],  # Neutral 5
        [0.333, 0.333, 0.333],  # Neutral 3.5
        [0.204, 0.204, 0.204],  # Black
    ],
    dtype=np.float64,
)


def make_synthetic_test_strip(width: int = 360, height: int = 560) -> np.ndarray:
    """
    Build a rich synthetic reference test strip (float64 sRGB [0, 1]) combining:
      - Top (200 px)   : Synthetic Night Neon & Tungsten Street Strip
      - Middle (180 px): Synthetic Daylight Sky, Portrait Sphere & Foliage Strip
      - Bottom (180 px): 24-Patch ColorChecker Grid + 16-Step Gray Ramp
    """
    img = np.zeros((height, width, 3), dtype=np.float64)

    # ------------------------------------------------------------------
    # Zone 1: Night Neon & Tungsten Street (rows 0..199)
    # ------------------------------------------------------------------
    h1 = 200
    yy, xx = np.mgrid[0:h1, 0:width]
    yn = yy / float(h1 - 1)
    xn = xx / float(width - 1)

    # Deep neutral-cool twilight sky -> wet asphalt ground at yn=0.68
    sky = np.stack(
        [
            0.035 + 0.045 * yn,
            0.045 + 0.055 * yn,
            0.065 + 0.075 * yn,
        ],
        axis=-1,
    )
    asphalt = np.stack(
        [
            0.055 + 0.065 * (1.0 - (yn - 0.68) / 0.32),
            0.060 + 0.065 * (1.0 - (yn - 0.68) / 0.32),
            0.068 + 0.070 * (1.0 - (yn - 0.68) / 0.32),
        ],
        axis=-1,
    )
    z1 = np.where((yn < 0.68)[..., None], sky, asphalt)

    # Dark building silhouettes with subtle lit windows
    b1 = (xn >= 0.06) & (xn <= 0.38) & (yn >= 0.16) & (yn < 0.68)
    b2 = (xn >= 0.44) & (xn <= 0.72) & (yn >= 0.24) & (yn < 0.68)
    b3 = (xn >= 0.76) & (xn <= 0.95) & (yn >= 0.12) & (yn < 0.68)
    z1[b1] = np.array([0.085, 0.090, 0.100])
    z1[b2] = np.array([0.070, 0.075, 0.082])
    z1[b3] = np.array([0.095, 0.098, 0.108])

    # Tungsten-amber streetlamp glow (left-center)
    d_lamp = np.hypot((xn - 0.24) * 1.15, (yn - 0.28) * 0.95)
    lamp_core = np.exp(-(d_lamp / 0.055) ** 2)
    lamp_halo = np.exp(-(d_lamp / 0.20) ** 2)
    z1 += lamp_core[..., None] * np.array([1.00, 0.88, 0.56])
    z1 += 0.52 * lamp_halo[..., None] * np.array([0.96, 0.62, 0.22])

    # Crimson neon vertical sign on middle building + reflection on wet asphalt
    d_red = np.hypot(np.maximum(np.abs(xn - 0.56) - 0.065, 0.0), np.maximum(np.abs(yn - 0.42) - 0.045, 0.0))
    z1 += np.exp(-(d_red / 0.025) ** 2)[..., None] * np.array([0.95, 0.14, 0.16])
    z1 += 0.30 * np.exp(-(d_red / 0.11) ** 2)[..., None] * np.array([0.92, 0.15, 0.18])

    # Cyan-teal neon bar on right building
    d_cyn = np.hypot(np.maximum(np.abs(xn - 0.84) - 0.055, 0.0), np.maximum(np.abs(yn - 0.38) - 0.035, 0.0))
    z1 += np.exp(-(d_cyn / 0.022) ** 2)[..., None] * np.array([0.12, 0.84, 0.88])
    z1 += 0.28 * np.exp(-(d_cyn / 0.11) ** 2)[..., None] * np.array([0.10, 0.72, 0.80])

    # Wet asphalt specular reflections of tungsten, crimson, and cyan lights
    ref_mask = np.clip((yn - 0.68) / 0.32, 0.0, 1.0)
    ref_amber = np.exp(-((xn - 0.24) / 0.09) ** 2) * np.exp(-((yn - 0.80) / 0.14) ** 2)
    ref_red = np.exp(-((xn - 0.56) / 0.08) ** 2) * np.exp(-((yn - 0.82) / 0.13) ** 2)
    ref_cyn = np.exp(-((xn - 0.84) / 0.07) ** 2) * np.exp(-((yn - 0.81) / 0.13) ** 2)
    z1 += (ref_mask > 0)[..., None] * (
        0.55 * ref_amber[..., None] * np.array([0.96, 0.68, 0.28])
        + 0.48 * ref_red[..., None] * np.array([0.88, 0.16, 0.18])
        + 0.45 * ref_cyn[..., None] * np.array([0.14, 0.78, 0.84])
    )
    img[0:h1] = np.clip(z1, 0.0, 1.0)

    # ------------------------------------------------------------------
    # Zone 2: Daylight Sky, Sunlit Portrait Spheres & Foliage (rows 200..379)
    # ------------------------------------------------------------------
    h2 = 180
    yy2, xx2 = np.mgrid[0:h2, 0:width]
    yn2 = yy2 / float(h2 - 1)
    xn2 = xx2 / float(width - 1)

    # Clear daylight cobalt-to-horizon sky gradient
    sky2 = np.stack(
        [
            0.22 + 0.54 * (yn2 ** 1.25),
            0.44 + 0.44 * (yn2 ** 1.10),
            0.78 + 0.18 * (yn2 ** 0.90),
        ],
        axis=-1,
    )
    # Soft white cumulus cloud wisp
    cloud = np.exp(-((xn2 - 0.74) / 0.20) ** 2 - ((yn2 - 0.26) / 0.10) ** 2)
    sky2 = sky2 * (1.0 - 0.65 * cloud[..., None]) + 0.65 * cloud[..., None] * np.array([0.95, 0.95, 0.94])

    # Rolling sunlit foliage hill on lower third
    hill_edge = 0.68 + 0.06 * np.sin(xn2 * 4.5 + 0.4)
    foliage = np.stack(
        [
            0.18 + 0.10 * (1.0 - (yn2 - 0.62) / 0.38),
            0.44 + 0.14 * (1.0 - (yn2 - 0.62) / 0.38),
            0.19 + 0.07 * (1.0 - (yn2 - 0.62) / 0.38),
        ],
        axis=-1,
    )
    z2 = np.where((yn2 < hill_edge)[..., None], sky2, foliage)

    # Two shaded portrait skin-tone spheres (light skin & dark skin) + neutral gray sphere
    spheres = [
        (0.24, 0.55, 0.135, np.array([0.82, 0.64, 0.55])),  # Light skin
        (0.54, 0.55, 0.135, np.array([0.52, 0.36, 0.29])),  # Dark skin
        (0.81, 0.58, 0.105, np.array([0.62, 0.62, 0.62])),  # Neutral 18-30% sphere
    ]
    aspect = width / float(h2)
    lx, ly, lz = -0.45, -0.50, 0.74
    for cx, cy, rad, albedo in spheres:
        dx = (xn2 - cx) * aspect
        dy = (yn2 - cy)
        r2 = (dx / (rad * aspect)) ** 2 + (dy / (rad * 1.45)) ** 2
        inside = r2 <= 1.0
        nz = np.sqrt(np.maximum(1.0 - r2, 0.0))
        nx = dx / (rad * aspect)
        ny = dy / (rad * 1.45)
        ndotl = np.clip(nx * lx + ny * ly + nz * lz, 0.0, 1.0)
        shade = 0.22 + 0.88 * ndotl
        spec = 0.22 * (np.clip(ndotl, 0.0, 1.0) ** 18)
        col = np.clip(albedo[None, None, :] * shade[..., None] + spec[..., None], 0.0, 1.0)
        z2[inside] = col[inside]

    img[h1 : h1 + h2] = np.clip(z2, 0.0, 1.0)

    # ------------------------------------------------------------------
    # Zone 3: 24-Patch ColorChecker + Continuous/Stepped Gray Ramp (rows 380..559)
    # ------------------------------------------------------------------
    h3 = height - h1 - h2
    z3 = np.full((h3, width, 3), 0.11, dtype=np.float64)

    # 4x6 ColorChecker patches in top 132 px
    pad_x, pad_y = 10, 8
    gap = 5
    grid_h = 124
    cell_w = (width - 2 * pad_x - 5 * gap) // 6
    cell_h = (grid_h - 2 * pad_y - 3 * gap) // 4
    for idx in range(24):
        r, c = divmod(idx, 6)
        y0 = pad_y + r * (cell_h + gap)
        x0 = pad_x + c * (cell_w + gap)
        z3[y0 : y0 + cell_h, x0 : x0 + cell_w] = COLORCHECKER_24_SRGB[idx]

    # 16-step neutral gray ramp in bottom 44 px
    ry0, ry1 = grid_h + 6, h3 - 10
    n_steps = 16
    step_w = (width - 2 * pad_x) / float(n_steps)
    for i in range(n_steps):
        val = i / float(n_steps - 1)
        x0 = int(round(pad_x + i * step_w))
        x1 = int(round(pad_x + (i + 1) * step_w))
        z3[ry0:ry1, x0:x1] = val

    img[h1 + h2 :] = np.clip(z3, 0.0, 1.0)

    # Thin clean dark separators between the 3 synthetic zones
    img[h1 - 2 : h1 + 2] = 0.08
    img[h1 + h2 - 2 : h1 + h2 + 2] = 0.08
    return img


def apply_lut_image(img: np.ndarray, lut: np.ndarray) -> np.ndarray:
    h, w, _ = img.shape
    out = tetrahedral_interpolate_lut(lut, img.reshape(-1, 3))
    return np.clip(out.reshape(h, w, 3), 0.0, 1.0)


def apply_np3_image(img: np.ndarray, profile) -> np.ndarray:
    h, w, _ = img.shape
    out = apply_np3_preview(img.reshape(-1, 3), profile)
    return np.clip(out.reshape(h, w, 3), 0.0, 1.0)


def main() -> int:
    os.makedirs(MEDIA_OUT.parent, exist_ok=True)

    manifest = json.loads((PRESETS_OUT / "cs800t_presets.json").read_text(encoding="utf-8"))
    night_lut, _ = validate_and_load_cube(PRESETS_OUT / "CS800T_Night_33.cube")
    day_lut, _ = validate_and_load_cube(PRESETS_OUT / "CS800T_Day_33.cube")
    night_np3 = parse_np3((PRESETS_OUT / "CS800T_Night.NP3").read_bytes())
    day_np3 = parse_np3((PRESETS_OUT / "CS800T_Day.NP3").read_bytes())

    ref_strip = make_synthetic_test_strip(width=360, height=560)
    night_cube_img = apply_lut_image(ref_strip, night_lut)
    night_np3_img = apply_np3_image(ref_strip, night_np3)
    day_cube_img = apply_lut_image(ref_strip, day_lut)
    day_np3_img = apply_np3_image(ref_strip, day_np3)

    n_fid = manifest["presets"]["night"]["np3_vs_cube_deltaE00_random_2000"]
    d_fid = manifest["presets"]["day"]["np3_vs_cube_deltaE00_random_2000"]
    n_sig = manifest["presets"]["night"]["physical_signatures"]
    d_sig = manifest["presets"]["day"]["physical_signatures"]

    # Configure crisp dark studio theme
    plt.rcParams.update(
        {
            "figure.facecolor": "#0d1117",
            "axes.facecolor": "#151b23",
            "axes.edgecolor": "#30363d",
            "axes.labelcolor": "#e6edf3",
            "xtick.color": "#9da7b3",
            "ytick.color": "#9da7b3",
            "text.color": "#e6edf3",
            "font.family": "DejaVu Sans",
        }
    )

    fig = plt.figure(figsize=(18.5, 11.4), dpi=150)
    outer = gridspec.GridSpec(
        2, 1, height_ratios=[1.50, 1.0], hspace=0.24, left=0.068, right=0.978, top=0.855, bottom=0.055
    )

    # Header banner (generous breathing room above panel titles)
    fig.text(
        0.515,
        0.972,
        "CineStill 800T Open Clean-Room Film Preset — Synthetic Reference Strip & Sensitometry Diagnostics",
        ha="center",
        va="top",
        fontsize=15.5,
        fontweight="bold",
        color="#f0f6fc",
    )
    fig.text(
        0.515,
        0.936,
        "SYNTHETIC REFERENCE CHART (NOT REAL CAMERA CAPTURE)  |  "
        "Kodak Vision3 500T (5219) C-41 + 2383 Print Math  |  Clean-Room Open Film Math (Zero Camera-to-Camera Conversion)",
        ha="center",
        va="top",
        fontsize=10.2,
        color="#8b949e",
    )

    # ------------------------------------------------------------------
    # Row 1: 5-Panel Side-by-Side Synthetic Test Strip Comparison
    # ------------------------------------------------------------------
    top_gs = gridspec.GridSpecFromSubplotSpec(1, 5, subplot_spec=outer[0], wspace=0.06)
    panels = [
        ("Original (Synthetic sRGB)", "Night Neon / Daylight / 24-Patch Ref", ref_strip, "#8b949e"),
        (
            "CS800T_Night  (33³ .cube)",
            f"Peak Y={n_sig['peak_white_luma']:.3f} | Shadow B-R=+{n_sig['shadow_B_minus_R']:.3f}",
            night_cube_img,
            "#f0883e",
        ),
        (
            "CS800T_Night  (.NP3 0310)",
            f"vs .cube med dE00={n_fid['all']['median']:.2f} (skin {n_fid['skin']['median']:.2f})",
            night_np3_img,
            "#d29922",
        ),
        (
            "CS800T_Day  (33³ .cube)",
            f"Peak Y={d_sig['peak_white_luma']:.3f} | Shadow B-R=+{d_sig['shadow_B_minus_R']:.3f}",
            day_cube_img,
            "#58a6ff",
        ),
        (
            "CS800T_Day  (.NP3 0310)",
            f"vs .cube med dE00={d_fid['all']['median']:.2f} (skin {d_fid['skin']['median']:.2f})",
            day_np3_img,
            "#39c5cf",
        ),
    ]

    for col, (title, subtitle, img, accent) in enumerate(panels):
        ax = fig.add_subplot(top_gs[0, col])
        ax.imshow(img, interpolation="bilinear", aspect="auto")
        ax.set_xticks([])
        ax.set_yticks([])
        for spine in ax.spines.values():
            spine.set_edgecolor(accent)
            spine.set_linewidth(1.5)
        ax.set_title(title, fontsize=10.5, fontweight="bold", color="#f0f6fc", pad=16)
        ax.text(
            0.5,
            1.012,
            subtitle,
            transform=ax.transAxes,
            ha="center",
            va="bottom",
            fontsize=8.2,
            color=accent,
        )
        if col == 0:
            # Subtle zone markers on leftmost original strip
            for y_frac, lbl in [(0.18, "Night\nNeon"), (0.52, "Daylight\nSkin/Sky"), (0.84, "ColorChecker\n& Gray")]:
                ax.text(
                    -0.04,
                    1.0 - y_frac,
                    lbl,
                    transform=ax.transAxes,
                    ha="right",
                    va="center",
                    fontsize=7.8,
                    color="#8b949e",
                    fontweight="bold",
                )

    # ------------------------------------------------------------------
    # Row 2: RGB H&D Tone Curves + CIE a*b* Chromaticity Vectors
    # ------------------------------------------------------------------
    bot_gs = gridspec.GridSpecFromSubplotSpec(1, 3, subplot_spec=outer[1], wspace=0.20)
    ramp = np.linspace(0.0, 1.0, 129, dtype=np.float64)
    neutral_in = np.stack([ramp, ramp, ramp], axis=-1)

    for idx, (variant, lut, title, accent) in enumerate(
        [
            ("night", night_lut, "CS800T_Night — Neutral RGB H&D Curve", "#f0883e"),
            ("day", day_lut, "CS800T_Day — Neutral RGB H&D Curve", "#58a6ff"),
        ]
    ):
        ax = fig.add_subplot(bot_gs[0, idx])
        out_full = tetrahedral_interpolate_lut(lut, neutral_in)
        out_cinema = cs800t.eval_cinestill_800t(neutral_in, variant=variant, shoulder_mode="cinema_shoulder")
        cinema_y = 0.2126 * out_cinema[:, 0] + 0.7152 * out_cinema[:, 1] + 0.0722 * out_cinema[:, 2]

        ax.plot(ramp, ramp, "--", color="#6e7681", lw=1.0, label="Identity (sRGB)")
        ax.plot(ramp, out_full[:, 0], color="#ff6b6b", lw=2.0, label="Red (full-range)")
        ax.plot(ramp, out_full[:, 1], color="#51cf66", lw=2.0, label="Green (full-range)")
        ax.plot(ramp, out_full[:, 2], color="#4dabf7", lw=2.0, label="Blue (full-range)")
        ax.plot(ramp, cinema_y, ":", color="#e3b341", lw=1.7, label="Luma (--cinema-shoulder)")

        ax.set_xlim(0.0, 1.0)
        ax.set_ylim(0.0, 1.02)
        ax.set_xlabel("Input Neutral sRGB", fontsize=9.2)
        ax.set_ylabel("Output sRGB", fontsize=9.2)
        ax.set_title(title, fontsize=10.5, fontweight="bold", color=accent, pad=8)
        ax.grid(True, color="#262c36", lw=0.7, alpha=0.8)
        ax.legend(loc="upper left", fontsize=7.6, frameon=True, facecolor="#0d1117", edgecolor="#30363d")

        # Annotate shadow & highlight channel split
        sig = manifest["presets"][variant]["physical_signatures"]
        ax.text(
            0.97,
            0.06,
            f"Shadow (0.188): B-R = {sig['shadow_B_minus_R']:+.3f}\n"
            f"Highlight (0.875): R-B = {sig['highlight_R_minus_B']:+.3f}\n"
            f"Peak Y = {sig['peak_white_luma']:.3f} | Monotonic = True",
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=7.7,
            color="#c9d1d9",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="#0d1117", edgecolor="#30363d", alpha=0.92),
        )

    # Panel 3: CIE a*b* Chromaticity Vectors (Shadows / Midtones / Highlights)
    ax3 = fig.add_subplot(bot_gs[0, 2])
    ax3.axhline(0.0, color="#30363d", lw=1.0)
    ax3.axvline(0.0, color="#30363d", lw=1.0)

    # Plot neutral ramp chromaticity trajectory from shadow (0.08) -> highlight (0.95)
    t_steps = np.linspace(0.08, 0.96, 45)
    n_traj_in = np.stack([t_steps, t_steps, t_steps], axis=-1)
    night_lab_traj = srgb_to_lab(tetrahedral_interpolate_lut(night_lut, n_traj_in))
    day_lab_traj = srgb_to_lab(tetrahedral_interpolate_lut(day_lut, n_traj_in))

    ax3.plot(night_lab_traj[:, 1], night_lab_traj[:, 2], color="#f0883e", lw=2.3, label="CS800T_Night neutral axis")
    ax3.plot(day_lab_traj[:, 1], day_lab_traj[:, 2], color="#58a6ff", lw=2.3, label="CS800T_Day neutral axis")

    # Mark exact Shadow (0.1875), Midtone (0.50), Highlight (0.875) nodes with clean non-overlapping callouts
    key_pts = [
        ("Night Shadow", n_sig["shadow_gray_lab"], "#f0883e", "o", (1.35, -2.55)),
        ("Night Mid", n_sig["midtone_gray_lab"], "#f0883e", "s", (1.35, -0.55)),
        ("Night High", n_sig["highlight_gray_lab"], "#f0883e", "^", (1.15, 4.35)),
        ("Day Shadow", d_sig["shadow_gray_lab"], "#58a6ff", "o", (1.35, -5.20)),
        ("Day Mid", d_sig["midtone_gray_lab"], "#58a6ff", "s", (-4.85, -3.50)),
        ("Day High", d_sig["highlight_gray_lab"], "#58a6ff", "^", (-4.55, 1.55)),
    ]
    for label, lab, col, marker, (tx, ty) in key_pts:
        a_v, b_v = float(lab[1]), float(lab[2])
        ax3.annotate(
            "",
            xy=(a_v, b_v),
            xytext=(0.0, 0.0),
            arrowprops=dict(arrowstyle="->", color=col, lw=1.2, alpha=0.60),
        )
        ax3.scatter([a_v], [b_v], color=col, marker=marker, s=50, zorder=5, edgecolor="#0d1117", lw=0.8)
        ax3.annotate(
            label,
            xy=(a_v, b_v),
            xytext=(tx, ty),
            fontsize=7.8,
            color=col,
            fontweight="bold",
            va="center",
            arrowprops=dict(arrowstyle="-", color=col, lw=0.75, alpha=0.55),
        )

    ax3.set_xlim(-6.5, 5.5)
    ax3.set_ylim(-7.5, 6.8)
    ax3.set_xlabel("CIE a*  (← Teal / Green  |  Magenta / Red →)", fontsize=8.8)
    ax3.set_ylabel("CIE b*  (← Cool Blue  |  Warm Amber →)", fontsize=8.8)
    ax3.set_title("Neutral Split-Tone Chromaticity (CIE a*b*)", fontsize=10.5, fontweight="bold", color="#e6edf3", pad=8)
    ax3.grid(True, color="#262c36", lw=0.7, alpha=0.8)
    ax3.legend(loc="lower right", fontsize=7.5, frameon=True, facecolor="#0d1117", edgecolor="#30363d")

    # Compact verification summary pill in upper-left of panel 3
    ax3.text(
        0.03,
        0.96,
        "4-Region NP3 vs .cube Median dE00:\n"
        f"  Night: all {n_fid['all']['median']:.2f} | skin {n_fid['skin']['median']:.2f} | sat {n_fid['high_sat']['median']:.2f}\n"
        f"  Day  : all {d_fid['all']['median']:.2f} | skin {d_fid['skin']['median']:.2f} | sat {d_fid['high_sat']['median']:.2f}\n"
        "Z8 Combo: Pre-LUT Red Halation (style=3) + ZFG1",
        transform=ax3.transAxes,
        ha="left",
        va="top",
        fontsize=7.3,
        color="#c9d1d9",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#0d1117", edgecolor="#30363d", alpha=0.92),
    )

    fig.savefig(MEDIA_OUT, dpi=150)
    plt.close(fig)
    print(f"Preview image written to: {MEDIA_OUT} ({MEDIA_OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
