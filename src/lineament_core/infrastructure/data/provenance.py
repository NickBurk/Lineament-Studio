"""Canonical provenance for outputs produced by the project Hillshade runner."""

import math
import re
from datetime import datetime

from lineament_core.science import curvature, lrm, tpi
from lineament_core.science.detection import (
    DETECTORS,
    DIRECT_METHODS,
    METRIC_HOUGH_DESCRIPTORS,
    MASKED_DESCRIPTOR,
    POST_DESCRIPTOR,
    SCALE_DESCRIPTOR,
)
from lineament_core.science.postprocess import MAX_SEGMENTS
from lineament_core.science.hillshade import (
    MULTIDIRECTIONAL_ID,
    MULTIDIRECTIONAL_VERSION,
    VERSION,
    Illumination,
    MultidirectionalIllumination,
)
from lineament_core.science.slope import VERSION as SLOPE_VERSION, SlopeParameters

from .manifest import ProjectError, encode, identity

FIELDS = frozenset(
    """
schema_version source_asset_id source_version_id source_checksum band algorithm
algorithm_version parameters source dependencies created_at output output_checksum
""".split()
)
GRID = ("crs", "transform", "bounds", "resolution", "width", "height")
RASTER = (
    *GRID,
    "format",
    "band",
    "bands",
    "dtype",
    "nodata",
    "band_scale",
    "band_offset",
    "horizontal_unit",
    "horizontal_metres_per_unit",
    "vertical_unit",
)
PARAMETERS = frozenset(("azimuth", "altitude", "z_factor", "vertical_metres_per_unit"))
HISTORICAL_HILLSHADE_VERSIONS = frozenset(("2.0.0", "2.0.1"))


def is_masked_detection(record):
    return (
        record["algorithm"] == MASKED_DESCRIPTOR.algorithm.id
        and record["algorithm_version"] == MASKED_DESCRIPTOR.algorithm.version
    )


GLOBAL_DETECTION_VERSION = "1.5.0"


def is_global_detection(record):
    return (
        record["algorithm"] == "canny_hough"
        and record["algorithm_version"] == GLOBAL_DETECTION_VERSION
    )


