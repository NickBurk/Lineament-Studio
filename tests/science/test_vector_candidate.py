import pytest
from rasterio.crs import CRS

from lineament_core.infrastructure.gis.vector import (
    read_candidate_lines,
    write_candidate_lines,
)


@pytest.mark.parametrize("has_lines", [True, False])
def test_candidate_geopackage_preserves_projected_geometry(tmp_path, has_lines):
    path = tmp_path / "линии.gpkg"
    crs = CRS.from_epsg(32633)
    segments = ((((500001, 5500001), (500001, 5500051)), 50, 0),) if has_lines else ()
    write_candidate_lines(path, crs.to_wkt(), segments)
    reopened_crs, reopened = read_candidate_lines(path)
    assert CRS.from_wkt(reopened_crs) == crs
    assert reopened == segments
    with pytest.raises(FileExistsError):
        write_candidate_lines(path, crs.to_wkt(), segments)
    assert list(tmp_path.iterdir()) == [path]


def test_candidate_rejects_sqlite_sidecar(tmp_path):
    path = tmp_path / "lines.gpkg"
    write_candidate_lines(path, CRS.from_epsg(32633).to_wkt(), ())
    path.with_name(path.name + "-wal").touch()
    with pytest.raises(ValueError, match="sidecars"):
        read_candidate_lines(path)


def test_candidate_rejects_feature_overflow_and_wrong_metrics(tmp_path, monkeypatch):
    from lineament_core.infrastructure.gis import vector

    path = tmp_path / "lines.gpkg"
    crs = CRS.from_epsg(32633).to_wkt()
    line = (((500001, 5500001), (500001, 5500051)), 51, 0)
    write_candidate_lines(path, crs, (line,))
    with pytest.raises(ValueError, match="metrics"):
        read_candidate_lines(path)
    monkeypatch.setattr(vector, "_MAX_FEATURES", 0)
    with pytest.raises(ValueError, match="bounded"):
        read_candidate_lines(path)
    with pytest.raises(ValueError, match="feature limit"):
        write_candidate_lines(tmp_path / "extra.gpkg", crs, (line,))
