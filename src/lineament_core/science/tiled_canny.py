"""Globally connected guarded Canny edge grids with disk-backed tile state."""

import math
import os
import shutil
import tempfile
from pathlib import Path

from lineament_core.infrastructure.execution import (
    check_cancelled,
    copy_stream,
    digest_file,
    notify,
)
from lineament_core.infrastructure.gis.raster import (
    band_calibration,
    open_tiff,
    physical_samples,
    read_dem_samples,
    require_self_contained,
    windows,
)

from .canny import PercentileEvidence, _masked_gradients, validate_canny


def _global_percentiles(population, count, percentiles, cancelled):
    """Select float64 order statistics in up to eight scans of the raw file."""
    import numpy as np

    if not count:
        return (0.0, 0.0)
    ranks = [(count - 1) * (p / 100.0) for p in percentiles]
    needed = {index for rank in ranks for index in (math.floor(rank), math.ceil(rank))}
    targets = {index: (0, index) for index in needed}
    for shift in range(56, -1, -8):
        histograms = {
            prefix: np.zeros(256, dtype=np.int64) for prefix, _ in targets.values()
        }
        with population.open("rb") as stream:
            while True:
                check_cancelled(cancelled)
                bits = np.fromfile(stream, dtype=np.uint64, count=16384)
                if not bits.size:
                    break
                for prefix, histogram in histograms.items():
                    matching = (
                        bits if shift == 56 else bits[(bits >> (shift + 8)) == prefix]
                    )
                    bins = ((matching >> shift) & 255).astype(np.intp)
                    histogram += np.bincount(bins, minlength=256)
        cumulative = {
            prefix: histogram.cumsum() for prefix, histogram in histograms.items()
        }
        for index, (prefix, rank) in targets.items():
            counts = cumulative[prefix]
            digit = int(np.searchsorted(counts, rank, side="right"))
            targets[index] = (
                prefix * 256 + digit,
                rank - (int(counts[digit - 1]) if digit else 0),
            )
    values = {
        index: np.uint64(prefix).view(np.float64).item()
        for index, (prefix, _) in targets.items()
    }
    result = []
    for rank in ranks:
        lower = math.floor(rank)
        a, b = values[lower], values[math.ceil(rank)]
        part = rank - lower
        delta = b - a
        result.append(a + delta * part if part < 0.5 else b - delta * (1 - part))
    return tuple(result)


def _core_gradients(src, core, read, floor, span, sigma, radius, aperture, l2_gradient):
    import numpy as np
    from rasterio.windows import Window

    col, row, width, height = map(int, core.flatten())
    halo = radius + aperture // 2 + 1
    x0, y0 = max(col - halo, 0), max(row - halo, 0)
    x1, y1 = min(col + width + halo, src.width), min(row + height + halo, src.height)
    samples = read(Window(x0, y0, x1 - x0, y1 - y0))
    valid = ~np.ma.getmaskarray(samples)
    image = np.zeros(samples.shape, dtype=np.uint8)
    if span:
        image[valid] = np.rint((samples.data[valid] - floor) / span * 255).astype(
            np.uint8
        )
    owned = np.s_[row - y0 : row - y0 + height, col - x0 : col - x0 + width]
    return tuple(
        field[owned]
        for field in _masked_gradients(
            image, valid, sigma, radius, aperture, l2_gradient
        )
    )


class _SeamComponents:
    """Track only components touching tile seams, with a preallocation gate."""

    def __init__(self, budget):
        self.parents = {}
        self.seeded = {}
        self.sizes = {}
        self.limit = budget // 512

    def add(self, component, strong):
        if component not in self.parents:
            if len(self.parents) >= self.limit:
                raise ValueError("Tiled Canny seam state exceeds its memory budget")
            self.parents[component] = component
            self.seeded[component] = bool(strong)
            self.sizes[component] = 1

    def root(self, component):
        while self.parents[component] != component:
            self.parents[component] = self.parents[self.parents[component]]
            component = self.parents[component]
        return component

    def connect(self, a, b):
        if not a or not b:
            return
        a, b = self.root(int(a)), self.root(int(b))
        if a != b:
            if self.sizes[a] < self.sizes[b]:
                a, b = b, a
            self.parents[b] = a
            self.sizes[a] += self.sizes.pop(b)
            self.seeded[a] |= self.seeded.pop(b)

    def state(self, component):
        return self.seeded[self.root(component)]


