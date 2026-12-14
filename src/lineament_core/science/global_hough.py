"""Global Hough voting for a checksum-bound guarded Canny edge grid."""

import hashlib
import math
import struct
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from lineament_core.infrastructure.execution import check_cancelled

from .canny import projected_segments, segment_cells
from .postprocess import _near_edges


_PI = "3.141592653589793238462643383279502884197169399375105820974944592307816406286209"


def validate_profile(canny, hough, *, band, tile):
    from .canny import validate_canny

    if type(band) is not int or band < 1:
        raise ValueError("Select an existing DEM band")
    if type(tile) is not int or not 1 <= tile <= 2048:
        raise ValueError("Global Canny tile size must be from 1 to 2048")
    canny = dict(canny)
    percentile = canny.pop("percentile", False)
    if type(percentile) is not bool:
        raise ValueError("Invalid global Canny threshold mode")
    validate_canny((64, 64), percentile=percentile, **canny)
    integer_limits = {
        "angle_count": (2, 720),
        "min_votes": (1, 2**31 - 1),
        "max_peaks": (1, 8192),
        "max_votes": (1, 2**63 - 1),
        "max_support_work": (1, 2**63 - 1),
        "max_segments": (1, 100_000),
    }
    distances = {"rho_step", "max_step_m", "min_length_m", "duplicate_tolerance_m"}
    if hough.keys() != integer_limits.keys() | distances:
        raise ValueError("Supply the global Hough options exactly once")
    for option, (low, high) in integer_limits.items():
        value = hough[option]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"Invalid global Hough option: {option}")
    for option in distances:
        value = hough[option]
        if (
            type(value) not in (int, float)
            or not 0 <= value < math.inf
            or (value == 0 and option != "duplicate_tolerance_m")
        ):
            raise ValueError(f"Invalid global Hough distance: {option}")


@dataclass(frozen=True)
class Peak:
    angle_index: int
    rho_bin: int
    votes: int


def angle_table(count):
    """Return canonical binary64 normals and their little-endian fingerprint."""
    if type(count) is not int or not 2 <= count <= 720:
        raise ValueError("Global Hough requires from 2 to 720 angles")
    table = []
    with localcontext(prec=80, rounding=ROUND_HALF_EVEN):
        pi = Decimal(_PI)
        for k in range(count):
            if k == 0:
                table.append((1.0, 0.0))
                continue
            if 2 * k == count:
                table.append((0.0, 1.0))
                continue
            x = Decimal(min(k, count - k)) * pi / count
            square = -(x * x)
            cos_term, sin_term = Decimal(1), x
            cosine, sine = cos_term, sin_term
            for degree in range(1, 128):
                even = 2 * degree
                cos_term = cos_term * square / ((even - 1) * even)
                sin_term = sin_term * square / (even * (even + 1))
                cosine += cos_term
                sine += sin_term
            cos64 = float(cosine)
            table.append((-cos64 if 2 * k > count else cos64, float(sine)))
    encoded = b"".join(struct.pack("<dd", *normal) for normal in table)
    return tuple(table), "sha256:" + hashlib.sha256(encoded).hexdigest()


def vote_bins(x, y, cosine, sine, rho_step):
    """Quantize signed offsets with explicit binary64 arithmetic and ties-to-even."""
    import numpy as np

    horizontal = np.multiply(x, cosine, dtype=np.float64)
    vertical = np.multiply(y, sine, dtype=np.float64)
    offset = np.divide(np.add(horizontal, vertical), rho_step)
    return np.rint(offset).astype(np.int64)


