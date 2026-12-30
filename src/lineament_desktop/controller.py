"""Qt-thread coordinator for project storage and the installed JSONL Worker."""

import json
import logging
import math
import sys
from collections import Counter, deque
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from uuid import UUID, uuid4

from PySide6.QtCore import QObject, QProcess, QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox

from lineament_core.application import Job
from lineament_core.science import curvature, lrm, tpi
from lineament_core.domain import AlgorithmRef, ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.project import (
    Project,
    RelinkConfirmationRequired,
)
from lineament_core.infrastructure.data.manifest import (
    CATALOG_SCHEMA,
    GLOBAL_SCHEMAS,
    GUARDED_SCHEMAS,
)
from lineament_core.infrastructure.data.artifact_catalog import (
    catalog_entries,
    model_provenance,
    register_model,
    register_review_history,
    select_review_revision,
)
from lineament_core.infrastructure.data.review_snapshot import (
    encode_review_snapshot,
    import_review_snapshot,
)
from lineament_core.review import ReviewStatus
from lineament_core.infrastructure.data.dataset_export import dataset_source
from lineament_core.infrastructure.data.consensus import confirmation_fingerprint
from lineament_core.infrastructure.data.exchange_jobs import (
    CLASSICAL_MODELS,
    CONSENSUS_EXPORT,
    CONSENSUS_PREVIEW,
    DATASET_EXPORT,
    EXCHANGES,
    GUARDED_DETECTION_EXPORT,
    GLOBAL_DETECTION_EXPORT,
    GLOBAL_DETECTION_RESULT,
    OSM_CONTEXT,
    OSM_GEOPACKAGE,
    OSM_IMPORTS,
    OSM_ONLINE,
    OSM_PBF,
    REVIEW_EXPORT,
    REVIEW_ADVICE,
    TUNING_PREVIEW,
    SCIENTIFIC_REPORT,
    SCIENTIFIC_REPORT_PDF,
    TRAIN_FOREST,
    STANDARD_ENSEMBLE,
)
from lineament_core.review import GeologicalAction
from lineament_core.infrastructure.gis.geological_faults import read_fault_traces
from lineament_core.infrastructure.gis.geological_raster import (
    inspect_geological_raster,
)
from lineament_core.infrastructure.gis.osm_context import ATTRIBUTION, read_osm_lines
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.science.detection import (
    DETECTORS,
    DIRECT_METHODS,
    MAX_WINDOW_PIXELS,
    MASKED_DESCRIPTOR,
    METRIC_HOUGH_DESCRIPTORS,
    POST_DESCRIPTOR,
    SCALE_DESCRIPTOR,
    export_project_detection,
)
from lineament_core.science.density import export_project_density
from lineament_core.science.nodes import export_project_nodes
from lineament_core.science.statistics import export_project_statistics
from lineament_core.science.support_map import export_project_support
from lineament_core.science.ensemble import export_project_ensemble
from lineament_core.science.ensemble_standard import ensemble_plan
from lineament_core.science.hillshade import (
    MULTIDIRECTIONAL_ID,
    MULTIDIRECTIONAL_VERSION,
)
from lineament_core.science.hillshade import VERSION as HILLSHADE_VERSION
from lineament_core.science.slope import VERSION as SLOPE_VERSION
from lineament_core.science.user_ranking import save_profile
from lineament_core.diagnostics import ErrorCode
from lineament_core.wire import MAX_FRAME_BYTES, Cancel, decode_event, encode_command

from .consensus_dialog import consensus_choices
from .detection_window import detection_window
from .map_canvas import MapCanvas, RasterLayer
from .review_advice_dialog import show_review_advice
from .tuning_dialog import show_tuning_preview
from .ranking_dialog import edit_rank_profile
from .osm_dialog import osm_settings
from .review_dialog import DatasetSnapshot, ReviewEntry, chip_settings, review_entry
from .workspace import GLOBAL_MIN_LENGTH_M, LayerDisplay, ProjectWindow

MAX_BATCH_SOURCES = 32


def _project_operation(kind, root, source=None, mode=None):
    if kind.startswith("catalog_"):
        with closing(Project.open(root)) as project:
            if kind == "catalog_add_review":
                return register_review_history(project, source)
            if kind == "catalog_add_model":
                return register_model(project, source, mode)
            if kind == "catalog_dataset":
                return catalog_entries(project, "review")
            if kind == "catalog_models":
                return catalog_entries(project, "model")
            if kind == "catalog_model_details":
                return model_provenance(project, source)
            raise ValueError("Unknown catalog operation")
    if kind == "geology_raster":
        return inspect_geological_raster(source)
    if kind == "geology_faults":
        path, crs, _ = read_fault_traces(source)
        return path, {
            "crs": crs.to_string(),
            "horizontal_unit": "degree" if crs.is_geographic else crs.linear_units,
        }
    backup = None
    if kind == "upgrade":
        migration = Project(root)
        try:
            backup = migration.migrate(confirmed=True)
        finally:
            migration.close()
    if kind == "osm_open":
        read_osm_lines(source)
        return source
    if kind == "new":
        project = Project.create(root)
    else:
        project = Project.open(root)
    try:
        changed_id = None
        if kind == "import":
            changed_id = project.add_dem(source, mode)
        elif kind == "relink":
            asset_id, expected = mode
            project.relink(
                asset_id,
                source,
                accept_changed=expected is not None,
                expected_checksum=expected.candidate_checksum if expected else None,
                expected_source_version=expected.source_version_id
                if expected
                else None,
            )
            changed_id = asset_id
        snapshot = project.snapshot()
        if kind in {"open", "upgrade"}:
            snapshot["_source_status"] = {
                asset["asset_id"]: project.source(asset["asset_id"])[1]
                for asset in snapshot["assets"]
            }
        elif changed_id is not None:
            snapshot["_source_status"] = {changed_id: project.source(changed_id)[1]}
        if backup is not None:
            snapshot["_upgrade_backup"] = str(backup)
        return snapshot
    finally:
        project.close()


def _stage_dataset_snapshot(root, source, staged):
    project = Project.open(root)
    try:
        if isinstance(source, tuple):
            review, _ = select_review_revision(project, *source)
            filename = f"{source[0]}-{source[1]}.json"
        else:
            review = import_review_snapshot(project, source)
            filename = source.name
        _, asset = dataset_source(project, review)
        metadata = asset["metadata"]
        with staged.open("xb") as stream:
            stream.write(encode_review_snapshot(review))
    finally:
        project.close()
    latest = {entry.candidate_id: entry for entry in review.decisions}
    statuses = {status: 0 for status in ReviewStatus}
    for entry in latest.values():
        statuses[entry.status] += 1
    return DatasetSnapshot(
        filename,
        review.title,
        len(review.decisions),
        statuses,
        sum(entry.needs_field_check for entry in latest.values()),
        metadata["width"],
        metadata["height"],
    )


