import hashlib
import importlib.util
import json
import shutil
from importlib.metadata import PathDistribution
from pathlib import Path
from runpy import run_path
from zipfile import ZipFile

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "package_portable.py"
SPEC = importlib.util.spec_from_file_location("package_portable", SCRIPT)
portable = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(portable)


@pytest.fixture
def candidate(tmp_path):
    base = tmp_path / "dist"
    native = base / "_internal"
    native.mkdir(parents=True)
    (native / "proj.db").write_bytes(b"synthetic database")
    (native / "python311.dll").write_bytes(b"synthetic runtime")
    exe = b"MZ" + bytes(58) + (64).to_bytes(4, "little") + b"PE\0\0\x64\x86"
    (base / "LineamentStudio.exe").write_bytes(exe)
    (base / "Qt данные.txt").write_text("bundle", encoding="utf-8")
    lock = tmp_path / "uv.lock"
    lock.write_text("test fixture", encoding="utf-8")
    return base, lock


def _package(candidate, destination, *, versions=None):
    base, lock = candidate
    return portable.create_portable(
        base,
        destination,
        inventory=[
            {"name": name, "version": "2.0.0", "license": "MIT"}
            for name in sorted(portable._REQUIRED)
        ],
        lockfile=lock,
        commit="1234567890abcdef" * 2 + "12345678",
        version="0.1.0",
        native_versions=versions,
    )


def test_portable_archives_have_stable_bytes_and_verifiable_checksums(
    candidate, tmp_path
):
    first = _package(candidate, tmp_path / "one")
    second = _package(candidate, tmp_path / "two")
    assert first.read_bytes() == second.read_bytes()
    outer = first.with_suffix(".zip.sha256").read_text().split()[0]
    assert outer == hashlib.sha256(first.read_bytes()).hexdigest()
    with ZipFile(first) as archive:
        guide = SCRIPT.parents[1] / "10_DELIVERY" / "USER_GUIDE_RU.md"
        assert archive.read("LineamentStudio/USER_GUIDE_RU.md") == guide.read_bytes()
        manifest = archive.read("LineamentStudio/SHA256SUMS").decode().splitlines()
        assert any(row.endswith("  USER_GUIDE_RU.md") for row in manifest)
        for row in manifest:
            digest, name = row.split("  ", 1)
            assert (
                hashlib.sha256(archive.read("LineamentStudio/" + name)).hexdigest()
                == digest
            )
        bom = json.loads(archive.read("LineamentStudio/SBOM.cdx.json"))
        assert bom["bomFormat"] == "CycloneDX"
        assert {
            item["name"] for item in bom["components"] if item["type"] == "library"
        } == portable._REQUIRED
        files = {
            item["name"]: item for item in bom["components"] if item["type"] == "file"
        }
        assert set(files) == {
            "LineamentStudio.exe",
            "_internal/python311.dll",
            "_internal/proj.db",
        }
        for name, item in files.items():
            checksum = hashlib.sha256(
                archive.read("LineamentStudio/" + name)
            ).hexdigest()
            assert item["hashes"] == [{"alg": "SHA-256", "content": checksum}]
            assert "version" not in item
        info = json.loads(archive.read("LineamentStudio/BUILD.json"))
        assert (
            info["uv_lock_sha256"]
            == hashlib.sha256(candidate[1].read_bytes()).hexdigest()
        )
    with pytest.raises(FileExistsError):
        _package(candidate, first.parent)


def test_portable_rejects_sensitive_names_and_non_x64(candidate, tmp_path):
    base, _ = candidate
    secret = base / ".env"
    secret.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="Unsafe name"):
        _package(candidate, tmp_path / "invalid")
    secret.unlink()
    image = base / "LineamentStudio.exe"
    image.write_bytes(image.read_bytes()[:-2] + b"\x4c\x01")
    with pytest.raises(ValueError, match="Windows x64"):
        _package(candidate, tmp_path / "invalid")
    assert not (tmp_path / "invalid").exists()


