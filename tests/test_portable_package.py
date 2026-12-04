import hashlib
import importlib.util
import json
from pathlib import Path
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
        manifest = archive.read("LineamentStudio/SHA256SUMS").decode().splitlines()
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
