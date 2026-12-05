"""Adapter archives are identical across Git checkout newline conventions."""

import importlib.util
from pathlib import Path
from zipfile import ZipFile


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "package_qgis_plugin.py"
SPEC = importlib.util.spec_from_file_location("package_qgis_plugin", SCRIPT)
packager = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(packager)


def test_plugin_zip_normalizes_checkout_line_endings(tmp_path, monkeypatch):
    folder = tmp_path / "lineament_studio"
    folder.mkdir()
    monkeypatch.setattr(packager, "PLUGIN_ROOT", folder)
    content = "# Рельеф\nlineament = True\n"
    clean = tmp_path / "posix.zip"
    windows = tmp_path / "windows.zip"
    for newline, destination in (("\n", clean), ("\r\n", windows)):
        for name in packager.PLUGIN_FILES:
            (folder / name).write_bytes(content.replace("\n", newline).encode("utf-8"))
        (folder / "developer-notes.txt").write_text("excluded", encoding="utf-8")
        packager.package_plugin(destination)
    assert clean.read_bytes() == windows.read_bytes()
    with ZipFile(clean) as archive:
        assert archive.namelist() == [
            f"lineament_studio/{name}" for name in packager.PLUGIN_FILES
        ]
        for name in archive.namelist():
            assert archive.read(name) == content.encode("utf-8")