@pytest.mark.parametrize("name", ("BUILD.json", "bUiLd.JsOn", "SHA256SUMS"))
def test_portable_rejects_reserved_metadata_directories(candidate, tmp_path, name):
    base, _ = candidate
    conflict = base / name
    conflict.mkdir()
    (conflict / "child.dll").write_bytes(b"fixture")
    with pytest.raises(ValueError, match="portable metadata"):
        _package(candidate, tmp_path / "conflicting")
    assert not (tmp_path / "conflicting").exists()


def test_native_versions_are_bound_to_actual_archive_members(candidate, tmp_path):
    versions = {
        "LineamentStudio.exe": "",
        "_internal/python311.dll": "3.11.9",
        "_internal/proj.db": "",
    }
    target = _package(candidate, tmp_path / "known-versions", versions=versions)
    with ZipFile(target) as archive:
        bom = json.loads(archive.read("LineamentStudio/SBOM.cdx.json"))
        python = next(
            item
            for item in bom["components"]
            if item["name"] == "_internal/python311.dll"
        )
        assert python["version"] == "3.11.9"
    del versions["_internal/proj.db"]
    with pytest.raises(ValueError, match="does not match"):
        _package(candidate, tmp_path / "missing-file", versions=versions)
    assert not (tmp_path / "missing-file").exists()


LICENSES = run_path(
    str(Path(__file__).resolve().parents[1] / "scripts" / "collect_runtime_licenses.py")
)
COLLECT = LICENSES["collect_notices"]


def _wheel(tmp_path, name, evidence):
    root = tmp_path / "site"
    info = root / f"{name}-1.0.dist-info"
    notices = info / "licenses"
    notices.mkdir(parents=True)
    (info / "METADATA").write_text(
        f"Name: {name}\nVersion: 1.0\nLicense-File: ATTRIBUTION\n",
        encoding="utf-8",
    )
    (notices / "ATTRIBUTION").write_bytes(evidence)
    (info / "RECORD").write_text(
        f"{info.name}/licenses/ATTRIBUTION,,\n../LICENSE-OUTSIDE.txt,,\n",
        encoding="utf-8",
    )
    return PathDistribution(info)


def test_portable_embeds_exact_wheel_notices_and_checksums(candidate, tmp_path):
    base, _ = candidate
    evidence = "Example licence attribution.\n".encode()
    cpython = tmp_path / "LICENSE.txt"
    cpython.write_bytes(b"Python notice\n")
    openssl = (
        Path(__file__).resolve().parents[1] / "packaging/licenses/openssl/LICENSE.txt"
    )
    folder = base / "THIRD_PARTY_NOTICES"
    COLLECT(
        {"sample": _wheel(tmp_path, "sample", evidence)},
        folder,
        python_license=cpython,
        openssl_license=openssl,
    )
    archive_path = _package(candidate, tmp_path / "package")
    with ZipFile(archive_path) as archive:
        prefix = "LineamentStudio/THIRD_PARTY_NOTICES/"
        index = json.loads(archive.read(prefix + "NOTICE_INDEX.json"))
        assert index["components_without_notice_documents"] == []
        expected = {
            "sample": evidence,
            "cpython": cpython.read_bytes(),
            "openssl": openssl.read_bytes(),
        }
        assert {row["component"] for row in index["packaged_files"]} == expected.keys()
        for row in index["packaged_files"]:
            actual = archive.read(prefix + row["path"])
            assert actual == expected[row["component"]]
            assert row["sha256"] == hashlib.sha256(actual).hexdigest()


def test_runtime_notices_reject_binary_payload(tmp_path):
    with pytest.raises(ValueError, match="notice document"):
        COLLECT(
            {"fixture": _wheel(tmp_path, "fixture", b"MZ\0fixture")},
            tmp_path / "notices",
            python_license=tmp_path / "missing",
        )


