"""DET-001 candidate pipeline for bounded projected DEM windows."""

from dataclasses import dataclass, replace
import math

from lineament_core.application import AlgorithmDescriptor, Parameter, ParameterType
from lineament_core.domain import AlgorithmRef
from lineament_core.infrastructure.execution import check_cancelled, notify
from lineament_core.infrastructure.gis.raster import (
    band_calibration,
    open_tiff,
    physical_samples,
    read_dem_samples,
)

from . import edlines as edlines_detector
from . import log as log_detector
from . import lsd as lsd_detector
from . import postprocess as line_processing
from .orientation import grid_bearing
from .multiscale import aggregate_dem, scale_grid
from .canny import (
    MaskEvidence,
    PercentileEvidence,
    edges,
    hough_pixel_segments,
    masked_edges,
    observed_segment,
    percentile_edges,
    projected_segments,
    validate_canny,
    validate_hough,
)


MAX_WINDOW_PIXELS = 1_000_000


DESCRIPTOR = AlgorithmDescriptor(
    algorithm=AlgorithmRef("canny_hough", "1.0.0"),
    input_names=frozenset({"source"}),
    output_kinds=frozenset({"vector"}),
    parameters={
        "window": Parameter(ParameterType.ARRAY),
        "canny": Parameter(ParameterType.OBJECT),
        "hough": Parameter(ParameterType.OBJECT),
        "band": Parameter(ParameterType.INTEGER, 1),
        "percentile": Parameter(ParameterType.BOOLEAN, False),
    },
    supports_progress=True,
    supports_cancellation=True,
    scientific_spec="03_ALGORITHMS/DETECTION_ENGINE.md",
)


LOG_DESCRIPTOR = AlgorithmDescriptor(
    algorithm=AlgorithmRef("log_hough", "1.0.0"),
    input_names=DESCRIPTOR.input_names,
    output_kinds=DESCRIPTOR.output_kinds,
    parameters={
        "window": DESCRIPTOR.parameters["window"],
        "log": Parameter(ParameterType.OBJECT),
        "hough": DESCRIPTOR.parameters["hough"],
        "band": DESCRIPTOR.parameters["band"],
    },
    supports_progress=True,
    supports_cancellation=True,
    scientific_spec="docs/architecture/adr/ADR-0005-LOG-ZERO-CROSSING.md",
)
LSD_DESCRIPTOR = AlgorithmDescriptor(
    algorithm=AlgorithmRef("lsd", "1.0.0"),
    input_names=DESCRIPTOR.input_names,
    output_kinds=DESCRIPTOR.output_kinds,
    parameters={
        "window": DESCRIPTOR.parameters["window"],
        "lsd": Parameter(ParameterType.OBJECT),
        "band": DESCRIPTOR.parameters["band"],
    },
    supports_progress=True,
    supports_cancellation=True,
    scientific_spec="03_ALGORITHMS/DETECTION_ENGINE.md",
)
EDLINES_DESCRIPTOR = AlgorithmDescriptor(
    algorithm=AlgorithmRef("edlines", "1.0.0"),
    input_names=DESCRIPTOR.input_names,
    output_kinds=DESCRIPTOR.output_kinds,
    parameters={
        "window": DESCRIPTOR.parameters["window"],
        "edlines": Parameter(ParameterType.OBJECT),
        "band": DESCRIPTOR.parameters["band"],
    },
    supports_progress=True,
    supports_cancellation=True,
    scientific_spec="03_ALGORITHMS/DETECTION_ENGINE.md",
)
DIRECT_METHODS = {"lsd": lsd_detector, "edlines": edlines_detector}

DETECTORS = {
    item.algorithm.id: item
    for item in (DESCRIPTOR, LOG_DESCRIPTOR, LSD_DESCRIPTOR, EDLINES_DESCRIPTOR)
}


METRIC_HOUGH_DESCRIPTORS = {
    descriptor.algorithm.id: replace(
        descriptor, algorithm=AlgorithmRef(descriptor.algorithm.id, "1.1.0")
    )
    for descriptor in (DESCRIPTOR, LOG_DESCRIPTOR)
}


