"""Check consistency of the private Windows input pins without private credentials."""

import json
from pathlib import Path


def test_private_gis_inputs_have_no_expiring_public_fallback():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/windows-dev-build.yml").read_text("utf-8")
    pin = json.loads((root / "packaging/windows-qualified-runtime.json").read_bytes())
    folder = f"gis-wheels/windows-x64/openssl-{pin['openssl_version']}/candidate-{pin['wheel_run_id']}"
    assert "sparse-checkout: |" in workflow
    assert f"/{folder}/*.whl" in workflow
    for name in ("native-inventory", "rasterio-evidence", "pyogrio-evidence"):
        assert f"/{folder}/{name}.zip" in workflow
    assert f"'--gis-evidence', 'private-inputs/{folder}'" in workflow
    assert f"'private-inputs/{folder}'" in workflow
    assert "actions/download-artifact@" not in workflow
    assert "github.event.repository.private" in workflow
    assert "ref: aee1c345263a53c9401edde43f03825cef1014ec" in workflow
    assert pin["wheels"] == {
        "rasterio-1.4.4-cp311-cp311-win_amd64.whl": "a42834d3ac15c9e1a972a0aa7d3b587535668cdb6b82b65d7bf06c09db765bd6",
        "pyogrio-0.13.0-cp311-abi3-win_amd64.whl": "0df57663b056f555f614edfa54a4abb190bd2199e1767748d6afbfbf06ee8d57",
    }