def test_runtime_inventory_canonicalizes_and_requires_qt_distributions(tmp_path):
    required = LICENSES["REQUIRED"]
    names = {
        "pyside6-addons": "PySide6_Addons",
        "pyside6-essentials": "PySide6_Essentials",
    }
    installed = {
        name: _wheel(tmp_path, names.get(name, name), b"license fixture")
        for name in sorted(required)
    }
    runtime = LICENSES["_runtime_distributions"]
    assert runtime(installed.values()) == installed
    del installed["pyside6-essentials"]
    with pytest.raises(ValueError, match="pyside6-essentials"):
        runtime(installed.values())
    duplicate = _wheel(tmp_path, "PySide6-Addons", b"duplicate fixture")
    with pytest.raises(ValueError, match="Duplicate.*pyside6-addons"):
        runtime([*installed.values(), duplicate])


def test_installed_payload_matches_verified_portable(candidate, tmp_path):
    check = run_path(str(SCRIPT.with_name("check_installed_payload.py")))
    verify = check["verify_installation"]
    with ZipFile(_package(candidate, tmp_path / "output")) as archive:
        archive.extractall(tmp_path / "source")
    source = tmp_path / "source" / "LineamentStudio"
    installed = shutil.copytree(source, tmp_path / "Установленная программа")
    for suffix in (".exe", ".dat", ".msg"):
        (installed / ("unins000" + suffix)).write_bytes(b"generated")
    assert verify(source, installed) == sum(p.is_file() for p in source.rglob("*"))

    # Inno can embed messages, but the uninstall log must accompany the EXE.
    (installed / "unins000.msg").unlink()
    verify(source, installed)
    log = installed / "unins000.dat"
    log.unlink()
    with pytest.raises(ValueError, match="uninstall log"):
        verify(source, installed)
    (installed / "unins001.dat").write_bytes(b"other")
    with pytest.raises(ValueError, match="uninstall log"):
        verify(source, installed)
    (installed / "unins001.dat").unlink()
    for required in (log, installed / "unins000.exe"):
        required.write_bytes(b"")
        with pytest.raises(ValueError, match="Empty Inno"):
            verify(source, installed)
        required.write_bytes(b"generated")

    extra = installed / "_internal" / "unins000.exe"
    extra.write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Unexpected installed"):
        verify(source, installed)
    extra.unlink()
    path = installed / "Qt данные.txt"
    path.write_bytes(b"broken")
    with pytest.raises(ValueError, match="missing or changed"):
        verify(source, installed)
    path.unlink()
    with pytest.raises(ValueError, match="missing or changed"):
        verify(source, installed)
    (source / "Qt данные.txt").unlink()
    with pytest.raises(ValueError, match="manifest"):
        verify(source, installed)


def test_qt_notices_supplement_wheel_files_and_require_matching_versions(tmp_path):
    names = ("pyside6", "pyside6-addons", "pyside6-essentials", "shiboken6")
    runtime = {}
    for name in names:
        item = _wheel(tmp_path, name, b"wheel notice")
        metadata = item.locate_file(f"{name}-1.0.dist-info/METADATA")
        metadata.write_text(
            f"Name: {name}\nVersion: 6.10.2\nLicense-File: ATTRIBUTION\n",
            encoding="utf-8",
        )
        runtime[name] = item
    destination = tmp_path / "notices"
    COLLECT(runtime, destination, python_license=tmp_path / "missing")
    index = json.loads((destination / "NOTICE_INDEX.json").read_bytes())
    rows = index["packaged_files"]
    assert {row["component"] for row in rows} == {*names, "qt"}
    assert len(rows) == 7
    expected = {
        "GPL-3.0-only.txt": "94a9ed024d3859793618152ea559a168bbcbb5e2",
        "LGPL-3.0-only.txt": "65c5ca88a67c30becee01c5a8816d964b03862f9",
    }
    for row in rows:
        path = destination / row["path"]
        data = path.read_bytes()
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
        if path.name in expected:
            # Compare the Git object ID with the Qt v6.10.2 source tree.
            blob = f"blob {len(data)}\0".encode() + data
            oid = hashlib.sha1(blob, usedforsecurity=False).hexdigest()
            assert oid == expected.pop(path.name)
        elif row["component"] in names:
            assert data == b"wheel notice"
    assert not expected
    runtime.pop("shiboken6")
    with pytest.raises(ValueError, match="Review Qt notices"):
        COLLECT(runtime, tmp_path / "changed", python_license=tmp_path / "missing")


