"""Emit the locked Python runtime distributions and declared license metadata."""

import argparse
import hashlib
import json
import platform
import re
import ssl
import sys
from io import BytesIO
from zipfile import ZipFile
from pathlib import Path, PureWindowsPath
from importlib.metadata import distributions

ML_RUNTIME = {"scikit-learn", "scipy", "threadpoolctl", "joblib", "cloudpickle"}
REQUIRED = {
    "numpy",
    "rasterio",
    "pyside6",
    "pyside6-addons",
    "pyside6-essentials",
    "shiboken6",
    "opencv-contrib-python-headless",
    "pyogrio",
} | ML_RUNTIME

NAMES = {
    "lineament-core",
    "numpy",
    "rasterio",
    "opencv-contrib-python-headless",
    "pyogrio",
    "packaging",
    "affine",
    "attrs",
    "certifi",
    "click",
    "click-plugins",
    "cligj",
    "pyparsing",
} | REQUIRED
_NOTICE_NAME = re.compile(
    r"^(?:LICENSE|LICENCE|COPYING|NOTICE|COPYRIGHT)(?:[-_.].*)?$", re.I
)
_MAX_NOTICE_BYTES = 2 * 1024**2
_MAX_TOTAL_BYTES = 32 * 1024**2


def _notice_entries(item):
    declared = set(item.metadata.get_all("License-File", []))
    root = Path(item.locate_file("")).resolve()
    for entry in item.files or ():
        parts = entry.parts
        if not parts or ".." in parts or entry.is_absolute():
            continue
        as_declared = (
            "/".join(parts[2:])
            if len(parts) > 2
            and parts[1] == "licenses"
            and parts[0].endswith(".dist-info")
            else ""
        )
        if not (as_declared and as_declared in declared) and not _NOTICE_NAME.fullmatch(
            entry.name
        ):
            continue
        if any(
            PureWindowsPath(part).is_reserved()
            or part.endswith((" ", "."))
            or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
            for part in parts
        ):
            raise ValueError(f"Unsafe installed notice path: {entry}")
        path = Path(item.locate_file(entry))
        if (
            path.is_symlink()
            or not path.resolve().is_relative_to(root)
            or not path.is_file()
        ):
            raise ValueError(
                f"Installed notice escapes distribution or is missing: {entry}"
            )
        yield str(entry), path


# Generated evidence from the reviewed private CCR-009 archive.
_GIS_ARCHIVES = {
    "native-inventory.zip": "36a4fd4dccc7fc6a052a6ac4e63404834b13e13c84c30023c2d39a54f7a23a9d",
    "pyogrio-evidence.zip": "ea03255426d77808c5211fa74a6a0e2947aad933ac403bfc6c13783c77a4ce94",
    "rasterio-evidence.zip": "28c746e63454a097081583e2da233f9a0878136f9e937fdbac349461dda7db77",
}


def _gis_archive(root, name):
    path = root / name
    with path.open("rb") as stream:
        data = stream.read(1024**2 + 1)
    if len(data) > 1024**2 or hashlib.sha256(data).hexdigest() != _GIS_ARCHIVES[name]:
        raise ValueError(f"Unverified GIS evidence: {name}")
    return ZipFile(BytesIO(data))


def _gis_notices(root):
    """Select only inventory-bound copyright files, never extract ZIP paths."""
    with _gis_archive(root, "native-inventory.zip") as inventory:
        for package in ("rasterio", "pyogrio"):
            report = json.loads(inventory.read(f"{package}/inventory.json"))
            with _gis_archive(root, f"{package}-evidence.zip") as evidence:
                if len(evidence.namelist()) != len(set(evidence.namelist())):
                    raise ValueError("Duplicate GIS archive path")
                notices = {}
                for entry in evidence.infolist():
                    parts = entry.filename.split("/")
                    if len(parts) < 2 or parts[-1] != "copyright":
                        continue
                    key = parts[-2]
                    if entry.file_size > _MAX_NOTICE_BYTES:
                        raise ValueError("Oversized GIS notice")
                    if key in notices:
                        # Pyogrio includes identical host and target SQLite notices.
                        if evidence.read(notices[key]) != evidence.read(entry):
                            raise ValueError("Ambiguous GIS notice")
                        continue
                    notices[key] = entry
                if "gdal" not in report["ports"]:
                    raise ValueError("Missing GDAL inventory")
                for name, port in sorted(report["ports"].items()):
                    if name == "boost-uninstall" and not port["notice"]:
                        # vcpkg internal uninstall helper, absent from the payload.
                        continue
                    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
                        raise ValueError("Invalid GIS port name")
                    if name not in notices:
                        raise ValueError(f"Missing GIS notice: {package}/{name}")
                    data = evidence.read(notices[name])
                    if hashlib.sha256(data).hexdigest() != port["notice"]:
                        raise ValueError(f"Invalid GIS notice: {package}/{name}")
                    yield f"vcpkg-{package}-{name}", port["version"], data