class ProjectController(QObject):
    """Bind user intents without running storage or raster work on the GUI thread."""

    def __init__(self, window: ProjectWindow, *, worker_command=None):
        super().__init__(window)
        self.window = window
        self.root: Path | None = None
        self.snapshot: dict | None = None
        self._geology_layers = {}
        self._source_status = {}
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="project-io")
        self._future = None
        self._tuning_report = None
        self._review_advice_report = None
        self._osm_layers = []
        self._osm_output = None
        self._consensus_preview = None
        self._dataset_snapshot = None
        self._closing = False
        self._operation_context = None
        self._poll = QTimer(self)
        self._poll.setInterval(20)
        self._poll.timeout.connect(self._poll_operation)
        self._process: QProcess | None = None
        self._lifecycle: JobLifecycle | None = None
        self._job: Job | None = None
        self._last_ensemble = None
        self._ensemble_timer = None
        self._batch_pending: deque[Job] = deque()
        self._batch_total = 0
        self._batch_completed = 0
        self._batch_stop = False
        self._buffer = bytearray()
        self._worker_command = worker_command or (
            sys.executable,
            "-m",
            "lineament_desktop",
            "--worker",
        )
        self.map = MapCanvas(window)
        self.map.preview_error.connect(window.show_problem)
        self.map.candidate_selected.connect(window.set_review_candidate)
        window.set_map_canvas(self.map)
        window.layers.itemChanged.connect(self._layer_changed)
        window.layers.currentItemChanged.connect(self._layer_selected)
        window.opacity.valueChanged.connect(self._opacity_changed)
        window.new_requested.connect(self._new_dialog)
        window.open_requested.connect(self._open_dialog)
        window.upgrade_requested.connect(self._upgrade_dialog)
        window.export_guarded_requested.connect(self._export_guarded_dialog)
        window.export_global_requested.connect(self._export_global_dialog)
        window.import_requested.connect(self._import_dialog)
        window.geology_raster_requested.connect(self._geology_raster_dialog)
        window.relink_requested.connect(self._relink_dialog)
        window.run_requested.connect(self._run_from_view)
        window.detection_window_requested.connect(self._run_detection_window)
        window.batch_requested.connect(self._batch_from_view)
        window.export_requested.connect(self._export_dialog)
        window.ensemble_requested.connect(self._ensemble_dialog)
        window.standard_ensemble_requested.connect(self._standard_ensemble_dialog)
        window.support_requested.connect(self._support_dialog)
        window.statistics_requested.connect(self._statistics_dialog)
        window.nodes_requested.connect(self._nodes_dialog)
        window.density_requested.connect(self._density_dialog)
        window.custom_rank_requested.connect(self._custom_rank_dialog)
        window.rank_profile_requested.connect(self._rank_profile_dialog)
        window.review_requested.connect(self._review_dialog)
        window.dataset_requested.connect(self._dataset_dialog)
        window.catalog_requested.connect(self._catalog_dialog)
        window.tuning_requested.connect(self._tuning_dialog)
        window.review_advice_requested.connect(self._review_advice_dialog)
        window.report_requested.connect(self._report_dialog)
        window.osm_import_requested.connect(self._osm_import_dialog)
        window.osm_open_requested.connect(self._osm_open_dialog)
        window.osm_online_requested.connect(self._osm_online_dialog)
        window.forest_requested.connect(self._forest_dialog)
        window.consensus_requested.connect(self._consensus_dialog)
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

    def open_geological_raster(self, source: str | Path) -> None:
        if self.root is None or not self.snapshot["assets"]:
            raise ValueError(self.window.text["geology_requires_dem"])
        self._start("geology_raster", self.root, Path(source).absolute())

    def open_geological_faults(self, source: str | Path) -> None:
        if self.root is None or not self.snapshot["assets"]:
            raise ValueError(self.window.text["geology_requires_dem"])
        self._start("geology_faults", self.root, Path(source).absolute())

    def _start(self, kind, root, source=None, mode=None):
        if self._process is not None or self.window._busy:
            raise RuntimeError("Another operation is active")
        label = (
            "open"
            if kind in {"refresh", "batch_refresh"}
            else "catalog_models"
            if kind == "catalog_model_details"
            else kind
        )
        self.window.show_busy(self.window.text[label])
        self._operation_context = (kind, root, source, mode)
        self._future = self._pool.submit(_project_operation, kind, root, source, mode)
        self._poll.start()

    def _poll_operation(self):
        if self._closing or self._future is None or not self._future.done():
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
        if self._closing:
            return
        kind, root, *request = context
        self.window.finish_busy()
        if kind == "dataset_snapshot":
            if self._closing or isinstance(result, Exception):
                self._discard_dataset_snapshot()
            else:
                self._choose_dataset_output(result)
                return
        if self._closing:
            return
        if kind == "relink" and isinstance(result, RelinkConfirmationRequired):
            path, (asset_id, _) = request
            original = next(
                item["uri"]
                for item in self.snapshot["assets"]
                if item["asset_id"] == asset_id
            )
            choice = QMessageBox.question(
                self.window,
                self.window.text["relink"],
                self.window.text["relink_confirm"].format(
                    previous=original, path=path, digest=result.candidate_checksum
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if choice == QMessageBox.StandardButton.Yes:
                self._start("relink", root, path, (asset_id, result))
            else:
                self.window.statusBar().showMessage(self.window.text["cancelled"])
            return
        if isinstance(result, Exception):
            logging.getLogger(__name__).error(
                "Project %s failed (%s)", kind, type(result).__name__
            )
            self.window.show_problem(str(result))
            return
        if kind in {"catalog_add_review", "catalog_add_model"}:
            self.window.statusBar().showMessage(self.window.text["artifact_saved"])
            return
        if kind in {"catalog_dataset", "catalog_models"}:
            self._select_catalog_entry(kind, result)
            return
        if kind == "catalog_model_details":
            info = QMessageBox(self.window)
            info.setWindowTitle(self.window.text["catalog_models"])
            info.setTextFormat(Qt.TextFormat.PlainText)
            info.setText(json.dumps(result, indent=2, ensure_ascii=False))
            info.exec()
            return
        if kind == "rank_profile_editor":
            self.window.statusBar().showMessage(self.window.text["artifact_saved"])
            return
        if kind == "osm_open":
            if self._attach_osm(result):
                self.window.statusBar().showMessage(self.window.text["completed"])
            return
        if kind in {"export", "ensemble", "support", "statistics", "density", "nodes"}:
            return
        if kind in {"geology_raster", "geology_faults"}:
            path, metadata = result
            self._geology_layers[path] = kind, metadata
            if self._render():
                self.window.statusBar().showMessage(self.window.text["completed"])
            return
        if self.root != root or kind in {"open", "upgrade"}:
            self._source_status = {}
            self.window.clear_job_error()
        self._source_status.update(result.pop("_source_status", {}))
        backup = result.pop("_upgrade_backup", None)
        if self.root != root:
            self._osm_layers.clear()
            self._geology_layers.clear()
        self.root = root
        self.snapshot = result
        if not self._render():
            if backup is not None:
                status = self.window.statusBar()
                saved = self.window.text["upgrade_backup"].format(path=backup)
                status.showMessage(f"{status.currentMessage()} · {saved}")
            return
        if kind == "batch_refresh":
            # Keep the queue outcome and count set by _finish_batch.
            return
        # A refresh follows a committed job. Do not leave its loading label
        # on screen or report success before the replacement view is ready.
        message = (
            self.window.text["upgrade_backup"].format(path=backup)
            if backup is not None
            else self.window.text["completed"]
        )
        for index, asset in enumerate(self.snapshot["assets"]):
            if self._source_status.get(asset["asset_id"], "available") != "available":
                label = self.window.dem.itemText(index)
                self.window.show_problem(f"{message} · {label}", warning=True)
                return
        self.window.statusBar().showMessage(message)

    def _render(self) -> bool:
        snapshot = self.snapshot
        project = ProjectRef(UUID(snapshot["project_id"]))
        layers = []
        rasters = []
        choices = []
        names = Counter(Path(a["uri"]).name.casefold() for a in snapshot["assets"])
        for index, asset in enumerate(snapshot["assets"], start=1):
            status = self._source_status.get(asset["asset_id"], "available")
            available = status == "available"
            info = asset["metadata"]
            path = Path(asset["uri"])
            name = (
                path.name
                if available
                else self.window.text[f"source_{status}"].format(name=path.name)
            )
            if names[path.name.casefold()] > 1:
                name = f"#{index} · {name} · {path.parent.name}"
            layers.append(
                self._display(name, info, preflight=self.window.dem_properties(info))
            )
            rasters.append(
                RasterLayer(
                    path if path.is_absolute() else self.root / path,
                    "dem",
                    visible=available,
                )
            )
            choices.append((name, asset["asset_id"]))
        # Rebuilding the list must not redirect a subsequent job to the first DEM.
        dem = self.window.dem
        selected = dem.currentData()
        with QSignalBlocker(dem):
            dem.clear()
            for name, asset_id in choices:
                dem.addItem(name, asset_id)
            if selected is not None and (index := dem.findData(selected)) >= 0:
                dem.setCurrentIndex(index)
        for result in snapshot["results"]:
            provenance = result["provenance"]
            info = provenance["output"]
            label = (
                "canny_guarded"
                if (provenance["algorithm"], provenance["algorithm_version"])
                == (MASKED_DESCRIPTOR.algorithm.id, MASKED_DESCRIPTOR.algorithm.version)
                else provenance["algorithm"]
            )
            details = ()
            if provenance["algorithm"] in DETECTORS:
                details = (
                    ("candidate_count", str(info["feature_count"])),
                    ("result_id", result["id"]),
                )
            if (provenance["algorithm"], provenance["algorithm_version"]) == (
                GLOBAL_DETECTION_RESULT.algorithm.id,
                GLOBAL_DETECTION_RESULT.algorithm.version,
            ):
                label = "canny_global"
                details += (
                    (
                        "global_min_votes",
                        str(provenance["parameters"]["hough"]["min_votes"]),
                    ),
                )
            layers.append(self._display(self.window.text[label], info, details))
            rasters.append(
                RasterLayer(
                    self.root / result["path"], result["provenance"]["algorithm"]
                )
            )
        for path, (kind, metadata) in self._geology_layers.items():
            key = "geology_fault_layer" if kind == "geology_faults" else "geology_layer"
            label = self.window.text[key].format(name=path.name)
            layers.append(self._display(label, metadata))
            rasters.append(RasterLayer(path, kind, opacity=0.55))
        for path in self._osm_layers:
            layers.append(
                self._display(
                    f"OSM · {path.name} · {ATTRIBUTION}", {"crs": "EPSG:4326"}
                )
            )
            rasters.append(RasterLayer(path, "osm_context"))
        self.window.vector_selected = False
        self.window.show_project(project, self.root.name, tuple(layers))
        grid_ready = self.map.set_layers(
            tuple(rasters),
            grid_metadata=snapshot["assets"][0]["metadata"] if rasters else None,
        )

        for index, asset in enumerate(snapshot["assets"]):
            item = self.window.layers.topLevelItem(index)
            item.setToolTip(0, asset["uri"])
            dem.setItemData(index, asset["uri"], Qt.ItemDataRole.ToolTipRole)
            if self._source_status.get(asset["asset_id"], "available") != "available":
                item.setCheckState(0, Qt.CheckState.Unchecked)
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        self._refresh_ensemble_action()
        return grid_ready

    def _refresh_ensemble_action(self):
        source_id = self.window.dem.currentData()
        asset = (
            next(
                (
                    item
                    for item in self.snapshot["assets"]
                    if item["asset_id"] == source_id
                ),
                None,
            )
            if self.snapshot is not None
            else None
        )
        self.window.source_available = (
            self._source_status.get(source_id, "available") == "available"
        )
        self.window.relink_available = (
            asset is not None and asset["storage_mode"] == "reference"
        )
        self.window.batch_sources_available = self.snapshot is not None and all(
            self._source_status.get(item["asset_id"], "available") == "available"
            for item in self.snapshot["assets"]
        )
        # Match the source identity filter in science.ensemble.read_detection_runs.
        self.window.ensemble_available = asset is not None and any(
            row["source_id"] == source_id
            and row["provenance"]["algorithm"] in DETECTORS
            and row["provenance"]["source_version_id"] == asset["source_version_id"]
            and row["provenance"]["source_checksum"] == asset["checksum"]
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

    def _standard_ensemble_source(self):
        self._require_idle_project()
        source = self.window.dem.currentData()
        if source is None:
            raise ValueError(self.window.text["standard_ensemble"])
        asset = next(
            item for item in self.snapshot["assets"] if item["asset_id"] == source
        )
        key = (
            self.snapshot["project_id"],
            source,
            asset["source_version_id"],
            self.window.ensemble_distance.value(),
        )
        return (
            source,
            key,
            ensemble_plan(asset["metadata"]["width"], asset["metadata"]["height"]),
        )

    def run_standard_ensemble(self, destination):
        source, key, _ = self._standard_ensemble_source()
        distance = self.window.ensemble_distance.value()
        if distance <= 0:
            raise ValueError(self.window.text["standard_distance_required"])
        self._ensemble_timer = (key, monotonic())
        self._run_exchange(
            STANDARD_ENSEMBLE.algorithm,
            {"distance_m": distance},
            destination,
            None,
            inputs={"source": SourceAssetRef(UUID(source))},
        )

    def _standard_ensemble_dialog(self):
        text = self.window.text
        try:
            _, key, plan = self._standard_ensemble_source()
            if self.window.ensemble_distance.value() <= 0:
                raise ValueError(text["standard_distance_required"])
        except (RuntimeError, ValueError) as error:
            self.window.show_problem(str(error))
            return
        _, _, width, height = plan["footprint_source_pixels"]
        limits = plan["estimate"]
        timing = text["standard_reference"]
        if self._last_ensemble is not None and self._last_ensemble[0] == key:
            timing = text["standard_previous"].format(seconds=self._last_ensemble[1])
        warning = text["standard_estimate"].format(
            timing=timing,
            width=width,
            height=height,
            memory=limits["memory_bytes"] // 1024**2,
            disk=limits["temporary_disk_bytes"] // 1024**2,
        )
        decision = QMessageBox.question(
            self.window,
            text["standard_ensemble"],
            warning,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if decision is not QMessageBox.StandardButton.Yes:
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            text["standard_ensemble"],
            "",
            "GeoJSON (*.geojson)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.run_standard_ensemble(
                path if path.lower().endswith(".geojson") else path + ".geojson"
            )

    def export_support(self, destination):
        if (
            not self.window.source_available
            or not self.window.ensemble_available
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
            full=self.window.support_full.isChecked(),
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

    def export_statistics(self, destination, *, user_profile=None):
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
            user_profile=user_profile,
        )
        self._poll.start()

    def _rank_profile_dialog(self):
        if self.window._busy or self._process is not None:
            return
        profile = edit_rank_profile(self.window)
        if profile is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["rank_profile_editor"],
            "",
            "JSON (*.json)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            destination = Path(
                path if path.lower().endswith(".json") else path + ".json"
            )
            self.window.show_busy(self.window.text["rank_profile_editor"])
            self._operation_context = ("rank_profile_editor", self.root)
            self._future = self._pool.submit(save_profile, destination, profile)
            self._poll.start()

    def _custom_rank_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window, self.window.text["custom_rank"], "", "JSON (*.json)"
        )
        if path:
            self._statistics_dialog(user_profile=path)

    def _statistics_dialog(self, *, user_profile=None):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["statistics"],
            "",
            "ZIP (*.zip)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_statistics(
                path if path.lower().endswith(".zip") else path + ".zip",
                user_profile=user_profile,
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
            "geology_mode": entry.geology_mode.value,
            "geology_label": entry.geology_label,
            "geology_scheme": entry.geology_scheme,
            "geology_evidence": entry.geology_evidence,
            "geology_confidence": entry.geology_confidence,
            "geology_notes": entry.geology_notes,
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

    def export_tuning_preview(self, destination, *, show_result=False):
        source = self.window.dem.currentData()
        if (
            self.root is None
            or self.window._busy
            or self._process is not None
            or not source
        ):
            raise ValueError(self.window.text["tuning_preview"])
        self._tuning_report = destination if show_result else None
        self._run_exchange(
            TUNING_PREVIEW.algorithm,
            {},
            destination,
            None,
            inputs={"source": SourceAssetRef(UUID(source))},
        )

    def _tuning_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["tuning_preview"],
            "",
            "JSON (*.json)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_tuning_preview(
                path if path.lower().endswith(".json") else path + ".json",
                show_result=True,
            )

    def export_review_advice(self, destination, *, review=None, show_result=False):
        result_id = self._selected_vector()
        if result_id is None or self.window._busy or self._process is not None:
            raise ValueError(self.window.text["review_advice"])
        self._review_advice_report = (
            Path(destination).absolute() if show_result else None
        )
        self._run_exchange(
            REVIEW_ADVICE.algorithm,
            {
                "result_id": result_id,
                "distance_m": self.window.ensemble_distance.value(),
            },
            destination,
            review,
        )

    def _review_advice_dialog(self):
        text = self.window.text
        choice = QMessageBox.question(
            self.window,
            text["review_advice"],
            text["review_advice_use_snapshot"],
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.No,
        )
        if choice == QMessageBox.StandardButton.Cancel:
            return
        review = None
        if choice == QMessageBox.StandardButton.Yes:
            review, _ = QFileDialog.getOpenFileName(
                self.window, text["review_previous"], "", "JSON (*.json)"
            )
            if not review:
                return
        destination, _ = QFileDialog.getSaveFileName(
            self.window,
            text["review_advice"],
            "",
            "JSON (*.json)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if destination:
            self.export_review_advice(
                destination
                if destination.lower().endswith(".json")
                else destination + ".json",
                review=review,
                show_result=True,
            )

    def export_scientific_report(self, destination):
        source = self.window.dem.currentData()
        if (
            self.root is None
            or self.window._busy
            or self._process is not None
            or not source
            or not self.window.ensemble_available
        ):
            raise ValueError(self.window.text["scientific_report"])
        report = (
            SCIENTIFIC_REPORT_PDF
            if Path(destination).suffix.casefold() == ".pdf"
            else SCIENTIFIC_REPORT
        )
        self._run_exchange(
            report.algorithm,
            {"language": self.window.language},
            destination,
            None,
            inputs={"source": SourceAssetRef(UUID(source))},
        )

    def _report_dialog(self):
        path, selected = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["scientific_report"],
            "",
            "HTML (*.html);;PDF (*.pdf)",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            extension = ".pdf" if selected == "PDF (*.pdf)" else ".html"
            if Path(path).suffix.casefold() != extension:
                path += extension
            self.export_scientific_report(path)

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

    def _attach_osm(self, resolved) -> bool:
        if resolved not in self._osm_layers:
            self._osm_layers.append(resolved)
            return self._render()
        return bool(self.map._layers) or self._render()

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

    def train_review_forest(
        self,
        dataset,
        review,
        destination,
        *,
        seed=1,
        algorithm_id=TRAIN_FOREST.algorithm.id,
    ):
        if self.root is None or self.window._busy or self._process is not None:
            raise ValueError(self.window.text["forest_train"])
        descriptor, _ = CLASSICAL_MODELS[algorithm_id]
        self._run_exchange(
            descriptor.algorithm,
            {"seed": seed},
            destination,
            review,
            dataset=dataset,
        )

    def _run_exchange(
        self,
        algorithm,
        parameters,
        destination,
        review,
        *,
        inputs=None,
        consensus=(),
        osm_source=None,
        dataset=None,
    ):
        job = Job(
            uuid4(),
            ProjectRef(UUID(self.snapshot["project_id"])),
            algorithm,
            inputs or {},
            parameters,
            "standard",
        )
        flags = ["--exchange-target", str(Path(destination).absolute())]
        if review is not None:
            flags.extend(("--review-snapshot", str(Path(review).absolute())))
        if osm_source is not None:
            flags.extend(("--osm-source", str(Path(osm_source).absolute())))
        if dataset is not None:
            flags.extend(("--dataset-archive", str(Path(dataset).absolute())))
        for path in consensus:
            flags.extend(("--consensus-source", str(Path(path).absolute())))
        self._start_job(job, exchange_args=flags)

    def _review_dialog(self):
        entry = review_entry(self.window)
        if entry is None:
            return
        if entry.geology_mode is GeologicalAction.ASSIGN and not all(
            (entry.geology_label, entry.geology_scheme, entry.geology_evidence)
        ):
            self.window.show_problem(self.window.text["geology_required"])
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

    def _catalog_dialog(self):
        if self.root is None or self.window._busy or self._process is not None:
            return
        text = self.window.text
        if self.snapshot["schema_version"] != CATALOG_SCHEMA:
            self.window.show_problem(text["catalog_upgrade"])
            return
        labels = {
            text[key]: key
            for key in (
                "catalog_add_review",
                "catalog_dataset",
                "catalog_add_model",
                "catalog_models",
            )
        }
        label, accepted = QInputDialog.getItem(
            self.window,
            text["artifact_catalog"],
            text["artifact_catalog"],
            list(labels),
            0,
            False,
        )
        if not accepted:
            return
        operation = labels[label]
        if operation in {"catalog_dataset", "catalog_models"}:
            self._start(operation, self.root)
            return
        source, _ = QFileDialog.getOpenFileName(
            self.window,
            label,
            "",
            "JSON (*.json)" if operation == "catalog_add_review" else "ZIP (*.zip)",
        )
        if not source:
            return
        dataset = None
        if operation == "catalog_add_model":
            dataset, _ = QFileDialog.getOpenFileName(
                self.window, text["dataset_export"], "", "ZIP (*.zip)"
            )
            if not dataset:
                return
        self._start(
            operation, self.root, Path(source), Path(dataset) if dataset else None
        )

    def _select_catalog_entry(self, operation, entries):
        text = self.window.text
        if not entries:
            self.window.show_problem(text["catalog_empty"])
            return
        labels = {
            f"{artifact} · {revision}": (artifact, revision)
            for artifact, revision, _, _ in entries
        }
        label, accepted = QInputDialog.getItem(
            self.window, text[operation], text["catalog_select"], list(labels), 0, False
        )
        if accepted:
            artifact, revision = labels[label]
            if operation == "catalog_dataset":
                self._inspect_dataset_source((artifact, revision))
            else:
                self._start("catalog_model_details", self.root, artifact)

    def _dataset_dialog(self):
        if self.root is None or self.window._busy or self._process is not None:
            return
        source, _ = QFileDialog.getOpenFileName(
            self.window, self.window.text["review_previous"], "", "JSON (*.json)"
        )
        if source:
            self._inspect_dataset_source(Path(source))

    def _inspect_dataset_source(self, source):
        try:
            self._dataset_snapshot = TemporaryDirectory(prefix="lineament-dataset-")
        except OSError as exc:
            self.window.show_problem(str(exc))
            return
        self.window.show_busy(self.window.text["dataset_inspecting"])
        self._operation_context = ("dataset_snapshot", self.root)
        self._future = self._pool.submit(
            _stage_dataset_snapshot,
            self.root,
            source,
            Path(self._dataset_snapshot.name) / "snapshot.json",
        )
        self._poll.start()

    def _choose_dataset_output(self, summary: DatasetSnapshot):
        try:
            settings = chip_settings(self.window, summary)
            if settings is None:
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
                    Path(self._dataset_snapshot.name) / "snapshot.json",
                    path if path.lower().endswith(".zip") else path + ".zip",
                    size=settings[0],
                    stride=settings[1],
                )
        finally:
            if self._process is None:
                self._discard_dataset_snapshot()

    def _discard_dataset_snapshot(self):
        if self._dataset_snapshot is not None:
            self._dataset_snapshot.cleanup()
            self._dataset_snapshot = None

    def _forest_dialog(self):
        text = self.window.text
        labels = {text[key]: key for key in CLASSICAL_MODELS}
        choice, accepted = QInputDialog.getItem(
            self.window,
            text["forest_train"],
            text["forest_method"],
            list(labels),
            0,
            False,
        )
        if not accepted:
            return
        dataset, _ = QFileDialog.getOpenFileName(
            self.window, text["forest_dataset"], "", "ZIP (*.zip)"
        )
        if not dataset:
            return
        review, _ = QFileDialog.getOpenFileName(
            self.window, text["review_previous"], "", "JSON (*.json)"
        )
        if not review:
            return
        seed, accepted = QInputDialog.getInt(
            self.window,
            text["forest_train"],
            text["forest_seed"],
            1,
            -(2**31),
            2**31 - 1,
        )
        if not accepted:
            return
        output, _ = QFileDialog.getSaveFileName(
            self.window,
            text["forest_train"],
            "",
            "ZIP (*.zip)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if output:
            self.train_review_forest(
                dataset,
                review,
                output if output.lower().endswith(".zip") else output + ".zip",
                seed=seed,
                algorithm_id=labels[choice],
            )

    def _consensus_dialog(self):
        if self.root is None or self.window._busy or self._process is not None:
            return
        selected, _ = QFileDialog.getOpenFileNames(
            self.window, self.window.text["consensus_preview"], "", "JSON (*.json)"
        )
        if not selected:
            return
        if not 2 <= len(selected) <= 8:
            self.window.show_problem(self.window.text["consensus_count"])
            return
        sources = tuple(map(Path, selected))
        staging = TemporaryDirectory(prefix="lineament-review-preview-")
        path = Path(staging.name) / "comparison.json"
        self._consensus_preview = staging, path, sources
        self._run_exchange(
            CONSENSUS_PREVIEW.algorithm, {}, path, None, consensus=sources
        )

    def _finish_consensus_preview(self):
        if self._closing:
            self._discard_consensus_preview()
            return
        staging, path, sources = self._consensus_preview
        self._consensus_preview = None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            result = consensus_choices(self.window, raw["comparison"], sources)
            if result is None:
                return
            reviewer, choices = result
            fingerprint = confirmation_fingerprint(
                raw["preview_checksum"], reviewer, choices
            )
            confirm = QMessageBox.question(
                self.window,
                self.window.text["consensus_preview"],
                self.window.text["consensus_confirm"],
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if confirm is not QMessageBox.StandardButton.Yes:
                return
            destination, _ = QFileDialog.getSaveFileName(
                self.window,
                self.window.text["consensus_save"],
                "",
                "JSON (*.json)",
                QFileDialog.Option.DontConfirmOverwrite,
            )
            if destination:
                self._run_exchange(
                    CONSENSUS_EXPORT.algorithm,
                    {
                        "adjudicator": str(reviewer),
                        "confirmed_digest": fingerprint,
                        "choices": {
                            str(fid): {
                                "source_set": str(item.source_set)
                                if item.source_set
                                else None,
                                "reason": item.reason,
                            }
                            for fid, item in choices.items()
                        },
                    },
                    destination
                    if destination.lower().endswith(".json")
                    else destination + ".json",
                    None,
                    consensus=sources,
                )
        finally:
            staging.cleanup()

    def _discard_consensus_preview(self):
        if self._consensus_preview is not None:
            staging, _, _ = self._consensus_preview
            self._consensus_preview = None
            staging.cleanup()

    def export_density(self, destination):
        if (
            not self.window.ensemble_available
            or self.window._busy
            or self._process is not None
        ):
            raise ValueError(self.window.text["density"])
        radius = self.window.density_radius.value()
        if radius <= 0:
            raise ValueError(self.window.text["density_required"])
        self.window.show_busy(self.window.text["density"])
        self._operation_context = ("density", self.root)
        self._future = self._pool.submit(
            export_project_density,
            self.root,
            self.window.dem.currentData(),
            destination,
            radius_m=radius,
        )
        self._poll.start()

    def _density_dialog(self):
        if self.window.density_radius.value() <= 0:
            self.window.show_problem(self.window.text["density_required"])
            return
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["density"],
            "",
            "ZIP (*.zip)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_density(
                path if path.lower().endswith(".zip") else path + ".zip"
            )

    def export_nodes(self, destination):
        if (
            not self.window.ensemble_available
            or self.window._busy
            or self._process is not None
        ):
            raise ValueError(self.window.text["nodes"])
        self.window.show_busy(self.window.text["nodes"])
        self._operation_context = ("nodes", self.root)
        self._future = self._pool.submit(
            export_project_nodes,
            self.root,
            self.window.dem.currentData(),
            destination,
            min_angle_deg=self.window.nodes_angle.value(),
            convergence_m=self.window.nodes_convergence.value(),
            merge_m=self.window.nodes_merge.value(),
        )
        self._poll.start()

    def _nodes_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["nodes"],
            "",
            "GeoJSON (*.geojson)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            self.export_nodes(
                path if path.lower().endswith(".geojson") else path + ".geojson"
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
        index = self.window.layers.indexOfTopLevelItem(item) if item else -1
        self.map.select_review_layer(index if self.window.vector_selected else None)
        self.window._update_actions()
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
    def _display(label, metadata, details=(), *, preflight=()):
        return LayerDisplay(
            label,
            metadata.get("crs"),
            metadata.get("horizontal_unit"),
            metadata.get("vertical_unit"),
            str(metadata.get("nodata")) if metadata.get("nodata") is not None else None,
            metadata.get("dtype"),
            details,
            preflight,
        )

    def _require_idle_project(self) -> None:
        if (
            self.root is None
            or self.snapshot is None
            or self._process is not None
            or self.window._busy
        ):
            raise RuntimeError("No idle project")

    def run_selected(self, *, window=None) -> None:
        self._require_idle_project()
        source_id = self.window.dem.currentData()
        if source_id is None:
            raise ValueError("Select a DEM")
        self._start_job(self._configured_job(source_id, window=window))

    def run_batch(self) -> None:
        """Run the selected method on all DEMs serially with frozen settings."""
        self._require_idle_project()
        assets = self.snapshot["assets"]
        if not 2 <= len(assets) <= MAX_BATCH_SOURCES:
            raise ValueError(
                self.window.text["batch_limit"].format(limit=MAX_BATCH_SOURCES)
            )
        jobs = deque(self._configured_job(asset["asset_id"]) for asset in assets)
        self._batch_total = len(jobs)
        self._batch_completed = 0
        self._batch_stop = False
        self._batch_pending = jobs
        self._start_job(self._batch_pending.popleft())

    def _detection_extent(self, source_id, algorithm, *, allow_scale=True):
        asset = next(
            item for item in self.snapshot["assets"] if item["asset_id"] == source_id
        )
        width, height = (asset["metadata"][key] for key in ("width", "height"))
        factor = (
            self.window.scale_factor.value()
            if allow_scale and algorithm == SCALE_DESCRIPTOR.algorithm.id
            else 0
        )
        if factor:
            width, height = width // factor, height // factor
        return width, height, factor

    def _run_detection_window(self):
        try:
            self._require_idle_project()
            source_id = self.window.dem.currentData()
            algorithm = self.window.algorithm.currentData()
            if source_id is None or algorithm not in DETECTORS:
                raise ValueError(self.window.text["detection_window"])
            width, height, factor = self._detection_extent(source_id, algorithm)
            if not width or not height:
                raise ValueError(self.window.text["detection_limit"])
            selected = detection_window(self.window, width, height, factor)
            if selected is not None:
                self.run_selected(window=selected)
        except (RuntimeError, ValueError) as exc:
            self.window.show_problem(str(exc))

    def _configured_job(self, source_id: str, *, window=None, detached=False) -> Job:
        algorithm = self.window.algorithm.currentData()
        if window is not None and algorithm not in DETECTORS:
            raise ValueError(self.window.text["detection_window"])
        if algorithm == "canny_global":
            if self.snapshot["schema_version"] not in GLOBAL_SCHEMAS:
                raise ValueError(self.window.text["global_project_required"])
            return Job(
                uuid4(),
                ProjectRef(UUID(self.snapshot["project_id"])),
                GLOBAL_DETECTION_RESULT.algorithm,
                {"source": SourceAssetRef(UUID(source_id))},
                self._global_parameters(source_id),
                "standard",
            )
        guarded = algorithm == "canny_guarded"
        if guarded:
            if not detached and self.snapshot["schema_version"] not in GUARDED_SCHEMAS:
                raise ValueError(self.window.text["guarded_project_required"])
            algorithm = MASKED_DESCRIPTOR.algorithm.id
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
            width, height, factor = self._detection_extent(
                source_id, algorithm, allow_scale=not guarded
            )
            if factor and (
                self.window.refine_lines.isChecked()
                or self.window.hough_length.value() > 0
            ):
                raise ValueError(self.window.text["scale_conflict"])
            bounds = [0, 0, width, height] if window is None else window
            col, row, cols, rows = bounds
            if (
                any(type(value) is not int for value in bounds)
                or min(col, row) < 0
                or min(cols, rows) <= 0
                or col + cols > width
                or row + rows > height
                or cols * rows > MAX_WINDOW_PIXELS
            ):
                raise ValueError(self.window.text["detection_limit"])
            parameters = {
                "window": list(bounds),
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
            if guarded:
                version = MASKED_DESCRIPTOR.algorithm.version
            elif factor:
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
        return Job(
            uuid4(),
            ProjectRef(UUID(self.snapshot["project_id"])),
            AlgorithmRef(algorithm, version),
            {"source": SourceAssetRef(UUID(source_id))},
            parameters,
            "standard",
        )

    def _start_job(self, job: Job, *, exchange_args=()) -> None:
        command = encode_command(job)
        self.window.clear_job_error()
        self._worker_error = None
        self._lifecycle = JobLifecycle(job)
        self._job = job
        self._buffer.clear()
        self._stderr_size = 0
        process = QProcess(self)
        self._process = process
        process.readyReadStandardOutput.connect(self._read_events)
        process.readyReadStandardError.connect(self._drain_stderr)
        process.started.connect(lambda: process.write(command))
        process.errorOccurred.connect(self._process_error)
        process.finished.connect(self._process_finished)
        program, *args = self._worker_command
        process.setProgram(str(program))
        process.setArguments([*map(str, args), str(self.root), *exchange_args])
        self.window.show_busy(
            self.window.text["starting_worker"],
            batch=self._batch_position(),
            can_cancel=bool(self._batch_pending),
        )
        process.start()

    def _run_from_view(self):
        try:
            self.run_selected()
        except (RuntimeError, ValueError) as exc:
            self.window.show_problem(str(exc))

    def _batch_from_view(self):
        try:
            self.run_batch()
        except (RuntimeError, ValueError) as exc:
            self.window.show_problem(str(exc))

    def _batch_position(self):
        if self._batch_total:
            return self._batch_total - len(self._batch_pending), self._batch_total
        return None

    def _finish_batch(self, state, detail=""):
        summary = self.window.text[state].format(
            done=self._batch_completed,
            total=self._batch_total,
        )
        self._batch_pending.clear()
        self._batch_total = 0
        self._batch_stop = False
        self.window.finish_busy()
        if not self._closing:
            self._start("batch_refresh", self.root)
        self.window.statusBar().showMessage(
            f"{summary} — {detail}" if detail else summary
        )

    def _drain_stderr(self):
        # Drain during execution. Never retain paths, signed URLs or credentials.
        self._stderr_size += self._process.readAllStandardError().size()

    def _read_events(self):
        while self._process.bytesAvailable():
            # QIODevice.readLine reserves one byte for the trailing NUL.
            chunk = self._process.readLine(MAX_FRAME_BYTES + 1 - len(self._buffer))
            if not chunk:
                return
            self._buffer.extend(chunk.data())
            if not self._buffer.endswith(b"\n") and len(self._buffer) < MAX_FRAME_BYTES:
                continue
            # At the limit even a missing newline is already a Wire error.
            frame = bytes(self._buffer)
            self._buffer.clear()
            try:
                self._lifecycle.accept_frame(frame)
                if self._lifecycle.state is JobState.FAILED:
                    # Only inspect the fixed diagnostic on an accepted terminal frame.
                    self._worker_error = decode_event(frame).data
                self.window.show_job(
                    self._lifecycle,
                    batch=self._batch_position(),
                    can_stop_queue=bool(self._batch_pending) and not self._batch_stop,
                )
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
        if self._batch_total:
            self._batch_stop = True
        if (
            self._process is not None
            and self._lifecycle is not None
            and self._lifecycle.state is JobState.RUNNING
        ):
            self._process.write(encode_command(Cancel(self._job.id)))

    def _process_error(self, error):
        logging.getLogger(__name__).error("Worker process error: %s", error)
        if error == QProcess.ProcessError.FailedToStart:
            self._discard_dataset_snapshot()
            self._process.deleteLater()
            self._process = None
            self._ensemble_timer = None
            self.window.show_job_error(self._job, ErrorCode.TRANSPORT_FAILURE)
            self._tuning_report = None
            self._review_advice_report = None
            self._osm_output = None
            self._discard_consensus_preview()
            message = self.window.text["worker_failed_start"]
            if self._batch_total:
                self._finish_batch("batch_failed", message)
            else:
                self.window.show_transport_failure(message, process_exited=True)
        else:
            self.window.show_problem(f"Worker process error: {error}")

    def _process_finished(self, returncode, status):
        self._drain_stderr()
        if self._stderr_size:
            logging.getLogger(__name__).log(
                logging.WARNING if returncode == 0 else logging.ERROR,
                "Worker %s exited with code %d, stderr bytes: %d",
                self._job.id,
                returncode,
                self._stderr_size,
            )
        self._read_events()
        process = self._process
        self._process = None
        process.deleteLater()
        timer, self._ensemble_timer = self._ensemble_timer, None
        tuning_report, self._tuning_report = self._tuning_report, None
        advice, self._review_advice_report = self._review_advice_report, None
        self._discard_dataset_snapshot()
        osm_output, self._osm_output = self._osm_output, None
        completed_job = None
        try:
            if self._buffer:
                raise ValueError("Incomplete Worker frame")
            self._lifecycle.finish(returncode)
            if self._lifecycle.result is not None:
                completed_job = self._job
            if self._closing:
                self._discard_consensus_preview()
                return
            if self._lifecycle.state is JobState.FAILED:
                self.window.show_job_error(
                    self._job,
                    self._worker_error,
                    whole_dem=self._job.algorithm
                    in (
                        GLOBAL_DETECTION_RESULT.algorithm,
                        GLOBAL_DETECTION_EXPORT.algorithm,
                    ),
                )
            if self._batch_total:
                if self._lifecycle.result is not None:
                    self._batch_completed += 1
                    if self._batch_pending and not self._batch_stop:
                        self._start_job(self._batch_pending.popleft())
                        return
                if self._lifecycle.state is JobState.FAILED:
                    self._finish_batch("batch_failed")
                elif self._batch_stop or self._lifecycle.state is JobState.CANCELLED:
                    self._finish_batch("batch_stopped")
                else:
                    self._finish_batch("batch_completed")
                return
            self.window.show_job(self._lifecycle, process_exited=True)
            if self._lifecycle.result is not None:
                if self._job.algorithm == CONSENSUS_PREVIEW.algorithm:
                    self._finish_consensus_preview()
                elif self._job.algorithm.id in EXCHANGES:
                    if self._job.algorithm == STANDARD_ENSEMBLE.algorithm and timer:
                        key, started = timer
                        self._last_ensemble = (key, monotonic() - started)
                    if (
                        any(
                            self._job.algorithm == entry.algorithm
                            for entry in (*OSM_IMPORTS, OSM_ONLINE)
                        )
                        and osm_output is not None
                        and not self._attach_osm(osm_output)
                    ):
                        return
                    self.window.statusBar().showMessage(
                        self.window.text["artifact_saved"]
                    )
                    if (
                        self._job.algorithm == TUNING_PREVIEW.algorithm
                        and tuning_report is not None
                    ):
                        show_tuning_preview(self.window, tuning_report)
                    if (
                        self._job.algorithm == REVIEW_ADVICE.algorithm
                        and advice is not None
                    ):
                        show_review_advice(self.window, advice)
                else:
                    self._start("refresh", self.root)
            else:
                self._discard_consensus_preview()
        except Exception as exc:
            self._discard_consensus_preview()
            if completed_job is not None and not self._batch_total:
                self.window.finish_busy()
                self.window.show_problem(
                    self.window.text["result_display_failed"].format(
                        id=completed_job.id
                    )
                )
                return
            self.window.show_job_error(self._job, ErrorCode.TRANSPORT_FAILURE)
            if self._batch_total:
                self._finish_batch("batch_failed", str(exc))
            else:
                self.window.show_transport_failure(str(exc), process_exited=True)

    def _new_dialog(self):
        path = QFileDialog.getSaveFileName(
            self.window, self.window.text["new"], "", "Project (*.lspx)"
        )[0]
        if path:
            location = Path(path)
            self.new_project(location.parent / location.stem)

    def _export_guarded_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["export_guarded"],
            "",
            "GeoJSON (*.geojson)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            destination = (
                path if path.casefold().endswith(".geojson") else path + ".geojson"
            )
            try:
                self.export_guarded_detection(destination)
            except (RuntimeError, ValueError) as error:
                self.window.show_problem(str(error))

    def export_guarded_detection(self, destination):
        self._require_idle_project()
        source_id = self.window.dem.currentData()
        if source_id is None or self.window.algorithm.currentData() != "canny_guarded":
            raise ValueError(self.window.text["export_guarded"])
        job = self._configured_job(source_id, detached=True)
        self._run_exchange(
            GUARDED_DETECTION_EXPORT.algorithm,
            job.parameters,
            destination,
            None,
            inputs=job.inputs,
        )

    def _export_global_dialog(self):
        path, _ = QFileDialog.getSaveFileName(
            self.window,
            self.window.text["export_global"],
            "",
            "GeoPackage (*.gpkg)",
            QFileDialog.Option.DontConfirmOverwrite,
        )
        if path:
            destination = path if path.casefold().endswith(".gpkg") else path + ".gpkg"
            try:
                self.export_global_detection(destination)
            except (RuntimeError, ValueError) as error:
                self.window.show_problem(str(error))

    def export_global_detection(self, destination):
        self._require_idle_project()
        source_id = self.window.dem.currentData()
        self._run_exchange(
            GLOBAL_DETECTION_EXPORT.algorithm,
            self._global_parameters(source_id),
            destination,
            None,
            inputs={"source": SourceAssetRef(UUID(source_id))},
        )

    def _global_parameters(self, source_id):
        asset = next(
            (
                entry
                for entry in self.snapshot["assets"]
                if entry["asset_id"] == source_id
            ),
            None,
        )
        if asset is None:
            raise ValueError(self.window.text["export_global"])
        metadata = asset["metadata"]
        scale = metadata.get("horizontal_metres_per_unit")
        if type(scale) not in (int, float) or not 0 < scale < math.inf:
            raise ValueError(self.window.text["global_projected_required"])
        a, b, _, d, e, _ = metadata["transform"]
        max_step = 2 * max(math.hypot(a + b, d + e), math.hypot(a - b, d - e)) * scale
        if not 0 < max_step < math.inf:
            raise ValueError(self.window.text["global_projected_required"])
        length = self.window.hough_length.value() or float(GLOBAL_MIN_LENGTH_M)
        canny = {"sigma": 1.0, "low": 20.0, "high": 80.0}
        if self.window.global_percentile.isChecked():
            canny["percentile"] = True
        return {
            "canny": canny,
            "hough": {
                "angle_count": 180,
                "rho_step": 1.0,
                "min_votes": self.window.global_min_votes.value(),
                "max_peaks": 256,
                "max_votes": 2_000_000_000,
                "max_support_work": 200_000_000,
                "max_segments": 4096,
                "max_step_m": max_step,
                "min_length_m": length,
                "duplicate_tolerance_m": max_step / 2,
            },
        }

    def _upgrade_dialog(self):
        path = QFileDialog.getExistingDirectory(
            self.window, self.window.text["upgrade"], str(self.root or "")
        )
        if (
            path
            and QMessageBox.question(
                self.window,
                self.window.text["upgrade"],
                self.window.text["upgrade_confirm"],
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            is QMessageBox.StandardButton.Yes
        ):
            self._start("upgrade", Path(path))

    def _open_dialog(self):
        path = QFileDialog.getOpenFileName(
            self.window, self.window.text["open"], "", "Project (*.lspx)"
        )[0]
        if path:
            self.open_project(Path(path).parent)

    def _geology_raster_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            self.window.text["geology_raster"],
            "",
            "GeoTIFF / GeoJSON / GeoPackage / Shapefile (*.tif *.tiff *.geojson *.gpkg *.shp)",
        )
        if path:
            if Path(path).suffix.lower() in {".geojson", ".gpkg", ".shp"}:
                self.open_geological_faults(path)
            else:
                self.open_geological_raster(path)

    def _relink_dialog(self):
        asset_id = self.window.dem.currentData()
        if not self.window.relink_available or self.root is None:
            return
        asset = next(
            item for item in self.snapshot["assets"] if item["asset_id"] == asset_id
        )
        path, _ = QFileDialog.getOpenFileName(
            self.window,
            self.window.text["relink"],
            asset["uri"],
            "GeoTIFF (*.tif *.tiff)",
        )
        if path:
            self._start("relink", self.root, Path(path).absolute(), (asset_id, None))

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
        self._batch_stop = True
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
        self._discard_consensus_preview()
        self._pool.shutdown(wait=True, cancel_futures=False)
        self._discard_dataset_snapshot()
        self.map.shutdown()
        self._future = None
        self._operation_context = None
        self.window.set_controller_ready(False)
        self.window.finish_busy()