def _gis_fixture(root, monkeypatch, *, port="gdal", digest=None, second=None):
    text = b"GDAL license\n"
    report = {
        "ports": {
            port: {
                "notice": digest or hashlib.sha256(text).hexdigest(),
                "version": "3.10.3",
            },
            "boost-uninstall": {"notice": None},
        }
    }
    pins = LICENSES["_GIS_ARCHIVES"]
    with ZipFile(root / "native-inventory.zip", "w") as inventory:
        for package in ("rasterio", "pyogrio"):
            inventory.writestr(f"{package}/inventory.json", json.dumps(report))
            with ZipFile(root / f"{package}-evidence.zip", "w") as evidence:
                evidence.writestr(f"share/{port}/copyright", text)
                evidence.writestr("logs/build.log", "excluded")
                if second is not None:
                    evidence.writestr(f"host/share/{port}/copyright", second)
    for name in pins:
        value = hashlib.sha256((root / name).read_bytes()).hexdigest()
        monkeypatch.setitem(pins, name, value)


def test_native_notices_only_copy_inventory_bound_text(tmp_path, monkeypatch):
    _gis_fixture(tmp_path, monkeypatch)
    dest = tmp_path / "notices"
    COLLECT({}, dest, python_license=tmp_path / "missing", gis_evidence=tmp_path)
    index = json.loads((dest / "NOTICE_INDEX.json").read_bytes())
    rows = index["packaged_files"]
    assert {row["component"] for row in rows} == {
        "vcpkg-rasterio-gdal",
        "vcpkg-pyogrio-gdal",
    }
    for row in rows:
        data = (dest / row["path"]).read_bytes()
        assert data == b"GDAL license\n"
        assert hashlib.sha256(data).hexdigest() == row["sha256"]
    assert not list(dest.rglob("*.zip")) and not list(dest.rglob("*.log"))


@pytest.mark.parametrize("name", sorted(LICENSES["_GIS_ARCHIVES"]))
def test_native_archive_substitution_is_rejected(tmp_path, monkeypatch, name):
    _gis_fixture(tmp_path, monkeypatch)
    (tmp_path / name).write_bytes(b"substitution")
    with pytest.raises(ValueError, match="Unverified GIS evidence"):
        list(LICENSES["_gis_notices"](tmp_path))


def test_native_notice_substitution_is_rejected(tmp_path, monkeypatch):
    _gis_fixture(tmp_path, monkeypatch, digest="0" * 64)
    with pytest.raises(ValueError, match="Invalid GIS notice"):
        list(LICENSES["_gis_notices"](tmp_path))


def test_identical_gis_notices_at_distinct_paths_are_deduplicated(
    tmp_path, monkeypatch
):
    _gis_fixture(tmp_path, monkeypatch, second=b"GDAL license\n")
    assert len(list(LICENSES["_gis_notices"](tmp_path))) == 2


def test_conflicting_gis_notices_are_rejected(tmp_path, monkeypatch):
    _gis_fixture(tmp_path, monkeypatch, second=b"other text")
    with pytest.raises(ValueError, match="Ambiguous GIS notice"):
        list(LICENSES["_gis_notices"](tmp_path))