def _seam_labels(src, core, labels):
    import numpy as np

    col, row, width, height = map(int, core.flatten())
    edges = []
    if row:
        edges.append(labels[0])
    if row + height < src.height:
        edges.append(labels[-1])
    if col:
        edges.append(labels[:, 0])
    if col + width < src.width:
        edges.append(labels[:, -1])
    if not edges:
        return ()
    local_ids = np.unique(np.concatenate(edges))
    return local_ids[local_ids != 0]


def _edge_tile(src, core, stored_tile, seams):
    import numpy as np

    with np.load(stored_tile, allow_pickle=False) as stored:
        labels, flags, first = stored["labels"], stored["seeded"], int(stored["first"])
    for label in _seam_labels(src, core, labels):
        flags[label] = seams.state(first + int(label) - 1)
    return flags[labels]


def _connect_frontier(seams, boundary, neighbors, offset, cancelled):
    for index, label in enumerate(boundary):
        if index % 128 == 0:
            check_cancelled(cancelled)
        along = index + offset
        for neighbor in neighbors[max(0, along - 1) : along + 2]:
            seams.connect(label, neighbor)


def _label_tiles(src, tile, gradient, low, high, work, seams, cancelled):
    import cv2
    import numpy as np

    previous_bottom = np.zeros(src.width, dtype=np.int64)
    current_bottom = np.zeros_like(previous_bottom)
    left_edge = None
    next_component = 1
    usable_count = positive_count = 0
    for index, core in enumerate(windows(src.width, src.height, tile)):
        check_cancelled(cancelled)
        col, row, width, height = map(int, core.flatten())
        magnitude, usable, maxima = gradient(core)
        usable_count += int(usable.sum())
        positive_count += int((usable & (magnitude > 0)).sum())
        count, labels = cv2.connectedComponents(
            (maxima & (magnitude > low)).astype(np.uint8),
            connectivity=8,
        )
        flags = np.zeros(count, dtype=bool)
        flags[labels[maxima & (magnitude > high)]] = True
        for label in _seam_labels(src, core, labels):
            seams.add(next_component + int(label) - 1, flags[label])

        def frontier(label):
            return np.where(label, label.astype(np.int64) + next_component - 1, 0)

        if row:
            _connect_frontier(
                seams, frontier(labels[0]), previous_bottom, col, cancelled
            )
        if col:
            _connect_frontier(seams, frontier(labels[:, 0]), left_edge, 0, cancelled)
        left_edge = frontier(labels[:, -1])
        current_bottom[col : col + width] = frontier(labels[-1])
        if col + width == src.width:
            previous_bottom, current_bottom = current_bottom, previous_bottom
        np.savez(
            work / f"{index}.npz", labels=labels, seeded=flags, first=next_component
        )
        next_component += count - 1
    return usable_count, positive_count


