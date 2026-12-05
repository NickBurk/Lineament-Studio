"""Bounded offline Random Forest for explicitly reviewed candidate geometry."""

import math
from dataclasses import dataclass

from lineament_core.infrastructure.execution import check_cancelled, notify

from .structure import metrics

VERSION = "1.0.0"
FEATURES = (
    "length_m",
    "straightness",
    "deflection_deg",
    "deflection_deg_per_m",
    "axial_sine",
    "axial_cosine",
)
SPLITS = ("train", "validation", "test")
MAX_EXAMPLES = 2_000
PARAMETERS = {"tree_count": 64, "max_depth": 12, "min_samples": 2}


@dataclass(frozen=True, slots=True)
class Example:
    identity: str
    geometry: tuple[tuple[float, float], ...]
    split: str
    label: int


def _features(geometry, metres_per_unit):
    measured = metrics(geometry, metres_per_unit=metres_per_unit)
    angle = measured.bearing_deg
    doubled = 0 if angle is None else math.radians(2 * angle)
    return (
        measured.length_m,
        measured.straightness,
        measured.deflection_deg,
        measured.deflection_deg_per_m,
        0 if angle is None else math.sin(doubled),
        0 if angle is None else math.cos(doubled),
    )


def _score(observed, inferred):
    tp = fp = tn = fn = 0
    for truth, guess in zip(observed, inferred, strict=True):
        if guess not in (0, 1):
            raise ValueError("Training produced an invalid class")
        if truth:
            tp += int(guess)
            fn += 1 - int(guess)
        else:
            fp += int(guess)
            tn += 1 - int(guess)
    return {
        "confusion": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "balanced_accuracy": ((tp / (tp + fn)) + (tn / (tn + fp))) / 2,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn),
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    }


def training_arrays(examples, metres_per_unit, seed, cancelled):
    import numpy as np

    if type(seed) is not int or not -(2**31) <= seed < 2**31:
        raise ValueError("Training seed must be a signed 32-bit integer")
    rows = {key: [] for key in SPLITS}
    seen = set()
    traces = {}
    for example in examples:
        check_cancelled(cancelled)
        if (
            example.identity in seen
            or len(seen) == MAX_EXAMPLES
            or example.split not in rows
            or type(example.label) is not int
            or example.label not in (0, 1)
        ):
            raise ValueError("Invalid or unbounded training example")
        seen.add(example.identity)
        geometry = min(example.geometry, example.geometry[::-1])
        if traces.setdefault(geometry, example.split) != example.split:
            raise ValueError("Identical candidate geometry leaks across spatial splits")
        rows[example.split].append(
            (example.identity, _features(geometry, metres_per_unit), example.label)
        )
    arrays = {}
    for split, samples in rows.items():
        samples.sort()
        if {label for _, _, label in samples} != {0, 1}:
            raise ValueError(f"{split} must contain both explicit classes")
        features = np.asarray([item for _, item, _ in samples], dtype="float32")
        if not np.isfinite(features).all():
            raise ValueError("Training features exceed Float32 range")
        labels = np.asarray([label for _, _, label in samples], dtype="int32")
        arrays[split] = features, labels
    return arrays, {
        split: [name for name, _, _ in values] for split, values in rows.items()
    }


def train_forest(
    examples,
    metres_per_unit,
    model_path,
    *,
    seed=1,
    cancelled=lambda: False,
    progress=lambda _: None,
):
    """Fit once on train, evaluate each split once and save the generated model."""
    import cv2

    arrays, identities = training_arrays(examples, metres_per_unit, seed, cancelled)
    check_cancelled(cancelled)
    forest = cv2.ml.RTrees_create()
    forest.setMaxDepth(PARAMETERS["max_depth"])
    forest.setMinSampleCount(PARAMETERS["min_samples"])
    # Use square-root feature sampling, and a count rather than convergence stop.
    forest.setActiveVarCount(math.isqrt(len(FEATURES)))
    forest.setTermCriteria((cv2.TERM_CRITERIA_MAX_ITER, PARAMETERS["tree_count"], 0))
    threads = cv2.getNumThreads()
    cv2.setNumThreads(1)
    cv2.setRNGSeed(seed)
    try:
        if not forest.train(arrays["train"][0], cv2.ml.ROW_SAMPLE, arrays["train"][1]):
            raise ValueError("OpenCV did not train a forest")
        notify(progress, 0.75)
        report = {}
        for split, (features, labels) in arrays.items():
            check_cancelled(cancelled)
            result = forest.predict(features)[1].ravel()
            report[split] = _score(labels, result)
        check_cancelled(cancelled)
        # OpenCV FileStorage narrows paths on Windows. Serialize YAML in memory
        # and let Python write the bytes using the native Unicode path API.
        storage = cv2.FileStorage(
            "",
            cv2.FILE_STORAGE_WRITE
            | cv2.FILE_STORAGE_MEMORY
            | cv2.FILE_STORAGE_FORMAT_YAML,
        )
        try:
            forest.write(storage, forest.getDefaultName())
            serialized = storage.releaseAndGetString()
        finally:
            storage.release()
        check_cancelled(cancelled)
        if not serialized:
            raise ValueError("OpenCV did not serialize the fitted forest")
        with model_path.open("xb") as target:
            target.write(serialized.encode("utf-8"))
    finally:
        cv2.setNumThreads(threads)
    return {
        "version": VERSION,
        "runtime": {"opencv": cv2.__version__},
        "method": "opencv-random-forest",
        "seed": seed,
        "feature_schema_version": 1,
        "features": FEATURES,
        "parameters": {**PARAMETERS, "active_feature_count": math.isqrt(len(FEATURES))},
        "metrics": report,
        "confidence": "uncalibrated-classification",
        "examples": identities,
    }