def _validate_global_detection(record):
    from rasterio.crs import CRS

    from lineament_core.science.global_hough import validate_profile

    source, output, evidence = (
        record[key] for key in ("source", "output", "parameters")
    )
    _validate_raster_metadata(source)
    if (
        type(evidence) is not dict
        or type(output) is not dict
        or type(record["dependencies"]) is not dict
        or evidence.keys()
        != {
            "method",
            "coordinate_reference",
            "source_band",
            "fingerprints",
            "canny",
            "hough",
            "edge_grid",
            "angle_table_checksum",
            "edge_count",
            "peak_count",
            "metres_per_unit",
            "transform",
            "memory_budget_bytes",
            "pyogrio",
            "feature_count",
            "contributors",
            "project_source",
        }
        or evidence["method"] != "global-standard-hough-candidate"
        or output.keys() != {"crs", "feature_count"}
        or CRS.from_wkt(output["crs"]) != CRS.from_wkt(source["crs"])
        or not CRS.from_wkt(output["crs"]).is_projected
        or evidence["coordinate_reference"] != output["crs"]
        or evidence["transform"] != source["transform"][:6]
        or evidence["metres_per_unit"] != source["horizontal_metres_per_unit"]
        or type(record["band"]) is not int
        or record["band"] != source["band"]
        or record["band"] != evidence["source_band"]
        or evidence["project_source"]
        != {
            "asset_id": record["source_asset_id"],
            "source_version_id": record["source_version_id"],
            "checksum": record["source_checksum"],
        }
        or type(evidence["fingerprints"]) is not dict
        or type(evidence["edge_grid"]) is not dict
        or type(evidence["contributors"]) is not list
        or evidence["fingerprints"].keys() != {"source", "edges", "observed"}
        or evidence["fingerprints"]["source"] != record["source_checksum"]
        or evidence["edge_grid"]["source_checksum"] != record["source_checksum"]
        or type(output["feature_count"]) is not int
        or output["feature_count"] != evidence["feature_count"]
        or output["feature_count"] != len(evidence["contributors"])
        or type(evidence["memory_budget_bytes"]) is not int
        or evidence["memory_budget_bytes"] != 512 * 1024**2
        or record["dependencies"].keys() != DEPENDENCIES | {"opencv", "pyogrio"}
        or any(type(v) is not str or not v for v in record["dependencies"].values())
        or datetime.fromisoformat(record["created_at"]).utcoffset() is None
    ):
        raise ValueError("Invalid global detection provenance")
    canny, hough, grid = (evidence[key] for key in ("canny", "hough", "edge_grid"))
    if type(canny) is not dict or type(hough) is not dict:
        raise ValueError("Invalid global detection options")
    validate_profile(canny, hough, band=record["band"], tile=grid["tile"])
    runtime = DEPENDENCIES | {"opencv"}
    if (
        grid.keys()
        != runtime
        | {
            "source_checksum",
            "valid_sample_count",
            "usable_gradient_count",
            "positive_gradient_count",
            "elevation_min",
            "elevation_max",
            "thresholds",
            "tile",
            "halo",
        }
        or any(grid[k] != record["dependencies"][k] for k in runtime)
        or evidence["pyogrio"] != record["dependencies"]["pyogrio"]
        or type(grid["halo"]) is not int
        or grid["halo"]
        != math.ceil(3 * canny["sigma"]) + canny.get("aperture", 3) // 2 + 1
        or record["band"] > source["bands"]
    ):
        raise ValueError("Invalid global detection grid evidence")
    valid, usable, positive, edges, peaks = (
        grid["valid_sample_count"],
        grid["usable_gradient_count"],
        grid["positive_gradient_count"],
        evidence["edge_count"],
        evidence["peak_count"],
    )
    if (
        any(type(n) is not int for n in (valid, usable, positive, edges, peaks))
        or not 0
        <= edges
        <= positive
        <= usable
        <= valid
        <= source["width"] * source["height"]
        or not 0 <= peaks <= hough["max_peaks"]
        or not 0 <= output["feature_count"] <= hough["max_segments"]
        or not all(valid_number(grid[k]) for k in ("elevation_min", "elevation_max"))
        or grid["elevation_min"] > grid["elevation_max"]
    ):
        raise ValueError("Invalid global detection counts")
    thresholds = grid["thresholds"]
    if canny.get("percentile", False):
        if (
            type(thresholds) is not dict
            or thresholds.keys()
            != {
                "low_percentile",
                "high_percentile",
                "low_threshold",
                "high_threshold",
                "positive_gradient_count",
            }
            or (thresholds["low_percentile"], thresholds["high_percentile"])
            != (canny["low"], canny["high"])
            or type(thresholds["positive_gradient_count"]) is not int
            or thresholds["positive_gradient_count"] != positive
            or not all(
                valid_number(thresholds[k]) for k in ("low_threshold", "high_threshold")
            )
            or not (
                0 < thresholds["low_threshold"] <= thresholds["high_threshold"]
                if positive
                else (thresholds["low_threshold"], thresholds["high_threshold"])
                == (0, 0)
            )
        ):
            raise ValueError("Invalid global percentile thresholds")
    elif thresholds is not None:
        raise ValueError("Absolute global detection has no percentile evidence")
    for digest in (
        *evidence["fingerprints"].values(),
        evidence["angle_table_checksum"],
    ):
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            raise ValueError("Invalid global detection fingerprint")
    from lineament_core.science.global_hough import angle_table

    if evidence["angle_table_checksum"] != angle_table(hough["angle_count"])[1]:
        raise ValueError("Invalid global detection angle table")
    identities = set()
    for number, item in enumerate(evidence["contributors"], 1):
        if (
            type(item) is not dict
            or item.keys()
            != {"fid", "identity", "votes", "support_count", "duplicates"}
            or type(item["fid"]) is not int
            or item["fid"] != number
            or any(type(item[k]) is not int for k in ("votes", "support_count"))
            or not hough["min_votes"] <= item["votes"] <= edges
            or not 2 <= item["support_count"] <= item["votes"]
            or type(item["duplicates"]) is not list
        ):
            raise ValueError("Invalid global detection contributor")
        for contributor in (item["identity"], *item["duplicates"]):
            key = _global_segment_identity(contributor, source, hough["angle_count"])
            if key in identities:
                raise ValueError("Duplicate global detection identity")
            identities.add(key)


