"""Single-job JSONL Worker for the installed raster algorithms."""

import argparse
import logging
import os
import select
import sys
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock, Thread
from uuid import UUID

from .application import AlgorithmRegistry, Job
from .diagnostics import ContractError, ErrorCode
from .domain import ArtifactRef, JobResult
from .infrastructure.data.exchange_jobs import (
    CONSENSUS,
    CONSENSUS_PREVIEW,
    DATASET_EXPORT,
    EXCHANGES,
    GUARDED_DETECTION_EXPORT,
    GLOBAL_DETECTION_EXPORT,
    GLOBAL_DETECTION_RESULT,
    STANDARD_ENSEMBLE,
    REVIEW_ADVICE,
    TUNING_PREVIEW,
    SCIENTIFIC_REPORTS,
    SCIENTIFIC_REPORT_PDF,
    OSM_IMPORTS,
    OSM_ONLINE,
    OSM_PBF,
    CLASSICAL_MODELS,
    REVIEW_EXPORT,
    REVIEW_EXPORT_V1,
)
from .infrastructure.data.manifest import ProjectError, external
from .infrastructure.data.project import Project
from .infrastructure.execution import Cancelled
from .lifecycle import ExitCode, JobLifecycle, JobState
from .science import curvature, lrm, tpi
from .science.detection import (
    DETECTORS,
    METRIC_HOUGH_DESCRIPTORS,
    MASKED_DESCRIPTOR,
    POST_DESCRIPTOR,
    SCALE_DESCRIPTOR,
    validate_hough_version,
    validate_options,
    validate_post_version,
    validate_scale_version,
)
from .science.hillshade import VERSION as HILLSHADE_VERSION
from .science.hillshade import (
    MULTIDIRECTIONAL_DESCRIPTOR,
    MULTIDIRECTIONAL_ID,
    Illumination,
    MultidirectionalIllumination,
)
from .science.slope import DESCRIPTOR as SLOPE_DESCRIPTOR, SlopeParameters
from .wire import (
    Cancel,
    EventKind,
    WorkerEvent,
    decode_command,
    encode_event,
    encode_version_offer,
    read_frame,
    MAX_FRAME_BYTES,
)


def _control_frames(source, stop):
    """Yield bounded control records without blocking Worker shutdown on stdin."""
    try:
        descriptor = source.fileno()
    except (AttributeError, OSError):
        while not stop.is_set():
            frame = read_frame(source)
            if frame is None:
                return
            yield frame
        return
    if os.name == "nt":
        import ctypes
        import ctypes.wintypes
        import msvcrt

        peek = ctypes.windll.kernel32.PeekNamedPipe
        peek.argtypes = (
            ctypes.wintypes.HANDLE,
            ctypes.wintypes.LPVOID,
            ctypes.wintypes.DWORD,
            ctypes.POINTER(ctypes.wintypes.DWORD),
            ctypes.POINTER(ctypes.wintypes.DWORD),
            ctypes.POINTER(ctypes.wintypes.DWORD),
        )
        peek.restype = ctypes.wintypes.BOOL
        handle = ctypes.wintypes.HANDLE(msvcrt.get_osfhandle(descriptor))
    pending = bytearray()
    while not stop.is_set():
        if b"\n" in pending:
            end = pending.index(b"\n") + 1
            frame = bytes(pending[:end])
            del pending[:end]
            yield frame
            continue
        if len(pending) > MAX_FRAME_BYTES:
            raise ContractError(ErrorCode.INVALID_FRAME)
        if os.name == "nt":
            available = ctypes.wintypes.DWORD()
            if not peek(handle, None, 0, None, ctypes.byref(available), None):
                if pending:
                    raise ContractError(ErrorCode.INVALID_FRAME)
                return
            count = available.value
            if not count:
                stop.wait(0.02)
                continue
        else:
            ready, _, _ = select.select([descriptor], [], [], 0.02)
            if not ready:
                continue
            count = MAX_FRAME_BYTES + 1
        chunk = os.read(descriptor, min(count, MAX_FRAME_BYTES + 1))
        if not chunk:
            if pending:
                raise ContractError(ErrorCode.INVALID_FRAME)
            return
        pending.extend(chunk)


