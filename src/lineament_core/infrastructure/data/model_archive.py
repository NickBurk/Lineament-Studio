"""Validate the immutable training archive without loading its model."""

import json
import os
import re
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from lineament_core.science.classical_ensembles import EXTRA_TREES, GRADIENT_BOOST
from lineament_core.science.classical_ensembles import VERSION as ENSEMBLE_VERSION
from lineament_core.science.classical_forest import FEATURES, VERSION as FOREST_VERSION

from ..execution import check_cancelled
from .manifest import encode, identity

MAX_MODEL_BYTES = 16 * 1024**2
_MAX_METADATA_BYTES = 1024**2
_MAX_ARCHIVE_BYTES = MAX_MODEL_BYTES + _MAX_METADATA_BYTES + 1024**2
_METHODS = {
    "opencv-random-forest": (FOREST_VERSION, "forest.yml", {"opencv"}),
    EXTRA_TREES: (ENSEMBLE_VERSION, "model.json", {"numpy", "scikit-learn"}),
    GRADIENT_BOOST: (ENSEMBLE_VERSION, "model.json", {"numpy", "scikit-learn"}),
}
_CHECKSUM_FIELDS = (
    "model_checksum",
    "dataset_checksum",
    "annotation_snapshot_checksum",
    "candidate_checksum",
    "source_checksum",
)


def _member(archive, name, limit):
    info = archive.getinfo(name)
    if (
        not 0 < info.file_size <= limit
        or info.flag_bits & 1
        or info.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
    ):
        raise ValueError(f"Invalid model archive member: {name}")
    return info


def validate_model_archive(path, *, cancelled=lambda: False):
    """Return canonical provenance for a bounded, checksum-bound archive."""
    check_cancelled(cancelled)
    try:
        with Path(path).open("rb") as source:
            info = os.fstat(source.fileno())
            if not S_ISREG(info.st_mode) or info.st_size > _MAX_ARCHIVE_BYTES:
                raise ValueError("Model archive must be a bounded regular file")
            with ZipFile(source) as archive:
                if len(archive.infolist()) != 2:
                    raise ValueError("Model archive requires two unique members")
                metadata = _member(archive, "metadata.json", _MAX_METADATA_BYTES)
                raw = archive.read(metadata)
                report = json.loads(raw)
                if type(report) is not dict or encode(report) != raw:
                    raise ValueError("Model provenance must be canonical JSON")
                version, model, runtime = _METHODS[report["method"]]
                if set(archive.namelist()) != {"metadata.json", model}:
                    raise ValueError(
                        "Model archive members differ from declared method"
                    )
                if (
                    report["version"] != version
                    or type(report["feature_schema_version"]) is not int
                    or report["feature_schema_version"] != 1
                    or report["features"] != list(FEATURES)
                    or type(report["runtime"]) is not dict
                    or report["runtime"].keys() != runtime
                    or any(
                        type(v) is not str or not v for v in report["runtime"].values()
                    )
                    or type(report["annotation_set_revision"]) is not int
                    or report["annotation_set_revision"] < 1
                ):
                    raise ValueError("Invalid model provenance")
                identity(report["annotation_set_id"])
                identity(report["source_result_id"])
                for key in _CHECKSUM_FIELDS:
                    if not re.fullmatch(r"sha256:[0-9a-f]{64}", report[key]):
                        raise ValueError(f"Invalid model checksum field: {key}")
                payload = _member(archive, model, MAX_MODEL_BYTES)
                digest = sha256()
                with archive.open(payload) as stream:
                    while block := stream.read(1024**2):
                        check_cancelled(cancelled)
                        digest.update(block)
                if report["model_checksum"] != "sha256:" + digest.hexdigest():
                    raise ValueError("Model checksum differs from provenance")
                return report
    except (
        BadZipFile,
        KeyError,
        TypeError,
        RecursionError,
        NotImplementedError,
    ) as exc:
        raise ValueError("Invalid model archive") from exc
