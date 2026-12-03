import json
from hashlib import sha256

import pytest

from lineament_core.infrastructure.gis.osm_context import (
    ATTRIBUTION,
    export_osm_context,
    read_osm_lines,
)

NOW = "2026-01-02"


def _feature(kind, coords, **tags):
    return {
        "type": "Feature",
        "properties": tags,
        "geometry": {"type": kind, "coordinates": coords},
    }


def _source(path, features):
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}),
        encoding="utf-8",
    )
    return path


def test_osm_context_filter_attribution_and_shape_round_trip(tmp_path):
    source = _source(
        tmp_path / "source.geojson",
        [
            _feature(
                "LineString",
                [[15, 50], [15.01, 50.01]],
                highway="service",
                name="Original",
            ),
            _feature("LineString", [[15.02, 50], [15.03, 50]], railway="rail"),
            _feature(
                "Polygon",
                [[[15, 50], [15.001, 50], [15.001, 50.001], [15, 50]]],
                building="yes",
            ),
            _feature("Point", [15, 50], power="tower"),
        ],
    )
    raw = source.read_bytes()
    target = tmp_path / "filtered.geojson"
    options = dict(
        source_label="Local verified city extract",
        acquisition_date=NOW,
        categories=("roads", "buildings", "power"),
    )
    export_osm_context(source, target, **options)
    report = json.loads(target.read_bytes())
    metadata = report["lineament_osm"]
    assert metadata["source_checksum"] == "sha256:" + sha256(raw).hexdigest()
    assert metadata["attribution"] == ATTRIBUTION and metadata["license"] == "ODbL-1.0"
    assert metadata["acquired_on"] == NOW and metadata["feature_count"] == 2
    assert metadata["skipped_point_features"] == 1
    assert [feature["properties"] for feature in report["features"]] == [
        {"roads": "service"},
        {"buildings": "yes"},
    ]
    assert len(read_osm_lines(target)) == 4
    with pytest.raises(FileExistsError):
        export_osm_context(source, target, **options)
    assert source.read_bytes() == raw


def test_osm_rejects_mislabeled_crs_and_antimeridian_crossing(tmp_path):
    source = _source(
        tmp_path / "unsupported.geojson",
        [
            _feature("LineString", [[179.9, 50], [-179.9, 50]], highway="service"),
        ],
    )
    output = tmp_path / "filtered.geojson"
    options = dict(source_label="Fixture", acquisition_date=NOW, categories=("roads",))
    with pytest.raises(ValueError, match="antimeridian"):
        export_osm_context(source, output, **options)
    geometry = json.loads(source.read_text())
    geometry["crs"] = {"name": "EPSG:32633"}
    source.write_text(json.dumps(geometry))
    with pytest.raises(ValueError, match="RFC 7946"):
        export_osm_context(source, output, **options)
    assert not output.exists()
