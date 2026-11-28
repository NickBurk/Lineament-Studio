import math
from uuid import uuid4

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.execution import Cancelled
from lineament_core.science.slope import SlopeParameters, run


def dem(path, data, transform, crs="EPSG:32633", unit="m", scale=1, offset=0):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=data.shape[1],
        height=data.shape[0],
        count=1,
        dtype=data.dtype,
        transform=transform,
        crs=crs,
        nodata=-9999,
    ) as ds:
        ds.write(data, 1)
        ds.scales = (scale,)
        ds.offsets = (offset,)
        if unit:
            ds.set_band_unit(1, unit)
    return path


@pytest.mark.parametrize(
    "transform",
    [
        Affine(2, 0, 50, 0, -3, 70),
        Affine(2, 0.4, 50, 0.7, -3, 70),
        Affine(0, -2, 50, 3, 0, 70),
    ],
)
@pytest.mark.parametrize("gradient", [(0, 0), (0.3, -0.4), (-2, 1)])
@pytest.mark.parametrize(
    "crs,h,unit,v",
    [("EPSG:32633", 1, "ft", 0.3048), ("EPSG:2277", 1200 / 3937, "m", 1)],
)
def test_physical_plane_and_tiling(tmp_path, transform, gradient, crs, h, unit, v):
    r, c = np.indices((19, 23))
    x, y = transform.a * c + transform.b * r, transform.d * c + transform.e * r
    values = (gradient[0] * x + gradient[1] * y) * h / v / 0.5
    source = dem(tmp_path / "in.tif", values, transform, crs, unit, 0.5, 1e20)
    results = []
    for tile in (4, 1024):
        path = tmp_path / f"{tile}.tif"
        run(source, path, SlopeParameters(v), tile=tile)
        with rasterio.open(path) as ds:
            result = ds.read(1)
            mask = ds.read_masks(1)
            expected = math.degrees(math.atan(math.hypot(*gradient)))
            assert np.max(np.abs(result[1:-1, 1:-1] - expected)) <= 1e-5
            assert (mask[1:-1, 1:-1] == 255).all()
            assert (mask[0] == 0).all() and (result[0] == -1).all()
            assert ds.transform == transform and ds.units == ("degree",)
            assert ds.mask_flag_enums[0] == [rasterio.enums.MaskFlags.per_dataset]
            assert len(ds.files) == 1
            results.append(result)
    assert np.array_equal(*results)


@pytest.mark.parametrize(
    "unit,factor,decl",
    [
        (None, 1, None),
        ("unknown", 1, "m"),
        ("m", 0.3048, None),
        ("m", 1, "ft"),
        ("m", float("inf"), None),
    ],
)
def test_invalid_vertical_units(tmp_path, unit, factor, decl):
    src = dem(
        tmp_path / "in.tif", np.ones((5, 5)), Affine(1, 0, 50, 0, -1, 70), unit=unit
    )
    with pytest.raises(ValueError):
        run(src, tmp_path / "out.tif", SlopeParameters(factor, decl))
    assert not (tmp_path / "out.tif").exists()


def test_project_roundtrip_defaults_and_override(tmp_path):
    src = dem(
        tmp_path / "in.tif",
        np.arange(99, dtype="float64").reshape(9, 11),
        Affine(2, 0.2, 50, 0.1, -3, 70),
        unit=None,
    )
    project = Project.create(tmp_path / "project")
    asset = project.add_dem(src, "copy")
    for tile in (None, 4):
        key = project.register_result(
            source_id=asset,
            job_id=str(uuid4()),
            slope=SlopeParameters(1, "m"),
            tile=tile,
        )
        record = next(x for x in project.snapshot()["results"] if x["id"] == key)
        assert record["provenance"]["parameters"]["tile_size"] == (tile or 1024)
        assert record["provenance"]["source"]["vertical_unit"] == "m"
    project.close()
    reopened = Project.open(tmp_path / "project")
    assert len(reopened.snapshot()["results"]) == 2
    reopened.close()


