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
    assert "ref: 5b6bdcb2b94a160561b919ed29da0655de7d685f" in workflow
    assert pin["wheels"] == {
        "rasterio-1.4.4-cp311-cp311-win_amd64.whl": "0ab02dc5fb19cbfe000cdb2cabc85a122921f8267f24237485492b6e0f18a79f",
        "pyogrio-0.13.0-cp311-abi3-win_amd64.whl": "0df57663b056f555f614edfa54a4abb190bd2199e1767748d6afbfbf06ee8d57",
    }
