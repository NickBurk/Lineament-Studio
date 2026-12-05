"""Small QGIS-side client for Wire 1.0 progress and cancellation frames."""

import json
import os
from pathlib import Path
from time import monotonic
from uuid import uuid4

from qgis.PyQt.QtCore import QProcess, QProcessEnvironment

_MAX_FRAME = 64 * 1024


def _process(runtime, args):
    process = QProcess()
    env = QProcessEnvironment.systemEnvironment()
    for key in env.keys():
        if key in {"PYTHONPATH", "PYTHONHOME"} or key.startswith(
            ("QGIS_", "GDAL_", "PROJ_")
        ):
            env.remove(key)
    env.insert("PROJ_NETWORK", "OFF")
    if os.name == "nt":
        windows = Path(env.value("SystemRoot", r"C:\Windows"))
        env.insert(
            "PATH",
            os.pathsep.join(map(str, (runtime.parent, windows / "System32", windows))),
        )
        env.remove("QT_PLUGIN_PATH")
        env.remove("QT_QPA_PLATFORM_PLUGIN_PATH")
    process.setProcessEnvironment(env)
    process.start(str(runtime), args)
    if not process.waitForStarted(5000):
        raise ValueError("The selected Lineament Studio runtime could not start.")
    return process


def _verify_runtime(runtime):
    if not runtime.is_absolute() or not runtime.is_file():
        raise ValueError("Select an existing, absolute Lineament Studio executable.")
    process = _process(runtime, ["--worker", "--probe"])
    try:
        if not process.waitForFinished(8000) or process.exitCode() != 0:
            raise ValueError("Lineament Studio runtime handshake failed.")
        raw = bytes(process.readAllStandardOutput())
        if len(raw) > _MAX_FRAME:
            raise ValueError(
                "Lineament Studio runtime handshake exceeded its size limit."
            )
        offer = json.loads(raw)
        if offer.get("type") != "hello" or "1.0" not in offer.get(
            "supported_versions", ()
        ):
            raise ValueError("Expected a Lineament Studio runtime supporting Wire 1.0.")
    finally:
        if process.state() != QProcess.NotRunning:
            process.kill()
            process.waitForFinished(3000)


def run_single(runtime, dem, output, feedback):
    return run_processing(runtime, dem, output, feedback, mode="SINGLE")


def run_processing(runtime, dem, output, feedback, *, mode, distance_m=0):
    if feedback.isCanceled():
        return False
    _verify_runtime(runtime)
    if output.exists() or output.is_symlink():
        raise ValueError("Select a new processing output file.")
    job = str(uuid4())
    arguments = [
        "--qgis-process",
        "--version",
        "1",
        "--job-id",
        job,
        "--mode",
        mode,
        "--dem",
        str(dem.absolute()),
        "--output",
        str(output.absolute()),
    ]
    if mode == "ENSEMBLE":
        arguments.extend(("--distance-m", str(distance_m)))
    process = _process(runtime, arguments)
    sequence = 0
    terminal = None
    deadline = None
    committing = False
    buffer = bytearray()
    try:
        while True:
            process.waitForReadyRead(50)
            buffer.extend(bytes(process.readAllStandardOutput()))
            process.readAllStandardError()  # Drain diagnostics without disclosing local paths.
            while b"\n" in buffer:
                boundary = buffer.index(b"\n") + 1
                if boundary > _MAX_FRAME:
                    raise ValueError("Processing Worker emitted an oversized event.")
                message = json.loads(bytes(buffer[:boundary]))
                del buffer[:boundary]
                sequence += 1
                if (
                    type(message) is not dict
                    or type(message.get("sequence")) is not int
                    or message.get("job_id") != job
                    or message.get("sequence") != sequence
                    or message.get("protocol_version") != "1.0"
                    or terminal is not None
                ):
                    raise ValueError("Processing Worker event stream is inconsistent.")
                kind = message.get("type")
                if kind == "progress":
                    percent = message.get("percent")
                    if type(percent) is not int or not 0 <= percent <= 100:
                        raise ValueError("Processing Worker progress is invalid.")
                    feedback.setProgress(percent)
                elif kind == "commit_started":
                    committing = True
                elif kind in ("completed", "cancelled", "failed"):
                    terminal = kind
            if len(buffer) > _MAX_FRAME:
                raise ValueError("Processing Worker emitted an oversized frame.")
            if process.state() == QProcess.NotRunning:
                break
            if feedback.isCanceled() and deadline is None and not committing:
                cancel = {"type": "cancel", "job_id": job, "protocol_version": "1.0"}
                process.write(json.dumps(cancel).encode("utf-8") + b"\n")
                deadline = monotonic() + 10
            if deadline is not None and not committing and monotonic() >= deadline:
                raise ValueError("Processing Worker did not acknowledge cancellation.")
        if buffer:
            raise ValueError("Processing Worker exited with a partial event.")
        if terminal == "cancelled" and process.exitCode() == 3 and not output.exists():
            return False
        if terminal != "completed" or process.exitCode() != 0 or not output.is_file():
            raise ValueError("Lineament Studio failed to publish a processing result.")
        feedback.setProgress(100)
        return True
    finally:
        if process.state() != QProcess.NotRunning:
            process.kill()
            process.waitForFinished(3000)
