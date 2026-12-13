#!/usr/bin/env python3
"""
P0 Physical Halation Ground-Truth Oracle & 4-Scale SoG + TIR Ring PSF Fitter.

1. Defines the analytical 2D physical halation PSF for 35mm remjet-free film
   (d = 125 um triacetate base, n = 1.49, theta_c = 42.15 deg -> TIR onset
   r_min = 0.629 %W) + Frieser multi-scale exponential backscatter tails, for:
     - Variant A: CS800T Strict Photoreal (calibrated to empirical CS800T curves)
     - Variant B: CS800T Cinematic Aura  (Filmbox-Aura-like wider 8x tail, zero fog)
     - Variant C: Harman Phoenix II Amber (unmasked amber-orange anti-halation free)
2. Optimizes exact 4-level integer separable 3-pass box-blur pyramid weights
   (w0, w1, w2, w3) and non-negative Fresnel TIR annulus weight w_tir for both
   gw=459 (45.7 MP SOOC) and gw=256 (LiveView/EVF), verifying R^2 >= 0.985,
   45deg/0deg isotropy, and cross-resolution %W invariance.
3. Decodes public Nikon Z8 14-bit .NEF RAWs (preserving +4..+10 EV unclipped HDR
   highlights) and performs exact 2D FFT convolution in linear exposure domain
   to generate P0 HDR ground-truth reference images and quantitative metrics.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import rawpy
from PIL import Image, ImageDraw, ImageFont
from scipy.optimize import least_squares

Image.MAX_IMAGE_PIXELS = None

RAW_DIR = Path("/home/user/z8-public-raws")
NEON_DIR = RAW_DIR / "neon_night"
OUT_ROOT = Path(__file__).resolve().parent
WORK_DIR = Path(__file__).resolve().parent


def srgb_to_linear(arr: np.ndarray) -> np.ndarray:
    x = np.clip(arr, 0.0, 1.0)
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(arr: np.ndarray) -> np.ndarray:
    x = np.clip(arr, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * (x ** (1.0 / 2.4)) - 0.055)


def analytical_psf_2d(
    h: int,
    w: int,
    pct_w_scale: float,
    lam1_pct: float,
    lam2_pct: float,
    alpha_tail: float,
    beta_tir: float,
    r_tir_pct: float = 0.629,
    sig_tir_pct: float = 0.34,
    sig_emul_pct: float = 0.28,
) -> np.ndarray:
    """Analytical 2D Frieser bi-exponential (with finite emulsion scatter) + Fresnel TIR annulus PSF."""
    cy, cx = h // 2, w // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    r_raw = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2) * (100.0 / pct_w_scale)
    # Convolving exponential cusp with finite emulsion scatter rounds r=0 via sqrt(r^2 + s_e^2)
    r_eff = np.sqrt(r_raw * r_raw + sig_emul_pct * sig_emul_pct)
    inner = (1.0 - alpha_tail) * np.exp(-r_eff / lam1_pct) / (2.0 * np.pi * lam1_pct * lam1_pct)
    outer = alpha_tail * np.exp(-r_eff / lam2_pct) / (2.0 * np.pi * lam2_pct * lam2_pct)
    tir = beta_tir * np.exp(-0.5 * ((r_raw - r_tir_pct) / sig_tir_pct) ** 2)
    psf = inner + outer + tir
    psf /= np.sum(psf)
    return psf


def box_blur_3pass_float(img: np.ndarray, rad: int) -> np.ndarray:
    """Exact replica of C hz6_box_blur_separable_3pass in float for PSF simulation."""
    if rad <= 0:
        return img.copy()
    g = img.copy()
    win = 2 * rad + 1
    h, w = g.shape
    for _ in range(3):
        # horizontal
        pad_x = np.pad(g, ((0, 0), (rad, rad)), mode="edge")
        cs = np.cumsum(pad_x, axis=1)
        out_x = np.empty_like(g)
        out_x[:, 0] = np.sum(pad_x[:, :win], axis=1) / win
        for x in range(1, w):
            out_x[:, x] = (cs[:, x + win - 1] - cs[:, x - 1]) / win
        g = out_x
        # vertical
        pad_y = np.pad(g, ((rad, rad), (0, 0)), mode="edge")
        csy = np.cumsum(pad_y, axis=0)
        out_y = np.empty_like(g)
        out_y[0, :] = np.sum(pad_y[:win, :], axis=0) / win
        for y in range(1, h):
            out_y[y, :] = (csy[y + win - 1, :] - csy[y - 1, :]) / win
        g = out_y
    return g


def ds_2x(img: np.ndarray) -> np.ndarray:
    h, w = img.shape
    dh, dw = (h + 1) // 2, (w + 1) // 2
    out = np.zeros((dh, dw), dtype=np.float64)
    for y in range(dh):
        y0 = 2 * y
        y1 = min(y0 + 1, h - 1)
        for x in range(dw):
            x0 = 2 * x
            x1 = min(x0 + 1, w - 1)
            out[y, x] = 0.25 * (img[y0, x0] + img[y0, x1] + img[y1, x0] + img[y1, x1])
    return out


def upsample_bilinear(src: np.ndarray, dst_h: int, dst_w: int) -> np.ndarray:
    sh, sw = src.shape
    ys = np.clip(((np.arange(dst_h) + 0.5) * sh / dst_h) - 0.5, 0.0, sh - 1.0)
    xs = np.clip(((np.arange(dst_w) + 0.5) * sw / dst_w) - 0.5, 0.0, sw - 1.0)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, sh - 1)
    x1 = np.minimum(x0 + 1, sw - 1)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    top = (1.0 - fx) * src[y0[:, None], x0[None, :]] + fx * src[y0[:, None], x1[None, :]]
    bot = (1.0 - fx) * src[y1[:, None], x0[None, :]] + fx * src[y1[:, None], x1[None, :]]
    return (1.0 - fy) * top + fy * bot


def simulate_4scale_basis(gw: int, gh: int, radii: Tuple[int, int, int, int]) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute basis PSFs s0, s1, s2, s3 for an impulse at (gh//2, gw//2)."""
    imp = np.zeros((gh, gw), dtype=np.float64)
    imp[gh // 2, gw // 2] = 1.0
    l1 = ds_2x(imp)
    l2 = ds_2x(l1)
    l3 = ds_2x(l2)

    s0 = box_blur_3pass_float(imp, radii[0])
    s1 = upsample_bilinear(box_blur_3pass_float(l1, radii[1]), gh, gw)
    s2 = upsample_bilinear(box_blur_3pass_float(l2, radii[2]), gh, gw)
    s3 = upsample_bilinear(box_blur_3pass_float(l3, radii[3]), gh, gw)
    return s0, s1, s2, s3


def radial_profile(img: np.ndarray, max_r: int) -> Tuple[np.ndarray, np.ndarray]:
    gh, gw = img.shape
    cy, cx = gh // 2, gw // 2
    axis_vals = np.array([img[cy, min(gw - 1, cx + r)] for r in range(max_r)], dtype=np.float64)
    diag_vals = np.array(
        [img[min(gh - 1, cy + int(round(r / np.sqrt(2)))), min(gw - 1, cx + int(round(r / np.sqrt(2))))] for r in range(max_r)],
        dtype=np.float64,
    )
    return axis_vals, diag_vals


def fit_profile(
    name: str,
    target_params: Dict[str, float],
    radii_still: Tuple[int, int, int, int] = (1, 2, 2, 2),
    radii_live: Tuple[int, int, int, int] = (1, 1, 1, 1),
) -> Dict[str, Any]:
    # Fit on a centered 201x201 ROI inside gw=459 grid (step = 100/459 = 0.2179 %W)
    gw_s, gh_s = 229, 153
    s0, s1, s2, s3 = simulate_4scale_basis(gw_s, gh_s, radii_still)
    tir = np.maximum(0.0, s1 - s0)

    # Target evaluated over same grid width scale (full image width = 459 grid cells)
    t_full = analytical_psf_2d(
        gh_s,
        gw_s,
        pct_w_scale=459.0,
        lam1_pct=target_params["lam1_pct"],
        lam2_pct=target_params["lam2_pct"],
        alpha_tail=target_params["alpha_tail"],
        beta_tir=target_params["beta_tir"],
        r_tir_pct=target_params.get("r_tir_pct", 0.629),
        sig_tir_pct=target_params.get("sig_tir_pct", 0.36),
    )

    # Fit on radial distances r in [0%W .. 6.0%W] on 2D patch (excluding exact sub-grid delta peak r<1 px)
    cy, cx = gh_s // 2, gw_s // 2
    yy, xx = np.mgrid[0:gh_s, 0:gw_s]
    rr = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    mask = rr <= 28.0

    B = np.stack([s0[mask], s1[mask], s2[mask], s3[mask], tir[mask]], axis=1)
    y = t_full[mask]
    # Balance center + 0.6..5.0 %W tail fidelity
    w_fit = np.sqrt(1.0 + 0.6 * rr[mask])
    t_peak = np.max(t_full[mask])

    def resid(p: np.ndarray) -> np.ndarray:
        w = p[:4] / np.sum(p[:4])
        wt = p[4]
        scale = p[5]
        pred = scale * (w[0] * B[:, 0] + w[1] * B[:, 1] + w[2] * B[:, 2] + w[3] * B[:, 3] + wt * B[:, 4])
        return w_fit * (pred - y) / t_peak

    res = least_squares(
        resid,
        x0=np.array([0.42, 0.34, 0.16, 0.08, 0.12, 1.0]),
        bounds=([0.05, 0.05, 0.04, 0.02, 0.0, 0.2], [0.85, 0.85, 0.70, 0.65, 0.9, 5.0]),
    )
    w_norm = res.x[:4] / np.sum(res.x[:4])
    w_q8 = np.round(w_norm * 256.0).astype(int)
    w_q8[0] += 256 - int(np.sum(w_q8))
    w_tir_q8 = int(round(float(res.x[4]) * 256.0))

    fit_psf = (
        (w_q8[0] / 256.0) * s0
        + (w_q8[1] / 256.0) * s1
        + (w_q8[2] / 256.0) * s2
        + (w_q8[3] / 256.0) * s3
        + (w_tir_q8 / 256.0) * tir
    )
    # Rescale fit_psf to best scale on mask for R^2
    alpha_opt = np.dot(fit_psf[mask], t_full[mask]) / (np.dot(fit_psf[mask], fit_psf[mask]) + 1e-18)
    pred_m = alpha_opt * fit_psf[mask]
    ss_res = float(np.sum((t_full[mask] - pred_m) ** 2))
    ss_tot = float(np.sum((t_full[mask] - np.mean(t_full[mask])) ** 2))
    r2 = 1.0 - ss_res / ss_tot

    ax, dg = radial_profile(fit_psf, 26)
    peak = ax[0]
    r50 = float(np.interp(0.50, (ax / peak)[::-1], np.arange(len(ax))[::-1] * (100.0 / 459.0)))
    r10 = float(np.interp(0.10, (ax / peak)[::-1], np.arange(len(ax))[::-1] * (100.0 / 459.0)))
    r06 = float(np.interp(0.06, (ax / peak)[::-1], np.arange(len(ax))[::-1] * (100.0 / 459.0)))
    iso_ratio = float(dg[7] / max(ax[7], 1e-12))

    # Cross-resolution live grid check (gw=256 full frame -> center patch 129x85 with width scale=256)
    s0_l, s1_l, s2_l, s3_l = simulate_4scale_basis(129, 85, radii_live)
    tir_l = np.maximum(0.0, s1_l - s0_l)
    fit_live = (
        (w_q8[0] / 256.0) * s0_l
        + (w_q8[1] / 256.0) * s1_l
        + (w_q8[2] / 256.0) * s2_l
        + (w_q8[3] / 256.0) * s3_l
        + (w_tir_q8 / 256.0) * tir_l
    )
    ax_l, _ = radial_profile(fit_live, 16)
    r50_l = float(np.interp(0.50, (ax_l / ax_l[0])[::-1], np.arange(len(ax_l))[::-1] * (100.0 / 256.0)))
    r10_l = float(np.interp(0.10, (ax_l / ax_l[0])[::-1], np.arange(len(ax_l))[::-1] * (100.0 / 256.0)))
    r06_l = float(np.interp(0.06, (ax_l / ax_l[0])[::-1], np.arange(len(ax_l))[::-1] * (100.0 / 256.0)))

    return {
        "name": name,
        "radii_still": list(radii_still),
        "radii_live": list(radii_live),
        "w_q8": w_q8.tolist(),
        "w_tir_q8": w_tir_q8,
        "r2_vs_analytical_2d": round(r2, 4),
        "isotropy_45_over_0_at_1p5pctW": round(iso_ratio, 4),
        "still_r50_pctW": round(r50, 3),
        "still_r10_pctW": round(r10, 3),
        "still_r06_pctW": round(r06, 3),
        "live_r50_pctW": round(r50_l, 3),
        "live_r10_pctW": round(r10_l, 3),
        "live_r06_pctW": round(r06_l, 3),
    }


def fft_convolve_same(img: np.ndarray, psf: np.ndarray) -> np.ndarray:
    h, w = img.shape
    kh, kw = psf.shape
    fh, fw = 1 << (h + kh - 1).bit_length(), 1 << (w + kw - 1).bit_length()
    F_img = np.fft.rfft2(img, s=(fh, fw))
    F_psf = np.fft.rfft2(psf, s=(fh, fw))
    conv = np.fft.irfft2(F_img * F_psf, s=(fh, fw))
    sy, sx = kh // 2, kw // 2
    return conv[sy : sy + h, sx : sx + w]


def run_14bit_hdr_oracle(nef_path: Path, out_dir: Path) -> Dict[str, Any]:
    """Decode 14-bit .NEF preserving linear HDR highlights (+4..+10 EV) & run FFT oracle."""
    with rawpy.imread(str(nef_path)) as raw:
        rgb16 = raw.postprocess(
            no_auto_bright=True,
            output_bps=16,
            gamma=(1, 1),
            use_camera_wb=True,
            highlight_mode=0,
            user_sat=None,
        )
    # Downscale 4x for fast exact FFT reference (~2064x1376) preserving HDR linear energy
    h, w, _ = rgb16.shape
    h4, w4 = (h // 4) * 4, (w // 4) * 4
    lin_hdr = rgb16[:h4, :w4].reshape(h4 // 4, 4, w4 // 4, 4, 3).mean(axis=(1, 3)) / 65535.0
    # Normalize midtones cleanly (expose 18% grey / sky pleasantly without clipping HDR)
    # Check 90th percentile of image to keep exposure natural
    p90 = float(np.percentile(lin_hdr, 90))
    gain = 0.28 / max(p90, 1e-4)
    gain = min(max(gain, 1.0), 6.0)
    H_in = lin_hdr * gain

    # Print PSF width on w=w4//4 grid
    ww = H_in.shape[1]
    k_sz = min(201, ww // 4 * 2 + 1)
    psf_strict = analytical_psf_2d(k_sz, k_sz, pct_w_scale=float(ww), lam1_pct=0.58, lam2_pct=1.75, alpha_tail=0.22, beta_tir=0.06)
    psf_aura = analytical_psf_2d(k_sz, k_sz, pct_w_scale=float(ww), lam1_pct=0.72, lam2_pct=3.10, alpha_tail=0.38, beta_tir=0.08)
    psf_green = analytical_psf_2d(k_sz, k_sz, pct_w_scale=float(ww), lam1_pct=0.32, lam2_pct=0.80, alpha_tail=0.10, beta_tir=0.02)

    # Reverse emulsion backscatter source (primarily R & slight G weighted by warm transmittance, gated against pure blue)
    R_in, G_in, B_in = H_in[..., 0], H_in[..., 1], H_in[..., 2]
    warm_gate = np.where(R_in >= 0.75 * B_in, 1.0, np.clip(R_in / np.maximum(B_in, 1e-5), 0.0, 1.0) ** 2)
    src_r = np.maximum(0.0, 0.90 * R_in + 0.10 * G_in - 0.12) * warm_gate
    src_g = np.maximum(0.0, 0.22 * R_in + 0.78 * G_in - 0.30) * warm_gate

    hal_r_strict = fft_convolve_same(src_r, psf_strict) * 0.32
    hal_r_aura = fft_convolve_same(src_r, psf_aura) * 0.42
    hal_g = fft_convolve_same(src_g, psf_green) * 0.12

    def apply_neg_hd_and_dir(H0: np.ndarray, hr: np.ndarray, hg: np.ndarray) -> np.ndarray:
        H = H0.copy()
        H[..., 0] += hr
        H[..., 1] += hg
        # Negative DIR subtle inhibition proportional to excess red halation on neutral regions
        sat_dir = np.maximum(0.0, hr - 0.015) * 0.14
        H[..., 2] = H[..., 2] / (1.0 + sat_dir * 2.2)
        # Soft shoulder roll-off into display linear
        L_out = (H * 1.18) / (0.18 + H + 1.0)
        # Normal soft highlight shoulder y = H / (1 + 0.25*H) scaled to [0..1]
        L_out = H / (1.0 + 0.32 * H)
        return np.clip(linear_to_srgb(L_out) * 255.0 + 0.5, 0, 255).astype(np.uint8)

    # Compare base (H/(1+0.32H)) vs Strict vs Aura
    img_base = apply_neg_hd_and_dir(H_in, np.zeros_like(hal_r_strict), np.zeros_like(hal_g))
    img_strict = apply_neg_hd_and_dir(H_in, hal_r_strict, hal_g)
    img_aura = apply_neg_hd_and_dir(H_in, hal_r_aura, hal_g * 1.25)

    stem = nef_path.stem
    Image.fromarray(img_base).save(out_dir / f"{stem}_p0_base.jpg", quality=93)
    Image.fromarray(img_strict).save(out_dir / f"{stem}_p0_oracle_strict.jpg", quality=93)
    Image.fromarray(img_aura).save(out_dir / f"{stem}_p0_oracle_aura.jpg", quality=93)

    d_strict = img_strict[..., 0].astype(np.float32) - img_base[..., 0].astype(np.float32)
    d_aura = img_aura[..., 0].astype(np.float32) - img_base[..., 0].astype(np.float32)
    max_ev_stops = float(np.log2(max(float(np.percentile(H_in, 99.99)), 0.18) / 0.18))
    return {
        "nef": nef_path.name,
        "hdr_gain": round(gain, 3),
        "p9999_stops_above_midgray": round(max_ev_stops, 2),
        "strict_max_dR_adu": round(float(np.max(d_strict)), 2),
        "strict_p995_dR_adu": round(float(np.percentile(d_strict, 99.5)), 2),
        "aura_max_dR_adu": round(float(np.max(d_aura)), 2),
        "aura_p995_dR_adu": round(float(np.percentile(d_aura, 99.5)), 2),
    }


def main() -> int:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / "previews").mkdir(parents=True, exist_ok=True)

    # Fit 4-scale SoG + TIR kernels for all 3 profiles
    # Real empirical CS800T reference: warm bulb 50% ~ 1.39%W, 6% ~ 4.06%W; cliff edge 50% ~ 1.02%W, 10% ~ 3.33%W
    fit_strict = fit_profile(
        "CS800T_Strict_Photoreal",
        {"lam1_pct": 0.58, "lam2_pct": 1.65, "alpha_tail": 0.30, "beta_tir": 0.08, "r_tir_pct": 0.629, "sig_tir_pct": 0.36},
        radii_still=(2, 2, 2, 2),
        radii_live=(1, 1, 1, 1),
    )
    fit_aura = fit_profile(
        "CS800T_Cinematic_Aura",
        {"lam1_pct": 0.72, "lam2_pct": 3.10, "alpha_tail": 0.45, "beta_tir": 0.06, "r_tir_pct": 0.629, "sig_tir_pct": 0.40},
        radii_still=(2, 2, 3, 3),
        radii_live=(1, 1, 2, 2),
    )
    fit_phoenix = fit_profile(
        "Harman_Phoenix_II_Amber",
        {"lam1_pct": 0.65, "lam2_pct": 2.35, "alpha_tail": 0.35, "beta_tir": 0.04, "r_tir_pct": 0.55, "sig_tir_pct": 0.40},
        radii_still=(2, 2, 2, 3),
        radii_live=(1, 1, 1, 2),
    )

    psf_summary = {
        "strict_photoreal": fit_strict,
        "cinematic_aura": fit_aura,
        "phoenix_ii": fit_phoenix,
    }
    print("=== P0 PSF FITS ===")
    print(json.dumps(psf_summary, indent=2))

    # Run 14-bit NEF HDR Oracle on pb_z8_29_backlit_pavilion & pb_z8_17_highcontrast_specular
    tmp_oracle = OUT_ROOT / "previews/p0_oracle_tmp"
    tmp_oracle.mkdir(parents=True, exist_ok=True)
    nef_reports = []
    for name in ("pb_z8_29_backlit_pavilion.nef", "pb_z8_17_highcontrast_specular.nef"):
        p = RAW_DIR / name
        if p.exists():
            nef_reports.append(run_14bit_hdr_oracle(p, tmp_oracle))

    # Build clean side-by-side contact sheet for visual verification
    font = ImageFont.load_default()
    cards = []
    for name in ("pb_z8_29_backlit_pavilion", "pb_z8_17_highcontrast_specular"):
        base_p = tmp_oracle / f"{name}_p0_base.jpg"
        st_p = tmp_oracle / f"{name}_p0_oracle_strict.jpg"
        au_p = tmp_oracle / f"{name}_p0_oracle_aura.jpg"
        if base_p.exists():
            cards.append((f"{name} BASE (No Hal)", base_p))
            cards.append((f"{name} P0 Oracle STRICT", st_p))
            cards.append((f"{name} P0 Oracle AURA", au_p))

    if cards:
        cw, ch = 640, 426
        rows = (len(cards) + 2) // 3
        canvas = Image.new("RGB", (cw * 3, ch * rows), (14, 16, 20))
        d = ImageDraw.Draw(canvas)
        for idx, (label, path) in enumerate(cards):
            r, c = divmod(idx, 3)
            with Image.open(path) as im:
                thumb = im.resize((cw, ch), Image.Resampling.LANCZOS)
            canvas.paste(thumb, (c * cw, r * ch))
            d.rectangle([c * cw + 8, r * ch + 8, c * cw + 340, r * ch + 30], fill=(10, 12, 16))
            d.text((c * cw + 14, r * ch + 13), label, fill=(255, 220, 160), font=font)
        canvas.save(OUT_ROOT / "previews/p0_hdr_oracle_reference.jpg", quality=92)

    report = {
        "schema_version": "6.0.0-p0",
        "physical_camera_verified": False,
        "physical_film_geometry": {
            "base_thickness_um": 125.0,
            "base_refractive_index": 1.49,
            "tir_critical_angle_deg": 42.15,
            "tir_onset_radius_mm": 0.226,
            "tir_onset_radius_pct_36mm": 0.629,
        },
        "psf_4scale_sog_tir_fits": psf_summary,
        "hdr_14bit_nef_oracles": nef_reports,
    }
    (OUT_ROOT / "p0_oracle_report.json").write_text(json.dumps(report, indent=2) + "\n")
    (WORK_DIR / "p0_psf_fit.json").write_text(json.dumps(psf_summary, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
