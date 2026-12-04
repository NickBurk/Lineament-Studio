import json
from hashlib import sha256
from pathlib import Path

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


def test_osm_reopen_requires_complete_metadata_and_matching_category_tags(tmp_path):
    from lineament_core.infrastructure.data.manifest import encode

    source = _source(
        tmp_path / "source.geojson",
        [
            _feature("LineString", [[15, 50], [15.01, 50.01]], highway="service"),
        ],
    )
    target = tmp_path / "filtered.geojson"
    export_osm_context(
        source,
        target,
        source_label="Fixture",
        acquisition_date=NOW,
        categories=("roads",),
    )
    original = json.loads(target.read_bytes())
    for missing in (
        "source",
        "source_checksum",
        "acquired_on",
        "imported_at",
        "categories",
    ):
        modified = json.loads(encode(original))
        del modified["lineament_osm"][missing]
        target.write_bytes(encode(modified))
        with pytest.raises(ValueError, match="complete normalized"):
            read_osm_lines(target)
    original["features"][0]["properties"] = {"railways": "rail"}
    target.write_bytes(encode(original))
    with pytest.raises(ValueError, match="category provenance"):
        read_osm_lines(target)


@pytest.fixture
def projected_osm(tmp_path):
    import struct

    import numpy as np
    from pyogrio.raw import write

    package = tmp_path / "roads.gpkg"
    coordinates = (500000, 5500000, 500020, 5500020)
    wkb = struct.pack("<BII4d", 1, 2, 2, *coordinates)
    for layer, value in (("primary", "primary"), ("service", "service")):
        write(
            package,
            np.asarray([wkb], dtype=object),
            [np.asarray([value], dtype=object)],
            ["highway"],
            layer=layer,
            driver="GPKG",
            geometry_type="LineString",
            crs="EPSG:32633",
        )
    return package, coordinates


def test_osm_geopackage_layer_projection_and_original_digest(tmp_path, projected_osm):
    from rasterio.warp import transform

    package, (x1, y1, x2, y2) = projected_osm
    before = package.read_bytes()
    options = dict(source_label="Fixture", acquisition_date=NOW, categories=("roads",))
    output = tmp_path / "overlay.geojson"
    with pytest.raises(ValueError, match="spatial layer"):
        export_osm_context(package, output, source_layer="", **options)
    with pytest.raises(ValueError, match="spatial layer"):
        export_osm_context(package, output, source_layer="missing", **options)
    export_osm_context(package, output, source_layer="service", **options)
    document = json.loads(output.read_bytes())
    metadata = document["lineament_osm"]
    assert metadata["source_checksum"] == "sha256:" + sha256(before).hexdigest()
    assert (
        metadata["source_format"] == "GeoPackage"
        and metadata["source_layer"] == "service"
    )
    assert metadata["schema_version"] == 2
    assert package.read_bytes() == before
    assert document["features"][0]["properties"] == {"roads": "service"}
    xs, ys = transform("EPSG:32633", "EPSG:4326", (x1, x2), (y1, y2))
    (actual,) = read_osm_lines(output)
    for point, expected in zip(actual, zip(xs, ys, strict=True), strict=True):
        assert point == pytest.approx(expected, abs=1e-8, rel=0)


def test_osm_geopackage_rejects_sidecars_and_cancellation(tmp_path, projected_osm):
    from lineament_core.infrastructure.execution import Cancelled

    package, _ = projected_osm
    options = dict(
        source_label="Fixture",
        acquisition_date=NOW,
        categories=("roads",),
        source_layer="primary",
    )
    output = tmp_path / "overlay.geojson"
    sidecar = package.with_name(package.name + "-journal")
    sidecar.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="sidecars"):
        export_osm_context(package, output, **options)
    sidecar.unlink()
    stop = False

    def stop_after_conversion(_):
        nonlocal stop
        stop = True

    with pytest.raises(Cancelled):
        export_osm_context(
            package,
            output,
            progress=stop_after_conversion,
            cancelled=lambda: stop,
            **options,
        )
    assert not output.exists()


def test_osm_geopackage_requires_sqlite_header_before_native_read(tmp_path):
    file = _source(tmp_path / "imposter.gpkg", [])
    with pytest.raises(ValueError, match="SQLite file header"):
        export_osm_context(
            file,
            tmp_path / "overlay.geojson",
            source_label="Fixture",
            acquisition_date=NOW,
            categories=("roads",),
            source_layer="",
        )


@pytest.fixture
def osm_pbf():
    # Synthetic PBF: one two-node highway way and one closed triangular building way.
    return Path(__file__).parents[1] / "fixtures" / "osm-context.osm.pbf"