POST_DESCRIPTOR = replace(
    DESCRIPTOR,
    algorithm=AlgorithmRef(DESCRIPTOR.algorithm.id, "1.2.0"),
    parameters={
        **DESCRIPTOR.parameters,
        "postprocess": Parameter(ParameterType.OBJECT),
    },
)


SCALE_DESCRIPTOR = replace(
    DESCRIPTOR,
    algorithm=AlgorithmRef(DESCRIPTOR.algorithm.id, "1.3.0"),
    parameters={
        **DESCRIPTOR.parameters,
        "scale_factor": Parameter(ParameterType.INTEGER),
    },
)


MASKED_DESCRIPTOR = replace(
    DESCRIPTOR,
    algorithm=AlgorithmRef(DESCRIPTOR.algorithm.id, "1.4.0"),
)


def validate_scale_version(factor, version):
    if (factor is not None) != (version == SCALE_DESCRIPTOR.algorithm.version):
        raise ValueError("Block scale requires Canny/Hough algorithm version 1.3.0")


def validate_post_version(options, version):
    if (options is not None) != (version == POST_DESCRIPTOR.algorithm.version):
        raise ValueError("Postprocessing requires Canny/Hough algorithm version 1.2.0")


def hough_options(options):
    native = dict(options)
    if "min_length_m" not in native:
        return native, None
    length = native.pop("min_length_m")
    if type(length) not in (float, int) or not 0 < length < math.inf:
        raise ValueError("Hough projected minimum length must be finite and positive")
    return native, length


def validate_hough_version(options, version):
    minimum = hough_options(options)[1] if options is not None else None
    if (minimum is not None) != (version == "1.1.0"):
        raise ValueError(
            "Projected Hough minimum length requires algorithm version 1.1.0"
        )


def validate_options(
    window,
    *,
    hough=None,
    canny=None,
    log=None,
    lsd=None,
    edlines=None,
    percentile=False,
    postprocess=None,
    scale_factor=None,
    mixed_validity=False,
):
    if len(window) != 4 or any(type(value) is not int for value in window):
        raise ValueError("Detection requires four integer window coordinates")
    col, row, width, height = window
    if (
        min(col, row) < 0
        or min(width, height) <= 0
        or width * height > MAX_WINDOW_PIXELS
    ):
        raise ValueError("Detection window is empty, oversized or outside raster")
    if type(percentile) is not bool:
        raise ValueError("Invalid threshold mode")
    shape = height, width
    if sum(option is not None for option in (canny, log, lsd, edlines)) != 1 or (
        canny is None and percentile
    ):
        raise ValueError("Select exactly one detector with a compatible threshold mode")
    if (
        type(mixed_validity) is not bool
        or mixed_validity
        and (
            canny is None
            or hough is None
            or hough_options(hough)[1] is not None
            or scale_factor is not None
            or postprocess is not None
        )
    ):
        raise ValueError(
            "Mixed validity requires native unscaled Canny/Hough without postprocessing"
        )
    if scale_factor is not None and (
        type(scale_factor) is not int
        or not 1 <= scale_factor <= 16
        or canny is None
        or postprocess is not None
        or "min_length_m" in hough
    ):
        raise ValueError("Invalid scale factor or detector combination")
    if postprocess is not None:
        if canny is None or "min_length_m" in hough:
            raise ValueError(
                "Postprocessing requires Canny and the native Hough options"
            )
        line_processing.validate_options(**postprocess)
    if lsd is not None or edlines is not None:
        if hough is not None:
            raise ValueError("Direct detectors extract segments without Hough")
        name, options = ("lsd", lsd) if lsd is not None else ("edlines", edlines)
        DIRECT_METHODS[name].validate_options(**options)
        return
    if log is not None:
        log_detector.validate_options(shape, **log)
    else:
        validate_canny(shape, percentile=percentile, **canny)
    validate_hough(shape, **hough_options(hough)[0])