def _parameters(
    job: Job,
) -> tuple[
    Illumination | MultidirectionalIllumination | SlopeParameters | dict, int, int
]:
    if job.algorithm == GLOBAL_DETECTION_RESULT.algorithm:
        from .science.global_hough import validate_profile

        registry = AlgorithmRegistry()
        registry.register(GLOBAL_DETECTION_RESULT)
        values = dict(registry.validate(job))
        try:
            validate_profile(**values)
        except (TypeError, ValueError, OverflowError):
            raise ContractError(ErrorCode.INVALID_PARAMETERS) from None
        band, tile = values.pop("band"), values.pop("tile")
        return values, band, tile
    if job.algorithm.id in DETECTORS:
        registry = AlgorithmRegistry()
        registry.register(DETECTORS[job.algorithm.id])
        metric = METRIC_HOUGH_DESCRIPTORS.get(job.algorithm.id)
        if metric is not None:
            registry.register(metric)
        if job.algorithm.id == POST_DESCRIPTOR.algorithm.id:
            registry.register(POST_DESCRIPTOR)
            registry.register(SCALE_DESCRIPTOR)
            registry.register(MASKED_DESCRIPTOR)
        values = dict(registry.validate(job))
        if job.algorithm == MASKED_DESCRIPTOR.algorithm:
            values["mixed_validity"] = True
        band = values.pop("band")
        if band < 1:
            raise ContractError(ErrorCode.INVALID_PARAMETERS)
        try:
            validate_hough_version(values.get("hough"), job.algorithm.version)
            validate_post_version(values.get("postprocess"), job.algorithm.version)
            validate_scale_version(values.get("scale_factor"), job.algorithm.version)
            validate_options(**values)
        except (TypeError, ValueError, OverflowError):
            raise ContractError(ErrorCode.INVALID_PARAMETERS) from None
        return values, band, 512
    if job.algorithm.id not in {
        "hillshade",
        "slope",
        MULTIDIRECTIONAL_ID,
        curvature.ALGORITHM,
        tpi.ALGORITHM,
        lrm.ALGORITHM,
    }:
        raise ContractError(ErrorCode.UNKNOWN_OPERATION)
    if job.algorithm.id in {
        "slope",
        MULTIDIRECTIONAL_ID,
        curvature.ALGORITHM,
        tpi.ALGORITHM,
        lrm.ALGORITHM,
    }:
        registry = AlgorithmRegistry()
        registry.register(SLOPE_DESCRIPTOR)
        registry.register(curvature.DESCRIPTOR)
        registry.register(tpi.DESCRIPTOR)
        registry.register(lrm.DESCRIPTOR)
        registry.register(MULTIDIRECTIONAL_DESCRIPTOR)
        registry.resolve(job.algorithm)
    elif job.algorithm.version != HILLSHADE_VERSION:
        raise ContractError(ErrorCode.UNSUPPORTED_ALGORITHM_VERSION)
    if job.resource_profile != "standard" or set(job.inputs) != {"source"}:
        raise ContractError(ErrorCode.INVALID_INPUTS)
    values = dict(
        registry.validate(job)
        if job.algorithm.id
        in {MULTIDIRECTIONAL_ID, curvature.ALGORITHM, tpi.ALGORITHM, lrm.ALGORITHM}
        else job.parameters
    )
    optional = {"band", "tile"}
    if job.algorithm.id in {tpi.ALGORITHM, lrm.ALGORITHM}:
        required = {"vertical_metres_per_unit", "radius_m"}
        optional.add("vertical_unit")
        default_tile = tpi.DEFAULT_TILE
        parameter_type = tpi.TPIParameters
    elif job.algorithm.id in {"slope", curvature.ALGORITHM}:
        required = {"vertical_metres_per_unit"}
        optional.add("vertical_unit")
        default_tile = 1024
        parameter_type = SlopeParameters
    elif job.algorithm.id == MULTIDIRECTIONAL_ID:
        required = {"vertical_metres_per_unit"}
        optional.update(("azimuths", "weights", "altitude", "z_factor"))
        default_tile = 512
        parameter_type = MultidirectionalIllumination
    else:
        required = {"azimuth", "altitude", "z_factor", "vertical_metres_per_unit"}
        default_tile = 512
        parameter_type = Illumination
    if required - values.keys() or values.keys() - (required | optional):
        raise ContractError(ErrorCode.INVALID_PARAMETERS)
    band = values.pop("band", 1)
    tile = values.pop("tile", default_tile)
    if type(band) is not int or band < 1 or type(tile) is not int or tile < 1:
        raise ContractError(ErrorCode.INVALID_PARAMETERS)
    try:
        return parameter_type(**values), band, tile
    except (TypeError, ValueError, OverflowError):
        raise ContractError(ErrorCode.INVALID_PARAMETERS) from None


