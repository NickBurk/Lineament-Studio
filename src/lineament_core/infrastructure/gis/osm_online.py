"""A single, explicit, bounded Overpass query for OpenStreetMap ways."""

import json
import math
from datetime import UTC, datetime
from hashlib import sha256
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from ..execution import check_cancelled

ENDPOINT = "https://overpass-api.de/api/interpreter"
_MAX_RESPONSE = 4 * 1024**2
_MAX_WAYS = 5_000
_MAX_DEGREES = 0.2
_SOCKET_SECONDS = 12
_WALL_SECONDS = 30


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def overpass_query(bounds, tags):
    if (
        type(bounds) not in (tuple, list)
        or len(bounds) != 4
        or any(
            type(value) not in (int, float) or not -180 <= value <= 180
            for value in bounds
        )
    ):
        raise ValueError(
            "Enter four finite WGS84 bounds in south west north east order"
        )
    south, west, north, east = [round(float(value), 7) for value in bounds]
    if (
        not -90 <= south < north <= 90
        or not west < east
        or round(north - south, 7) > _MAX_DEGREES
        or round(east - west, 7) > _MAX_DEGREES
    ):
        raise ValueError("Overpass bounds must span 0 to 0.2 degrees on each axis")
    canonical = (south, west, north, east)
    bbox = ",".join(f"{value:.7f}" for value in canonical)
    if not tags or any(
        tag not in {"highway", "railway", "waterway", "power", "building"}
        for tag in tags
    ):
        raise ValueError("Select supported OpenStreetMap categories")
    clauses = "".join(f'way["{tag}"]({bbox});' for tag in tags)
    query = f"[out:json][timeout:12][maxsize:16777216];({clauses});out geom {_MAX_WAYS + 1};"
    return canonical, query


def _download(query, cancelled):
    request = Request(
        ENDPOINT,
        data=urlencode({"data": query}).encode("ascii"),
        headers={
            "User-Agent": "LineamentStudio/0.1 (https://github.com/NickBurk/Lineament-Studio)",
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        },
    )
    deadline = monotonic() + _WALL_SECONDS
    data = bytearray()
    try:
        with build_opener(_NoRedirect()).open(
            request, timeout=_SOCKET_SECONDS
        ) as response:
            if response.status != 200 or "Content-Range" in response.headers:
                raise ValueError("Overpass must return a complete HTTP 200 response")
            lengths = response.headers.get_all("Content-Length", [])
            encodings = [
                encoding.strip().casefold()
                for encoding in response.headers.get_all("Transfer-Encoding", [])
            ]
            if (
                len(lengths) > 1
                or (encodings and encodings != ["chunked"])
                or (lengths and encodings)
            ):
                raise ValueError("Ambiguous Overpass body framing")
            length = lengths[0].strip() if lengths else None
            if length is not None:
                if len(length) > 20 or not length.isascii() or not length.isdecimal():
                    raise ValueError("Invalid Overpass Content-Length")
                length = int(length)
                if length > _MAX_RESPONSE:
                    raise ValueError("Overpass response exceeds the 4 MiB limit")
            if (
                response.headers.get("Content-Encoding", "identity").lower()
                != "identity"
            ):
                raise ValueError("Unexpected Overpass response encoding")
            while True:
                check_cancelled(cancelled)
                if monotonic() >= deadline:
                    raise ValueError("Overpass response timed out")
                block = response.read1(min(64 * 1024, _MAX_RESPONSE - len(data) + 1))
                if not block:
                    if length is not None and len(data) != length:
                        raise ValueError(
                            "Overpass response ended before its declared length"
                        )
                    return bytes(data)
                data.extend(block)
                if len(data) > _MAX_RESPONSE:
                    raise ValueError("Overpass response exceeds the 4 MiB limit")
    except HTTPError as error:
        error.close()
        if error.code == 429:
            raise ValueError("Overpass rate limit reached. Try again later.") from error
        raise ValueError(f"Overpass request failed with HTTP {error.code}") from error
    except (TimeoutError, URLError) as error:
        raise ValueError("Overpass is temporarily unavailable") from error


def snapshot_time(value):
    if type(value) is not str:
        raise ValueError("Overpass source timestamp is required")
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() != UTC.utcoffset(None):
        raise ValueError("Overpass source timestamp must use UTC")
    return timestamp


def read_overpass(bounds, tags, cancelled):
    canonical, query = overpass_query(bounds, tags)
    check_cancelled(cancelled)
    data = _download(query, cancelled)
    check_cancelled(cancelled)
    try:
        raw = json.loads(data.decode("utf-8"))
        timestamp = snapshot_time(raw["osm3s"]["timestamp_osm_base"])
        rows = raw["elements"]
        if "remark" in raw or type(rows) is not list or len(rows) > _MAX_WAYS:
            raise ValueError("Incomplete or oversized Overpass results")
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise ValueError("Expected a complete bounded Overpass response") from error
    features = []
    way_ids = set()
    for element in rows:
        check_cancelled(cancelled)
        if (
            type(element) is not dict
            or element.get("type") != "way"
            or type(identity := element.get("id")) is not int
            or not 0 < identity < 2**63
            or identity in way_ids
            or type(properties := element.get("tags")) is not dict
            or type(points := element.get("geometry")) is not list
        ):
            raise ValueError("Invalid Overpass way")
        way_ids.add(identity)
        coordinates = []
        for point in points:
            if type(point) is not dict:
                raise ValueError("Invalid Overpass node")
            lon, lat = point.get("lon"), point.get("lat")
            if (
                type(lon) not in (int, float)
                or type(lat) not in (int, float)
                or not -180 <= lon <= 180
                or not -90 <= lat <= 90
                or not math.isfinite(lon + lat)
            ):
                raise ValueError("Invalid Overpass longitude or latitude")
            coordinates.append([lon, lat])
        if len(coordinates) < 2:
            raise ValueError("Incomplete Overpass way geometry")
        building = properties.get("building")
        polygon = (
            "building" in tags
            and type(building) is str
            and building.strip().lower() not in ("", "no", "false")
            and coordinates[0] == coordinates[-1]
        )
        features.append(
            {
                "type": "Feature",
                "id": identity,
                "properties": properties,
                "geometry": {
                    "type": "Polygon" if polygon else "LineString",
                    "coordinates": [coordinates] if polygon else coordinates,
                },
            }
        )
    evidence = {
        "source_format": "Overpass",
        "request_bounds_wgs84": canonical,
        "request_query": query,
        "snapshot_timestamp": timestamp.isoformat(),
    }
    return features, "sha256:" + sha256(data).hexdigest(), evidence
