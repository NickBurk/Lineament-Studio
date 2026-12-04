import io
import json
from hashlib import sha256
from http.client import HTTPMessage
from urllib.error import HTTPError

import pytest

from lineament_core.infrastructure.execution import Cancelled
from lineament_core.infrastructure.gis import osm_online
from lineament_core.infrastructure.gis.osm_context import (
    export_online_osm_context,
    plan_online_osm,
    read_osm_lines,
)

BOUNDS = (50.0, 15.0, 50.1, 15.1)
RESPONSE = {
    "osm3s": {"timestamp_osm_base": "2026-03-01T12:00:00Z"},
    "elements": [
        {
            "id": 42,
            "type": "way",
            "tags": {"highway": "secondary"},
            "geometry": [{"lat": 50.01, "lon": 15.01}, {"lat": 50.02, "lon": 15.02}],
        }
    ],
}


def test_overpass_request_is_fixed_post_no_redirect_and_has_provenance(
    tmp_path, monkeypatch
):
    raw = json.dumps(RESPONSE).encode()
    calls = []

    class Response(io.BytesIO):
        status = 200
        headers = HTTPMessage()

    class Opener:
        def open(self, request, *, timeout):
            calls.append(request)
            assert request.full_url == osm_online.ENDPOINT and timeout > 0
            assert request.get_method() == "POST"
            assert request.get_header("Accept-encoding") == "identity"
            return Response(raw)

    def opener(handler):
        assert handler.redirect_request(None, None, None, None, None, None) is None
        return Opener()

    monkeypatch.setattr(osm_online, "build_opener", opener)
    path = tmp_path / "overlay.geojson"
    export_online_osm_context(path, bounds=BOUNDS, categories=("roads",))
    assert len(calls) == 1
    document = json.loads(path.read_bytes())
    metadata = document["lineament_osm"]
    assert metadata["source_checksum"] == "sha256:" + sha256(raw).hexdigest()
    assert metadata["snapshot_timestamp"] == "2026-03-01T12:00:00+00:00"
    assert metadata["request_bounds_wgs84"] == list(BOUNDS)
    assert 'way["highway"]' in metadata["request_query"]
    assert read_osm_lines(path) == (((15.01, 50.01), (15.02, 50.02)),)


@pytest.mark.parametrize(
    "bounds",
    (
        (50.0, 15.0, 51.0, 15.1),
        (50.0, 179.99, 50.1, -179.99),
        (float("nan"), 15.0, 50.1, 15.1),
        (True, 15.0, 50.1, 15.1),
        (50.0, 15.0, 50.00000001, 15.1),
    ),
)
def test_overpass_admission_rejects_bad_boxes(bounds):
    with pytest.raises(ValueError):
        plan_online_osm(bounds, ("roads",))


def test_overpass_failures_never_publish(tmp_path, monkeypatch):
    class Response(io.BytesIO):
        status = 200
        headers = HTTPMessage()

    options = dict(bounds=BOUNDS, categories=("roads",))
    path = tmp_path / "blocked.geojson"
    monkeypatch.setattr(osm_online, "_MAX_RESPONSE", 48)
    monkeypatch.setattr(
        osm_online,
        "build_opener",
        lambda _: type(
            "Opener",
            (),
            {
                "open": lambda *args, **kwargs: Response(b"x" * 49),
            },
        )(),
    )
    with pytest.raises(ValueError, match="4 MiB"):
        export_online_osm_context(path, **options)
    with pytest.raises(Cancelled):
        export_online_osm_context(path, **options, cancelled=lambda: True)

    def rate_limited(*args, **kwargs):
        raise HTTPError(osm_online.ENDPOINT, 429, "Too Many Requests", {}, None)

    monkeypatch.setattr(
        osm_online,
        "build_opener",
        lambda _: type(
            "Opener",
            (),
            {
                "open": rate_limited,
            },
        )(),
    )
    with pytest.raises(ValueError, match="rate limit"):
        export_online_osm_context(path, **options)
    monkeypatch.setattr(
        osm_online,
        "_download",
        lambda *_: json.dumps({**RESPONSE, "remark": "Query timed out"}).encode(),
    )
    with pytest.raises(ValueError, match="complete bounded"):
        export_online_osm_context(path, **options)
    assert not path.exists()


@pytest.mark.parametrize(
    ("status", "headers", "error"),
    (
        (206, {}, "HTTP 200"),
        (200, {"Content-Range": "bytes 0-48/100"}, "HTTP 200"),
        (200, {"Content-Length": "256"}, "before its declared length"),
    ),
)
def test_complete_json_cannot_bypass_http_body_validation(
    tmp_path, monkeypatch, status, headers, error
):
    raw = json.dumps(RESPONSE).encode()
    assert len(raw) < 256
    response = io.BytesIO(raw)
    response.status = status
    response.headers = HTTPMessage()
    for key, value in headers.items():
        response.headers.add_header(key, value)
    monkeypatch.setattr(
        osm_online,
        "build_opener",
        lambda _: type("Opener", (), {"open": lambda *args, **kwargs: response})(),
    )
    output = tmp_path / "context.geojson"
    with pytest.raises(ValueError, match=error):
        export_online_osm_context(output, bounds=BOUNDS, categories=("roads",))
    assert not output.exists()


def test_overpass_rejects_duplicate_lengths_before_read(tmp_path, monkeypatch):
    raw = json.dumps(RESPONSE).encode()
    response = io.BytesIO(raw)
    response.status = 200
    response.headers = HTTPMessage()
    response.headers.add_header("Content-Length", str(len(raw)))
    response.headers.add_header("Content-Length", str(len(raw) + 1))
    monkeypatch.setattr(
        osm_online,
        "build_opener",
        lambda _: type("Opener", (), {"open": lambda *args, **kwargs: response})(),
    )
    output = tmp_path / "context.geojson"
    with pytest.raises(ValueError, match="Ambiguous"):
        export_online_osm_context(output, bounds=BOUNDS, categories=("roads",))
    assert not output.exists()