@dataclass(frozen=True)
class WindowDetection:
    crs_wkt: str
    elevation_min: float
    elevation_max: float
    thresholds: PercentileEvidence | None
    segments: tuple
    band: int
    window: tuple[int, int, int, int]
    canny: tuple
    hough: tuple
    opencv_version: str
    log: tuple | None = None
    lsd: tuple | None = None
    edlines: tuple | None = None
    postprocess: tuple | None = None
    raw_count: int | None = None
    contributors: tuple = ()
    scale: dict | None = None
    mask: MaskEvidence | None = None
    mask_runtime: tuple = ()

    def lineage(self):
        return [
            {"fid": fid, "contributors": list(group)}
            for fid, group in enumerate(self.contributors, 1)
        ]

    def direct_method(self):
        for key in DIRECT_METHODS:
            options = getattr(self, key)
            if options is not None:
                return key, dict(options)
        return None


def detect_dem_window(
    source,
    window,
    *,
    hough=None,
    canny=None,
    log=None,
    lsd=None,
    edlines=None,
    percentile=False,
    band=1,
    postprocess=None,
    scale_factor=None,
    mixed_validity=False,
    cancelled=lambda: False,
    progress=lambda fraction: None,
):
    """Detect lines in a bounded window, with explicit opt-in to guarded Canny."""
    import cv2
    import numpy as np

    check_cancelled(cancelled)
    coordinates = (window.col_off, window.row_off, window.width, window.height)
    if any(not np.isfinite(x) or int(x) != x for x in coordinates):
        raise ValueError("Detection requires an integral raster window")
    col, row, width, height = map(int, coordinates)
    validate_options(
        (col, row, width, height),
        canny=canny,
        log=log,
        lsd=lsd,
        edlines=edlines,
        hough=hough,
        percentile=percentile,
        postprocess=postprocess,
        scale_factor=scale_factor,
        mixed_validity=mixed_validity,
    )
    if scale_factor is not None:
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from rasterio.windows import Window

        with open_tiff(source) as dataset:
            scale = scale_grid(
                dataset.width, dataset.height, dataset.transform, scale_factor
            )
        with TemporaryDirectory() as folder:
            scaled = Path(folder) / "scale.tif"
            aggregate_dem(
                source,
                scaled,
                factor=scale_factor,
                region=window,
                band=band,
                cancelled=cancelled,
                progress=lambda fraction: notify(progress, 0.4 * fraction),
            )
            result = detect_dem_window(
                scaled,
                Window(0, 0, width, height),
                canny=canny,
                hough=hough,
                percentile=percentile,
                cancelled=cancelled,
                progress=lambda fraction: notify(progress, 0.4 + 0.6 * fraction),
            )
        return replace(result, band=band, window=(col, row, width, height), scale=scale)
    with open_tiff(source) as dataset:
        if col + width > dataset.width or row + height > dataset.height:
            raise ValueError("Detection window extends outside raster")
        if type(band) is not int or not 1 <= band <= dataset.count:
            raise ValueError("Detection band does not exist")
        if not dataset.crs or not dataset.crs.is_projected:
            raise ValueError("Detection requires a projected CRS")
        if np.dtype(dataset.dtypes[band - 1]).kind not in "uif":
            raise ValueError("Detection requires a real numeric band")
        crs = dataset.crs.to_wkt()
        factor = dataset.crs.linear_units_factor[1]
        transform = dataset.window_transform(window)
        samples = physical_samples(
            read_dem_samples(dataset, band, window), *band_calibration(dataset, band)
        )
    notify(progress, 0.25)
    check_cancelled(cancelled)
    valid = ~np.ma.getmaskarray(samples)
    if not mixed_validity and not valid.all():
        raise ValueError("Detection window contains NoData or nonfinite samples")
    if not valid.any():
        raise ValueError("Detection window has no observed samples")
    observed = samples.data[valid] if mixed_validity else samples.data
    low, high = float(observed.min()), float(observed.max())
    span = high - low
    if not np.isfinite(span):
        raise ValueError("Detection elevation range exceeds float64")
    if mixed_validity:
        grayscale = np.zeros(samples.shape, dtype="uint8")
        if span:
            grayscale[valid] = np.rint((observed - low) / span * 255).astype("uint8")
    else:
        grayscale = (
            np.rint((observed - low) / span * 255).astype("uint8")
            if span
            else np.zeros(samples.shape, dtype="uint8")
        )
    minimum_metres = None
    mask_evidence = None
    if lsd is not None or edlines is not None:
        check_cancelled(cancelled)
        name, options = ("lsd", lsd) if lsd is not None else ("edlines", edlines)
        candidates, evidence = (
            DIRECT_METHODS[name].pixel_segments(grayscale, **options),
            None,
        )
        notify(progress, 0.60)
    else:
        if log is not None:
            edge_map, evidence = log_detector.edges(grayscale, **log), None
        elif mixed_validity:
            edge_map, evidence, mask_evidence = masked_edges(
                grayscale, valid, percentile=percentile, **canny
            )
        elif percentile:
            edge_map, evidence = percentile_edges(grayscale, **canny)
        else:
            edge_map, evidence = edges(grayscale, **canny), None
        notify(progress, 0.60)
        check_cancelled(cancelled)
        native_options, minimum_metres = hough_options(hough)
        candidates = hough_pixel_segments(edge_map, **native_options)
        if mixed_validity:
            observed_candidates = []
            for start, end in candidates:
                check_cancelled(cancelled)
                if observed_segment(start, end, valid):
                    observed_candidates.append((start, end))
            candidates = observed_candidates
    check_cancelled(cancelled)
    segments = tuple(
        projected_segments(
            candidates,
            transform,
            horizontal_metres_per_unit=factor,
            min_length_m=minimum_metres,
        )
    )
    contributors = ()
    raw_count = None
    if postprocess is not None:
        raw_count = len(segments)
        processed = line_processing.process_lines(
            (
                line_processing.Line(str(index), geometry)
                for index, (geometry, _, _) in enumerate(segments, 1)
            ),
            metres_per_unit=factor,
            cancelled=cancelled,
            **postprocess,
        )
        contributors = tuple(
            tuple(sorted(map(int, line.contributors))) for line in processed
        )
        segments = tuple(
            (
                line.endpoints,
                line.length_m,
                grid_bearing(
                    line.endpoints[1][0] - line.endpoints[0][0],
                    line.endpoints[1][1] - line.endpoints[0][1],
                ),
            )
            for line in processed
        )
    check_cancelled(cancelled)
    notify(progress, 1.0)
    canny_parameters = (
        {"aperture": 3, "l2_gradient": True, **canny} if canny is not None else {}
    )
    mask_runtime = ()
    if mask_evidence is not None:
        import rasterio

        mask_runtime = (
            ("rasterio", rasterio.__version__),
            ("gdal", rasterio.__gdal_version__),
            ("proj", rasterio.__proj_version__),
            ("numpy", np.__version__),
        )
    return WindowDetection(
        crs,
        low,
        high,
        evidence,
        segments,
        band,
        (col, row, width, height),
        tuple(sorted(canny_parameters.items())),
        tuple(sorted(hough.items())) if hough is not None else (),
        cv2.__version__,
        tuple(sorted(log.items())) if log is not None else None,
        tuple(sorted(lsd.items())) if lsd is not None else None,
        tuple(sorted(edlines.items())) if edlines is not None else None,
        tuple(sorted(postprocess.items())) if postprocess is not None else None,
        raw_count,
        contributors,
        mask=mask_evidence,
        mask_runtime=mask_runtime,
    )


