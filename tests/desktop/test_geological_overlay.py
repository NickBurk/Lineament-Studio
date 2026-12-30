"""A geological map retains its colors and registration in the project view."""

import json
import struct
from pathlib import Path

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent, QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog
from pyogrio.raw import write as write_vector
from rasterio.enums import ColorInterp
from rasterio.transform import Affine
from rasterio.warp import transform

from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.gis.geological_faults import read_fault_traces
from lineament_core.infrastructure.gis.geological_raster import (
    inspect_geological_raster,
)
from lineament_core.infrastructure.gis.osm_context import export_osm_context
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


def _write_native_faults(path, coordinates, *, crs="EPSG:3857", layer="faults"):
    flat = [value for point in coordinates for value in point]
    line = struct.pack(f"<BII{len(flat)}d", 1, 2, len(coordinates), *flat)
    geometry = np.array([struct.pack("<BII", 1, 5, 1) + line], dtype=object)
    write_vector(
        path,
        geometry,
        [],
        [],
        driver="ESRI Shapefile" if path.suffix == ".shp" else "GPKG",
        layer=layer if path.suffix == ".gpkg" else None,
        geometry_type="MultiLineString",
        crs=crs,
    )


@pytest.mark.parametrize("fault_extension", ("geojson", "gpkg", "shp"))
def test_desktop_attaches_external_map_without_changing_project(
    tmp_path, monkeypatch, fault_extension
):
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
        assert window.statusBar().currentMessage() == window.text["completed"]
        assert window.layers.topLevelItemCount() == 2
        assert (
            window.layers.topLevelItem(1).text(0) == "Геологическая карта: геология.tif"
        )
        assert controller.map._layers[1].kind == "geology_raster"
        assert controller.map._items[1].opacity() == 0.55
        faults = tmp_path / f"разломы.{fault_extension}"
        coordinates = [
            TRANSFORM @ (2, 2),
            TRANSFORM @ (4, 3),
            TRANSFORM @ (6, 5),
        ]
        x, y = zip(*coordinates, strict=True)
        lon, lat = transform("EPSG:32633", "EPSG:4326", x, y)
        if fault_extension != "geojson":
            east, north = transform("EPSG:32633", "EPSG:3857", x, y)
            _write_native_faults(faults, tuple(zip(east, north, strict=True)))
            _, declared_crs, traces = read_fault_traces(faults)
            assert declared_crs.to_epsg() == 3857
            np.testing.assert_array_equal(traces[0][0], (east[0], north[0]))
        else:
            _write_faults(
                faults,
                {
                    "type": "MultiLineString",
                    "coordinates": [list(zip(lon, lat, strict=True))],
                },
            )
        component_paths = [faults]
        if fault_extension == "shp":
            component_paths += [
                faults.with_suffix(ext) for ext in (".shx", ".dbf", ".prj", ".cpg")
            ]
        source_bytes = {p: p.read_bytes() for p in component_paths}
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (str(faults), "")
        )
        window.actions["geology_raster"].trigger()
        _wait(window)
        assert window.statusBar().currentMessage() == window.text["completed"]
        assert window.layers.topLevelItemCount() == 3
        assert (
            window.layers.topLevelItem(2).text(0)
            == f"Геологические разломы: разломы.{fault_extension}"
        )
        assert controller.map._layers[2].kind == "geology_faults"
        for _ in range(250):
            if not controller.map._items[2].path().isEmpty():
                break
            QTest.qWait(20)
        rendered = controller.map._items[2].path()
        ends = [
            (rendered.elementAt(i).x, rendered.elementAt(i).y)
            for i in range(rendered.elementCount())
        ]
        np.testing.assert_allclose(ends, [(2, 2), (4, 3), (4, 3), (6, 5)], atol=1e-6)
        assert {p: p.read_bytes() for p in component_paths} == source_bytes
        window.layers.topLevelItem(2).setCheckState(0, Qt.CheckState.Unchecked)
        assert not controller.map._items[2].isVisible()
        osm_source = tmp_path / "roads.geojson"
        osm_source.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "properties": {"highway": "service"},
                            "geometry": {
                                "type": "LineString",
                                "coordinates": list(zip(lon[:2], lat[:2], strict=True)),
                            },
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        osm_path = tmp_path / "osm.geojson"
        export_osm_context(
            osm_source,
            osm_path,
            source_label="Test extract",
            acquisition_date="2026-01-01",
            categories=("roads",),
        )
        controller.open_osm_context(osm_path)
        _wait(window)
        assert window.statusBar().currentMessage() == window.text["completed"]
        assert [layer.kind for layer in controller.map._layers[1:]] == [
            "geology_raster",
            "geology_faults",
            "osm_context",
        ]
        for _ in range(250):
            if not controller.map._items[3].path().isEmpty():
                break
            QTest.qWait(20)
        rendered = controller.map._items[3].path()
        ends = [
            (rendered.elementAt(i).x, rendered.elementAt(i).y)
            for i in range(rendered.elementCount())
        ]
        np.testing.assert_allclose(ends, [(2, 2), (4, 3)], atol=1e-6)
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


