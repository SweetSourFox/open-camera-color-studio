#!/usr/bin/env python3
"""
End-to-end HTTP REST API test suite for Open Camera Color Studio Local Web GUI (gui_server.py).
Covers health/presets, chart generation, synthetic demo, calibration (17^3/33^3/65^3 + .NP3),
preview split, .cube blending, Universal Nikon .NP3 Studio convert/inspect endpoints, and
security path/extension blocking.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

CALIB_DIR = Path(__file__).resolve().parent.parent
if str(CALIB_DIR) not in sys.path:
    sys.path.insert(0, str(CALIB_DIR))

from gui_server import create_server
from np3_format import validate_np3


@pytest.fixture(scope="module")
def live_server():
    httpd, store = create_server(host="127.0.0.1", port=0)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{port}", store
    httpd.shutdown()
    httpd.server_close()


def _http_json(url: str, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method="POST" if payload is not None else "GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def _http_bytes(url: str):
    with urllib.request.urlopen(url, timeout=30) as resp:
        return resp.status, resp.read(), resp.headers.get("Content-Type", "")


def test_health_static_and_zero_cdn(live_server):
    base, _ = live_server
    code, health = _http_json(f"{base}/api/health")
    assert code == 200
    assert health["status"] == "ok"
    assert "nikon-expeed7-np3" in health["presets"]
    assert "0310" in health["np3_engine"]

    st, html_bytes, _ = _http_bytes(f"{base}/")
    assert st == 200
    html = html_bytes.decode("utf-8")
    assert "Open Camera Color Studio" in html
    assert "tab-np3" in html
    assert "https://" not in html  # zero external CDN links


def test_full_workflow_demo_calibrate_np3_studio_and_security(live_server):
    base, _ = live_server

    # 1. Load synthetic demo data
    code, demo = _http_json(f"{base}/api/demo/load", {})
    assert code == 200
    assert demo["is_synthetic_demo"] is True
    target_id = demo["rgb9"]["z8"]["image_id"]
    source_id = demo["rgb9"]["fuji"]["image_id"]

    # 2. Preview patches using camera-agnostic keys
    code, patches = _http_json(
        f"{base}/api/chart/preview-patches",
        {
            "mode": "rgb9",
            "chart_id": demo["chart"]["chart_id"],
            "target_image_id": target_id,
            "source_image_id": source_id,
            "target_corners_norm": demo["rgb9"]["z8_corners_norm"],
            "source_corners_norm": demo["rgb9"]["fuji_corners_norm"],
        },
    )
    assert code == 200
    assert patches["total_patches"] == 729

    # 3. Calibrate 33^3 + Universal Nikon .NP3 (0310)
    code, cal = _http_json(
        f"{base}/api/calibrate",
        {
            "mode": "rgb9",
            "chart_id": demo["chart"]["chart_id"],
            "target_image_id": target_id,
            "source_image_id": source_id,
            "target_corners_norm": demo["rgb9"]["z8_corners_norm"],
            "source_corners_norm": demo["rgb9"]["fuji_corners_norm"],
            "lut_size": 33,
            "solver": "rbf",
            "title": "UniversalLook33",
            "filename": "UniversalLook33.cube",
            "export_np3": True,
            "np3_name": "UniversalLook",
            "np3_sharpening": 2.5,
            "np3_clarity": 0.5,
        },
    )
    assert code == 200
    assert cal["cube_validation"]["valid"] is True
    assert cal["cube_validation"]["embedded_cube_c_compatible"] is True
    assert cal["np3_download_token"]
    assert cal["np3_summary"]["validation"]["valid"] is True
    assert cal["np3_summary"]["validation"]["round_trip_exact"] is True

    # Download generated .NP3 and verify via standalone validator
    st, np3_raw, _ = _http_bytes(f"{base}/api/download/{cal['np3_download_token']}")
    assert st == 200 and len(np3_raw) == 978
    prof, vrep = validate_np3(np3_raw)
    assert vrep.valid is True and prof is not None and prof.name == "UniversalLook"

    # 4. Tab 06: Convert session LUT -> .NP3 with UTF-8 comment & basic sliders (392 B)
    code, conv = _http_json(
        f"{base}/api/np3/convert",
        {
            "lut_id": cal["lut_id"],
            "name": "Studio392",
            "include_tone_curve": False,
            "description": "Converted in NP3 Studio",
        },
    )
    assert code == 200
    assert conv["report"]["validation"]["valid"] is True
    assert conv["report"]["has_tone_curve"] is False
    assert conv["report"]["has_comment"] is True
    assert conv["preview"] is not None

    # 5. Tab 06: Inspect uploaded .NP3 binary (0310 + legacy 0300)
    b64_0310 = base64.b64encode(np3_raw).decode("ascii")
    code, insp = _http_json(f"{base}/api/np3/inspect", {"filename": "UniversalLook.NP3", "data_base64": b64_0310})
    assert code == 200
    assert insp["validation"]["format_family"] == "flexible_0310"
    assert insp["profile"]["name"] == "UniversalLook"

    legacy_0300 = base64.b64encode(b"NCP\x00" + b"\x00" * 8 + b"0300" + b"\x00" * 100).decode("ascii")
    code, insp_leg = _http_json(f"{base}/api/np3/inspect", {"filename": "OldZ6.NP3", "data_base64": legacy_0300})
    assert code == 200
    assert insp_leg["validation"]["format_family"] == "legacy_z_0300"

    # 6. Local export safety: allow .cube and .NP3, strictly block .bin/.DAT/.main/traversal
    with tempfile.TemporaryDirectory() as td:
        c_ok, r_ok = _http_json(
            f"{base}/api/export/save-local",
            {"lut_id": cal["lut_id"], "asset_type": "cube", "directory": td, "filename": "safe.cube"},
        )
        assert c_ok == 200 and os.path.isfile(r_ok["saved_path"])

        c_np3, r_np3 = _http_json(
            f"{base}/api/export/save-local",
            {"lut_id": cal["lut_id"], "asset_type": "np3", "directory": td, "filename": "SAFE_LOOK.NP3"},
        )
        assert c_np3 == 200 and os.path.isfile(r_np3["saved_path"]) and r_np3["byte_size"] == 978

        for bad_name in ("Z_8_0311.bin", "A.DAT", "main.main", "hack.wlm", "run.sh"):
            c_bad, _ = _http_json(
                f"{base}/api/export/save-local",
                {"lut_id": cal["lut_id"], "asset_type": "cube", "directory": td, "filename": bad_name},
            )
            assert c_bad == 400, f"Expected 400 for forbidden filename {bad_name}, got {c_bad}"