def collect_notices(
    runtime, destination, *, python_license, openssl_license=None, gis_evidence=None
):
    """Copy exact wheel, CPython and qualified OpenSSL notices."""
    destination = Path(destination)
    destination.mkdir()
    entries = []
    missing = []
    total = 0
    seen = set()

    def copy(name, version, relative, original):
        nonlocal total
        archive_name = f"{name}/{relative}"
        folded = archive_name.casefold()
        if folded in seen:
            raise ValueError(f"Windows notice filename collision: {archive_name}")
        seen.add(folded)
        if isinstance(original, bytes):
            data = original
        else:
            with original.open("rb") as stream:
                data = stream.read(_MAX_NOTICE_BYTES + 1)
        total += len(data)
        if (
            not data
            or b"\0" in data
            or len(data) > _MAX_NOTICE_BYTES
            or total > _MAX_TOTAL_BYTES
        ):
            raise ValueError(f"Invalid installed notice document: {archive_name}")
        output = destination / archive_name
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            stream.write(data)
        entries.append(
            {
                "component": name,
                "version": version,
                "path": archive_name,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )

    for name, item in sorted(runtime.items()):
        selected = sorted(_notice_entries(item))
        if not selected:
            missing.append(name)
        for relative, original in selected:
            copy(name, item.version, relative, original)
    if python_license.is_file():
        copy("cpython", platform.python_version(), "LICENSE.txt", python_license)
    else:
        missing.append("cpython")
    scope = "installed-wheel-and-cpython-notice-documents"
    if "pyside6" in runtime:
        qt = Path(__file__).resolve().parents[1] / "packaging/licenses/qt"
        for name in ("pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6"):
            if name not in runtime or runtime[name].version != "6.10.2":
                raise ValueError(f"Review Qt notices for changed distribution: {name}")
        for filename in ("GPL-3.0-only.txt", "LGPL-3.0-only.txt", "NOTICE.txt"):
            copy("qt", "6.10.2", filename, qt / filename)
        scope += "-and-qt-license-texts"
    if openssl_license is not None:
        copy("openssl", ssl.OPENSSL_VERSION.split()[1], "LICENSE.txt", openssl_license)
        scope += "-and-qualified-openssl"
    if gis_evidence is not None:
        for name, version, data in _gis_notices(gis_evidence):
            copy(name, version, "copyright.txt", data)
        scope += "-and-gis-build-ports"
    index = {
        "scope": scope,
        "packaged_files": entries,
        "components_without_notice_documents": sorted(missing),
    }
    (destination / "NOTICE_INDEX.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _runtime_distributions(installed):
    runtime = {}
    for item in installed:
        name = re.sub(r"[-_.]+", "-", item.metadata.get("Name", "")).lower()
        if name in NAMES:
            if name in runtime:
                raise ValueError(f"Duplicate installed distribution for {name}")
            runtime[name] = item
    if missing := REQUIRED - runtime.keys():
        raise ValueError(
            f"Missing runtime license metadata for: {', '.join(sorted(missing))}"
        )
    return runtime


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notices", type=Path)
    parser.add_argument("--openssl-license", type=Path)
    parser.add_argument("--gis-evidence", type=Path)
    options = parser.parse_args()
    runtime = _runtime_distributions(distributions())
    if options.notices is not None:
        collect_notices(
            runtime,
            options.notices,
            python_license=Path(sys.base_prefix) / "LICENSE.txt",
            openssl_license=options.openssl_license,
            gis_evidence=options.gis_evidence,
        )
    rows = []
    for name, item in sorted(runtime.items()):
        rows.append(
            {
                "name": name,
                "version": item.version,
                "license": item.metadata.get("License-Expression")
                or item.metadata.get("License")
                or "UNDECLARED",
                "classifiers": [
                    value
                    for value in (item.metadata.get_all("Classifier") or ())
                    if value.startswith("License ::")
                ],
            }
        )
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