def _global_segment_identity(identity, source, angle_count):
    if (
        type(identity) is not list
        or len(identity) != 3
        or type(identity[0]) is not int
        or not 0 <= identity[0] < angle_count
        or type(identity[1]) is not int
        or type(identity[2]) is not list
        or len(identity[2]) != 2
    ):
        raise ValueError("Invalid global detection identity")
    ends = identity[2]
    for point in ends:
        if (
            type(point) is not list
            or len(point) != 2
            or any(type(value) is not int for value in point)
            or not 0 <= point[0] < source["width"]
            or not 0 <= point[1] < source["height"]
        ):
            raise ValueError("Invalid global detection endpoint")
    if ends[0] >= ends[1]:
        raise ValueError("Global detection endpoints must be sorted and distinct")
    return identity[0], identity[1], tuple(map(tuple, ends))


def is_vector_result(record):
    if type(record["algorithm"]) is not str:
        return False
    if is_masked_detection(record) or is_global_detection(record):
        return True
    if record["algorithm_version"] == POST_DESCRIPTOR.algorithm.version:
        return record["algorithm"] == POST_DESCRIPTOR.algorithm.id
    if record["algorithm_version"] == SCALE_DESCRIPTOR.algorithm.version:
        return record["algorithm"] == SCALE_DESCRIPTOR.algorithm.id
    descriptors = (
        METRIC_HOUGH_DESCRIPTORS
        if record["algorithm_version"] == "1.1.0"
        else DETECTORS
    )
    descriptor = descriptors.get(record["algorithm"])
    return (
        descriptor is not None
        and record["algorithm_version"] == descriptor.algorithm.version
    )


def result_suffix(record):
    return ".gpkg" if is_vector_result(record) else ".tif"


def executable_supported(algorithm, version):
    return is_vector_result({"algorithm": algorithm, "algorithm_version": version}) or (
        algorithm,
        version,
    ) in {
        ("hillshade", VERSION),
        ("slope", SLOPE_VERSION),
        (curvature.ALGORITHM, curvature.VERSION),
        (tpi.ALGORITHM, tpi.VERSION),
        (lrm.ALGORITHM, lrm.VERSION),
        (MULTIDIRECTIONAL_ID, MULTIDIRECTIONAL_VERSION),
    }


DEPENDENCIES = frozenset(("rasterio", "gdal", "proj", "numpy"))


def raster_metadata(info):
    return {key: info[key] for key in RASTER}


def valid_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _validate_raster_metadata(raster):
    if (
        type(raster) is not dict
        or raster.keys() != set(RASTER)
        or raster["format"] != "GTiff"
        or type(raster["crs"]) is not str
        or not raster["crs"]
        or type(raster["dtype"]) is not str
        or not raster["dtype"]
        or type(raster["horizontal_unit"]) is not str
        or not raster["horizontal_unit"]
    ):
        raise ValueError("Incomplete raster metadata")
    for key in ("width", "height", "band", "bands"):
        if type(raster[key]) is not int or raster[key] < 1:
            raise ValueError("Invalid raster dimensions or band")
    for key, size in (("transform", 6), ("bounds", 4), ("resolution", 2)):
        if (
            type(raster[key]) is not list
            or len(raster[key]) != size
            or not all(map(valid_number, raster[key]))
        ):
            raise ValueError("Invalid raster spatial metadata")
    for key in ("band_scale", "horizontal_metres_per_unit"):
        if not valid_number(raster[key]) or raster[key] <= 0:
            raise ValueError("Invalid raster scaling metadata")
    if not valid_number(raster["band_offset"]):
        raise ValueError("Invalid band offset")


