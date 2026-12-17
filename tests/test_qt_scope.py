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