def accumulate_votes(
    shape,
    chunks,
    normals,
    rho_step,
    *,
    memory_bytes,
    max_votes,
    cancelled=lambda: False,
):
    """Accumulate each supplied (column, row) edge exactly once.

    The reader owns cell uniqueness and mask verification. Each chunk must
    fit within the reservation derived from the caller's memory budget.
    """
    import numpy as np

    height, width = shape
    if any(type(side) is not int or not 1 <= side <= 2**31 - 1 for side in shape):
        raise ValueError("Invalid global Hough grid dimensions")
    if type(rho_step) not in (int, float) or not 0 < rho_step < math.inf:
        raise ValueError("Global Hough rho step must be positive and finite")
    if type(max_votes) is not int or max_votes < 1:
        raise ValueError("Global Hough requires a finite vote-work limit")
    x0, y0 = (width - 1) // 2, (height - 1) // 2
    extent = math.hypot(width - 1 - x0, height - 1 - y0) / rho_step
    if not math.isfinite(extent) or extent > 2**31 - 1:
        raise ValueError("Global Hough rho extent exceeds the supported range")
    radius = math.ceil(extent) + 1
    columns = 2 * radius + 1
    accumulator_bytes = len(normals) * columns * 8
    # Reserve one bincount row and charge the array inputs and temporaries.
    if type(memory_bytes) is not int:
        raise ValueError("Invalid global Hough memory budget")
    chunk_limit = (memory_bytes - accumulator_bytes - columns * 16) // 96
    if chunk_limit < 1:
        raise ValueError("Global Hough accumulator exceeds the memory budget")
    accumulator = np.zeros((len(normals), columns), dtype=np.uint64)
    edges = 0

    for cols, rows in chunks:
        check_cancelled(cancelled)
        if (
            not isinstance(cols, np.ndarray)
            or not isinstance(rows, np.ndarray)
            or cols.ndim != 1
            or cols.shape != rows.shape
            or cols.dtype.kind not in "iu"
            or rows.dtype.kind not in "iu"
            or cols.size > chunk_limit
        ):
            raise ValueError("Invalid or oversized global Hough edge chunk")
        if not cols.size:
            continue
        if (
            cols.min() < 0
            or cols.max() >= width
            or rows.min() < 0
            or rows.max() >= height
        ):
            raise ValueError("Global Hough edge falls outside the grid")
        edges += cols.size
        if edges > height * width or edges * len(normals) > max_votes:
            raise ValueError("Global Hough vote-work budget exceeded")
        x = cols.astype(np.float64) - x0
        y = rows.astype(np.float64) - y0
        for index, (cosine, sine) in enumerate(normals):
            check_cancelled(cancelled)
            bins = vote_bins(x, y, cosine, sine, rho_step) + radius
            first = int(bins.min())
            counts = np.bincount(bins - first).astype(np.uint64)
            accumulator[index, first : first + counts.size] += counts
    return accumulator, radius, edges


def find_peaks(accumulator, radius, *, min_votes, max_peaks, cancelled=lambda: False):
    """Pick a canonical one-bin local maximum at the periodic angle boundary."""
    import numpy as np

    if (
        type(min_votes) is not int
        or min_votes < 1
        or type(max_peaks) is not int
        or max_peaks < 1
    ):
        raise ValueError("Global Hough peak limits must be positive integers")
    angles, columns = accumulator.shape
    peaks = []
    for angle_index, row in enumerate(accumulator):
        check_cancelled(cancelled)
        selected = row >= min_votes
        for delta_angle in (-1, 0, 1):
            angle = angle_index + delta_angle
            other = accumulator[angle % angles]
            if not 0 <= angle < angles:
                other = other[::-1]
            for delta_rho in (-1, 0, 1):
                if not delta_angle and not delta_rho:
                    continue
                start, stop = max(0, -delta_rho), min(columns, columns - delta_rho)
                neighbors = other[start + delta_rho : stop + delta_rho]
                here = row[start:stop]
                other_angle = angle % angles
                if other_angle == angle_index:
                    earlier = delta_rho < 0
                else:
                    earlier = other_angle < angle_index
                selected[start:stop] &= (
                    here > neighbors if earlier else here >= neighbors
                )
        for offset in np.flatnonzero(selected):
            if len(peaks) >= max_peaks:
                raise ValueError("Global Hough peak limit exceeded")
            peaks.append(Peak(angle_index, int(offset) - radius, int(row[offset])))
    return tuple(sorted(peaks, key=lambda p: (-p.votes, p.angle_index, p.rho_bin)))


@dataclass(frozen=True)
class GlobalLine:
    peak: Peak
    pixels: tuple
    geometry: tuple
    length_m: float
    grid_bearing_deg: float
    support_count: int
    duplicate_ids: tuple = ()

    @property
    def identity(self):
        return self.peak.angle_index, self.peak.rho_bin, self.pixels