def validate_provenance(record, *, source_id, output_checksum, bound_asset=None):
    try:
        if (
            type(record) is not dict
            or record.keys() != FIELDS
            or record["schema_version"] != ("2" if is_vector_result(record) else "1")
        ):
            raise ValueError("Unknown schema or missing provenance fields")
        if identity(record["source_asset_id"]) != identity(source_id):
            raise ValueError("Source asset mismatch")
        identity(record["source_version_id"])
        for key in ("source_checksum", "output_checksum"):
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", record[key]):
                raise ValueError("Malformed checksum")
        if record["output_checksum"] != output_checksum:
            raise ValueError("Output checksum mismatch")
        if bound_asset and (
            record["source_version_id"] != bound_asset["source_version_id"]
            or record["source_checksum"] != bound_asset["checksum"]
        ):
            raise ValueError("Source snapshot differs from declared source version")
        if is_global_detection(record):
            _validate_global_detection(record)
            return encode(record)
        if is_vector_result(record):
            from rasterio.crs import CRS

            source, output, params = (
                record[key] for key in ("source", "output", "parameters")
            )
            has_postprocess = (
                record["algorithm_version"] == POST_DESCRIPTOR.algorithm.version
            )
            post_keys = (
                {"postprocess", "raw_count", "lineage"} if has_postprocess else set()
            )
            has_scale = (
                record["algorithm_version"] == SCALE_DESCRIPTOR.algorithm.version
            )
            if has_scale:
                post_keys.add("scale")
            has_mask = is_masked_detection(record)
            if has_mask:
                post_keys.add("mask")
            detector_key = {
                "log_hough": "log",
                **{key: key for key in DIRECT_METHODS},
            }.get(record["algorithm"], "canny")
            _validate_raster_metadata(source)
            if (
                type(output) is not dict
                or output.keys() != {"crs", "feature_count"}
                or type(output["feature_count"]) is not int
                or not 0 <= output["feature_count"] <= 100_000
                or not CRS.from_wkt(output["crs"]).is_projected
                or CRS.from_wkt(output["crs"]) != CRS.from_wkt(source["crs"])
                or type(record["band"]) is not int
                or record["band"] != source["band"]
                or source["band"] > source["bands"]
                or type(params) is not dict
                or params.keys()
                != post_keys
                | ({f"{detector_key}_method"} if detector_key != "canny" else set())
                | {
                    "window",
                    detector_key,
                    "hough",
                    "percentile",
                    "thresholds",
                    "elevation_min",
                    "elevation_max",
                }
                or type(params["window"]) is not list
                or len(params["window"]) != 4
                or any(type(value) is not int for value in params["window"])
                or type(params["percentile"]) is not bool
                or not all(
                    valid_number(params[key])
                    for key in ("elevation_min", "elevation_max")
                )
                or params["elevation_min"] > params["elevation_max"]
                or type(record["dependencies"]) is not dict
                or record["dependencies"].keys() != DEPENDENCIES | {"opencv", "pyogrio"}
                or any(
                    type(value) is not str or not value
                    for value in record["dependencies"].values()
                )
                or datetime.fromisoformat(record["created_at"]).utcoffset() is None
            ):
                raise ValueError("Invalid detection provenance")
            from lineament_core.science.detection import (
                validate_hough_version,
                validate_options,
                validate_post_version,
                validate_scale_version,
            )

            options = {
                key: params[key] for key in ("window", detector_key, "percentile")
            }
            if detector_key in DIRECT_METHODS:
                if (
                    params["hough"] != {}
                    or params[f"{detector_key}_method"]
                    != DIRECT_METHODS[detector_key].method_evidence()
                ):
                    raise ValueError("Invalid direct detector method evidence")
            else:
                options["hough"] = params["hough"]
            validate_hough_version(options.get("hough"), record["algorithm_version"])
            if has_postprocess:
                options["postprocess"] = params["postprocess"]
                raw_count, lineage = params["raw_count"], params["lineage"]
                if (
                    type(raw_count) is not int
                    or not 0 <= raw_count <= MAX_SEGMENTS
                    or type(lineage) is not list
                    or len(lineage) != output["feature_count"]
                ):
                    raise ValueError("Invalid postprocessing lineage")
                used = set()
                for fid, item in enumerate(lineage, 1):
                    if (
                        type(item) is not dict
                        or item.keys() != {"fid", "contributors"}
                        or type(item["fid"]) is not int
                        or item["fid"] != fid
                    ):
                        raise ValueError("Invalid postprocessing feature identity")
                    group = item["contributors"]
                    if (
                        type(group) is not list
                        or not group
                        or any(
                            type(value) is not int or not 1 <= value <= raw_count
                            for value in group
                        )
                        or group != sorted(set(group))
                        or used.intersection(group)
                    ):
                        raise ValueError("Invalid postprocessing contributors")
                    used.update(group)
            validate_post_version(
                options.get("postprocess"), record["algorithm_version"]
            )
            max_width, max_height = source["width"], source["height"]
            if has_scale:
                from affine import Affine
                from lineament_core.science.multiscale import scale_grid

                if type(params["scale"]) is not dict:
                    raise ValueError("Invalid scale evidence")
                factor = params["scale"]["factor"]
                expected = scale_grid(
                    max_width, max_height, Affine(*source["transform"]), factor
                )
                if params["scale"] != expected:
                    raise ValueError("Scale evidence disagrees with source")
                max_width, max_height = expected["width"], expected["height"]
                options["scale_factor"] = factor
            validate_scale_version(
                options.get("scale_factor"), record["algorithm_version"]
            )
            validate_options(**options, mixed_validity=has_mask)
            if detector_key == "log":
                from lineament_core.science.log import method_evidence

                if params["log_method"] != method_evidence(params["log"]["sigma"]):
                    raise ValueError("Invalid LoG method evidence")
            col, row, width, height = params["window"]
            if (
                type(source["width"]) is not int
                or type(source["height"]) is not int
                or col + width > max_width
                or row + height > max_height
                or datetime.fromisoformat(record["created_at"])
                .utcoffset()
                .total_seconds()
                != 0
            ):
                raise ValueError("Invalid detection window or timestamp")
            pixel_limit = width * height
            if has_mask:
                from lineament_core.science.canny import MASK_POLICY

                mask = params["mask"]
                radius = math.ceil(3 * params["canny"]["sigma"])
                guard = radius + params["canny"].get("aperture", 3) // 2
                keys = {
                    "valid_sample_count",
                    "usable_gradient_count",
                    "gaussian_radius",
                    "guard_radius",
                }
                if (
                    type(mask) is not dict
                    or mask.keys() != keys | {"policy"}
                    or any(type(mask[key]) is not int for key in keys)
                    or not 1 <= mask["valid_sample_count"] <= pixel_limit
                    or not 0
                    <= mask["usable_gradient_count"]
                    <= mask["valid_sample_count"]
                    or (mask["gaussian_radius"], mask["guard_radius"])
                    != (radius, guard)
                    or mask["policy"] != MASK_POLICY
                ):
                    raise ValueError("Invalid detection mask evidence")
                pixel_limit = mask["usable_gradient_count"]
            evidence = params["thresholds"]
            if params["percentile"]:
                if (
                    type(evidence) is not dict
                    or evidence.keys()
                    != {
                        "low_percentile",
                        "high_percentile",
                        "low_threshold",
                        "high_threshold",
                        "positive_gradient_count",
                    }
                    or not all(valid_number(value) for value in evidence.values())
                    or (evidence["low_percentile"], evidence["high_percentile"])
                    != (params["canny"]["low"], params["canny"]["high"])
                    or not 0 <= evidence["low_threshold"] <= evidence["high_threshold"]
                    or type(evidence["positive_gradient_count"]) is not int
                    or not 0 <= evidence["positive_gradient_count"] <= pixel_limit
                    or (
                        evidence["low_threshold"] <= 0
                        if evidence["positive_gradient_count"]
                        else (evidence["low_threshold"], evidence["high_threshold"])
                        != (0, 0)
                    )
                ):
                    raise ValueError("Invalid detection threshold evidence")
            elif evidence is not None:
                raise ValueError("Absolute detection has no percentile evidence")
            return encode(record)
        params = record["parameters"]
        is_slope = record["algorithm"] == "slope"
        is_curvature = record["algorithm"] == curvature.ALGORITHM
        is_tpi = record["algorithm"] == tpi.ALGORITHM
        is_lrm = record["algorithm"] == lrm.ALGORITHM
        disk = is_tpi or is_lrm
        disk_method = lrm if is_lrm else tpi
        signed = is_curvature or disk
        unit_name = (
            "degree"
            if is_slope
            else curvature.UNIT
            if is_curvature
            else disk_method.UNIT
            if disk
            else None
        )
        if is_slope or signed:
            version = (
                SLOPE_VERSION
                if is_slope
                else curvature.VERSION
                if is_curvature
                else disk_method.VERSION
            )
            if record["algorithm_version"] != version:
                raise ValueError("Unsupported slope version")
            if type(params) is not dict or params.keys() != (
                {"radius_m", "fit_order", "rank_ratio"}
                if is_lrm
                else {"radius_m"}
                if is_tpi
                else set()
            ) | {
                "method",
                "vertical_metres_per_unit",
                "output_unit",
                "mask_policy",
                "tile_size",
            }:
                raise ValueError("Incomplete slope parameters")
            if (
                params["method"]
                != (
                    "horn"
                    if is_slope
                    else curvature.METHOD
                    if is_curvature
                    else disk_method.METHOD
                )
                or params["output_unit"] != unit_name
                or params["mask_policy"]
                != ("all-disk-valid-internal" if disk else "all-nine-valid-internal")
                or type(params["tile_size"]) is not int
                or params["tile_size"] <= 0
                or type(params["vertical_metres_per_unit"]) is not float
            ):
                raise ValueError("Invalid slope parameters")
            if disk:
                if type(params["radius_m"]) is not float:
                    raise ValueError("Invalid derivative radius")
                light = tpi.TPIParameters(
                    vertical_metres_per_unit=params["vertical_metres_per_unit"],
                    radius_m=params["radius_m"],
                )
                from affine import Affine

                source = record["source"]
                _validate_raster_metadata(source)
                geometry = (
                    Affine(*source["transform"]),
                    source["horizontal_metres_per_unit"],
                    light.radius_m,
                )
                if is_lrm:
                    if (
                        type(params["fit_order"]) is not int
                        or params["fit_order"] != 2
                        or params["rank_ratio"] != lrm.RANK_RATIO
                    ):
                        raise ValueError("Invalid LRM fit settings")
                    offsets, _, _ = lrm.support(*geometry)
                else:
                    offsets, _ = tpi.footprint(*geometry)
                if params["tile_size"] ** 2 * len(offsets) > tpi.MAX_PAIRS:
                    raise ValueError(
                        "Derivative provenance exceeds the bounded work budget"
                    )
            else:
                light = SlopeParameters(params["vertical_metres_per_unit"])
        elif record["algorithm"] == MULTIDIRECTIONAL_ID:
            if record["algorithm_version"] != MULTIDIRECTIONAL_VERSION:
                raise ValueError("Unsupported multidirectional version")
            if type(params) is not dict:
                raise ValueError("Invalid multidirectional parameters")
            options = dict(params)
            method = options.pop("method")
            tile = options.pop("tile_size")
            light = MultidirectionalIllumination(**options)
            if (
                method != "weighted-lambertian-average"
                or type(tile) is not int
                or tile <= 0
                or params != light.provenance(tile)
            ):
                raise ValueError("Invalid multidirectional parameters")
        else:
            if (
                record["algorithm"] != "hillshade"
                or record["algorithm_version"] not in HISTORICAL_HILLSHADE_VERSIONS
            ):
                raise ValueError("Unsupported algorithm or version")
            if (
                type(params) is not dict
                or params.keys() != PARAMETERS
                or any(type(v) is not float for v in params.values())
            ):
                raise ValueError("Incomplete or noncanonical processing parameters")
            light = Illumination(**params)
        deps = record["dependencies"]
        if (
            type(deps) is not dict
            or deps.keys() != DEPENDENCIES
            or any(
                not re.fullmatch(r"\d+\.\d+(?:\.[0-9A-Za-z.+-]+)?", v)
                for v in deps.values()
            )
        ):
            raise ValueError("Missing or malformed dependency versions")
        stamp = record["created_at"]
        if type(stamp) is not str or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)",
            stamp,
        ):
            raise ValueError("Processing timestamp must be explicit UTC ISO-8601")
        if datetime.fromisoformat(stamp).utcoffset().total_seconds() != 0:
            raise ValueError("Processing timestamp must be UTC")
        source, output = record["source"], record["output"]
        _validate_raster_metadata(source)
        _validate_raster_metadata(output)
        if (
            type(record["band"]) is not int
            or record["band"] != source["band"]
            or source["band"] > source["bands"]
        ):
            raise ValueError("Selected band mismatch")
        if not isinstance(source["vertical_unit"], str) or not source["vertical_unit"]:
            raise ValueError("Missing vertical units")
        unit = source["vertical_unit"].strip().lower()
        factors = {
            "m": 1.0,
            "metre": 1.0,
            "meter": 1.0,
            "ft": 0.3048,
            "foot": 0.3048,
            "us survey foot": 1200 / 3937,
        }
        if is_slope or signed:
            light.resolve_unit(source["vertical_unit"])
        if unit != "explicit metres-per-unit" and (
            unit not in factors
            or not math.isclose(light.vertical_metres_per_unit, factors[unit])
        ):
            raise ValueError("Vertical units conflict with processing scale")
        if any(
            source[k] != output[k]
            for k in GRID + ("horizontal_unit", "horizontal_metres_per_unit")
        ) or (
            output["band"],
            output["bands"],
            output["dtype"],
            output["nodata"],
            output["band_scale"],
            output["band_offset"],
            output["vertical_unit"],
        ) != (
            1,
            1,
            "float64" if signed else "float32",
            curvature.NODATA if signed else -1.0,
            1.0,
            0.0,
            unit_name,
        ):
            raise ValueError("Incompatible Hillshade output metadata")
        return encode(record)
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        raise ProjectError(f"Invalid result provenance: {exc}") from exc
