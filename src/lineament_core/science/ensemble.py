"""ENS-002 bounded original-representative matching of projected lines."""

import math
from dataclasses import dataclass

from lineament_core.infrastructure.execution import check_cancelled

from .postprocess import Line, _length, _point

VERSION = "1.0.0"
MAX_RUNS = 256
MAX_SEGMENTS = 2000


@dataclass(frozen=True)
class Run:
    id: str
    family: str
    scale: str
    state: str
    candidates: tuple[Line, ...] = ()


@dataclass(frozen=True)
class Match:
    representative: tuple[tuple[float, float], tuple[float, float]]
    members: tuple[tuple[str, str], ...]
    run_support: int
    run_count: int
    family_support: int
    family_count: int
    scale_support: int
    scale_count: int
    ambiguous_count: int

    @property
    def stability(self):
        return self.run_support / self.run_count

    @property
    def detector_agreement(self):
        return self.family_support / self.family_count

    @property
    def scale_persistence(self):
        return self.scale_support / self.scale_count


@dataclass(frozen=True)
class _Candidate:
    run: Run
    line_id: str
    geometry: tuple
    length: float
    angle: float


def _distance_angle(a, b):
    delta = abs(a - b)
    return min(delta, math.pi - delta)


def _score(representative, other, distance, overlap, angle_limit):
    angle = _distance_angle(representative.angle, other.angle)
    if angle > angle_limit:
        return None
    a, b = representative.geometry
    length = representative.length
    dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    translated = [(x - a[0], y - a[1]) for x, y in other.geometry]
    offset = max(abs(x * dy - y * dx) for x, y in translated)
    if not math.isfinite(offset) or offset > distance:
        return None
    lo, hi = sorted(x * dx + y * dy for x, y in translated)
    if not all(map(math.isfinite, (lo, hi))):
        return None
    shorter = min(length, hi - lo)
    common = min(length, hi) - max(0, lo)
    if shorter <= 0 or common <= 0 or common / shorter < overlap:
        return None
    return -common / shorter, offset, angle


def match_runs(
    runs,
    *,
    metres_per_unit,
    distance_m,
    angular_tolerance_deg=15,
    minimum_overlap=0.5,
    cancelled=lambda: False,
):
    """Match complete runs only, retaining the representative geometry."""
    for value in (metres_per_unit, distance_m, angular_tolerance_deg, minimum_overlap):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Ensemble thresholds must be finite numbers")
    if not (
        metres_per_unit > 0
        and distance_m >= 0
        and 0 <= angular_tolerance_deg < 90
        and 0 < minimum_overlap <= 1
    ):
        raise ValueError("Invalid ensemble matching thresholds")
    distance = distance_m / metres_per_unit
    if not math.isfinite(distance):
        raise ValueError("Ensemble distance exceeds the projected coordinate range")
    angle_limit = math.radians(angular_tolerance_deg)
    seen, families, scales = set(), set(), set()
    eligible = 0
    candidates = []
    for run in runs:
        check_cancelled(cancelled)
        if len(seen) == MAX_RUNS:
            raise ValueError("Ensemble run count exceeds the supported profile")
        if (
            any(
                type(value) is not str or not value
                for value in (run.id, run.family, run.scale)
            )
            or run.id in seen
            or run.state not in ("completed", "failed", "cancelled", "inapplicable")
        ):
            raise ValueError("Invalid or duplicate ensemble run identity")
        seen.add(run.id)
        if run.state != "completed":
            continue
        eligible += 1
        families.add(run.family)
        scales.add(run.scale)
        segment_ids = set()
        for candidate in run.candidates:
            if len(candidates) == MAX_SEGMENTS:
                raise ValueError(
                    "Ensemble candidate count exceeds the supported profile"
                )
            if (
                type(candidate.id) is not str
                or not candidate.id
                or candidate.id in segment_ids
            ):
                raise ValueError(
                    "Invalid or duplicate segment identity in an ensemble run"
                )
            segment_ids.add(candidate.id)
            a, b = sorted(map(_point, candidate.endpoints))
            length = _length(a, b)
            angle = math.atan2(b[1] - a[1], b[0] - a[0]) % math.pi
            candidates.append(_Candidate(run, candidate.id, (a, b), length, angle))
    candidates.sort(key=lambda item: (-item.length, item.run.id, item.line_id))
    representatives = []
    groups = []
    groups_runs = []
    ambiguity = []
    for candidate in candidates:
        check_cancelled(cancelled)
        matches = []
        for index, representative in enumerate(representatives):
            if candidate.run.id in groups_runs[index]:
                continue
            score = _score(
                representative, candidate, distance, minimum_overlap, angle_limit
            )
            if score is not None and all(
                _distance_angle(member.angle, candidate.angle) <= angle_limit
                for member in groups[index]
            ):
                matches.append((*score, index))
        if not matches:
            representatives.append(candidate)
            groups.append([candidate])
            groups_runs.append({candidate.run.id})
            ambiguity.append(0)
            continue
        index = min(matches)[-1]
        groups[index].append(candidate)
        groups_runs[index].add(candidate.run.id)
        ambiguity[index] += len(matches) > 1

    return tuple(
        Match(
            representative.geometry,
            tuple(sorted((member.run.id, member.line_id) for member in group)),
            len(group),
            eligible,
            len({member.run.family for member in group}),
            len(families),
            len({member.run.scale for member in group}),
            len(scales),
            count,
        )
        for representative, group, count in zip(
            representatives, groups, ambiguity, strict=True
        )
    )