def write_tiled_canny_edges(
    source,
    destination,
    *,
    source_checksum,
    sigma,
    low,
    high,
    aperture=3,
    l2_gradient=True,
    percentile=False,
    tile=512,
    band=1,
    memory_bytes=512 * 1024**2,
    cancelled=lambda: False,
    progress=lambda fraction: None,
):
    """Write an intermediate projected 0/1 edge grid from a verified DEM snapshot."""
    import cv2
    import numpy as np
    import rasterio

    source, destination = Path(source), Path(destination)
    if type(tile) is not int or tile < 1:
        raise ValueError("Tiled Canny tile size must be a positive integer")
    if type(percentile) is not bool:
        raise ValueError("Invalid threshold mode")
    if type(memory_bytes) is not int or memory_bytes < 4 * 1024**2:
        raise ValueError("Tiled Canny requires a memory budget of at least four MiB")
    require_self_contained(source)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        work = Path(temp)
        snapshot = work / "source.tif"
        source_bytes = source.stat().st_size
        if source_bytes >= shutil.disk_usage(work).free:
            raise OSError("Insufficient disk space for the Canny source snapshot")
        with source.open("rb") as original, snapshot.open("xb") as target:
            copy_stream(original, target, cancelled, max_bytes=source_bytes)
        require_self_contained(source)
        if digest_file(snapshot, cancelled) != source_checksum:
            raise ValueError("Canny snapshot checksum does not match the source")
        output = work / "edges.tif"
        gdal_cache = memory_bytes // 8
        with rasterio.Env(GDAL_CACHEMAX=gdal_cache), open_tiff(snapshot) as src:
            if not src.crs or not src.crs.is_projected:
                raise ValueError("Detection requires a projected CRS")
            if type(band) is not int or not 1 <= band <= src.count:
                raise ValueError("Detection band does not exist")
            if np.dtype(src.dtypes[band - 1]).kind not in "uif":
                raise ValueError("Detection requires a real numeric band")
            shape = src.height, src.width
            validate_canny(
                shape,
                sigma=sigma,
                low=low,
                high=high,
                percentile=percentile,
                aperture=aperture,
                l2_gradient=l2_gradient,
            )
            radius = math.ceil(3 * sigma)
            halo = radius + aperture // 2 + 1
            expanded = math.prod(min(side, tile + 2 * halo) for side in shape)
            array_budget = 128 * expanded + 16 * src.width + 2 * 1024**2
            if memory_bytes < array_budget + gdal_cache:
                raise ValueError("Tiled Canny window exceeds its memory budget")
            block_bytes = 12 * math.prod(src.block_shapes[band - 1])
            if block_bytes > memory_bytes - array_budget - gdal_cache:
                raise ValueError("Source GeoTIFF block exceeds the read budget")
            seam_budget = memory_bytes - array_budget - block_bytes - gdal_cache
            tile_count = math.prod(math.ceil(side / tile) for side in shape)
            scratch_bytes = (16 if percentile else 8) * math.prod(
                shape
            ) + 2048 * tile_count
            if scratch_bytes >= shutil.disk_usage(work).free:
                raise OSError("Insufficient disk space for tiled Canny state")
            calibration = band_calibration(src, band)

            def read(window):
                check_cancelled(cancelled)
                return physical_samples(
                    read_dem_samples(src, band, window), *calibration
                )

            elevation_min, elevation_max = math.inf, -math.inf
            valid_count = 0
            for window in windows(src.width, src.height, tile):
                samples = read(window)
                observed = samples.compressed()
                if observed.size:
                    valid_count += observed.size
                    elevation_min = min(elevation_min, float(observed.min()))
                    elevation_max = max(elevation_max, float(observed.max()))
            if not valid_count:
                raise ValueError("Detection raster has no observed samples")
            span = elevation_max - elevation_min
            if not math.isfinite(span):
                raise ValueError("Detection elevation range exceeds float64")
            notify(progress, 0.25)
            check_cancelled(cancelled)

            def gradient(window):
                return _core_gradients(
                    src,
                    window,
                    read,
                    elevation_min,
                    span,
                    sigma,
                    radius,
                    aperture,
                    l2_gradient,
                )

            evidence = None
            if percentile:
                population = work / "gradients.bin"
                positive = 0
                with population.open("xb") as stream:
                    for window in windows(src.width, src.height, tile):
                        magnitude, usable, _ = gradient(window)
                        values = magnitude[usable & (magnitude > 0)]
                        values.tofile(stream)
                        positive += values.size
                a, b = _global_percentiles(population, positive, (low, high), cancelled)
                evidence = PercentileEvidence(low, high, a, b, positive)
                low, high = a, b
                population.unlink()
            notify(progress, 0.5)
            check_cancelled(cancelled)
            seams = _SeamComponents(seam_budget)
            usable_count, positive_count = _label_tiles(
                src, tile, gradient, low, high, work, seams, cancelled
            )
            notify(progress, 0.75)
            profile = dict(
                driver="GTiff",
                width=src.width,
                height=src.height,
                count=1,
                dtype="uint8",
                crs=src.crs,
                transform=src.transform,
                tiled=True,
                blockxsize=256,
                blockysize=256,
                compress="deflate",
                BIGTIFF="IF_SAFER",
            )
            with rasterio.open(output, "w", **profile) as target:
                for index, core in enumerate(windows(src.width, src.height, tile)):
                    check_cancelled(cancelled)
                    bitmap = _edge_tile(src, core, work / f"{index}.npz", seams)
                    target.write(bitmap.astype(np.uint8), 1, window=core)
        if digest_file(snapshot, cancelled) != source_checksum:
            raise ValueError("Canny snapshot changed during processing")
        check_cancelled(cancelled)
        os.link(output, destination)
    notify(progress, 1.0)
    return {
        "source_checksum": source_checksum,
        "valid_sample_count": valid_count,
        "usable_gradient_count": usable_count,
        "positive_gradient_count": positive_count,
        "elevation_min": elevation_min,
        "elevation_max": elevation_max,
        "thresholds": evidence,
        "tile": tile,
        "halo": halo,
        "numpy": np.__version__,
        "rasterio": rasterio.__version__,
        "gdal": rasterio.__gdal_version__,
        "proj": rasterio.__proj_version__,
        "opencv": cv2.__version__,
    }
