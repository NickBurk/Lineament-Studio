"""Bounded preview canvas for project DEM and derived GeoTIFF layers."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import rasterio
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainterPath, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
)
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform as transform_points
from rasterio.windows import Window

from lineament_core.infrastructure.gis.geological_faults import read_fault_traces
from lineament_core.infrastructure.gis.geological_raster import render_geological_raster
from lineament_core.infrastructure.gis.osm_context import read_osm_lines
from lineament_core.infrastructure.gis.vector import read_candidate_lines
from lineament_core.science.detection import DETECTORS


@dataclass(frozen=True)
class RasterLayer:
    path: Path
    kind: str
    visible: bool = True
    opacity: float = 1.0


def _grid(path):
    with rasterio.open(path) as dataset:
        if dataset.crs is None:
            raise ValueError("Map preview requires a known CRS")
        return dataset.crs, dataset.transform, dataset.width, dataset.height


def _grid_from_metadata(metadata):
    if metadata.get("crs") is None:
        raise ValueError("Map preview requires a known CRS")
    return (
        rasterio.crs.CRS.from_wkt(metadata["crs"]),
        Affine(*metadata["transform"]),
        metadata["width"],
        metadata["height"],
    )


def _aligned_line_points(layer, crs, transform):
    if layer.kind == "geology_faults":
        _, source_crs, traces = read_fault_traces(layer.path)
    elif layer.kind == "osm_context":
        source_crs = "EPSG:4326"
        traces = read_osm_lines(layer.path)
    else:
        source_crs, candidates = read_candidate_lines(layer.path)
        traces = (geometry for geometry, _, _ in candidates)
    points = [point for trace in traces for point in trace]
    if not points:
        return points
    x, y = zip(*points, strict=True)
    if rasterio.crs.CRS.from_user_input(source_crs) != crs:
        with rasterio.Env(PROJ_NETWORK="OFF"):
            x, y = transform_points(source_crs, crs, x, y)
    inverse = ~transform
    aligned = [inverse @ point for point in zip(x, y, strict=True)]
    if layer.kind not in DETECTORS and not np.isfinite(aligned).all():
        raise ValueError("Vector traces cannot be aligned to the project grid")
    return aligned


def _render(layers, grid, rect, pixels):
    """Read only the visible reference window into capped RGBA previews."""
    crs, transform, width, height = grid
    left = max(0, int(rect.left()))
    top = max(0, int(rect.top()))
    right = min(width, int(np.ceil(rect.right())))
    bottom = min(height, int(np.ceil(rect.bottom())))
    if right <= left or bottom <= top:
        return None
    window = Window(left, top, right - left, bottom - top)
    preview_width = max(1, min(1024, pixels[0], right - left))
    preview_height = max(1, min(1024, pixels[1], bottom - top))
    output = []
    for layer in layers:
        if not layer.visible:
            output.append(None)
            continue
        if layer.kind == "geology_raster":
            try:
                rgba = render_geological_raster(
                    layer.path,
                    crs,
                    transform,
                    (width, height),
                    window,
                    (preview_width, preview_height),
                )
                output.append((rgba.tobytes(), preview_width, preview_height, window))
            except (OSError, ValueError, rasterio.errors.RasterioError) as error:
                output.append(error)
            continue
        if layer.kind in DETECTORS or layer.kind in {"geology_faults", "osm_context"}:
            try:
                output.append(_aligned_line_points(layer, crs, transform))
            except (OSError, ValueError, rasterio.errors.RasterioError) as error:
                if layer.kind in DETECTORS:
                    raise
                output.append(error)
            continue
        with rasterio.open(layer.path) as source:
            if source.crs is None:
                raise ValueError(f"Layer has no CRS: {layer.path}")
            with WarpedVRT(
                source,
                crs=crs,
                transform=transform,
                width=width,
                height=height,
                resampling=Resampling.bilinear,
            ) as aligned:
                samples = aligned.read(
                    1,
                    window=window,
                    out_shape=(preview_height, preview_width),
                    masked=True,
                    resampling=Resampling.bilinear,
                )
        valid = ~np.ma.getmaskarray(samples) & np.isfinite(samples.data)
        values = np.asarray(samples.data[valid], dtype="float64")
        gray = np.zeros(samples.shape, dtype="uint8")
        if layer.kind in {"hillshade", "multidirectional_hillshade"}:
            intensity = np.clip(values, 0, 1) * 255
        elif layer.kind == "slope":
            intensity = np.clip(values, 0, 90) * (255 / 90)
        elif values.size:
            # Leave headroom for percentile interpolation and subtraction.
            values *= 0.5
            low, high = np.percentile(values, (2, 98))
            intensity = (
                (np.clip(values, low, high) - low) / max(high - low, 5e-10)
            ) * 255
        else:
            intensity = values
        gray[valid] = intensity.astype("uint8")
        rgba = np.empty((*gray.shape, 4), dtype="uint8")
        rgba[..., :3] = gray[..., None]
        rgba[..., 3] = valid.astype("uint8") * 255
        output.append((rgba.tobytes(), preview_width, preview_height, window))
    return output


class MapCanvas(QGraphicsView):
    """Pan/zoom view that closes every raster handle after each bounded read."""

    preview_error = Signal(str)
    candidate_selected = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setScene(QGraphicsScene(self))
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(Qt.GlobalColor.darkGray)
        self._layers: tuple[RasterLayer, ...] = ()
        self._grid = None
        self._items: list[QGraphicsPixmapItem | QGraphicsPathItem] = []
        self._review_paths: np.ndarray | None = None
        self._review_layer: int | None = None
        self._selected_fid: int | None = None
        self._highlight = None
        self._generation = 0
        self._running = False
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="map-preview")
        self._future = None
        self._pending_generation = 0
        self._poll = QTimer(self)
        self._poll.setInterval(20)
        self._poll.timeout.connect(self._poll_render)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._request)
        self.horizontalScrollBar().valueChanged.connect(self.refresh)
        self.verticalScrollBar().valueChanged.connect(self.refresh)

    def set_layers(self, layers: tuple[RasterLayer, ...], grid_metadata=None) -> bool:
        """Return whether the grid was accepted. Preview pixels arrive later."""
        previous_grid = self._grid
        previous = self._layers[0].path if self._layers else None
        self._generation += 1
        self._layers = layers
        self._review_paths = None
        self.select_review_layer(None)
        self._highlight = None
        if not layers:
            self._grid = None
            self.scene().clear()
            self._items.clear()
            return True
        try:
            self._grid = (
                _grid_from_metadata(grid_metadata)
                if grid_metadata is not None
                else _grid(layers[0].path)
            )
        except (OSError, ValueError) as exc:
            self._layers = ()
            self._grid = None
            self.scene().clear()
            self._items.clear()
            self.preview_error.emit(str(exc))
            return False
        if layers[0].path != previous or self._grid != previous_grid:
            self.scene().setSceneRect(0, 0, self._grid[2], self._grid[3])
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
        self.scene().clear()
        self._items = []
        for layer in layers:
            if layer.kind in DETECTORS or layer.kind in {
                "geology_faults",
                "osm_context",
            }:
                item = QGraphicsPathItem()
                color = {
                    "geology_faults": Qt.GlobalColor.magenta,
                    "osm_context": Qt.GlobalColor.cyan,
                }.get(layer.kind, Qt.GlobalColor.yellow)
                pen = QPen(color)
                pen.setCosmetic(True)
                pen.setWidth(2)
                item.setPen(pen)
            else:
                item = QGraphicsPixmapItem()
            item.setOpacity(layer.opacity)
            item.setZValue(len(self._items))
            self.scene().addItem(item)
            self._items.append(item)
        self._highlight = QGraphicsPathItem()
        pen = QPen(Qt.GlobalColor.cyan)
        pen.setCosmetic(True)
        pen.setWidth(4)
        self._highlight.setPen(pen)
        self._highlight.setZValue(len(self._items))
        self.scene().addItem(self._highlight)
        self.refresh()
        return True

    def select_review_layer(self, index: int | None):
        if self._review_layer != index:
            self._review_layer = index
            self._review_paths = None
            self._set_candidate(None)
            if index is not None:
                self.refresh()

    def _set_candidate(self, fid: int | None):
        self._selected_fid = fid
        self._draw_highlight()
        self.candidate_selected.emit(fid)

    def _draw_highlight(self):
        if self._highlight is None:
            return
        path = QPainterPath()
        paths = self._review_paths
        if (
            self._selected_fid is not None
            and paths is not None
            and self._selected_fid <= len(paths)
        ):
            start, end = paths[self._selected_fid - 1]
            path.moveTo(*start)
            path.lineTo(*end)
        self._highlight.setPath(path)

    def set_visible(self, index: int, visible: bool):
        layer = self._layers[index]
        self._layers = (
            self._layers[:index]
            + (RasterLayer(layer.path, layer.kind, visible, layer.opacity),)
            + self._layers[index + 1 :]
        )
        self._items[index].setVisible(visible)
        if not visible and index == self._review_layer:
            self._set_candidate(None)
        if visible:
            self.refresh()

    def set_opacity(self, index: int, opacity: float):
        layer = self._layers[index]
        self._layers = (
            self._layers[:index]
            + (RasterLayer(layer.path, layer.kind, layer.visible, opacity),)
            + self._layers[index + 1 :]
        )
        self._items[index].setOpacity(opacity)

    def refresh(self):
        self._generation += 1
        if self._grid is not None:
            self._timer.start()

    def _request(self):
        if self._running or self._grid is None:
            return
        self._running = True
        rect = self.mapToScene(self.viewport().rect()).boundingRect()
        pixels = (max(1, self.viewport().width()), max(1, self.viewport().height()))
        self._pending_generation = self._generation
        self._future = self._pool.submit(
            _render, self._layers, self._grid, rect, pixels
        )
        self._poll.start()

    def _poll_render(self):
        if not self._future.done():
            return
        self._poll.stop()
        future = self._future
        self._future = None
        try:
            result = future.result()
        except Exception as exc:
            result = exc
        self._complete(self._pending_generation, result)

    def _complete(self, generation, result):
        self._running = False
        if generation != self._generation:
            self.refresh()
            return
        if isinstance(result, Exception):
            self._review_paths = None
            self._set_candidate(None)
            for item in self._items:
                if isinstance(item, QGraphicsPathItem):
                    item.setPath(QPainterPath())
                else:
                    item.setPixmap(QPixmap())
            self.preview_error.emit(str(result))
            return
        if result is None:
            return
        for index, (item, layer, preview) in enumerate(
            zip(self._items, self._layers, result, strict=True)
        ):
            if isinstance(preview, Exception):
                if isinstance(item, QGraphicsPathItem):
                    item.setPath(QPainterPath())
                else:
                    item.setPixmap(QPixmap())
                item.setVisible(False)
                self.preview_error.emit(str(preview))
                continue
            if preview is None:
                item.setVisible(False)
                continue
            item.setVisible(layer.visible)
            if isinstance(item, QGraphicsPathItem):
                path = QPainterPath()
                segments = np.asarray(preview, dtype="float64").reshape((-1, 2, 2))
                if index == self._review_layer:
                    segments.setflags(write=False)
                    self._review_paths = segments
                for start, end in segments:
                    path.moveTo(*start)
                    path.lineTo(*end)
                item.setPath(path)
                continue
            raw, width, height, window = preview
            image = QImage(raw, width, height, 4 * width, QImage.Format.Format_RGBA8888)
            item.setPixmap(QPixmap.fromImage(image.copy()))
            item.setTransform(
                QTransform(
                    window.width / width,
                    0,
                    0,
                    window.height / height,
                    window.col_off,
                    window.row_off,
                )
            )

        self._draw_highlight()

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.modifiers() == Qt.KeyboardModifier.ShiftModifier
            and self._review_layer is not None
        ):
            self._pick_candidate(event.position().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def _pick_candidate(self, point):
        index = self._review_layer
        paths = self._review_paths
        if paths is None or not len(paths) or not self._layers[index].visible:
            return
        scene = self.mapToScene(point)
        starts, ends = paths[:, 0], paths[:, 1]
        vectors = ends - starts
        offsets = np.array([scene.x(), scene.y()]) - starts
        squared_lengths = np.einsum("ij,ij->i", vectors, vectors)
        proportions = np.divide(
            np.einsum("ij,ij->i", offsets, vectors),
            squared_lengths,
            out=np.zeros_like(squared_lengths),
            where=squared_lengths > 0,
        )
        residuals = offsets - np.clip(proportions, 0, 1)[:, None] * vectors
        squared_distances = np.einsum("ij,ij->i", residuals, residuals)
        squared_distances[~np.isfinite(squared_distances)] = np.inf
        nearest = int(squared_distances.argmin())
        radius = 7 / self.viewportTransform().m11()
        # The candidate reader checks that GeoPackage FIDs are contiguous from 1.
        self._set_candidate(
            nearest + 1 if squared_distances[nearest] <= radius**2 else None
        )

    def wheelEvent(self, event):
        self.scale(
            1.25 if event.angleDelta().y() > 0 else 0.8,
            1.25 if event.angleDelta().y() > 0 else 0.8,
        )
        self.refresh()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refresh()

    def closeEvent(self, event):
        self._timer.stop()
        self._poll.stop()
        self.set_layers(())
        super().closeEvent(event)

    def shutdown(self):
        self._timer.stop()
        self._poll.stop()
        self._pool.shutdown(wait=True, cancel_futures=False)
        self.set_layers(())