def serve(
    project_root: Path,
    source,
    target,
    *,
    exchange_target=None,
    review_snapshot=None,
    osm_source=None,
    dataset_archive=None,
    consensus_sources=(),
    pdf_writer=None,
) -> ExitCode:
    """Consume one job and cooperative cancellation records from binary streams."""
    try:
        frame = read_frame(source)
        if frame is None:
            return ExitCode.INVALID_REQUEST
        job = decode_command(frame)
        if not isinstance(job, Job):
            return ExitCode.INVALID_REQUEST
        exchange = EXCHANGES.get(job.algorithm.id)
        training_job = CLASSICAL_MODELS.get(job.algorithm.id)
        if exchange is None:
            if (
                exchange_target is not None
                or review_snapshot is not None
                or osm_source is not None
                or dataset_archive is not None
                or consensus_sources
            ):
                return ExitCode.INVALID_REQUEST
            parameters, band, tile = _parameters(job)
        else:
            if (
                exchange_target is None
                or (exchange is TUNING_PREVIEW and review_snapshot is not None)
                or (exchange is STANDARD_ENSEMBLE and review_snapshot is not None)
                or (exchange is SCIENTIFIC_REPORT_PDF and pdf_writer is None)
                or (exchange in SCIENTIFIC_REPORTS and review_snapshot is not None)
                or ((exchange in OSM_IMPORTS) != (osm_source is not None))
                or (
                    (exchange in OSM_IMPORTS or exchange is OSM_ONLINE)
                    and review_snapshot is not None
                )
                or (
                    (exchange is DATASET_EXPORT or training_job is not None)
                    and review_snapshot is None
                )
                or ((training_job is not None) != (dataset_archive is not None))
                or (
                    exchange
                    in (
                        STANDARD_ENSEMBLE,
                        GUARDED_DETECTION_EXPORT,
                        GLOBAL_DETECTION_EXPORT,
                    )
                    and review_snapshot is not None
                )
                or bool(consensus_sources) != (exchange in CONSENSUS)
                or (exchange in CONSENSUS and review_snapshot is not None)
            ):
                return ExitCode.INVALID_REQUEST
            exchange_target = external(str(exchange_target))
            if exchange_target.resolve().is_relative_to(project_root.resolve()):
                return ExitCode.INVALID_REQUEST
            if review_snapshot is not None:
                review_snapshot = external(str(review_snapshot))
            consensus_sources = tuple(external(str(path)) for path in consensus_sources)
            if osm_source is not None:
                osm_source = external(str(osm_source))
            if dataset_archive is not None:
                dataset_archive = external(str(dataset_archive))
            registry = AlgorithmRegistry()
            registry.register(exchange)
            if exchange is REVIEW_EXPORT:
                registry.register(REVIEW_EXPORT_V1)
            parameters = dict(registry.validate(job))
            if exchange is GUARDED_DETECTION_EXPORT:
                band = parameters.pop("band")
                parameters["mixed_validity"] = True
                if band < 1:
                    return ExitCode.INVALID_REQUEST
                try:
                    validate_options(**parameters)
                except (TypeError, OverflowError):
                    return ExitCode.INVALID_REQUEST
            elif exchange is GLOBAL_DETECTION_EXPORT:
                from .science.global_hough import validate_profile

                try:
                    validate_profile(**parameters)
                except (TypeError, OverflowError):
                    return ExitCode.INVALID_REQUEST
        detached = exchange in (GUARDED_DETECTION_EXPORT, GLOBAL_DETECTION_EXPORT)
        project = Project(project_root) if detached else Project.open(project_root)
        try:
            snapshot = (
                project.snapshot(detached=True) if detached else project.snapshot()
            )
        except BaseException:
            project.close()
            raise
        if snapshot["project_id"] != str(job.project.id):
            project.close()
            return ExitCode.INVALID_REQUEST
        selected_source = None
        if exchange is None or detached:
            source_id = str(job.inputs["source"].id)
            selected_source = next(
                (
                    asset
                    for asset in snapshot["assets"]
                    if asset["asset_id"] == source_id
                ),
                None,
            )
            if selected_source is None:
                project.close()
                return ExitCode.INVALID_REQUEST
    except (ContractError, ProjectError, ValueError, OSError):
        return ExitCode.INVALID_REQUEST

    lifecycle = JobLifecycle(job)
    lock = Lock()
    sequence = 0
    invalid_control = False
    stop_controls = Event()

    def emit(kind, data=None):
        nonlocal sequence
        sequence += 1
        event = WorkerEvent(kind, job.id, sequence, datetime.now(UTC), data)
        lifecycle.accept(event)
        target.write(encode_event(event))
        target.flush()

    def cancelled():
        with lock:
            return invalid_control or lifecycle.state is JobState.CANCEL_REQUESTED

    def before_commit():
        with lock:
            if invalid_control or lifecycle.state is JobState.CANCEL_REQUESTED:
                raise Cancelled()
            emit(EventKind.COMMIT_STARTED)

    def progress(fraction):
        if fraction >= 1:
            return
        with lock:
            if lifecycle.state is JobState.RUNNING:
                emit(EventKind.PROGRESS, min(99, int(fraction * 100)))

    def commands():
        nonlocal invalid_control
        try:
            for record in _control_frames(source, stop_controls):
                command = decode_command(record)
                with lock:
                    if not isinstance(command, Cancel):
                        if lifecycle.state in (
                            JobState.RUNNING,
                            JobState.CANCEL_REQUESTED,
                        ):
                            invalid_control = True
                        return
                    if lifecycle.can_acknowledge_cancel(command):
                        emit(EventKind.CANCEL_REQUESTED)
        except (ContractError, OSError):
            logging.getLogger(__name__).warning("Invalid Worker control record")
            with lock:
                if lifecycle.state in (JobState.RUNNING, JobState.CANCEL_REQUESTED):
                    invalid_control = True

    with lock:
        emit(EventKind.STARTED)
    reader = Thread(target=commands, daemon=True)
    reader.start()
    try:
        if job.algorithm == GLOBAL_DETECTION_RESULT.algorithm:
            result = project.register_global_detection(
                source_id=str(job.inputs["source"].id),
                job_id=str(job.id),
                band=band,
                tile=tile,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
                **parameters,
            )
            artifact = ArtifactRef(UUID(result), "vector")
        elif exchange is None:
            result_id = project.register_result(
                source_id=str(job.inputs["source"].id),
                job_id=str(job.id),
                **(
                    {
                        "curvature"
                        if job.algorithm.id == curvature.ALGORITHM
                        else "tpi"
                        if job.algorithm.id == tpi.ALGORITHM
                        else "local_relief"
                        if job.algorithm.id == lrm.ALGORITHM
                        else "slope": parameters
                    }
                    if isinstance(parameters, SlopeParameters)
                    else {"detection": parameters}
                    if isinstance(parameters, dict)
                    else {"light": parameters}
                ),
                band=band,
                tile=tile,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(
                UUID(result_id), "vector" if isinstance(parameters, dict) else "raster"
            )
        elif exchange is DATASET_EXPORT:
            from .infrastructure.data.dataset_export import export_dataset

            export_dataset(
                project,
                review_snapshot,
                exchange_target,
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "dataset_archive")
        elif exchange is REVIEW_ADVICE:
            from .infrastructure.data.review_advice_export import export_review_advice

            export_review_advice(
                project,
                review_path=review_snapshot,
                destination=exchange_target,
                actor_id="desktop-user",
                job_id=str(job.id),
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "review_advice")
        elif exchange is TUNING_PREVIEW:
            from .infrastructure.data.tuning_export import export_tuning_preview

            export_tuning_preview(
                project,
                str(job.inputs["source"].id),
                exchange_target,
                actor_id="desktop-user",
                job_id=str(job.id),
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "tuning_preview")
        elif exchange in SCIENTIFIC_REPORTS:
            from .science.report import export_scientific_report

            export_scientific_report(
                project_root,
                str(job.inputs["source"].id),
                exchange_target,
                output_format="pdf" if exchange is SCIENTIFIC_REPORT_PDF else "html",
                pdf_writer=pdf_writer,
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "scientific_report")
        elif exchange is OSM_ONLINE:
            from .infrastructure.gis.osm_context import export_online_osm_context

            export_online_osm_context(
                exchange_target,
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "osm_context")
        elif exchange in OSM_IMPORTS:
            from .infrastructure.gis.osm_context import export_osm_context

            export_osm_context(
                osm_source,
                exchange_target,
                pbf=exchange is OSM_PBF,
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "osm_context")
        elif training_job is not None:
            from .infrastructure.data.ml_dataset import export_trained_forest

            export_trained_forest(
                project,
                dataset_archive,
                review_snapshot,
                exchange_target,
                method=training_job[1],
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, next(iter(exchange.output_kinds)))
        elif exchange is GLOBAL_DETECTION_EXPORT:
            project.export_global_detection(
                str(job.inputs["source"].id),
                exchange_target,
                source_version_id=selected_source["source_version_id"],
                source_checksum=selected_source["checksum"],
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
                **parameters,
            )
            artifact = ArtifactRef(job.id, "global_detection_geopackage")
        elif exchange is GUARDED_DETECTION_EXPORT:
            project.export_guarded_detection(
                str(job.inputs["source"].id),
                exchange_target,
                parameters,
                source_version_id=selected_source["source_version_id"],
                source_checksum=selected_source["checksum"],
                band=band,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "detection_geojson")
        elif exchange is STANDARD_ENSEMBLE:
            from .science.ensemble_standard import export_standard_ensemble

            export_standard_ensemble(
                project,
                str(job.inputs["source"].id),
                exchange_target,
                **parameters,
                cancelled=cancelled,
                progress=progress,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "standard_ensemble")
        elif exchange in CONSENSUS:
            from .infrastructure.data.consensus import (
                Adjudication,
                export_consensus,
                export_consensus_preview,
            )

            if exchange is CONSENSUS_PREVIEW:
                export_consensus_preview(
                    project,
                    consensus_sources,
                    exchange_target,
                    cancelled=cancelled,
                    on_commit_started=before_commit,
                )
                artifact = ArtifactRef(job.id, "consensus_preview")
            else:
                selections = {}
                for key, choice in parameters["choices"].items():
                    fid = int(key)
                    if (
                        fid <= 0
                        or str(fid) != key
                        or choice.keys() != {"source_set", "reason"}
                    ):
                        raise ValueError(
                            "Invalid consensus candidate or decision fields"
                        )
                    selections[fid] = Adjudication(
                        UUID(choice["source_set"])
                        if choice["source_set"] is not None
                        else None,
                        choice["reason"],
                    )
                export_consensus(
                    project,
                    consensus_sources,
                    exchange_target,
                    adjudicator=UUID(parameters["adjudicator"]),
                    choices=selections,
                    confirmed_digest=parameters["confirmed_digest"],
                    cancelled=cancelled,
                    on_commit_started=before_commit,
                )
                artifact = ArtifactRef(job.id, "consensus_snapshot")
        else:
            from .infrastructure.data.review_snapshot import record_review_snapshot

            record_review_snapshot(
                project,
                destination=exchange_target,
                previous=review_snapshot,
                max_format=1 if job.algorithm == REVIEW_EXPORT_V1.algorithm else 2,
                **parameters,
                cancelled=cancelled,
                on_commit_started=before_commit,
            )
            artifact = ArtifactRef(job.id, "annotation_snapshot")
        with lock:
            if invalid_control:
                return ExitCode.INVALID_REQUEST
            emit(EventKind.ARTIFACT_CREATED, artifact)
            emit(
                EventKind.COMPLETED,
                JobResult(job.id, job.algorithm, (artifact,)),
            )
        return ExitCode.COMPLETED
    except Cancelled:
        with lock:
            if invalid_control:
                return ExitCode.INVALID_REQUEST
            if lifecycle.state is JobState.RUNNING:
                emit(EventKind.CANCEL_REQUESTED)
            emit(EventKind.CANCELLED)
        return ExitCode.CANCELLED
    except Exception:
        logging.getLogger(__name__).exception("Worker execution failed")
        with lock:
            emit(EventKind.FAILED, ErrorCode.EXECUTION_FAILED)
        return ExitCode.FAILED
    finally:
        project.close()
        stop_controls.set()
        reader.join()


def main(*, pdf_writer=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?", type=Path)
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--exchange-target", type=Path)
    parser.add_argument("--review-snapshot", type=Path)
    parser.add_argument("--osm-source", type=Path)
    parser.add_argument("--dataset-archive", type=Path)
    parser.add_argument("--consensus-source", type=Path, action="append", default=[])
    args = parser.parse_args()
    if args.probe:
        sys.stdout.buffer.write(encode_version_offer())
        return ExitCode.COMPLETED
    if args.project is None:
        parser.error("project path required")
    return serve(
        args.project,
        sys.stdin.buffer.raw,
        sys.stdout.buffer,
        exchange_target=args.exchange_target,
        review_snapshot=args.review_snapshot,
        osm_source=args.osm_source,
        dataset_archive=args.dataset_archive,
        consensus_sources=args.consensus_source,
        pdf_writer=pdf_writer,
    )


if __name__ == "__main__":
    raise SystemExit(main())
