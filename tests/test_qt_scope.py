from pathlib import Path
from runpy import run_path

import pytest

SCOPE = run_path(
    str(Path(__file__).resolve().parents[1] / "scripts" / "check_qt_scope.py")
)


def prepared(root):
    qt = root / "_internal" / "PySide6"
    qt.mkdir(parents=True)
    for name in SCOPE["REQUIRED"] | SCOPE["OPTIONAL"]:
        (qt / name).touch()
    return qt


def test_scope_only_selects_optional_qt_files(tmp_path):
    qt = prepared(tmp_path)
    keep = qt / "Qt6Network.dll"
    keep.touch()
    files = SCOPE["plan"](tmp_path, lambda _: ["qt6core.dll"])
    assert {file.name for file in files} == SCOPE["OPTIONAL"]
    assert keep.exists() and all(path.exists() for path in files)


@pytest.mark.parametrize("reason", ["missing", "blocked", "imported", "outside"])
def test_qt_gate_fails_before_exclusion(tmp_path, reason):
    qt = prepared(tmp_path)
    if reason == "missing":
        (qt / "qwindows.dll").unlink()
    if reason == "blocked":
        (qt / "Qt6WebEngineCore.dll").touch()
    if reason == "outside":
        (tmp_path / "qt6pdf.dll").touch()
    deps = ["qt6virtualkeyboard.dll"] if reason == "imported" else []
    with pytest.raises(ValueError):
        SCOPE["plan"](tmp_path, lambda _: deps)
    assert (qt / "qt6pdf.dll").exists()


def test_scope_limits_fixture_selection_to_staged_dependency_tests(tmp_path):
    prepared(tmp_path)
    base = tmp_path / "_internal"
    sample = base / "pyogrio/tests/fixtures/sample.osm.pbf"
    openml = base / "sklearn/datasets/tests/data/openml/example.arff.gz"
    keep = [
        base / "pyogrio/gdal_data/vcpkg.spdx.json",
        base / "sklearn/datasets/data/iris.csv",
        base / "other/tests/sample.osm.pbf",
        tmp_path / "THIRD_PARTY_NOTICES/license.txt",
    ]
    for path in [sample, openml, *keep]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    selected = SCOPE["plan"](tmp_path, lambda _: [])
    assert {sample, openml} <= set(selected)
    assert not set(keep).intersection(selected)
    assert all(path.is_file() for path in selected)


@pytest.mark.parametrize("name", ["driver.dll", "license.txt", "NOTICE.md", "data.whl"])
def test_scope_rejects_unexpected_fixture_payload_before_changes(tmp_path, name):
    qt = prepared(tmp_path)
    folder = tmp_path / "_internal" / "pyogrio" / "tests"
    folder.mkdir(parents=True)
    (folder / "test_core.py").touch()
    (folder / name).touch()
    with pytest.raises(ValueError, match="Unexpected test payload"):
        SCOPE["plan"](tmp_path, lambda _: [])
    assert (folder / "test_core.py").exists() and (qt / "qt6pdf.dll").exists()


def test_scope_does_not_follow_test_directory_links(tmp_path, monkeypatch):
    prepared(tmp_path)
    folder = tmp_path / "_internal" / "sklearn" / "datasets"
    folder.mkdir(parents=True)
    original = Path.lstat

    def fake_lstat(path):
        if path == folder:
            from types import SimpleNamespace

            return SimpleNamespace(st_mode=0o040755, st_file_attributes=0x400)
        return original(path)

    monkeypatch.setattr(Path, "lstat", fake_lstat)
    with pytest.raises(ValueError, match="Unexpected test directory"):
        SCOPE["plan"](tmp_path, lambda _: [])
