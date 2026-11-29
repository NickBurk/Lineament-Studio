"""Single-job JSONL Worker for the installed raster algorithms."""

import argparse
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock, Thread
from uuid import UUID

from .application import AlgorithmRegistry, Job
from .diagnostics import ContractError, ErrorCode
from .domain import ArtifactRef, JobResult
from .infrastructure.data.manifest import ProjectError
from .infrastructure.data.project import Project
from .infrastructure.execution import Cancelled
from .lifecycle import ExitCode, JobLifecycle, JobState
from .science.hillshade import VERSION as HILLSHADE_VERSION, Illumination
from .science.slope import DESCRIPTOR as SLOPE_DESCRIPTOR, SlopeParameters
from .wire import (
    Cancel,
    EventKind,
    WorkerEvent,
    decode_command,
    encode_event,
    encode_version_offer,
    read_frame,
)


def _parameters(job: Job) -> tuple[Illumination | SlopeParameters, int, int]:
    if job.algorithm.id not in {"hillshade", "slope"}:
        raise ContractError(ErrorCode.UNKNOWN_OPERATION)
    if job.algorithm.id == "slope":
        registry = AlgorithmRegistry()
        registry.register(SLOPE_DESCRIPTOR)
        registry.resolve(job.algorithm)
    elif job.algorithm.version != HILLSHADE_VERSION:
        raise ContractError(ErrorCode.UNSUPPORTED_ALGORITHM_VERSION)
    if job.resource_profile != "standard" or set(job.inputs) != {"source"}:
        raise ContractError(ErrorCode.INVALID_INPUTS)
    values = dict(job.parameters)
    optional = {"band", "tile"}
    if job.algorithm.id == "slope":
        required = {"vertical_metres_per_unit"}
        optional.add("vertical_unit")
        default_tile = 1024
        parameter_type = SlopeParameters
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
    except (TypeError, ValueError):
        raise ContractError(ErrorCode.INVALID_PARAMETERS) from None


def serve(project_root: Path, source, target) -> ExitCode:
    """Consume one job and cooperative cancellation records from binary streams."""
    try:
        frame = read_frame(source)
        if frame is None:
            return ExitCode.INVALID_REQUEST
        job = decode_command(frame)
        if not isinstance(job, Job):
            return ExitCode.INVALID_REQUEST
        parameters, band, tile = _parameters(job)
        project = Project.open(project_root)
        try:
            snapshot = project.snapshot()
        except BaseException:
            project.close()
            raise
        if snapshot["project_id"] != str(job.project.id):
            project.close()
            return ExitCode.INVALID_REQUEST
        if not any(
            a["asset_id"] == str(job.inputs["source"].id) for a in snapshot["assets"]
        ):
            project.close()
            return ExitCode.INVALID_REQUEST
    except (ContractError, ProjectError, ValueError, OSError):
        return ExitCode.INVALID_REQUEST

    lifecycle = JobLifecycle(job)
    lock = Lock()
    sequence = 0
    invalid_control = False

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
        while True:
            try:
                record = read_frame(source)
                if record is None:
                    return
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
                return

    with lock:
        emit(EventKind.STARTED)
    reader = Thread(target=commands, daemon=True)
    reader.start()
    try:
        result_id = project.register_result(
            source_id=str(job.inputs["source"].id),
            job_id=str(job.id),
            **(
                {"slope": parameters}
                if isinstance(parameters, SlopeParameters)
                else {"light": parameters}
            ),
            band=band,
            tile=tile,
            cancelled=cancelled,
            progress=progress,
            on_commit_started=before_commit,
        )
        with lock:
            if invalid_control:
                return ExitCode.INVALID_REQUEST
            artifact = ArtifactRef(UUID(result_id), "raster")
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
        # The parent closes its write channel after the terminal event. Wait for
        # the control reader to leave BufferedReader before interpreter teardown.
        reader.join(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    if args.probe:
        sys.stdout.buffer.write(encode_version_offer())
        return ExitCode.COMPLETED
    if args.project is None:
        parser.error("project path required")
    return serve(args.project, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    raise SystemExit(main())