def _peak_support(chunks, peak, normal, origin, rho_step, extent, cancelled):
    import numpy as np

    x0, y0 = origin
    cosine, sine = normal
    count = 2 * extent + 1
    distance = np.full(count, np.inf)
    best_cols = np.zeros(count, dtype=np.int64)
    best_rows = np.zeros(count, dtype=np.int64)
    for cols, rows in chunks():
        check_cancelled(cancelled)
        x, y = cols.astype(np.float64) - x0, rows.astype(np.float64) - y0
        offsets = np.add(np.multiply(x, cosine), np.multiply(y, sine))
        same_bin = np.rint(np.divide(offsets, rho_step)) == peak.rho_bin
        if not same_bin.any():
            continue
        tangent = np.add(
            np.multiply(-x[same_bin], sine), np.multiply(y[same_bin], cosine)
        )
        bins = np.rint(tangent).astype(np.int64) + extent
        errors = np.abs(offsets[same_bin] - peak.rho_bin * rho_step)
        c, r = cols[same_bin], rows[same_bin]
        order = np.lexsort((c, r, errors, bins))
        _, unique = np.unique(bins[order], return_index=True)
        first = order[unique]
        b, err, c, r = bins[first], errors[first], c[first], r[first]
        better = (err < distance[b]) | (
            (err == distance[b])
            & ((r < best_rows[b]) | ((r == best_rows[b]) & (c < best_cols[b])))
        )
        indexes = b[better]
        distance[indexes], best_cols[indexes], best_rows[indexes] = (
            err[better],
            c[better],
            r[better],
        )
    seen = np.isfinite(distance)
    cols, rows = best_cols[seen], best_rows[seen]
    tangent = np.add(
        np.multiply(x0 - cols.astype(np.float64), sine),
        np.multiply(rows.astype(np.float64) - y0, cosine),
    )
    return list(zip(cols.tolist(), rows.tolist(), strict=True)), tangent


class _SupportBudget:
    def __init__(self, limit):
        if type(limit) is not int or limit < 1:
            raise ValueError("Invalid global Hough support-work budget")
        self.remaining = limit

    def spend(self, count=1):
        self.remaining -= count
        if self.remaining < 0:
            raise ValueError("Global Hough support-work budget exceeded")


def _crossing(start, end, observed, cancelled, budget):
    for index, cell in enumerate(segment_cells(start, end)):
        if index % 512 == 0:
            check_cancelled(cancelled)
        budget.spend()
        if not observed(*cell):
            return cell
    return None