def test_nodata_mask_and_cancel(tmp_path):
    values = np.ones((7, 7))
    values[3, 3] = np.nan
    src = dem(tmp_path / "in.tif", values, Affine(1, 0, 50, 0, -1, 70))
    run(src, tmp_path / "out.tif", SlopeParameters(1), tile=2)
    with rasterio.open(tmp_path / "out.tif") as ds:
        assert (ds.read_masks(1)[2:5, 2:5] == 0).all()
    with pytest.raises(Cancelled):
        run(src, tmp_path / "cancel.tif", SlopeParameters(1), cancelled=lambda: True)
    assert not (tmp_path / "cancel.tif").exists()


@pytest.mark.parametrize("crs", [None, "EPSG:4326"])
def test_reject_unprojected(tmp_path, crs):
    src = dem(
        tmp_path / "in.tif", np.ones((5, 5)), Affine(1, 0, 50, 0, -1, 70), crs=crs
    )
    with pytest.raises(ValueError, match="projected"):
        run(src, tmp_path / "out.tif", SlopeParameters(1))


@pytest.mark.parametrize("tile", [0, -1, True, 1.5])
def test_invalid_tiles(tmp_path, tile):
    src = dem(tmp_path / "in.tif", np.ones((5, 5)), Affine(1, 0, 50, 0, -1, 70))
    with pytest.raises(ValueError, match="Tile"):
        run(src, tmp_path / "out.tif", SlopeParameters(1), tile=tile)


def test_partial_1024_tile_and_scalar_oracle(tmp_path):
    from lineament_core.science.slope import slope_degrees

    transform = Affine(2, 0.3, 50, 0.2, -3, 70)
    r, c = np.indices((7, 1031))
    values = np.sin(c * 0.2) + r * 0.4
    src = dem(tmp_path / "in.tif", values, transform)
    run(src, tmp_path / "out.tif", SlopeParameters(1))
    with rasterio.open(tmp_path / "out.tif") as ds:
        got = ds.read(1)
    reference = slope_degrees(np.ma.array(values), transform, 1, SlopeParameters(1))
    assert np.array_equal(got[1:-1, 1:-1], reference)
    for col in (1022, 1023, 1024, 1025):
        z = values[2:5, col - 1 : col + 2]
        p = ((z[0, 2] - z[0, 0]) + 2 * (z[1, 2] - z[1, 0]) + (z[2, 2] - z[2, 0])) / 8
        q = ((z[2, 0] - z[0, 0]) + 2 * (z[2, 1] - z[0, 1]) + (z[2, 2] - z[0, 2])) / 8
        g = np.linalg.solve(np.array([[2, 0.3], [0.2, -3]]).T, [p, q])
        assert abs(got[3, col] - math.degrees(math.atan(math.hypot(*g)))) <= 1e-5


def test_small_raster_callback_and_fresh_process(tmp_path):
    import subprocess
    import sys

    src = dem(tmp_path / "in.tif", np.ones((2, 2)), Affine(1, 0, 50, 0, -1, 70))
    project = Project.create(tmp_path / "project")
    asset = project.add_dem(src, "reference")

    def broken(fraction):
        raise RuntimeError("observer")

    project.register_result(
        source_id=asset, job_id=str(uuid4()), slope=SlopeParameters(1), progress=broken
    )
    project.close()
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from lineament_core.infrastructure.data.project import Project; "
            "p=Project.open(sys.argv[1]); assert len(p.snapshot()['results'])==1; p.close()",
            str(tmp_path / "project"),
        ],
        check=True,
    )


def test_strict_slope_provenance(tmp_path):
    import copy
    from lineament_core.infrastructure.data.provenance import validate_provenance
    from lineament_core.infrastructure.data.manifest import ProjectError

    src = dem(tmp_path / "in.tif", np.ones((5, 5)), Affine(1, 0, 50, 0, -1, 70))
    project = Project.create(tmp_path / "project")
    asset = project.add_dem(src, "reference")
    project.register_result(
        source_id=asset, job_id=str(uuid4()), slope=SlopeParameters(1)
    )
    original = project.snapshot()["results"][0]["provenance"]
    for key, value in [
        ("tile_size", True),
        ("method", "other"),
        ("vertical_metres_per_unit", 0.3048),
    ]:
        record = copy.deepcopy(original)
        record["parameters"][key] = value
        with pytest.raises(ProjectError):
            validate_provenance(
                record, source_id=asset, output_checksum=record["output_checksum"]
            )
    project.close()
