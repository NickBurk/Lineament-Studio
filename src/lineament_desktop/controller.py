"""Qt-thread coordinator for project storage and the installed JSONL Worker."""

import logging
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import UUID, uuid4

from PySide6.QtCore import QObject, QProcess, Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QMessageBox

from lineament_core.application import Job
from lineament_core.science import curvature, lrm, tpi
from lineament_core.domain import AlgorithmRef, ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data.exchange_jobs import (
    DATASET_EXPORT,
    EXCHANGES,
    OSM_CONTEXT,
    OSM_GEOPACKAGE,
    OSM_IMPORTS,
    OSM_ONLINE,
    OSM_PBF,
    REVIEW_EXPORT,
)
from lineament_core.infrastructure.gis.osm_context import ATTRIBUTION, read_osm_lines
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.science.detection import (
    DETECTORS,
    DIRECT_METHODS,
    METRIC_HOUGH_DESCRIPTORS,
    POST_DESCRIPTOR,
    SCALE_DESCRIPTOR,
    export_project_detection,
)
from lineament_core.science.statistics import export_project_statistics
from lineament_core.science.support_map import export_project_support
from lineament_core.science.ensemble import export_project_ensemble
from lineament_core.science.hillshade import (
    MULTIDIRECTIONAL_ID,
    MULTIDIRECTIONAL_VERSION,
)
from lineament_core.science.hillshade import VERSION as HILLSHADE_VERSION
from lineament_core.science.slope import VERSION as SLOPE_VERSION
from lineament_core.wire import Cancel, encode_command

from .map_canvas import MapCanvas, RasterLayer
from .osm_dialog import osm_settings
from .review_dialog import ReviewEntry, chip_settings, review_entry
from .workspace import LayerDisplay, ProjectWindow


def _project_operation(kind, root, source=None, mode=None):
    if kind == "osm_open":
        read_osm_lines(source)
        return source
    if kind == "new":
        project = Project.create(root)
    else:
        project = Project.open(root)
    try:
        if kind == "import":
            project.add_dem(source, mode)
        return project.snapshot()
    finally:
        project.close()