def _support_lines(
    points,
    tangent,
    peak,
    normal,
    origin,
    observed,
    transform,
    metres_per_unit,
    max_step_m,
    min_length_m,
    cancelled,
    budget,
):
    import numpy as np

    def length(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        return (
            math.hypot(
                transform.a * dx + transform.b * dy, transform.d * dx + transform.e * dy
            )
            * metres_per_unit
        )

    splits = [0]
    for index in range(1, len(points)):
        check_cancelled(cancelled)
        a, b = points[index - 1], points[index]
        if (
            length(a, b) > max_step_m
            or _crossing(a, b, observed, cancelled, budget) is not None
        ):
            splits.append(index)
    splits.append(len(points))
    pending = list(zip(splits[:-1], splits[1:], strict=True))[::-1]
    while pending:
        check_cancelled(cancelled)
        lo, hi = pending.pop()
        if hi - lo < 2:
            continue
        start, end = points[lo], points[hi - 1]
        invalid = _crossing(start, end, observed, cancelled, budget)
        if invalid is not None:
            cosine, sine = normal
            x, y = invalid[0] - origin[0], invalid[1] - origin[1]
            crossing = -x * sine + y * cosine
            at = int(np.searchsorted(tangent[lo:hi], crossing))
            split = min(max(lo + at, lo + 1), hi - 1)
            pending.extend(((split, hi), (lo, split)))
            continue
        pixels = tuple(sorted((start, end)))
        for geometry, metres, bearing in projected_segments(
            (pixels,),
            transform,
            horizontal_metres_per_unit=metres_per_unit,
            min_length_m=min_length_m,
        ):
            yield GlobalLine(peak, pixels, geometry, metres, bearing, hi - lo)


def deduplicate_lines(lines, duplicate_units, *, budget, cancelled=lambda: False):
    from dataclasses import replace

    ranked = sorted(
        lines,
        key=lambda line: (
            -line.support_count,
            -line.length_m,
            line.pixels,
            line.peak.angle_index,
            line.peak.rho_bin,
        ),
    )
    retained = []
    contributor_ids = []
    for line in ranked:
        check_cancelled(cancelled)
        for index, representative in enumerate(retained):
            if index % 128 == 0:
                check_cancelled(cancelled)
            budget.spend()
            if _near_edges(representative.geometry, line.geometry, duplicate_units):
                contributor_ids[index].append(line.identity)
                break
        else:
            retained.append(line)
            contributor_ids.append([])
    return tuple(
        replace(line, duplicate_ids=tuple(identities))
        for line, identities in zip(retained, contributor_ids, strict=True)
    )


def assemble_lines(
    shape,
    chunks,
    normals,
    peaks,
    observed,
    transform,
    *,
    rho_step,
    metres_per_unit,
    max_step_m,
    min_length_m,
    duplicate_tolerance_m,
    edge_count,
    max_support_work,
    max_segments,
    memory_bytes,
    cancelled=lambda: False,
):
    """Collect line support globally and retain checked native projected segments."""
    for distance in (metres_per_unit, max_step_m, min_length_m):
        if type(distance) not in (int, float) or not 0 < distance < math.inf:
            raise ValueError("Global Hough requires positive finite metric distances")
    if (
        type(duplicate_tolerance_m) not in (int, float)
        or not 0 <= duplicate_tolerance_m < math.inf
    ):
        raise ValueError("Invalid global Hough duplicate tolerance")
    if type(max_segments) is not int or not 1 <= max_segments <= 100_000:
        raise ValueError("Invalid global Hough segment limit")
    budget = _SupportBudget(max_support_work)
    budget.spend(edge_count * len(peaks))
    height, width = shape
    origin = (width - 1) // 2, (height - 1) // 2
    extent = math.ceil(math.hypot(width - 1 - origin[0], height - 1 - origin[1])) + 1
    if (2 * extent + 1) * 256 + max_segments * 1024 > memory_bytes:
        raise ValueError("Global Hough support exceeds the memory budget")
    duplicate_units = duplicate_tolerance_m / metres_per_unit
    if not math.isfinite(duplicate_units):
        raise ValueError("Global Hough duplicate tolerance exceeds the CRS unit range")
    candidates = []
    for peak in peaks:
        check_cancelled(cancelled)
        normal = normals[peak.angle_index]
        points, tangent = _peak_support(
            chunks, peak, normal, origin, rho_step, extent, cancelled
        )
        for candidate in _support_lines(
            points,
            tangent,
            peak,
            normal,
            origin,
            observed,
            transform,
            metres_per_unit,
            max_step_m,
            min_length_m,
            cancelled,
            budget,
        ):
            if len(candidates) >= max_segments:
                raise ValueError("Global Hough segment limit exceeded")
            candidates.append(candidate)
    return deduplicate_lines(
        candidates, duplicate_units, budget=budget, cancelled=cancelled
    )


def _make_observation_grid(source, output, band, tile, cancelled):
    import numpy as np
    import rasterio

    from lineament_core.infrastructure.gis.raster import (
        open_tiff,
        read_dem_samples,
        windows,
    )

    with open_tiff(source) as dem:
        profile = dict(
            driver="GTiff",
            width=dem.width,
            height=dem.height,
            count=1,
            dtype="uint8",
            crs=dem.crs,
            transform=dem.transform,
            tiled=True,
            blockxsize=256,
            blockysize=256,
            compress="deflate",
            BIGTIFF="IF_SAFER",
        )
        with rasterio.open(output, "w", **profile) as mask:
            for core in windows(dem.width, dem.height, tile):
                check_cancelled(cancelled)
                samples = read_dem_samples(dem, band, core)
                observed = ~np.ma.getmaskarray(samples) & np.isfinite(samples.data)
                mask.write(observed.astype(np.uint8), 1, window=core)


def _line_result_from_grids(
    edge_path,
    mask_path,
    *,
    tile,
    angle_count,
    rho_step,
    min_votes,
    max_peaks,
    max_votes,
    max_support_work,
    max_segments,
    max_step_m,
    min_length_m,
    duplicate_tolerance_m,
    memory_bytes,
    cancelled,
    progress,
):
    import shutil
    import tempfile
    from functools import lru_cache

    import numpy as np
    from rasterio.windows import Window

    from lineament_core.infrastructure.execution import notify
    from lineament_core.infrastructure.gis.raster import open_tiff, windows

    normals, normal_sha = angle_table(angle_count)
    with (
        open_tiff(edge_path) as edges,
        open_tiff(mask_path) as mask,
        tempfile.TemporaryFile(dir=edge_path.parent) as coordinates,
    ):
        if (
            edges.shape != mask.shape
            or edges.transform != mask.transform
            or edges.crs != mask.crs
            or not edges.crs
            or not edges.crs.is_projected
            or edges.count != 1
            or mask.count != 1
        ):
            raise ValueError(
                "Global Hough requires matching projected edge and mask grids"
            )

        if type(max_votes) is not int or max_votes < 1:
            raise ValueError("Invalid global Hough vote-work budget")
        max_edges = min(edges.width * edges.height, max_votes // len(normals))
        if max_edges * 8 >= shutil.disk_usage(edge_path.parent).free:
            raise OSError(
                "Insufficient disk space for the global edge coordinate stream"
            )

        def indexed_edges():
            stored = 0
            for core in windows(edges.width, edges.height, tile):
                check_cancelled(cancelled)
                data = edges.read(1, window=core)
                observed_data = mask.read(1, window=core)
                if (
                    not np.logical_or(data == 0, data == 1).all()
                    or not np.logical_or(observed_data == 0, observed_data == 1).all()
                    or (data.astype(bool) & ~observed_data.astype(bool)).any()
                ):
                    raise ValueError("Invalid binary edge or observed grid")
                rows, cols = data.nonzero()
                cols, rows = cols + int(core.col_off), rows + int(core.row_off)
                stored += cols.size
                if stored > max_edges:
                    raise ValueError("Global Hough vote-work budget exceeded")
                np.column_stack((cols, rows)).astype("<u4").tofile(coordinates)
                yield cols, rows

        def chunks():
            coordinates.seek(0)
            while True:
                check_cancelled(cancelled)
                pair = np.fromfile(coordinates, dtype="<u4", count=32768)
                if not pair.size:
                    return
                yield pair[::2], pair[1::2]

        @lru_cache(maxsize=4)
        def mask_block(left, top):
            return mask.read(
                1,
                window=Window(
                    left, top, min(256, mask.width - left), min(256, mask.height - top)
                ),
            )

        def observed(col, row):
            left, top = col // 256 * 256, row // 256 * 256
            return mask_block(left, top)[row - top, col - left] == 1

        counts, radius, edge_count = accumulate_votes(
            edges.shape,
            indexed_edges(),
            normals,
            rho_step,
            memory_bytes=memory_bytes,
            max_votes=max_votes,
            cancelled=cancelled,
        )
        coordinates.flush()
        peaks = find_peaks(
            counts,
            radius,
            min_votes=min_votes,
            max_peaks=max_peaks,
            cancelled=cancelled,
        )
        del counts
        notify(progress, 0.75)
        transform = edges.transform
        factor = edges.crs.linear_units_factor[1]
        crs = edges.crs.to_wkt()
        lines = assemble_lines(
            edges.shape,
            chunks,
            normals,
            peaks,
            observed,
            transform,
            rho_step=rho_step,
            metres_per_unit=factor,
            max_step_m=max_step_m,
            min_length_m=min_length_m,
            duplicate_tolerance_m=duplicate_tolerance_m,
            edge_count=edge_count,
            max_support_work=max_support_work,
            max_segments=max_segments,
            memory_bytes=memory_bytes,
            cancelled=cancelled,
        )
        mask_block.cache_clear()
    return (
        crs,
        lines,
        dict(
            angle_table_checksum=normal_sha,
            edge_count=edge_count,
            peak_count=len(peaks),
            metres_per_unit=factor,
            transform=list(transform[:6]),
        ),
    )


def write_global_lineaments(
    source,
    destination,
    *,
    source_checksum,
    canny,
    hough,
    band=1,
    tile=512,
    memory_bytes=512 * 1024**2,
    project_source=None,
    inspect_snapshot=None,
    cancelled=lambda: False,
    progress=lambda fraction: None,
    on_commit_started=lambda: None,
):
    """Write native GeoPackage lines from one immutable full-raster DEM."""
    import json
    import os
    import shutil
    import tempfile
    from dataclasses import asdict
    from pathlib import Path

    import pyogrio
    import rasterio

    from lineament_core.infrastructure.execution import copy_stream, digest_file, notify
    from lineament_core.infrastructure.gis.raster import require_self_contained
    from lineament_core.infrastructure.gis.vector import write_candidate_lines

    from .tiled_canny import write_tiled_canny_edges

    validate_profile(canny, hough, band=band, tile=tile)
    source, destination = Path(source), Path(destination)
    if destination.suffix.casefold() != ".gpkg":
        raise ValueError("Global Hough requires a GeoPackage destination")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if type(memory_bytes) is not int or memory_bytes < 4 * 1024**2:
        raise ValueError("Global Hough memory budget must be at least four MiB")
    require_self_contained(source)
    with tempfile.TemporaryDirectory(dir=destination.parent) as stage:
        work = Path(stage)
        snapshot = work / "source.tif"
        edge_grid, mask_grid = work / "edges.tif", work / "mask.tif"
        size = source.stat().st_size
        if size >= shutil.disk_usage(work).free:
            raise OSError("Insufficient disk space for the global source snapshot")
        with source.open("rb") as inp, snapshot.open("xb") as out:
            copy_stream(inp, out, cancelled, max_bytes=size)
        require_self_contained(source)
        if digest_file(snapshot, cancelled) != source_checksum:
            raise ValueError("Global Hough source checksum mismatch")
        if inspect_snapshot is not None:
            inspect_snapshot(snapshot)
        edge_evidence = write_tiled_canny_edges(
            snapshot,
            edge_grid,
            source_checksum=source_checksum,
            band=band,
            tile=tile,
            memory_bytes=memory_bytes,
            cancelled=cancelled,
            progress=lambda fraction: notify(progress, 0.5 * fraction),
            **canny,
        )
        thresholds = edge_evidence["thresholds"]
        if thresholds is not None:
            edge_evidence["thresholds"] = asdict(thresholds)
        with rasterio.Env(GDAL_CACHEMAX=memory_bytes // 8):
            _make_observation_grid(snapshot, mask_grid, band, tile, cancelled)
            fingerprints = {
                "source": source_checksum,
                "edges": digest_file(edge_grid, cancelled),
                "observed": digest_file(mask_grid, cancelled),
            }
            crs, result, votes = _line_result_from_grids(
                edge_grid,
                mask_grid,
                tile=tile,
                memory_bytes=memory_bytes * 7 // 8,
                cancelled=cancelled,
                progress=progress,
                **hough,
            )

        provenance = dict(
            method="global-standard-hough-candidate",
            coordinate_reference=crs,
            source_band=band,
            fingerprints=fingerprints,
            canny=dict(canny),
            hough=dict(hough),
            edge_grid=edge_evidence,
            **votes,
            memory_budget_bytes=memory_bytes,
            pyogrio=pyogrio.__version__,
            feature_count=len(result),
        )
        contributors = [
            {
                "fid": index,
                "identity": line.identity,
                "votes": line.peak.votes,
                "support_count": line.support_count,
                "duplicates": list(line.duplicate_ids),
            }
            for index, line in enumerate(result, 1)
        ]
        metadata = dict(provenance, contributors=contributors)
        if project_source is not None:
            metadata["project_source"] = project_source
        candidate = work / "global-lines.gpkg"
        check_cancelled(cancelled)
        write_candidate_lines(
            candidate,
            crs,
            ((line.geometry, line.length_m, line.grid_bearing_deg) for line in result),
            dataset_metadata={
                "LINEAMENT_GLOBAL_DETECTION": json.dumps(
                    metadata,
                    allow_nan=False,
                    separators=(",", ":"),
                )
            },
        )
        for path, key in (
            (snapshot, "source"),
            (edge_grid, "edges"),
            (mask_grid, "observed"),
        ):
            if digest_file(path, cancelled) != fingerprints[key]:
                raise ValueError("A bound input changed before global line publication")
        check_cancelled(cancelled)
        on_commit_started()
        os.link(candidate, destination)
    notify(progress, 1.0)
    return metadata