def export_window_geojson(
    result,
    destination,
    *,
    source_evidence=None,
    cancelled=lambda: False,
    on_commit_started=lambda: None,
):
    """Export candidate segments as RFC 7946 lines in longitude/latitude."""
    from dataclasses import asdict

    features = _geojson_features(
        result.crs_wkt,
        result.segments,
        cancelled,
        contributors=result.contributors if result.postprocess is not None else None,
    )
    direct = result.direct_method()
    if direct is not None:
        key, options = direct
        method = {
            "detector": key,
            "extractor": key,
            key: options,
            f"{key}_method": DIRECT_METHODS[key].method_evidence(),
        }
    else:
        method = {
            "detector": "log" if result.log is not None else "canny",
            "extractor": "probabilistic-hough",
            **(
                {
                    "log": dict(result.log),
                    "log_method": log_detector.method_evidence(
                        dict(result.log)["sigma"]
                    ),
                }
                if result.log is not None
                else {"canny": dict(result.canny)}
            ),
            "hough": dict(result.hough),
            "threshold_mode": (
                "response_difference"
                if result.log is not None
                else "percentile"
                if result.thresholds
                else "absolute"
            ),
        }
    if result.mask is not None:
        method["mask"] = asdict(result.mask)
        method["mask_runtime"] = dict(result.mask_runtime)
    if result.scale is not None:
        method["scale"] = result.scale
    if result.postprocess is not None:
        method.update(postprocess=dict(result.postprocess), raw_count=result.raw_count)
    collection = {
        "type": "FeatureCollection",
        "features": features,
        "lineament_detection": {
            **method,
            "opencv_version": result.opencv_version,
            "source_crs_wkt": result.crs_wkt,
            "band": result.band,
            "window": result.window,
            "elevation_min": result.elevation_min,
            "elevation_max": result.elevation_max,
            "thresholds": asdict(result.thresholds) if result.thresholds else None,
        },
    }
    if source_evidence is not None:
        collection["lineament_detection"]["source"] = source_evidence
    _write_geojson(collection, destination, cancelled, on_commit_started)