class ProjectController(QObject):
    """Bind user intents without running storage or raster work on the GUI thread."""

    def __init__(self, window: ProjectWindow, *, worker_command=None):
        super().__init__(window)
        self.window = window
        self.root: Path | None = None
        self.snapshot: dict | None = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="project-io")
        self._future = None
        self._osm_layers = []
        self._osm_output = None
        self._closing = False
        self._operation_context = None
        self._poll = QTimer(self)
        self._poll.setInterval(20)
        self._poll.timeout.connect(self._poll_operation)
        self._process: QProcess | None = None
        self._lifecycle: JobLifecycle | None = None
        self._job: Job | None = None
        self._buffer = bytearray()
        self._worker_command = worker_command or (
            sys.executable,
            "-m",
            "lineament_core.worker",
        )
        self.map = MapCanvas(window)
        self.map.preview_error.connect(window.show_problem)
        window.set_map_canvas(self.map)
        window.layers.itemChanged.connect(self._layer_changed)
        window.layers.currentItemChanged.connect(self._layer_selected)
        window.opacity.valueChanged.connect(self._opacity_changed)
        window.new_requested.connect(self._new_dialog)
        window.open_requested.connect(self._open_dialog)
        window.import_requested.connect(self._import_dialog)
        window.run_requested.connect(self._run_from_view)
        window.export_requested.connect(self._export_dialog)
        window.ensemble_requested.connect(self._ensemble_dialog)
        window.support_requested.connect(self._support_dialog)
        window.statistics_requested.connect(self._statistics_dialog)
        window.review_requested.connect(self._review_dialog)
        window.dataset_requested.connect(self._dataset_dialog)
        window.osm_import_requested.connect(self._osm_import_dialog)
        window.osm_open_requested.connect(self._osm_open_dialog)
        window.osm_online_requested.connect(self._osm_online_dialog)
        window.dem.currentIndexChanged.connect(self._refresh_ensemble_action)
        window.cancel_requested.connect(self.cancel)
        window.set_controller_ready(True)

    def new_project(self, root: str | Path) -> None:
        self._start("new", Path(root))

    def open_project(self, root: str | Path) -> None:
        self._start("open", Path(root))

    def import_dem(self, source: str | Path, mode: str) -> None:
        if self.root is None or mode not in ("reference", "copy"):
            raise ValueError("Open a project and select Reference or Copy")
        self._start("import", self.root, Path(source), mode)

    def _start(self, kind, root, source=None, mode=None):
        if self._process is not None or self.window._busy:
            raise RuntimeError("Another operation is active")
        self.window.show_busy(self.window.text[kind])
        self._operation_context = (kind, root)
        self._future = self._pool.submit(_project_operation, kind, root, source, mode)
        self._poll.start()

    def _poll_operation(self):
        if not self._future.done():
            return
        self._poll.stop()
        future = self._future
        self._future = None
        try:
            result = future.result()
        except Exception as exc:
            result = exc
        self._operation_finished(self._operation_context, result)

    def _operation_finished(self, context, result):
        kind, root = context
        self.window.finish_busy()
        if isinstance(result, Exception):
            logging.getLogger(__name__).exception(
                "Project %s failed", kind, exc_info=result
            )
            self.window.show_problem(str(result))
            return
        if kind == "osm_open":
            self._attach_osm(result)
            return
        if kind in {"export", "ensemble", "support", "statistics"}:
            return
        if self.root != root:
            self._osm_layers.clear()
        self.root = root
        self.snapshot = result
        self._render()

    def _render(self):
        snapshot = self.snapshot
        project = ProjectRef(UUID(snapshot["project_id"]))
        layers = []
        rasters = []
        self.window.dem.clear()
        for asset in snapshot["assets"]:
            info = asset["metadata"]
            layers.append(self._display(Path(asset["uri"]).name, info))
            path = Path(asset["uri"])
            rasters.append(
                RasterLayer(path if path.is_absolute() else self.root / path, "dem")
            )
            self.window.dem.addItem(Path(asset["uri"]).name, asset["asset_id"])
        for result in snapshot["results"]:
            info = result["provenance"]["output"]
            layers.append(
                self._display(self.window.text[result["provenance"]["algorithm"]], info)
            )
            rasters.append(
                RasterLayer(
                    self.root / result["path"], result["provenance"]["algorithm"]
                )
            )
        for path in self._osm_layers:
            layers.append(
                self._display(
                    f"OSM · {path.name} · {ATTRIBUTION}", {"crs": "EPSG:4326"}
                )
            )
            rasters.append(RasterLayer(path, "osm_context"))
        self.window.vector_selected = False
        self.window.show_project(project, self.root.name, tuple(layers))
        self.map.set_layers(
            tuple(rasters),
            grid_metadata=snapshot["assets"][0]["metadata"] if rasters else None,
        )

    def _refresh_ensemble_action(self):
        source_id = self.window.dem.currentData()
        self.window.ensemble_available = self.snapshot is not None and any(
            row["source_id"] == source_id
            and row["provenance"]["algorithm"] in DETECTORS
            for row in self.snapshot["results"]
        )
        self.window._update_actions()

    def export_ensemble(self, destination):
        if (
            not self.window.ensemble_available
            or self.window._busy
            or self._process is not None
        ):
            raise ValueError(self.window.text["ensemble"])
        self.window.show_busy(self.window.text["ensemble"])
        self._operation_context = ("ensemble", self.root)
        self._future = self._pool.submit(
            export_project_ensemble,
            self.root,
            self.window.dem.currentData(),
            destination,
            distance_m=self.window.ensemble_distance.value(),
        )
        self._poll.start()

    def _ensemble_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["ensemble"],
            "",
            "GeoJSON (*.geojson)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_ensemble(
                path if path.lower().endswith(".geojson") else path + ".geojson"
            )

    def export_support(self, destination):
        if (
            not self.window.ensemble_available
            or self.window._busy
            or self._process is not None
        ):
            raise ValueError(self.window.text["support"])
        sigma, cutoff = (
            self.window.support_sigma.value(),
            self.window.support_cutoff.value(),
        )
        if min(sigma, cutoff) <= 0:
            raise ValueError(self.window.text["support_required"])
        self.window.show_busy(self.window.text["support"])
        self._operation_context = ("support", self.root)
        self._future = self._pool.submit(
            export_project_support,
            self.root,
            self.window.dem.currentData(),
            destination,
            sigma_m=sigma,
            cutoff_m=cutoff,
        )
        self._poll.start()

    def _support_dialog(self):
        if (
            min(self.window.support_sigma.value(), self.window.support_cutoff.value())
            <= 0
        ):
            self.window.show_problem(self.window.text["support_required"])
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["support"],
            "",
            "ZIP (*.zip)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_support(
                path if path.lower().endswith(".zip") else path + ".zip"
            )

    def export_statistics(self, destination):
        if (
            not self.window.ensemble_available
            or self.window._busy
            or self._process is not None
        ):
            raise ValueError(self.window.text["statistics"])
        self.window.show_busy(self.window.text["statistics"])
        self._operation_context = ("statistics", self.root)
        self._future = self._pool.submit(
            export_project_statistics,
            self.root,
            self.window.dem.currentData(),
            destination,
        )
        self._poll.start()

    def _statistics_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["statistics"],
            "",
            "ZIP (*.zip)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_statistics(
                path if path.lower().endswith(".zip") else path + ".zip"
            )

    def save_review(self, entry: ReviewEntry, destination):
        result_id = self._selected_vector()
        if result_id is None or self.window._busy or self._process is not None:
            raise ValueError(self.window.text["review_snapshot"])
        params = {
            "result_id": result_id,
            "candidate_id": entry.candidate_id,
            "status": entry.status.value,
            "title": entry.title,
            "reviewer_id": entry.reviewer_id,
            "notes": entry.notes,
            "field_check": entry.field_check,
        }
        self._run_exchange(REVIEW_EXPORT.algorithm, params, destination, entry.previous)

    def export_review_dataset(self, review, destination, *, size=256, stride=128):
        if self.root is None or self.window._busy or self._process is not None:
            raise ValueError(self.window.text["dataset_export"])
        self._run_exchange(
            DATASET_EXPORT.algorithm,
            {"size": size, "stride": stride},
            destination,
            review,
        )

    def import_osm_context(self, source, destination, parameters):
        if (
            self.root is None
            or self.window._busy
            or self._process is not None
            or not self.snapshot["assets"]
        ):
            raise ValueError(self.window.text["osm_import"])
        self._osm_output = Path(destination).absolute()
        descriptor = {".gpkg": OSM_GEOPACKAGE, ".pbf": OSM_PBF}.get(
            Path(source).suffix.casefold(), OSM_CONTEXT
        )
        self._run_exchange(
            descriptor.algorithm, parameters, destination, None, osm_source=source
        )

    def open_osm_context(self, path):
        if (
            self.root is None
            or self.window._busy
            or self._process is not None
            or not self.snapshot["assets"]
        ):
            raise ValueError(self.window.text["osm_open"])
        self._start("osm_open", self.root, Path(path).absolute())

    def _attach_osm(self, resolved):
        if resolved not in self._osm_layers:
            self._osm_layers.append(resolved)
            self._render()

    def _osm_import_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            self.window.text["osm_import"],
            "",
            "OpenStreetMap (*.geojson *.json *.gpkg *.pbf)",
        )
        if (
            not path
            or (
                parameters := osm_settings(
                    self.window, geopackage=Path(path).suffix.casefold() == ".gpkg"
                )
            )
            is None
        ):
            return
        if not parameters["source_label"] or not parameters["categories"]:
            self.window.show_problem(self.window.text["osm_required"])
            return
        destination, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["osm_import"],
            "",
            "GeoJSON (*.geojson)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if destination:
            self.import_osm_context(
                path,
                destination
                if destination.lower().endswith(".geojson")
                else destination + ".geojson",
                parameters,
            )

    def _osm_online_dialog(self):
        from lineament_core.infrastructure.gis.osm_context import plan_online_osm

        text = self.window.text
        settings = osm_settings(self.window, online=True)
        if settings is None:
            return
        try:
            categories = settings["categories"]
            bounds, _ = plan_online_osm(
                [float(value) for value in settings["bounds"]], categories
            )
        except (ValueError, KeyError):
            self.window.show_problem(text["osm_online_invalid"])
            return
        consent = QMessageBox.question(
            self.window,
            text["osm_online"],
            text["osm_online_consent"],
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if consent != QMessageBox.StandardButton.Yes:
            return
        destination, _ = QFileDialog.getSaveFileName(
            self.window,
            text["osm_online"],
            "",
            "GeoJSON (*.geojson)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if destination:
            if not destination.lower().endswith(".geojson"):
                destination += ".geojson"
            self._osm_output = Path(destination).absolute()
            self._run_exchange(
                OSM_ONLINE.algorithm,
                {"bounds": bounds, "categories": categories},
                destination,
                None,
            )

    def _osm_open_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window, self.window.text["osm_open"], "", "GeoJSON (*.geojson)"
        )
        if path:
            self.open_osm_context(path)

    def _run_exchange(
        self, algorithm, parameters, destination, review, *, osm_source=None
    ):
        job = Job(
            uuid4(),
            ProjectRef(UUID(self.snapshot["project_id"])),
            algorithm,
            {},
            parameters,
            "standard",
        )
        flags = ["--exchange-target", str(Path(destination).absolute())]
        if review is not None:
            flags.extend(("--review-snapshot", str(Path(review).absolute())))
        if osm_source is not None:
            flags.extend(("--osm-source", str(Path(osm_source).absolute())))
        self._start_job(job, exchange_args=flags)

    def _review_dialog(self):
        entry = review_entry(self.window)
        if entry is None:
            return
        if entry.previous is None and not entry.title:
            self.window.show_problem(self.window.text["review_title_required"])
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["review_snapshot"],
            "",
            "JSON (*.json)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.save_review(
                entry, path if path.lower().endswith(".json") else path + ".json"
            )

    def _dataset_dialog(self):
        source, _ = QFileDialog.getOpenFileName(
            self.window, self.window.text["review_previous"], "", "JSON (*.json)"
        )
        if not source or (settings := chip_settings(self.window)) is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["dataset_export"],
            "",
            "ZIP (*.zip)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_review_dataset(
                source,
                path if path.lower().endswith(".zip") else path + ".zip",
                size=settings[0],
                stride=settings[1],
            )

    def _layer_changed(self, item, column):
        index = self.window.layers.indexOfTopLevelItem(item)
        if index >= 0 and index < len(self.map._layers):
            self.map.set_visible(index, item.checkState(0) == Qt.CheckState.Checked)

    def _opacity_changed(self, value):
        item = self.window.layers.currentItem()
        if item is not None:
            index = self.window.layers.indexOfTopLevelItem(item)
            if 0 <= index < len(self.map._layers):
                self.map.set_opacity(index, value / 100)

    def _layer_selected(self, item, previous):
        self.window.vector_selected = self._selected_vector() is not None
        self.window._update_actions()
        if item is None:
            return
        index = self.window.layers.indexOfTopLevelItem(item)
        if 0 <= index < len(self.map._layers):
            self.window.opacity.blockSignals(True)
            self.window.opacity.setValue(round(self.map._layers[index].opacity * 100))
            self.window.opacity.blockSignals(False)

    def _selected_vector(self):
        if self.snapshot is None:
            return None
        item = self.window.layers.currentItem()
        if item is None:
            return None
        index = self.window.layers.indexOfTopLevelItem(item)
        offset = index - len(self.snapshot["assets"])
        results = self.snapshot["results"]
        if (
            0 <= offset < len(results)
            and results[offset]["provenance"]["algorithm"] in DETECTORS
        ):
            return results[offset]["id"]
        return None

    def export_selected(self, destination):
        result_id = self._selected_vector()
        if result_id is None or self.window._busy or self._process is not None:
            raise ValueError(self.window.text["export"])
        self.window.show_busy(self.window.text["export"])
        self._operation_context = ("export", self.root)
        self._future = self._pool.submit(
            export_project_detection, self.root, result_id, destination
        )
        self._poll.start()

    def _export_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["export"],
            "",
            "GeoJSON (*.geojson)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_selected(
                path if path.lower().endswith(".geojson") else path + ".geojson"
            )

    @staticmethod
    def _display(label, metadata):
        return LayerDisplay(
            label,
            metadata.get("crs"),
            metadata.get("horizontal_unit"),
            metadata.get("vertical_unit"),
            str(metadata.get("nodata")) if metadata.get("nodata") is not None else None,
            metadata.get("dtype"),
        )

    def run_selected(self) -> None:
        if (
            self.root is None
            or self.snapshot is None
            or self._process is not None
            or self.window._busy
        ):
            raise RuntimeError("No idle project")
        source_id = self.window.dem.currentData()
        if source_id is None:
            raise ValueError("Select a DEM")
        algorithm = self.window.algorithm.currentData()
        parameters = {
            "vertical_metres_per_unit": self.window.vertical_factor.value(),
            "tile": self.window.tile.value(),
        }
        if algorithm == "hillshade":
            parameters.update(
                azimuth=self.window.azimuth.value(),
                altitude=self.window.altitude.value(),
                z_factor=self.window.z_factor.value(),
            )
            version = HILLSHADE_VERSION
        elif algorithm == MULTIDIRECTIONAL_ID:
            parameters.update(
                altitude=self.window.altitude.value(),
                z_factor=self.window.z_factor.value(),
            )
            version = MULTIDIRECTIONAL_VERSION
        elif algorithm in DETECTORS:
            asset = next(
                item
                for item in self.snapshot["assets"]
                if item["asset_id"] == source_id
            )
            width, height = (asset["metadata"][key] for key in ("width", "height"))
            factor = (
                self.window.scale_factor.value()
                if algorithm == SCALE_DESCRIPTOR.algorithm.id
                else 0
            )
            if factor and (
                self.window.refine_lines.isChecked()
                or self.window.hough_length.value() > 0
            ):
                raise ValueError(self.window.text["scale_conflict"])
            if factor:
                width, height = width // factor, height // factor
            if not width or not height or width * height > 1_000_000:
                raise ValueError(self.window.text["detection_limit"])
            parameters = {
                "window": [0, 0, width, height],
                "canny": {"sigma": 1, "low": 20, "high": 60},
                "hough": {
                    "rho": 1,
                    "theta": math.pi / 180,
                    "votes": 20,
                    "min_length": 20,
                    "max_gap": 2,
                },
            }
            if algorithm == "log_hough":
                parameters.pop("canny")
                parameters["log"] = {"sigma": 1.2, "threshold": 0.02}
            if algorithm in DIRECT_METHODS:
                parameters.pop("canny")
                parameters.pop("hough")
                parameters[algorithm] = {"min_length": 20}
            version = DETECTORS[algorithm].algorithm.version
            if factor:
                parameters["scale_factor"] = factor
                version = SCALE_DESCRIPTOR.algorithm.version
            elif (
                algorithm == POST_DESCRIPTOR.algorithm.id
                and self.window.refine_lines.isChecked()
            ):
                parameters["postprocess"] = {
                    "minimum_length_m": self.window.hough_length.value(),
                    "duplicate_tolerance_m": 0.15,
                    "merge_gap_m": 0.2,
                    "perpendicular_tolerance_m": 0.1,
                    "axial_tolerance_deg": 8,
                }
                version = POST_DESCRIPTOR.algorithm.version
            elif (
                algorithm in METRIC_HOUGH_DESCRIPTORS
                and self.window.hough_length.value() > 0
            ):
                parameters["hough"]["min_length_m"] = self.window.hough_length.value()
                version = METRIC_HOUGH_DESCRIPTORS[algorithm].algorithm.version
        elif algorithm in {"slope", curvature.ALGORITHM, tpi.ALGORITHM, lrm.ALGORITHM}:
            declared = self.window.vertical_unit.text().strip()
            if declared:
                parameters["vertical_unit"] = declared
            version = SLOPE_VERSION if algorithm == "slope" else curvature.VERSION
            if algorithm in {tpi.ALGORITHM, lrm.ALGORITHM}:
                radius = self.window.tpi_radius.value()
                if radius <= 0:
                    raise ValueError(self.window.text["tpi_radius_required"])
                parameters["radius_m"] = radius
                version = tpi.VERSION if algorithm == tpi.ALGORITHM else lrm.VERSION
        else:
            raise ValueError("Unknown algorithm")
        job = Job(
            uuid4(),
            ProjectRef(UUID(self.snapshot["project_id"])),
            AlgorithmRef(algorithm, version),
            {"source": SourceAssetRef(UUID(source_id))},
            parameters,
            "standard",
        )
        self._start_job(job)

    def _start_job(self, job: Job, *, exchange_args=()):
        self._lifecycle = JobLifecycle(job)
        self._job = job
        self._buffer.clear()
        process = QProcess(self)
        self._process = process
        process.readyReadStandardOutput.connect(self._read_events)
        process.started.connect(lambda: process.write(encode_command(job)))
        process.errorOccurred.connect(self._process_error)
        process.finished.connect(self._process_finished)
        program, *args = self._worker_command
        process.setProgram(str(program))
        process.setArguments([*map(str, args), str(self.root), *exchange_args])
        self.window.show_busy(self.window.text["starting_worker"])
        process.start()

    def _run_from_view(self):
        try:
            self.run_selected()
        except (RuntimeError, ValueError) as exc:
            self.window.show_problem(str(exc))

    def _read_events(self):
        self._buffer.extend(self._process.readAllStandardOutput().data())
        while b"\n" in self._buffer:
            boundary = self._buffer.index(b"\n") + 1
            frame = bytes(self._buffer[:boundary])
            del self._buffer[:boundary]
            try:
                self._lifecycle.accept_frame(frame)
                self.window.show_job(self._lifecycle)
                if self._lifecycle.state in (
                    JobState.COMPLETED,
                    JobState.CANCELLED,
                    JobState.FAILED,
                ):
                    self._process.closeWriteChannel()
            except Exception as exc:
                self.window.show_problem(str(exc))
                self._process.kill()
                return

    def cancel(self):
        if self._process is not None and self._lifecycle is not None:
            self._process.write(encode_command(Cancel(self._job.id)))

    def _process_error(self, error):
        logging.getLogger(__name__).error("Worker process error: %s", error)
        if error == QProcess.ProcessError.FailedToStart:
            self._process.deleteLater()
            self._process = None
            self._osm_output = None
            self.window.show_transport_failure(
                self.window.text["worker_failed_start"], process_exited=True
            )
        else:
            self.window.show_problem(f"Worker process error: {error}")

    def _process_finished(self, returncode, status):
        stderr = bytes(self._process.readAllStandardError()).decode("utf-8", "replace")
        if stderr:
            logging.getLogger(__name__).error("Worker stderr: %s", stderr)
        self._read_events()
        process = self._process
        self._process = None
        process.deleteLater()
        osm_output, self._osm_output = self._osm_output, None
        try:
            if self._buffer:
                raise ValueError("Incomplete Worker frame")
            self._lifecycle.finish(returncode)
            if self._closing:
                return
            self.window.show_job(self._lifecycle, process_exited=True)
            if self._lifecycle.result is not None:
                if self._job.algorithm.id in EXCHANGES:
                    if (
                        any(
                            self._job.algorithm == entry.algorithm
                            for entry in (*OSM_IMPORTS, OSM_ONLINE)
                        )
                        and osm_output is not None
                    ):
                        self._attach_osm(osm_output)
                    self.window.statusBar().showMessage(
                        self.window.text["artifact_saved"]
                    )
                else:
                    self._start("open", self.root)
        except Exception as exc:
            self.window.show_transport_failure(str(exc), process_exited=True)

    def _new_dialog(self):
        path = QFileDialog.getSaveFileName(
            self.window, self.window.text["new"], "", "Project (*.lspx)"
        )[0]
        if path:
            location = Path(path)
            self.new_project(location.parent / location.stem)

    def _open_dialog(self):
        path = QFileDialog.getOpenFileName(
            self.window, self.window.text["open"], "", "Project (*.lspx)"
        )[0]
        if path:
            self.open_project(Path(path).parent)

    def _import_dialog(self):
        path = QFileDialog.getOpenFileName(
            self.window, self.window.text["import"], "", "GeoTIFF (*.tif *.tiff)"
        )[0]
        if not path:
            return
        choice = QMessageBox.question(
            self.window,
            self.window.text["import"],
            self.window.text["copy_question"],
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
        )
        if choice is not QMessageBox.StandardButton.Cancel:
            self.import_dem(
                path,
                "copy" if choice is QMessageBox.StandardButton.Yes else "reference",
            )

    def shutdown(self) -> None:
        """Reap the Worker and finish outstanding project IO before application exit."""
        self._closing = True
        self._poll.stop()
        if self._process is not None:
            if (
                self._lifecycle is not None
                and self._lifecycle.state is JobState.RUNNING
            ):
                self.cancel()
            self._process.closeWriteChannel()
            if not self._process.waitForFinished(5000):
                self._process.kill()
                self._process.waitForFinished(5000)
        self._pool.shutdown(wait=True, cancel_futures=False)
        self.map.shutdown()
