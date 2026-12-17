"""Check consistency of the private Windows input pins without private credentials."""

import json
from pathlib import Path


def test_private_gis_inputs_have_no_expiring_public_fallback():
    root = Path(__file__).resolve().parents[1]
    workflow = (root / ".github/workflows/windows-dev-build.yml").read_text("utf-8")
    pin = json.loads((root / "packaging/windows-qualified-runtime.json").read_bytes())
    folder = f"gis-wheels/windows-x64/openssl-{pin['openssl_version']}/candidate-{pin['wheel_run_id']}"
    assert f"sparse-checkout: /{folder}/*.whl" in workflow
    assert f"'private-inputs/{folder}'" in workflow
    assert "actions/download-artifact@" not in workflow
    assert "github.event.repository.private" in workflow
    assert "ref: 5e7b2b39abecb44b9b47d8c883c14b789b4fda56" in workflow
    assert pin["wheels"] == {
        "rasterio-1.4.4-cp311-cp311-win_amd64.whl": "fbd8a649b3061c97cc87ff06a648dcb7a6c3b989d44cbf841812964cdf0cc5ed",
        "pyogrio-0.13.0-cp311-abi3-win_amd64.whl": "0df57663b056f555f614edfa54a4abb190bd2199e1767748d6afbfbf06ee8d57",
    }
