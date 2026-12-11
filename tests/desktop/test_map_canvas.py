"""Bounded map previews preserve masks and align distinct raster grids."""

import numpy as np
import rasterio
import time
from PySide6.QtCore import QRectF
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from rasterio.transform import Affine

from lineament_desktop.map_canvas import MapCanvas, RasterLayer, _grid, _render


def test_bounded_preview_nodata_and_affine_alignment(tmp_path):
    base = tmp_path / "base.tif"
    shifted = tmp_path / "shifted.tif"
    for path, transform, value in (
        (base, Affine(2, 0, 500000, 0, -2, 5500000), 20),
        (shifted, Affine(2, 0, 500002, 0, -2, 5500000), 60),
    ):
        with rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=8,
            height=8,
            count=1,
            crs="EPSG:32633",
            transform=transform,
            dtype="float32",
            nodata=-1,
        ) as dataset:
            values = np.full((8, 8), value, dtype="float32")
            values[0, 0] = -1
            dataset.write(values, 1)
    layers = (RasterLayer(base, "dem"), RasterLayer(shifted, "slope"))
    previews = _render(layers, _grid(base), QRectF(0, 0, 8, 8), (8, 8))
    assert len(previews) == 2
    for raw, width, height, window in previews:
        assert (width, height) == (8, 8)
        assert (window.col_off, window.row_off, window.width, window.height) == (
            0,
            0,
            8,
            8,
        )
        assert len(raw) == 4 * width * height
    first = np.frombuffer(previews[0][0], dtype="uint8").reshape(8, 8, 4)
    second = np.frombuffer(previews[1][0], dtype="uint8").reshape(8, 8, 4)
    assert first[0, 0, 3] == 0
    assert (
        second[:, 0, 3].max() == 0
    )  # shifted raster has no data in base's first column
    bounded = _render(layers, _grid(base), QRectF(0, 0, 8, 8), (4, 4))
    assert bounded[0][1:3] == (4, 4)
    light = tmp_path / "hillshade.tif"
    with rasterio.open(
        light,
        "w",
        driver="GTiff",
        width=8,
        height=8,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float32",
        nodata=-1,
    ) as dataset:
        dataset.write(np.full((8, 8), 0.5, dtype="float32"), 1)
    preview = _render(
        (RasterLayer(light, "hillshade"),), _grid(base), QRectF(0, 0, 8, 8), (8, 8)
    )[0]
    gray = np.frombuffer(preview[0], dtype="uint8").reshape(8, 8, 4)
    assert gray[4, 4, 0] in (127, 128)


def test_canvas_visibility_opacity_and_reopen(tmp_path):
    app = QApplication.instance() or QApplication([])
    source = tmp_path / "source.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=8,
        height=8,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float32",
    ) as dataset:
        dataset.write(np.ones((8, 8), dtype="float32"), 1)
    canvas = MapCanvas()
    try:
        canvas.set_layers((RasterLayer(source, "dem"),))
        deadline = time.monotonic() + 5
        while canvas._items[0].pixmap().isNull() and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(10)
        assert not canvas._items[0].pixmap().isNull()
        original = source.read_bytes()
        source.unlink()
        canvas.refresh()
        deadline = time.monotonic() + 5
        while not canvas._items[0].pixmap().isNull() and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(10)
        assert canvas._items[0].pixmap().isNull()
        source.write_bytes(original)
        canvas.refresh()
        deadline = time.monotonic() + 5
        while canvas._items[0].pixmap().isNull() and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(10)
        assert not canvas._items[0].pixmap().isNull()
        assert canvas.sceneRect().width() == 8
        canvas.set_opacity(0, 0.4)
        assert canvas._items[0].opacity() == 0.4
        canvas.set_visible(0, False)
        assert not canvas._items[0].isVisible()
        canvas.set_visible(0, True)
        assert canvas._items[0].isVisible()
        canvas.set_layers(())
        assert not canvas._items
        canvas.set_layers((RasterLayer(tmp_path / "missing.tif", "dem"),))
        assert not canvas._layers
        canvas.set_layers((RasterLayer(source, "dem"),))
        assert canvas.sceneRect().height() == 8
    finally:
        canvas.shutdown()
        assert canvas.close()
        canvas.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_dem_preview_ignores_extreme_nodata_without_numeric_warnings(tmp_path):
    base = tmp_path / "float64.tif"
    nodata = -np.finfo("float64").max
    values = np.tile([nodata, 10.0, 20.0, 30.0], (4, 1))
    with rasterio.open(
        base,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float64",
        nodata=nodata,
    ) as dataset:
        dataset.write(values, 1)

    with np.errstate(over="raise", invalid="raise"):
        preview = _render(
            (RasterLayer(base, "dem"),), _grid(base), QRectF(0, 0, 4, 4), (4, 4)
        )[0]

    rgba = np.frombuffer(preview[0], dtype="uint8").reshape(4, 4, 4)
    assert rgba[:, 0, :].max() == 0
    assert (rgba[:, 1:, 3] == 255).all()
    assert rgba[0, 1, 0] == 0 < rgba[0, 2, 0] < rgba[0, 3, 0] == 255
