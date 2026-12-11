#!/usr/bin/env python3
"""
Generate a camera-agnostic darkroom monitor calibration chart for
Reference (Source) Look -> Target Camera 3D LUT & Nikon .NP3 profiling:
  - Default 3840x2160 (4K UHD); also supports 2560x1440 (QHD) or custom WxH
  - 9x9x9 = 729 uniform sRGB cube color patches (spatially shuffled with fixed seed
    to suppress OLED ABL / local dimming / lens veiling glare clustering, or ordered
    9x9 slices via --order blocks)
  - 21-step neutral grayscale ramp (0%, 5%, ..., 100%)
  - 16 identical mid-gray spatial uniformity anchors around the perimeter for
    automatic lens vignetting & backlight falloff compensation
  - 4 high-contrast corner fiducial markers (1:1:3:1:1 concentric finder squares)
    for fully automatic projective perspective correction
  - Companion JSON layout manifest (rgb_grid_layout.json) guaranteeing exact patch indexing
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont


# Neutral dark charcoal surround minimizes darkroom veiling glare & monitor bloom
BG_RGB = (24, 24, 24)
TEXT_RGB = (165, 165, 165)
UNIFORMITY_GRAY_U8 = 160  # Mid-high neutral gray for reliable radial vignetting estimation


def _draw_fiducial(img: np.ndarray, cx: int, cy: int, unit: int) -> Dict[str, int]:
    """
    Draw a 9u x 9u high-contrast concentric finder square centered at (cx, cy):
      - Outer white quiet frame: 9u x 9u (255)
      - Black ring:              7u x 7u (0)
      - White ring:              5u x 5u (255)
      - Black core:              3u x 3u (0)
    Horizontal and vertical cross-sections through (cx, cy) obey the exact
    projective-invariant 1 : 1 : 3 : 1 : 1 (B:W:B:W:B) run-length signature.
    """
    h, w, _ = img.shape
    layers = [
        (9, 255),
        (7, 0),
        (5, 255),
        (3, 0),
    ]
    for mult, val in layers:
        half = (mult * unit) // 2
        x0 = max(0, cx - half)
        x1 = min(w, cx - half + mult * unit)
        y0 = max(0, cy - half)
        y1 = min(h, cy - half + mult * unit)
        img[y0:y1, x0:x1, :] = val
    half_total = (9 * unit) // 2
    return {
        "cx": int(cx),
        "cy": int(cy),
        "unit_px": int(unit),
        "size_px": int(9 * unit),
        "x0": int(cx - half_total),
        "y0": int(cy - half_total),
        "x1": int(cx - half_total + 9 * unit),
        "y1": int(cy - half_total + 9 * unit),
    }


def _load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default()


def generate_rgb_grid_chart(
    output_png: str,
    output_json: str,
    width: int = 3840,
    height: int = 2160,
    order: str = "shuffled",
    seed: int = 20261211,
) -> Dict[str, object]:
    """
    Generate the 9x9x9 RGB calibration chart PNG and its JSON layout manifest.
    All coordinates in the manifest are recorded both in pixels and normalized to
    the fiducial-defined canonical coordinate frame [0, 1] x [0, 1] where:
      TL fiducial = (0, 0), TR = (1, 0), BR = (1, 1), BL = (0, 1).
    """
    if width < 1280 or height < 720:
        raise ValueError("Chart resolution must be at least 1280x720")

    img = np.full((height, width, 3), BG_RGB, dtype=np.uint8)

    # Fiducial marker sizing scaled cleanly to resolution (unit=18px at 2160p -> 162px marker)
    unit = max(8, int(round(height * 18.0 / 2160.0)))
    # Ensure odd center alignment symmetry
    margin_x = int(round(width * 0.042))
    margin_y = int(round(height * 0.068))
    min_margin = (9 * unit) // 2 + max(16, unit)
    margin_x = max(margin_x, min_margin)
    margin_y = max(margin_y, min_margin)

    fid_coords = {
        "TL": (margin_x, margin_y),
        "TR": (width - margin_x, margin_y),
        "BR": (width - margin_x, height - margin_y),
        "BL": (margin_x, height - margin_y),
    }
    fiducials: Dict[str, Dict[str, object]] = {}
    for key, (cx, cy) in fid_coords.items():
        info = _draw_fiducial(img, cx, cy, unit)
        info["norm_xy"] = [
            0.0 if key in ("TL", "BL") else 1.0,
            0.0 if key in ("TL", "TR") else 1.0,
        ]
        fiducials[key] = info

    # Canonical fiducial bounding box (maps to [0, 1] x [0, 1] after homography)
    fx0, fy0 = float(fid_coords["TL"][0]), float(fid_coords["TL"][1])
    fw = float(fid_coords["TR"][0] - fid_coords["TL"][0])
    fh = float(fid_coords["BL"][1] - fid_coords["TL"][1])

    def to_fid_norm(x: float, y: float) -> Tuple[float, float]:
        return (round((x - fx0) / fw, 6), round((y - fy0) / fh, 6))

    # Build 9x9x9 = 729 uniform sRGB levels
    levels_u8 = np.round(np.linspace(0, 255, 9)).astype(np.int32)  # [0,32,64,96,128,160,191,223,255]
    cube_entries: List[Tuple[int, int, int]] = []
    for b_i in range(9):
        for g_i in range(9):
            for r_i in range(9):
                cube_entries.append((r_i, g_i, b_i))

    if order == "shuffled":
        rng = np.random.default_rng(seed)
        perm = rng.permutation(len(cube_entries))
        ordered_entries = [cube_entries[int(i)] for i in perm]
    elif order == "blocks":
        # 3x3 super-grid of 9x9 (R,G) slices per B level
        ordered_entries = []
        for row in range(27):
            b_row, g_i = divmod(row, 9)
            for col in range(27):
                b_col, r_i = divmod(col, 9)
                b_i = b_row * 3 + b_col
                ordered_entries.append((r_i, g_i, b_i))
    else:
        raise ValueError(f"Unsupported order '{order}'; use 'shuffled' or 'blocks'")

    # Active interior layout (strictly clear of corner fiducials)
    pad_left = int(round(fiducials["TL"]["x1"] + width * 0.032))
    pad_right = int(round(fiducials["TR"]["x0"] - width * 0.032))
    header_bottom = int(round(height * 0.072))

    # Perimeter 16 spatial uniformity reference anchors (identical neutral gray)
    # 5 top (above grid), 5 bottom (below grayscale? no: 4 top, 4 left, 4 right, 4 bottom-mid)
    # Let's place 16 clean square uniformity anchors cleanly along Left & Right columns (5 left + 5 right)
    # and Top & Bottom strips (3 top + 3 bottom) = 16 anchors covering center & edges!
    anchor_size = max(24, int(round(height * 0.026)))
    grid_x0 = pad_left + anchor_size + int(round(width * 0.015))
    grid_x1 = pad_right - anchor_size - int(round(width * 0.015))
    grid_y0 = header_bottom + anchor_size + int(round(height * 0.020))
    gray_h = int(round(height * 0.068))
    gray_y1 = int(round(height - margin_y * 0.58))
    gray_y0 = gray_y1 - gray_h
    grid_y1 = gray_y0 - int(round(height * 0.024))

    # Draw 27x27 = 729 RGB cube patches
    n_cols, n_rows = 27, 27
    cell_w = (grid_x1 - grid_x0) / n_cols
    cell_h = (grid_y1 - grid_y0) / n_rows
    gap_x = max(2, int(round(cell_w * 0.09)))
    gap_y = max(2, int(round(cell_h * 0.11)))

    patches_729: List[Dict[str, object]] = []
    for idx, (r_i, g_i, b_i) in enumerate(ordered_entries):
        row, col = divmod(idx, n_cols)
        x0 = int(round(grid_x0 + col * cell_w + gap_x * 0.5))
        x1 = int(round(grid_x0 + (col + 1) * cell_w - gap_x * 0.5))
        y0 = int(round(grid_y0 + row * cell_h + gap_y * 0.5))
        y1 = int(round(grid_y0 + (row + 1) * cell_h - gap_y * 0.5))

        rgb_u8 = [int(levels_u8[r_i]), int(levels_u8[g_i]), int(levels_u8[b_i])]
        img[y0:y1, x0:x1, :] = rgb_u8

        nx0, ny0 = to_fid_norm(x0, y0)
        nx1, ny1 = to_fid_norm(x1, y1)
        patches_729.append(
            {
                "id": idx,
                "row": row,
                "col": col,
                "grid_idx": [r_i, g_i, b_i],
                "srgb_u8": rgb_u8,
                "srgb_norm": [round(v / 255.0, 6) for v in rgb_u8],
                "bbox_px": [x0, y0, x1, y1],
                "bbox_fid_norm": [nx0, ny0, nx1, ny1],
            }
        )

    # Draw 21-step neutral grayscale bar (0/20 .. 20/20)
    n_gray = 21
    g_cell_w = (grid_x1 - grid_x0) / n_gray
    g_gap = max(3, int(round(g_cell_w * 0.09)))
    gray_levels = np.round(np.linspace(0, 255, n_gray)).astype(np.int32)
    grayscale_21: List[Dict[str, object]] = []
    for i, val in enumerate(gray_levels):
        x0 = int(round(grid_x0 + i * g_cell_w + g_gap * 0.5))
        x1 = int(round(grid_x0 + (i + 1) * g_cell_w - g_gap * 0.5))
        y0 = gray_y0
        y1 = gray_y1
        v = int(val)
        img[y0:y1, x0:x1, :] = (v, v, v)
        nx0, ny0 = to_fid_norm(x0, y0)
        nx1, ny1 = to_fid_norm(x1, y1)
        grayscale_21.append(
            {
                "step": i,
                "srgb_u8": [v, v, v],
                "srgb_norm": [round(v / 255.0, 6)] * 3,
                "bbox_px": [x0, y0, x1, y1],
                "bbox_fid_norm": [nx0, ny0, nx1, ny1],
            }
        )

    # Draw 16 identical spatial uniformity gray anchors (for radial/2D vignetting correction)
    # 5 left column, 5 right column, 4 top strip, 2 center-flanking bottom? Better: 5 left + 5 right + 6 top = 16
    # Wait: even better symmetric coverage around all 4 edges: 4 top, 4 left, 4 right, 4 bottom-sides!
    # Check bottom-sides: gray bar spans [grid_x0, grid_x1], so below top & left/right are open:
    # Actually let's place 5 left (y from grid_y0 to gray_y1), 5 right (y from grid_y0 to gray_y1),
    # 6 top (x evenly across [grid_x0, grid_x1]) -> full 2D top/middle/bottom & left/center/right coverage!
    uniformity_anchors: List[Dict[str, object]] = []
    anchor_centers: List[Tuple[int, int, str]] = []
    left_ax = pad_left + anchor_size // 2
    right_ax = pad_right - anchor_size // 2
    for idx_y, cy in enumerate(np.linspace(grid_y0 + anchor_size // 2, gray_y1 - anchor_size // 2, 5)):
        anchor_centers.append((int(left_ax), int(round(cy)), f"L{idx_y}"))
        anchor_centers.append((int(right_ax), int(round(cy)), f"R{idx_y}"))
    top_ay = header_bottom + anchor_size // 2 + int(round(height * 0.005))
    for idx_x, cx in enumerate(np.linspace(grid_x0 + anchor_size, grid_x1 - anchor_size, 6)):
        anchor_centers.append((int(round(cx)), int(top_ay), f"T{idx_x}"))

    half_a = anchor_size // 2
    for a_idx, (cx, cy, tag) in enumerate(anchor_centers):
        x0, y0, x1, y1 = cx - half_a, cy - half_a, cx + half_a, cy + half_a
        img[y0:y1, x0:x1, :] = UNIFORMITY_GRAY_U8
        nx0, ny0 = to_fid_norm(x0, y0)
        nx1, ny1 = to_fid_norm(x1, y1)
        uniformity_anchors.append(
            {
                "id": a_idx,
                "tag": tag,
                "srgb_u8": [UNIFORMITY_GRAY_U8] * 3,
                "srgb_norm": [round(UNIFORMITY_GRAY_U8 / 255.0, 6)] * 3,
                "bbox_px": [x0, y0, x1, y1],
                "bbox_fid_norm": [nx0, ny0, nx1, ny1],
            }
        )

    # Render clean title text in header strip (strictly clear of fiducials and patches)
    pil_img = Image.fromarray(img, mode="RGB")
    draw = ImageDraw.Draw(pil_img)
    font_title = _load_font(max(15, int(round(height * 0.015))))
    font_small = _load_font(max(13, int(round(height * 0.011))))
    title_str = (
        f"OPEN CAMERA COLOR STUDIO  |  9x9x9 sRGB CUBE (729) + 21 GRAY  |  "
        f"{width}x{height}  |  {order.upper()}  |  sRGB 100% SDR NO-HDR"
    )
    bbox = draw.textbbox((0, 0), title_str, font=font_title)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = (width - tw) // 2
    ty = max(12, (header_bottom - th) // 2)
    draw.text((tx, ty), title_str, fill=TEXT_RGB, font=font_title)

    # Subtle grayscale step labels below the 21-step bar
    for g_item in grayscale_21:
        step = int(g_item["step"])
        if step % 2 == 0:
            x0, _, x1, y1 = g_item["bbox_px"]
            lbl = f"{step * 5}%"
            lb = draw.textbbox((0, 0), lbl, font=font_small)
            lx = (x0 + x1 - (lb[2] - lb[0])) // 2
            ly = min(height - (lb[3] - lb[1]) - 6, y1 + max(4, int(round(height * 0.004))))
            draw.text((lx, ly), lbl, fill=(130, 130, 130), font=font_small)

    os.makedirs(os.path.dirname(os.path.abspath(output_png)), exist_ok=True)
    pil_img.save(output_png, format="PNG", compress_level=6)

    manifest: Dict[str, object] = {
        "schema_version": "1.0",
        "chart_type": "grid729_srgb_cube",
        "resolution": {"width": width, "height": height},
        "order": order,
        "seed": seed,
        "cube_levels_per_axis": 9,
        "cube_levels_u8": [int(v) for v in levels_u8],
        "background_rgb_u8": list(BG_RGB),
        "fiducials": fiducials,
        "fiducial_canonical_frame_px": {
            "x0": fx0,
            "y0": fy0,
            "width": fw,
            "height": fh,
        },
        "patches_729": patches_729,
        "grayscale_21": grayscale_21,
        "uniformity_anchors_16": uniformity_anchors,
    }

    os.makedirs(os.path.dirname(os.path.abspath(output_json)), exist_ok=True)
    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 4K/1440p darkroom 9x9x9 (729-patch) sRGB calibration chart PNG + layout JSON."
    )
    parser.add_argument(
        "--output-png",
        default="rgb-grid-9x9x9-4k.png",
        help="Output PNG image path (default: rgb-grid-9x9x9-4k.png)",
    )
    parser.add_argument(
        "--output-json",
        default="rgb_grid_layout.json",
        help="Output JSON layout manifest path (default: rgb_grid_layout.json)",
    )
    parser.add_argument(
        "--preset",
        choices=["4k", "1440p"],
        default="4k",
        help="Resolution preset: 4k (3840x2160) or 1440p (2560x1440)",
    )
    parser.add_argument("--width", type=int, default=None, help="Custom width in pixels")
    parser.add_argument("--height", type=int, default=None, help="Custom height in pixels")
    parser.add_argument(
        "--order",
        choices=["shuffled", "blocks"],
        default="shuffled",
        help="Spatial arrangement of the 729 cube patches (default: shuffled to reduce ABL/flare bias)",
    )
    parser.add_argument("--seed", type=int, default=20261211, help="RNG seed for shuffled layout")
    args = parser.parse_args()

    if args.width is not None and args.height is not None:
        w, h = args.width, args.height
    elif args.preset == "1440p":
        w, h = 2560, 1440
    else:
        w, h = 3840, 2160

    manifest = generate_rgb_grid_chart(
        output_png=args.output_png,
        output_json=args.output_json,
        width=w,
        height=h,
        order=args.order,
        seed=args.seed,
    )
    print(
        f"[OK] Generated {w}x{h} chart ({len(manifest['patches_729'])} RGB patches + "
        f"{len(manifest['grayscale_21'])} grayscale + {len(manifest['uniformity_anchors_16'])} uniformity anchors)"
    )
    print(f"     PNG : {os.path.abspath(args.output_png)}")
    print(f"     JSON: {os.path.abspath(args.output_json)}")


if __name__ == "__main__":
    main()