@pytest.mark.parametrize("target_crs", ("EPSG:32633", "EPSG:4326"))
def test_geological_preview_preserves_both_explicit_mask_and_nodata(
    tmp_path, target_crs
):
    from rasterio.warp import calculate_default_transform

    dem = tmp_path / "dem.tif"
    source = tmp_path / "masked-map.tif"
    values = np.ones((1, 8, 8), dtype="uint8")
    values[0, 1:3, 1:3] = 0
    mask = np.full((8, 8), 255, dtype="uint8")
    mask[5:7, 5:7] = 0
    _write(source, values, nodata=0, palette={1: (220, 30, 14, 255)})
    with rasterio.open(source, "r+") as dataset:
        dataset.write_mask(mask)
        target, width, height = calculate_default_transform(
            dataset.crs, target_crs, dataset.width, dataset.height, *dataset.bounds
        )
    _write(
        dem,
        np.ones((1, height, width), dtype="float32"),
        affine=target,
        crs=target_crs,
    )
    ((raw, width, height, _),) = _render(
        (RasterLayer(source, "geology_raster"),),
        _grid(dem),
        QRectF(0, 0, width, height),
        (width, height),
    )
    rgba = np.frombuffer(raw, dtype="uint8").reshape(height, width, 4)
    from rasterio.warp import transform

    projected = [
        target @ (column + 0.5, row + 0.5)
        for row in range(height)
        for column in range(width)
    ]
    xs, ys = zip(*projected, strict=True)
    source_x, source_y = transform(target_crs, "EPSG:32633", xs, ys)
    source_pixels = [
        (~TRANSFORM) @ point for point in zip(source_x, source_y, strict=True)
    ]
    checked = set()
    for alpha, (column, row) in zip(rgba[..., 3].ravel(), source_pixels, strict=True):
        # This fixture avoids the ambiguity of an equal-distance nearest sample.
        column, row = int(np.floor(column)), int(np.floor(row))
        if not (0 <= column < 8 and 0 <= row < 8):
            continue
        if not values[0, row, column]:
            checked.add("nodata")
            assert alpha == 0
        elif not mask[row, column]:
            checked.add("mask")
            assert alpha == 0
        else:
            checked.add("valid")
            assert alpha == 255
    assert checked == {"nodata", "mask", "valid"}


def test_rgba_geology_combines_alpha_internal_mask_and_nodata(tmp_path):
    source = tmp_path / "карта & маска.tif"
    dem = tmp_path / "dem.tif"
    bands = np.broadcast_to(
        np.array([220, 30, 14, 160], dtype="uint8")[:, None, None], (4, 6, 6)
    ).copy()
    bands[:3, 1, 1] = 0
    bands[3, 3, 3] = 0
    _write(
        source,
        bands,
        nodata=0,
        colors=(
            ColorInterp.red,
            ColorInterp.green,
            ColorInterp.blue,
            ColorInterp.alpha,
        ),
    )
    with rasterio.open(source, "r+") as dataset:
        mask = np.full((6, 6), 255, dtype="uint8")
        mask[2, 2] = 0
        dataset.write_mask(mask)
    _write(dem, np.ones((1, 8, 8), dtype="float32"))
    ((raw, width, height, _),) = _render(
        (RasterLayer(source, "geology_raster"),), _grid(dem), QRectF(0, 0, 8, 8), (8, 8)
    )
    pixels = np.frombuffer(raw, dtype="uint8").reshape(height, width, 4)
    assert pixels[0, 0].tolist() == [220, 30, 14, 160]
    assert (pixels[(1, 2, 3, 7), (1, 2, 3, 7)] == 0).all()


def _write_faults(path, geometry, **members):
    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {"type": "Feature", "geometry": geometry, "properties": {}}
                ],
                **members,
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    ("geometry", "members", "message"),
    [
        ({"type": "Point", "coordinates": [15, 50]}, {}, "must contain lines"),
        (
            {"type": "LineString", "coordinates": [[15, 50], [500000, 5500000]]},
            {},
            "position",
        ),
        (
            {"type": "LineString", "coordinates": [[179, 50], [-179, 50]]},
            {},
            "antimeridian",
        ),
        (
            {"type": "LineString", "coordinates": [[15, 50], [16, 51]]},
            {"crs": {}},
            "RFC 7946",
        ),
    ],
)
def test_fault_adapter_rejects_unsupported_geometry_or_crs(
    tmp_path, geometry, members, message
):
    path = tmp_path / "faults.geojson"
    _write_faults(path, geometry, **members)
    with pytest.raises(ValueError, match=message):
        read_fault_traces(path)


@pytest.mark.parametrize("invalid", ("crs", "sidecar", "layers", "header"))
def test_geological_geopackage_requires_one_standalone_georeferenced_layer(
    tmp_path, invalid
):
    path = tmp_path / "разломы.gpkg"
    points = ((0, 0), (1, 1))
    if invalid == "header":
        path.write_bytes(b"not-a-geopackage")
        message = "SQLite file header"
    else:
        _write_native_faults(
            path, points, crs=None if invalid == "crs" else "EPSG:3857"
        )
        message = "declared CRS"
        if invalid == "sidecar":
            path.with_name(path.name + "-wal").touch()
            message = "sidecars"
        elif invalid == "layers":
            _write_native_faults(path, points, layer="another")
            message = "one spatial layer"
    with pytest.raises(ValueError, match=message):
        read_fault_traces(path)


def test_geological_shapefile_requires_sidecars_and_header(tmp_path):
    path = tmp_path / "разломы.shp"
    _write_native_faults(path, ((0, 0), (1, 1)))
    projection = path.with_suffix(".prj")
    saved = projection.read_bytes()
    projection.unlink()
    with pytest.raises(ValueError, match=r"requires .shp, .shx, .dbf and .prj"):
        read_fault_traces(path)
    projection.write_bytes(saved)
    path.with_suffix(".shx").write_bytes(b"not-a-shapefile-index")
    with pytest.raises(ValueError, match="ESRI Shapefile header"):
        read_fault_traces(path)
