#!/usr/bin/env python3
"""
Portable Clean-Room V5 Anti-Banding 38-Band (380-750 nm) Spectral Film Builder (CC BY-NC-SA 4.0 + EXCEPTIONS.md).

Builds all 17 quadrature 33^3 .cube LUTs + OKLab-weighted .NP3 (0310) profiles
into presets/ (9), presets-direct-negative/ (5), and presets-cinema/ (3) relative to --out-root.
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

V5_DIR = Path(__file__).resolve().parent
CALIBRATOR_DIR = V5_DIR.parents[1] / "calibrator"
for p in (V5_DIR, CALIBRATOR_DIR):
    if p.exists() and str(p) not in sys.path:
        sys.path.insert(0, str(p))

from color_math import (  # noqa: E402
    delta_e2000_srgb,
    evaluate_subdomain_delta_e,
    project_function_to_lut_quadrature,
    summarize_delta_e,
    tetrahedral_interpolate_lut,
    write_cube_file,
)
from np3_format import apply_np3_preview, parse_np3, validate_np3  # noqa: E402
import spectral_film_engine_v5 as se  # noqa: E402


def build_v5_preset(
    preset_id: str,
    out_dir: str,
    shoulder_mode: str = "full_range",
    readout_override: Optional[str] = None,
    suffix: str = "",
) -> Dict[str, Any]:
    t0 = time.time()
    spec = se.ALL_V5_PRESETS[preset_id]
    os.makedirs(out_dir, exist_ok=True)

    eval_fn = lambda pts: se.eval_spectral_film_v5(
        pts, preset_id=preset_id, shoulder_mode=shoulder_mode, readout_override=readout_override
    )
    axis = np.linspace(0.0, 1.0, 33, dtype=np.float64)
    gray_diag = eval_fn(np.stack([axis, axis, axis], axis=-1))
    lut_3d = project_function_to_lut_quadrature(
        eval_fn=eval_fn,
        grid_size=33,
        fixed_gray_diag=gray_diag,
        laplacian_reg=5e-6,
        chunk_size=65536,
    )

    rng = np.random.default_rng(20261500 + sum(ord(c) for c in preset_id))
    test_pts = rng.uniform(0.0, 1.0, size=(2000, 3))
    lut_pred = tetrahedral_interpolate_lut(lut_3d, test_pts)
    analytic_ref = eval_fn(test_pts)
    lut_de = summarize_delta_e(delta_e2000_srgb(lut_pred, analytic_ref))

    cube_name = spec.cube_filename.replace("_33.cube", f"{suffix}_33.cube")
    np3_file = spec.np3_filename.replace(".NP3", f"{suffix}.NP3")
    prof_name = se.sanitize_np3_name(f"{spec.np3_name}{suffix.replace('_', ' ')}")

    cube_path = os.path.join(out_dir, cube_name)
    np3_path = os.path.join(out_dir, np3_file)

    cube_rep = write_cube_file(
        path=cube_path,
        lut_3d=lut_3d,
        title=f"{spec.display_name} [{shoulder_mode}]",
        comments=[
            f"Clean-room V5 Anti-Banding 38-band (380-750nm) Engine ({preset_id}, {shoulder_mode})",
            f"Citation: {spec.datasheet_citation}",
            "Zero proprietary LUTs; zero private scan pixels embedded",
        ],
        strict_embedded=True,
    )
    if not cube_rep.valid or not cube_rep.embedded_cube_c_compatible:
        raise RuntimeError(f"{cube_path} failed cube.c check: {cube_rep.errors}")

    profile, _bytes, np3_diag = se.fit_np3_from_lut_oklab(
        lut_3d=lut_3d,
        np3_path=np3_path,
        name=prof_name,
        sharpening=spec.np3_sharpening,
        mid_range_sharpening=spec.np3_mid_sharpening,
        clarity=spec.np3_clarity,
        n_curve_pts=17,
        description=f"V5 Anti-Banding {spec.stock_family} ({readout_override or spec.readout_mode})",
    )

    reparsed = parse_np3(Path(np3_path).read_bytes())
    _, val_rep = validate_np3(Path(np3_path).read_bytes())
    if not val_rep.valid or not val_rep.round_trip_exact or asdict(reparsed) != asdict(profile):
        raise RuntimeError(f"{np3_path} failed NP3 round-trip check: {val_rep.errors}")

    np3_test_pred = apply_np3_preview(test_pts, reparsed)
    np3_subdomains = evaluate_subdomain_delta_e(test_pts, np3_test_pred, lut_pred)
    if np3_diag["curve_sign_flips_gt_0008"] > 4:
        raise RuntimeError(f"{np3_path} exceeded curve smoothness flips > 4: {np3_diag['curve_sign_flips_gt_0008']}")
    if np3_subdomains["all"]["median"] >= 4.3:
        raise RuntimeError(f"{np3_path} exceeded OKLab NP3 median dE00 >= 4.3: {np3_subdomains['all']['median']}")

    return {
        "preset_id": spec.preset_id,
        "stock_family": spec.stock_family,
        "display_name": spec.display_name,
        "files": {"cube_33": os.path.basename(cube_path), "np3_0310": os.path.basename(np3_path)},
        "cube_validation": asdict(cube_rep),
        "lut_vs_analytic_deltaE00": lut_de,
        "np3_validation": asdict(val_rep),
        "np3_fit_diagnostics": np3_diag,
        "np3_vs_cube_deltaE00_random_2000": np3_subdomains,
        "build_seconds": round(time.time() - t0, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Build V5 Anti-Banding 17-preset suite cleanly from datasheets.")
    ap.add_argument("--out-root", default=str(V5_DIR))
    args = ap.parse_args()
    root = Path(args.out_root)

    res_p = {pid: build_v5_preset(pid, str(root / "presets"), "full_range", None, "") for pid in se.V5_PRESETS}
    (root / "presets/v5_spectral_presets.json").write_text(json.dumps({"schema_version": "5.0.0", "presets": res_p}, indent=2) + "\n", encoding="utf-8")

    res_d = {pid: build_v5_preset(pid, str(root / "presets-direct-negative"), "full_range", None, "") for pid in se.DIRECT_NEGATIVE_PRESETS}
    (root / "presets-direct-negative/v5_direct_negative_presets.json").write_text(json.dumps({"schema_version": "5.0.0", "presets": res_d}, indent=2) + "\n", encoding="utf-8")

    res_c = {pid: build_v5_preset(pid, str(root / "presets-cinema"), "cinema_shoulder", None, "_Cinema") for pid in ("cs800t_night", "vision3_500t_night", "vision3_250d")}
    (root / "presets-cinema/v5_spectral_cinema_presets.json").write_text(json.dumps({"schema_version": "5.0.0", "presets": res_c}, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