def test_osm_pbf_import_recovers_tagged_ways_and_original_digest(tmp_path, osm_pbf):
    output = tmp_path / "overlay.geojson"
    raw = osm_pbf.read_bytes()
    export_osm_context(
        osm_pbf,
        output,
        source_label="PBF fixture",
        acquisition_date=NOW,
        categories=("roads", "buildings"),
        pbf=True,
    )
    report = json.loads(output.read_bytes())
    metadata = report["lineament_osm"]
    assert metadata["source_checksum"] == "sha256:" + sha256(raw).hexdigest()
    assert metadata["source_format"] == "OSM PBF"
    assert metadata["source_layer"] == "lines,multilinestrings,multipolygons"
    assert [feature["properties"] for feature in report["features"]] == [
        {"roads": "service"},
        {"buildings": "yes"},
    ]
    traces = read_osm_lines(output)
    assert traces[0] == ((15.0, 50.0), (15.001, 50.0))
    assert len(traces) == 4
    assert osm_pbf.read_bytes() == raw


def test_osm_pbf_rejects_mislabeled_data_and_total_limit(
    tmp_path, monkeypatch, osm_pbf
):
    from lineament_core.infrastructure.gis import osm_context

    output = tmp_path / "overlay.geojson"
    options = dict(
        source_label="Fixture", acquisition_date=NOW, categories=("roads",), pbf=True
    )
    fake = _source(tmp_path / "pretend.osm.pbf", [])
    with pytest.raises(ValueError, match="OpenStreetMap PBF header"):
        export_osm_context(fake, output, **options)
    monkeypatch.setattr(osm_context, "MAX_FEATURES", 1)
    with pytest.raises(ValueError, match="feature limit"):
        export_osm_context(osm_pbf, output, **options)
    assert not output.exists()


def _pbf_with_compressed_blob(tmp_path, osm_pbf, payload, declared):
    import zlib

    raw = osm_pbf.read_bytes()
    # The fixture's first BlobHeader and header Blob each fit in one-byte lengths.
    first_header = int.from_bytes(raw[:4], "big")
    first_blob = raw[4 + first_header - 1]
    end = 4 + first_header + first_blob
    encoded = zlib.compress(payload)
    blob = bytes((0x10, declared, 0x1A, len(encoded))) + encoded
    header = b"\x0a\x07OSMData\x18" + bytes((len(blob),))
    candidate = tmp_path / "compressed.osm.pbf"
    candidate.write_bytes(raw[:end] + len(header).to_bytes(4, "big") + header + blob)
    return candidate


def test_osm_pbf_rejects_oversized_and_lying_compressed_blobs(
    tmp_path, monkeypatch, osm_pbf
):
    from lineament_core.infrastructure.gis import osm_pbf as admission

    malicious = _pbf_with_compressed_blob(tmp_path, osm_pbf, b"x" * 100, 25)
    with pytest.raises(ValueError, match="decoded length"):
        admission.validate_osm_pbf(malicious, lambda: False)
    monkeypatch.setattr(admission, "_MAX_EXPANDED", 40)
    with pytest.raises(ValueError, match="decoded blob budget"):
        admission.validate_osm_pbf(malicious, lambda: False)
    malicious.write_bytes(malicious.read_bytes()[:-1])
    with pytest.raises(ValueError, match="Truncated"):
        admission.validate_osm_pbf(malicious, lambda: False)


def test_osm_pbf_admission_counts_nodes_before_native_parsing(osm_pbf, monkeypatch):
    from lineament_core.infrastructure.gis import osm_pbf as admission

    monkeypatch.setattr(admission, "_MAX_NODES", 2)
    with pytest.raises(ValueError, match="native indexing entity budget"):
        admission.validate_osm_pbf(osm_pbf, lambda: False)


def test_osm_pbf_accepts_valid_zlib_with_matching_decoded_length(tmp_path, osm_pbf):
    raw = osm_pbf.read_bytes()
    first_header = int.from_bytes(raw[:4], "big")
    next_header = 4 + first_header + raw[4 + first_header - 1]
    second_header = int.from_bytes(raw[next_header : next_header + 4], "big")
    primitive = raw[next_header + 4 + second_header + 2 :]
    compressed = _pbf_with_compressed_blob(tmp_path, osm_pbf, primitive, len(primitive))
    output = tmp_path / "overlay.geojson"
    export_osm_context(
        compressed,
        output,
        source_label="Compressed fixture",
        acquisition_date=NOW,
        categories=("roads", "buildings"),
        pbf=True,
    )
    assert len(read_osm_lines(output)) == 4


@pytest.mark.parametrize(
    ("which", "error"),
    (
        ("many", "relation exceeds the member budget"),
        ("nested", "Nested relations"),
    ),
)
def test_osm_pbf_limits_relation_expansion_before_native_parsing(
    tmp_path, osm_pbf, monkeypatch, which, error
):
    from lineament_core.infrastructure.gis import osm_pbf as admission

    member_types = (1, 1, 1) if which == "many" else (2, 1, 1)
    relation = b"\x08\x09\x42\x03\x00\x00\x00\x4a\x03\x0e\x00\x00\x52\x03" + bytes(
        member_types
    )
    primitive = b"\x12" + bytes((len(relation) + 2, 0x22, len(relation))) + relation
    path = _pbf_with_compressed_blob(tmp_path, osm_pbf, primitive, len(primitive))
    monkeypatch.setattr(admission, "_MAX_RELATION_MEMBERS", 2)
    with pytest.raises(ValueError, match=error):
        admission.validate_osm_pbf(path, lambda: False)
