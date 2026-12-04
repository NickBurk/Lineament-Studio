"""A geological map retains its colors and registration in the project view."""

from pathlib import Path

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent, QRectF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog
from rasterio.enums import ColorInterp
from rasterio.transform import Affine

from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.gis.geological_raster import (
    inspect_geological_raster,
)
from lineament_desktop.controller import ProjectController
from lineament_desktop.map_canvas import RasterLayer, _grid, _render
from lineament_desktop.workspace import ProjectWindow

TRANSFORM = Affine(2, 0, 500000, 0, -2, 5500000)


def _write(
    path,
    data,
    *,
    affine=TRANSFORM,
    crs="EPSG:32633",
    nodata=None,
    colors=None,
    palette=None,
):
    rows, columns = data.shape[1:]
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=columns,
        height=rows,
        count=len(data),
        dtype=data.dtype,
        crs=crs,
        transform=affine,
        nodata=nodata,
    ) as dataset:
        dataset.write(data)
        if len(data) == 1 and palette is None:
            dataset.set_band_unit(1, "m")
        if colors is not None:
            dataset.colorinterp = colors
        if palette is not None:
            dataset.write_colormap(1, palette)


def _wait(window):
    for _ in range(1500):
        if not window._busy:
            return
        QTest.qWait(20)
    raise AssertionError(window.statusBar().currentMessage())


@pytest.mark.parametrize("kind", ("palette", "rgb", "rgba"))
def test_geological_preview_preserves_source_colors_and_alignment(tmp_path, kind):
    dem = tmp_path / "dem.tif"
    source = tmp_path / "геология.tif"
    _write(dem, np.ones((1, 8, 8), dtype="float32"))
    shifted = TRANSFORM * Affine.translation(1, 0)
    if kind == "palette":
        values = np.ones((1, 6, 6), dtype="uint8")
        values[0, 0, 2] = 0
        _write(
            source, values, affine=shifted, nodata=0, palette={1: (220, 30, 14, 255)}
        )
    else:
        color = (220, 30, 14) + ((160,) if kind == "rgba" else ())
        data = np.broadcast_to(
            np.array(color, dtype="uint8")[:, None, None], (len(color), 6, 6)
        )
        _write(
            source,
            data,
            affine=shifted,
            colors=(ColorInterp.red, ColorInterp.green, ColorInterp.blue)
            + ((ColorInterp.alpha,) if kind == "rgba" else ()),
        )
    before = source.read_bytes()
    ((raw, width, height, _),) = _render(
        (RasterLayer(source, "geology_raster"),), _grid(dem), QRectF(0, 0, 8, 8), (8, 8)
    )
    rgba = np.frombuffer(raw, dtype="uint8").reshape(height, width, 4)
    assert (rgba[:, 0, 3] == 0).all()
    assert tuple(rgba[0, 1]) == (220, 30, 14, 160 if kind == "rgba" else 255)
    if kind == "palette":
        assert rgba[0, 3, 3] == 0
    assert source.read_bytes() == before


def test_geology_requires_georeferencing_and_self_contained_file(tmp_path):
    source = tmp_path / "bad.tif"
    data = np.ones((1, 4, 4), dtype="uint8")
    _write(source, data, crs=None, palette={1: (10, 20, 30, 255)})
    with pytest.raises(ValueError, match="known CRS"):
        inspect_geological_raster(source)
    source = tmp_path / "valid.tif"
    _write(source, data, palette={1: (10, 20, 30, 255)})
    Path(str(source) + ".aux.xml").write_text("<PAMDataset/>", encoding="utf-8")
    with pytest.raises(ValueError, match="sidecar|dependency"):
        inspect_geological_raster(source)


def test_desktop_attaches_external_map_without_changing_project(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    assert app
    source = tmp_path / "геология.tif"
    dem = tmp_path / "dem.tif"
    _write(dem, np.ones((1, 8, 8), dtype="float32"))
    _write(source, np.ones((1, 8, 8), dtype="uint8"), palette={1: (220, 30, 14, 255)})
    root = tmp_path / "project"
    project = Project.create(root)
    try:
        project.add_dem(dem, "copy")
    finally:
        project.close()
    original = (root / "project.lspx").read_bytes()
    window = ProjectWindow("ru")
    controller = ProjectController(window)
    try:
        controller.open_project(root)
        _wait(window)
        assert window.actions["geology_raster"].isEnabled()
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (str(source), "")
        )
        window.actions["geology_raster"].trigger()
        _wait(window)
        assert window.layers.topLevelItemCount() == 2
        assert (
            window.layers.topLevelItem(1).text(0) == "Геологическая карта: геология.tif"
        )
        assert controller.map._layers[1].kind == "geology_raster"
        assert controller.map._items[1].opacity() == 0.55
        assert (root / "project.lspx").read_bytes() == original
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)


def test_geological_map_reprojects_into_project_display_grid(tmp_path):
    dem = tmp_path / "project.tif"
    source = tmp_path / "geology-wgs84.tif"
    _write(dem, np.ones((1, 8, 8), dtype="float32"))
    _write(
        source,
        np.ones((1, 32, 32), dtype="uint8"),
        affine=Affine(0.0001, 0, 14.999, 0, -0.0001, 49.654),
        crs="EPSG:4326",
        palette={1: (120, 45, 205, 255)},
    )
    before = source.read_bytes()
    ((raw, width, height, _),) = _render(
        (RasterLayer(source, "geology_raster"),), _grid(dem), QRectF(0, 0, 8, 8), (8, 8)
    )
    rgba = np.frombuffer(raw, dtype="uint8").reshape(height, width, 4)
    assert np.all(rgba == [120, 45, 205, 255])
    assert source.read_bytes() == before