def read_detection_runs(root, source_id):
    """Read comparable completed detections from the current DEM version."""
    from rasterio.crs import CRS

    from lineament_core.infrastructure.data.manifest import checksum
    from lineament_core.infrastructure.data.project import Project
    from lineament_core.infrastructure.data.provenance import is_global_detection
    from lineament_core.infrastructure.gis.vector import read_candidate_lines

    family_ids = {
        "canny_hough": "canny",
        "log_hough": "log",
        "lsd": "lsd",
        "edlines": "edlines",
    }
    project = Project.open(root)
    try:
        snapshot = project.snapshot()
        source = next(
            (item for item in snapshot["assets"] if item["asset_id"] == source_id), None
        )
        if source is None:
            raise ValueError("Select a DEM with completed detections")
        source_crs = CRS.from_wkt(source["metadata"]["crs"])
        runs, evidence = [], []
        count = 0
        coverage = None
        band = None
        source_path = project._asset_path(source)
        for result in snapshot["results"]:
            record = result["provenance"]
            family = family_ids.get(record["algorithm"])
            if (
                family is None
                or result["source_id"] != source_id
                or record["source_version_id"] != source["source_version_id"]
                or record["source_checksum"] != source["checksum"]
            ):
                continue
            count += record["output"]["feature_count"]
            if len(runs) == MAX_RUNS or count > MAX_SEGMENTS:
                raise ValueError("Selected DEM exceeds the bounded ensemble profile")
            parameters = record["parameters"]
            scale_factor = parameters.get("scale", {}).get("factor", 1)
            if is_global_detection(record):
                # Full-DEM results use the native grid and have no window parameter.
                grid = record["source"]
                if any(
                    grid[key] != source["metadata"][key]
                    for key in ("width", "height", "transform")
                ):
                    raise ValueError("Full-DEM detection grid differs from source")
                footprint = (0, 0, grid["width"], grid["height"])
            else:
                footprint = tuple(
                    value * scale_factor for value in parameters["window"]
                )
            if coverage is None:
                coverage = footprint
                band = record["band"]
            elif footprint != coverage or band != record["band"]:
                raise ValueError(
                    "Ensemble requires identical DEM coverage and band for all selected runs"
                )
            artifact = project.root / result["path"]
            if checksum(artifact) != result["checksum"]:
                raise ValueError("Ensemble candidate checksum changed")
            crs, segments = read_candidate_lines(artifact)
            if (
                CRS.from_wkt(crs) != source_crs
                or checksum(artifact) != result["checksum"]
            ):
                raise ValueError("Ensemble candidate CRS or checksum changed")
            scale = str(scale_factor)
            candidates = tuple(
                Line(str(index), geometry)
                for index, (geometry, _, _) in enumerate(segments, 1)
            )
            runs.append(Run(result["id"], family, scale, "completed", candidates))
            evidence.append(
                {
                    "id": result["id"],
                    "job_id": result["job_id"],
                    "family": family,
                    "scale": scale,
                    "algorithm": record["algorithm"],
                    "algorithm_version": record["algorithm_version"],
                    "checksum": result["checksum"],
                }
            )
    finally:
        project.close()
    if not runs:
        raise ValueError("Select a DEM with completed detections")
    return source, source_path, source_crs, runs, evidence, coverage, band


def ensemble_features(matches, source_crs, *, include_projected=False):
    """Render the common compatible GeoJSON ensemble fields."""
    import rasterio
    from rasterio.warp import transform

    features = []
    with rasterio.Env(PROJ_NETWORK="OFF"):
        for feature_id, match in enumerate(matches, 1):
            x, y = zip(*match.representative, strict=True)
            lon, lat = transform(source_crs, "EPSG:4326", x, y)
            features.append(
                {
                    "type": "Feature",
                    "id": feature_id,
                    "geometry": {
                        "type": "LineString",
                        "coordinates": list(zip(lon, lat, strict=True)),
                    },
                    "properties": {
                        **(
                            {"projected_representative": match.representative}
                            if include_projected
                            else {}
                        ),
                        "members": match.members,
                        "stability": match.stability,
                        "detector_agreement": match.detector_agreement,
                        "scale_persistence": match.scale_persistence,
                        "run_support": match.run_support,
                        "run_count": match.run_count,
                        "family_support": match.family_support,
                        "family_count": match.family_count,
                        "scale_support": match.scale_support,
                        "scale_count": match.scale_count,
                        "ambiguous_count": match.ambiguous_count,
                    },
                }
            )
    return features


def export_project_ensemble(root, source_id, destination, *, distance_m):
    """Compare completed detections for one current DEM and export the comparison."""
    import json
    import os
    import tempfile
    from pathlib import Path

    source, _, source_crs, runs, evidence, coverage, band = read_detection_runs(
        root, source_id
    )
    matches = match_runs(
        runs,
        metres_per_unit=source_crs.linear_units_factor[1],
        distance_m=distance_m,
    )
    features = ensemble_features(matches, source_crs)
    destination = Path(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        staged = Path(folder) / "ensemble.geojson"
        staged.write_text(
            json.dumps(
                {
                    "type": "FeatureCollection",
                    "features": features,
                    "lineament_ensemble": {
                        "version": VERSION,
                        "mode": "single" if len(runs) == 1 else "ensemble",
                        "angular_tolerance_deg": 15,
                        "minimum_overlap": 0.5,
                        "distance_m": distance_m,
                        "runs": evidence,
                        "source_asset_id": source_id,
                        "source_version_id": source["source_version_id"],
                        "source_checksum": source["checksum"],
                        "source_crs": source_crs.to_wkt(),
                        "coverage_source_pixels": coverage,
                        "band": band,
                    },
                },
                allow_nan=False,
            ),
            encoding="utf-8",
        )
        os.link(staged, destination)
