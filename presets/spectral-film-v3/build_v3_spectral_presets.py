#!/usr/bin/env python3
"""
Portable Clean-Room V3 Spectral Film Simulation Suite Builder (CC BY-NC-SA 4.0 + EXCEPTIONS.md).

Builds all 15 quadrature 33^3 .cube LUTs + OKLab-weighted .NP3 (0310) profiles
into presets/, presets-cinema/, and presets-scanner/ relative to this directory.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np

V3_DIR = Path(__file__).resolve().parent
CALIBRATOR_DIR = V3_DIR.parents[1] / "calibrator"
for p in (V3_DIR, CALIBRATOR_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from color_math import (  # noqa: E402
    delta_e2000_srgb,
    evaluate_subdomain_delta_e,
    project_function_to_lut_quadrature,
    srgb_to_lab,
    srgb_to_oklch,
    summarize_delta_e,
    tetrahedral_interpolate_lut,
    write_cube_file,
)
from np3_format import apply_np3_preview, parse_np3, validate_np3  # noqa: E402
import spectral_film_engine_v3 as se  # noqa: E402


def measure_signatures(lut_3d: np.ndarray) -> Dict[str, Any]:
    gray_x = np.linspace(0.0, 1.0, 33)
    gray_out = tetrahedral_interpolate_lut(lut_3d, np.stack([gray_x, gray_x, gray_x], axis=-1))
    gray_luma = 0.2126 * gray_out[:, 0] + 0.7152 * gray_out[:, 1] + 0.0722 * gray_out[:, 2]
    gray_lab = srgb_to_lab(gray_out)

    probes = {
        "crimson_red": np.array([[0.82, 0.14, 0.16]]),
        "tungsten_amber": np.array([[0.95, 0.68, 0.28]]),
        "light_skin": np.array([[0.76, 0.58, 0.49]]),
        "dark_skin": np.array([[0.45, 0.32, 0.26]]),
        "foliage_green": np.array([[0.22, 0.52, 0.24]]),
        "neon_cyan": np.array([[0.12, 0.76, 0.80]]),
        "cobalt_blue": np.array([[0.16, 0.32, 0.78]]),
    }
    probe_stats: Dict[str, Dict[str, Any]] = {}
    for pname, pin in probes.items():
        pout = tetrahedral_interpolate_lut(lut_3d, pin)
        lch_in = srgb_to_oklch(pin)[0]
        lch_out = srgb_to_oklch(pout)[0]
        dh = float(((lch_out[2] - lch_in[2] + 180.0) % 360.0) - 180.0)
        probe_stats[pname] = {
            "in_rgb": [round(float(v), 4) for v in pin[0]],
            "out_rgb": [round(float(v), 4) for v in pout[0]],
            "oklch_delta_L": round(float(lch_out[0] - lch_in[0]), 4),
            "oklch_chroma_ratio": round(float(lch_out[1] / max(lch_in[1], 1e-6)), 4),
            "oklch_delta_hue_deg": round(dh, 2),
        }

    rng = np.random.default_rng(12345)
    sample_rgb = rng.uniform(0.08, 0.92, size=(500, 3))
    sample_out = tetrahedral_interpolate_lut(lut_3d, sample_rgb)
    c_in = np.mean(srgb_to_oklch(sample_rgb)[:, 1])
    c_out = np.mean(srgb_to_oklch(sample_out)[:, 1])

    angles = np.linspace(0.0, 2.0 * np.pi, 73, endpoint=True)
    ring = np.clip(
        np.stack([
            0.5 + 0.3 * np.cos(angles),
            0.5 + 0.3 * np.cos(angles - 2.0 * np.pi / 3.0),
            0.5 + 0.3 * np.cos(angles + 2.0 * np.pi / 3.0),
        ], axis=-1),
        0.0, 1.0,
    )
    ring_out = tetrahedral_interpolate_lut(lut_3d, ring)
    max_ring_de = float(np.max(delta_e2000_srgb(ring_out[:-1], ring_out[1:])))

    idx_sh, idx_mid, idx_hi, idx_w = 6, 16, 29, 32
    return {
        "black_point_rgb": [round(float(v), 4) for v in gray_out[0]],
        "white_point_rgb": [round(float(v), 4) for v in gray_out[idx_w]],
        "peak_white_luma": round(float(gray_luma[idx_w]), 4),
        "shadow_gray_lab": [round(float(v), 2) for v in gray_lab[idx_sh]],
        "midtone_gray_lab": [round(float(v), 2) for v in gray_lab[idx_mid]],
        "highlight_gray_lab": [round(float(v), 2) for v in gray_lab[idx_hi]],
        "contrast_span_sh_to_hi_L": round(float(gray_lab[idx_hi, 0] - gray_lab[idx_sh, 0]), 2),
        "global_mean_chroma_ratio": round(float(c_out / max(c_in, 1e-6)), 4),
        "hue_ring_max_dE00_step": round(max_ring_de, 3),
        "gray_strictly_monotonic": bool(float(np.min(np.diff(gray_luma))) > 0.0),
        "color_probes": probe_stats,
    }


def build_v3_preset(
    preset_id: str,
    out_dir: Path,
    shoulder_mode: str = "full_range",
    readout_override: Optional[str] = None,
    suffix: str = "",
) -> Dict[str, Any]:
    t0 = time.time()
    spec = se.V3_PRESETS[preset_id]
    out_dir.mkdir(parents=True, exist_ok=True)

    eval_fn = lambda pts: se.eval_spectral_film_v3(
        pts, preset_id=preset_id, shoulder_mode=shoulder_mode, readout_override=readout_override
    )
    axis = np.linspace(0.0, 1.0, 33, dtype=np.float64)
    gray_diag = eval_fn(np.stack([axis, axis, axis], axis=-1))
    lut_3d = project_function_to_lut_quadrature(
        eval_fn=eval_fn, grid_size=33, fixed_gray_diag=gray_diag, laplacian_reg=5e-6, chunk_size=65536
    )

    rng = np.random.default_rng(20261350 + sum(ord(c) for c in preset_id))
    test_pts = rng.uniform(0.0, 1.0, size=(2000, 3))
    lut_pred = tetrahedral_interpolate_lut(lut_3d, test_pts)
    analytic_ref = eval_fn(test_pts)
    lut_de = summarize_delta_e(delta_e2000_srgb(lut_pred, analytic_ref))

    cube_name = spec.cube_filename.replace("_33.cube", f"{suffix}_33.cube")
    np3_file = spec.np3_filename.replace(".NP3", f"{suffix}.NP3")
    prof_name = se.sanitize_np3_name(f"{spec.np3_name}{suffix.replace('_', ' ')}")

    cube_path = out_dir / cube_name
    np3_path = out_dir / np3_file
    cube_rep = write_cube_file(
        path=str(cube_path),
        lut_3d=lut_3d,
        title=f"{spec.display_name} [{shoulder_mode}]",
        comments=[
            f"Clean-room V3 36-band Spectral + Carey Lea Yellow Filter + Hanson Dynamic Masking ({preset_id}, {shoulder_mode})",
            f"Readout: {readout_override or spec.readout_mode}; Illuminant: {spec.scene_illuminant} on {spec.film_balance_illuminant}",
            "Zero proprietary LUTs; zero private scan pixels embedded",
        ],
        strict_embedded=True,
    )
    if not cube_rep.valid or not cube_rep.embedded_cube_c_compatible:
        raise RuntimeError(f"{cube_path} failed cube.c check: {cube_rep.errors}")

    profile, _bytes, np3_diag = se.fit_np3_from_lut_oklab(
        lut_3d=lut_3d,
        np3_path=str(np3_path),
        name=prof_name,
        sharpening=spec.np3_sharpening,
        mid_range_sharpening=spec.np3_mid_sharpening,
        clarity=spec.np3_clarity,
        n_curve_pts=17,
        description=f"V3 Spectral {spec.stock_family} ({readout_override or spec.readout_mode})",
    )
    reparsed = parse_np3(np3_path.read_bytes())
    _, val_rep = validate_np3(np3_path.read_bytes())
    if not val_rep.valid or not val_rep.round_trip_exact or asdict(reparsed) != asdict(profile):
        raise RuntimeError(f"{np3_path} failed NP3 round-trip check: {val_rep.errors}")

    np3_test_pred = apply_np3_preview(test_pts, reparsed)
    np3_subdomains = evaluate_subdomain_delta_e(test_pts, np3_test_pred, lut_pred)
    sig = measure_signatures(lut_3d)
    return {
        "preset_id": spec.preset_id,
        "stock_family": spec.stock_family,
        "display_name": spec.display_name,
        "shoulder_mode": shoulder_mode,
        "readout_mode": readout_override or spec.readout_mode,
        "files": {"cube_33": cube_name, "np3_0310": np3_file},
        "cube_validation": asdict(cube_rep),
        "lut_vs_analytic_deltaE00": lut_de,
        "np3_validation": asdict(val_rep),
        "np3_fit_diagnostics": np3_diag,
        "np3_vs_cube_deltaE00_random_2000": np3_subdomains,
        "physical_signatures": sig,
        "recommended_settings": spec.recommended_settings,
        "build_seconds": round(time.time() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Build V3 36-band Spectral film presets (CC BY-NC-SA 4.0 + EXCEPTIONS.md).")
    ap.add_argument("--out-root", default=str(V3_DIR))
    args = ap.parse_args()
    root = Path(args.out_root)
    rng = np.random.default_rng(2026)
    id_pts = rng.uniform(0.0, 1.0, size=(2000, 3))
    id_de = summarize_delta_e(delta_e2000_srgb(id_pts, se.spectrum_to_srgb_d65(se.upsample_srgb_to_spectrum(id_pts))))

    res_primary = {pid: build_v3_preset(pid, root / "presets") for pid in se.V3_PRESETS}
    (root / "presets/v3_spectral_presets.json").write_text(
        json.dumps({"schema_version": "3.0.0", "license": "CC-BY-NC-SA-4.0 + EXCEPTIONS.md", "spectral_upsampling_identity_dE00": id_de, "presets": res_primary}, indent=2) + "\n",
        encoding="utf-8",
    )
    res_cin = {pid: build_v3_preset(pid, root / "presets-cinema", "cinema_shoulder", None, "_Cinema") for pid in ("cs800t_night", "vision3_500t_night", "vision3_250d")}
    (root / "presets-cinema/v3_spectral_cinema_presets.json").write_text(json.dumps({"presets": res_cin}, indent=2) + "\n", encoding="utf-8")
    res_scan = {pid: build_v3_preset(pid, root / "presets-scanner", "full_range", "rgb_led_scanner", "_Scan") for pid in ("cs800t_night", "vision3_500t_night", "vision3_250d")}
    (root / "presets-scanner/v3_spectral_scanner_presets.json").write_text(json.dumps({"presets": res_scan}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