def _geojson_features(crs, segments, cancelled, *, contributors=None):
    from rasterio import Env
    from rasterio.warp import transform

    features = []
    for index, (geometry, length, bearing) in enumerate(segments, 1):
        check_cancelled(cancelled)
        x, y = zip(*geometry, strict=True)
        with Env(PROJ_NETWORK="OFF"):
            longitude, latitude = transform(crs, "EPSG:4326", x, y)
        features.append(
            {
                "type": "Feature",
                "id": index,
                "geometry": {
                    "type": "LineString",
                    "coordinates": list(zip(longitude, latitude, strict=True)),
                },
                "properties": {
                    "length_m": length,
                    "grid_bearing_deg": bearing,
                    **(
                        {"contributors": contributors[index - 1]}
                        if contributors is not None
                        else {}
                    ),
                },
            }
        )
    return features


def _write_geojson(collection, destination, cancelled, on_commit_started):
    import json
    import os
    import tempfile
    from pathlib import Path

    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        staged = Path(folder) / "detection.geojson"
        staged.write_text(json.dumps(collection, allow_nan=False), encoding="utf-8")
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)


def export_project_detection(root, result_id, destination):
    """Export a checked persisted detection result using its original provenance."""
    from pathlib import Path

    from lineament_core.infrastructure.data.project import Project
    from lineament_core.infrastructure.data.provenance import is_global_detection
    from lineament_core.infrastructure.gis.vector import read_candidate_lines

    project = Project.open(root)
    try:
        item = next(
            (item for item in project.snapshot()["results"] if item["id"] == result_id),
            None,
        )
        if item is None or item["provenance"]["algorithm"] not in DETECTORS:
            raise ValueError("Select a published detection result")
        provenance = item["provenance"]
        options = provenance["parameters"]
        crs, segments = read_candidate_lines(Path(root) / item["path"])
        if is_global_detection(provenance):
            _write_geojson(
                {
                    "type": "FeatureCollection",
                    "features": _geojson_features(crs, segments, lambda: False),
                    "lineament_detection": provenance,
                },
                destination,
                lambda: False,
                lambda: None,
            )
            return
        evidence = options["thresholds"]
        export_window_geojson(
            WindowDetection(
                crs,
                options["elevation_min"],
                options["elevation_max"],
                PercentileEvidence(**evidence) if evidence is not None else None,
                segments,
                provenance["band"],
                tuple(options["window"]),
                tuple(options.get("canny", {}).items()),
                tuple(options["hough"].items()),
                provenance["dependencies"]["opencv"],
                tuple(options["log"].items()) if "log" in options else None,
                tuple(options["lsd"].items()) if "lsd" in options else None,
                tuple(options["edlines"].items()) if "edlines" in options else None,
                tuple(options["postprocess"].items())
                if "postprocess" in options
                else None,
                options.get("raw_count"),
                tuple(
                    tuple(item["contributors"]) for item in options.get("lineage", ())
                ),
                scale=options.get("scale"),
                mask=MaskEvidence(**options["mask"]) if "mask" in options else None,
                mask_runtime=tuple(
                    (key, provenance["dependencies"][key])
                    for key in ("rasterio", "gdal", "proj", "numpy")
                ),
            ),
            destination,
        )
    finally:
        project.close()
