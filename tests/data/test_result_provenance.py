import copy
import json
import shutil
import sqlite3
import subprocess
import sys
from contextlib import closing
from uuid import uuid4

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from lineament_core.infrastructure.data.manifest import ProjectError, checksum
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data.provenance import validate_provenance
from lineament_core.infrastructure.gis.raster import SidecarError
from lineament_core.science.hillshade import Illumination


def _dem(path, offset=0):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=11,
        height=9,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0.25, 500, 0.5, -2, 700),
        dtype="int16",
    ) as dst:
        dst.write(np.arange(99, dtype="int16").reshape(9, 11), 1)
        dst.scales = (0.5,)
        dst.offsets = (offset,)
        dst.set_band_unit(1, "m")
    return path


@pytest.fixture
def seeded(tmp_path):
    dem = _dem(tmp_path / "DEM.tif")
    project = Project.create(tmp_path / "project")
    key = project.add_dem(dem, "reference")
    return project, dem, key


def _compute(project, key, **kwargs):
    return project.register_result(
        source_id=key,
        job_id=str(uuid4()),
        light=Illumination(315, 1, 1),
        tile=4,
        **kwargs,
    )


def _reopen(root):
    code = """
import json
import sys
from lineament_core.infrastructure.data.project import Project
print(json.dumps(Project.open(sys.argv[1]).snapshot()))
"""
    return json.loads(subprocess.check_output([sys.executable, "-c", code, str(root)]))


def _crash(root, key, job, point):
    code = """
import os
import sys
from lineament_core.infrastructure.data.project import Project
from lineament_core.science.hillshade import Illumination
def kill(name):
    if name == sys.argv[4]:
        os._exit(73)
Project.open(sys.argv[1], checkpoint=kill).register_result(
    source_id=sys.argv[2], job_id=sys.argv[3], light=Illumination(135, 1, 1), tile=4)
"""
    assert (
        subprocess.run(
            [sys.executable, "-c", code, str(root), key, job, point]
        ).returncode
        == 73
    )


@pytest.mark.parametrize(
    "point,visible",
    [
        ("staged", False),
        ("before_prepared_commit", False),
        ("prepared_committed", True),
        ("artifact_promoted", True),
        ("manifest_staged", True),
        ("manifest_installed", True),
        ("catalog_transaction", True),
        ("catalog_committed", True),
    ],
)
def test_result_process_death(seeded, point, visible):
    project, dem, key = seeded
    first_id = _compute(project, key)
    original = project.snapshot()["results"][0]
    job = str(uuid4())
    _crash(project.root, key, job, point)
    state = _reopen(project.root)
    assert state == _reopen(project.root)
    assert original in state["results"]
    assert len(state["results"]) == 1 + visible
    new = [result for result in state["results"] if result["job_id"] == job]
    assert bool(new) == visible
    if new:
        assert new[0]["id"] != first_id
        assert new[0]["provenance"]["source_asset_id"] == key
        assert (
            new[0]["provenance"]["source_version_id"]
            == state["assets"][0]["source_version_id"]
        )
        assert new[0]["provenance"]["source_checksum"] == checksum(dem)
        assert new[0]["checksum"] == checksum(project.root / new[0]["path"])
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        ids = db.execute(
            "SELECT result_id FROM receipts WHERE result_id IS NOT NULL"
        ).fetchall()
        assert sorted(ids) == sorted((result["id"],) for result in state["results"])
        assert db.execute("SELECT count(*) FROM receipts").fetchone() == (2 + visible,)
        assert db.execute("SELECT count(*) FROM pending").fetchone() == (0,)


@pytest.mark.parametrize(
    "boundary,directory,pattern",
    [
        ("prepared_committed", "cache", "*.stage"),
        ("artifact_promoted", "results", "*.tif"),
    ],
)
def test_damaged_uncommitted_result_fails_closed(seeded, boundary, directory, pattern):
    project, _, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"][0]
    _crash(project.root, key, str(uuid4()), boundary)
    (candidate,) = [
        p
        for p in (project.root / directory).glob(pattern)
        if p != project.root / original["path"]
    ]
    candidate.write_bytes(b"damaged")
    with pytest.raises(ProjectError, match="differs|damaged"):
        Project.open(project.root)
    assert checksum(project.root / original["path"]) == original["checksum"]
    assert candidate.read_bytes() == b"damaged"


def test_recovery_can_itself_be_interrupted(seeded):
    project, _, key = seeded
    _compute(project, key)
    _crash(project.root, key, str(uuid4()), "prepared_committed")
    code = """
import os
import sys
from lineament_core.infrastructure.data.project import Project
Project.open(sys.argv[1], checkpoint=lambda name: os._exit(74) if name == "manifest_installed" else None)
"""
    assert (
        subprocess.run([sys.executable, "-c", code, str(project.root)]).returncode == 74
    )
    state = _reopen(project.root)
    assert state == _reopen(project.root)
    assert len(state["results"]) == 2
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        assert db.execute(
            "SELECT count(*) FROM receipts WHERE result_id IS NOT NULL"
        ).fetchone() == (2,)


def test_relink_keeps_historical_provenance(seeded):
    project, dem, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"][0]["provenance"]
    identical = dem.with_name("identical.tif")
    shutil.copyfile(dem, identical)
    project.relink(key, identical)
    assert (
        project.snapshot()["assets"][0]["source_version_id"]
        == original["source_version_id"]
    )
    changed = _dem(dem.with_name("changed.tif"), 100)
    with pytest.raises(ProjectError, match="confirmation"):
        project.relink(key, changed)
    project.relink(key, changed, accept_changed=True)
    state = _reopen(project.root)
    assert state["assets"][0]["source_version_id"] != original["source_version_id"]
    assert state["results"][0]["provenance"] == original


@pytest.mark.parametrize("change", ["bytes", "relink", "sidecar"])
def test_source_changes_during_processing_leave_no_intent(seeded, change):
    project, dem, key = seeded
    target = _dem(dem.with_name("next.tif"), 42)
    mutated = False

    def change_during_tile(_):
        nonlocal mutated
        if mutated:
            return
        mutated = True
        if change == "bytes":
            shutil.copyfile(target, dem)
        elif change == "relink":
            project.relink(key, target, accept_changed=True)
        else:
            dem.with_suffix(".tfw").write_text("1\n0\n0\n-1\n500\n700\n")

    with pytest.raises((ProjectError, SidecarError)):
        _compute(project, key, progress=change_during_tile)
    assert mutated and not project.snapshot()["results"]
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone() == (0,)


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_asset_id", "not-a-uuid"),
        ("source_version_id", "b805558d-6ed5-4535-8dcd-e2f9db164ce6"),
        ("source_checksum", "sha256:123"),
        ("output_checksum", "sha256:" + "1" * 64),
        ("band", 2),
        ("algorithm", "different"),
        ("algorithm_version", ""),
        ("parameters", {}),
        ("dependencies", {}),
        ("created_at", "2026-11-27T00:00:00"),
        ("source", {}),
        ("output", {}),
    ],
)
def test_strict_provenance(seeded, field, value):
    project, _, key = seeded
    _compute(project, key)
    state = project.snapshot()
    result = state["results"][0]
    record = copy.deepcopy(result["provenance"])
    record[field] = value
    with pytest.raises(ProjectError, match="Invalid result provenance"):
        validate_provenance(
            record,
            source_id=key,
            output_checksum=result["checksum"],
            bound_asset=state["assets"][0],
        )


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-11-27T19:00:00+00:00",
        "2026-11-27T19:00:00Z",
        "2026-11-27T19:00:00.123456+00:00",
        "2026-11-27T19:00:00.123456Z",
    ],
)
def test_provenance_accepts_explicit_utc(seeded, stamp):
    project, _, key = seeded
    _compute(project, key)
    state = project.snapshot()
    result = state["results"][0]
    record = copy.deepcopy(result["provenance"])
    record["created_at"] = stamp
    assert validate_provenance(
        record,
        source_id=key,
        output_checksum=result["checksum"],
        bound_asset=state["assets"][0],
    )


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-11-27T19:00:00",
        "2026-11-27T22:00:00+03:00",
        "2026-11-27T14:00:00-05:00",
        "2026-11-27T19:00:00-00:00",
        "2026-02-30T19:00:00Z",
        "2026-11-27T25:00:00Z",
        "2026-11-27 19:00:00Z",
        "2026-11-27T19:00Z",
        "2026-11-27T19:00:00+0000",
        None,
        0,
    ],
)
def test_provenance_rejects_noncanonical_or_non_utc(seeded, stamp):
    project, _, key = seeded
    _compute(project, key)
    state = project.snapshot()
    result = state["results"][0]
    record = copy.deepcopy(result["provenance"])
    record["created_at"] = stamp
    with pytest.raises(ProjectError, match="Invalid result provenance"):
        validate_provenance(
            record,
            source_id=key,
            output_checksum=result["checksum"],
            bound_asset=state["assets"][0],
        )


def test_generated_provenance_timestamp_is_utc(seeded):
    project, _, key = seeded
    _compute(project, key)
    state = project.snapshot()
    result = state["results"][0]
    assert result["provenance"]["created_at"].endswith("+00:00")
    assert validate_provenance(
        result["provenance"],
        source_id=key,
        output_checksum=result["checksum"],
        bound_asset=state["assets"][0],
    )


def test_invalid_publication_provenance_leaves_no_intent(seeded):
    project, _, key = seeded
    with pytest.raises(ProjectError, match="Vertical units conflict"):
        project.register_result(
            source_id=key,
            job_id=str(uuid4()),
            light=Illumination(315, 0.3048, 1),
            tile=4,
        )
    assert not project.snapshot()["results"]
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone() == (0,)


def test_selected_band_provenance_uses_actual_calibration(tmp_path):
    dem = tmp_path / "multiband.tif"
    with rasterio.open(
        dem,
        "w",
        driver="GTiff",
        width=9,
        height=7,
        count=2,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500, 0, -2, 700),
        dtype="int16",
    ) as dst:
        dst.write(np.zeros((7, 9), dtype="int16"), 1)
        dst.write(np.arange(63, dtype="int16").reshape(7, 9), 2)
        dst.scales, dst.offsets = (1.0, 0.5), (0.0, 125.0)
        dst.set_band_unit(2, "m")
    project = Project.create(tmp_path / "project")
    key = project.add_dem(dem, "reference")
    _compute(project, key, band=2)
    result = project.snapshot()["results"][0]
    record = result["provenance"]
    assert (
        record["band"],
        record["source"]["band_scale"],
        record["source"]["band_offset"],
    ) == (2, 0.5, 125.0)
    assert record["output"]["band"] == 1 and record["output"]["vertical_unit"] is None
    record["output"]["transform"][0] += 1
    with pytest.raises(ProjectError, match="Incompatible Hillshade output"):
        validate_provenance(record, source_id=key, output_checksum=result["checksum"])


def test_legacy_manifest_is_rejected_without_rewrite(tmp_path):
    root = tmp_path / "project"
    Project.create(root)
    manifest = root / "project.lspx"
    legacy = manifest.read_bytes().replace(
        b'"format_version":"2.0"', b'"format_version":"1.0"'
    )
    manifest.write_bytes(legacy)
    with pytest.raises(ProjectError, match="Unsupported"):
        Project.open(root)
    assert manifest.read_bytes() == legacy


@pytest.mark.parametrize(
    "point,visible",
    [
        ("before_commit_boundary", False),
        ("prepared_committed", True),
        ("before_prepared_commit", False),
    ],
)
def test_cancellation_publication_boundary(seeded, point, visible):
    from lineament_core.science.hillshade import Cancelled

    project, _, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"][0]
    requested = False

    def request(name):
        nonlocal requested
        if name == point:
            requested = True

    project.checkpoint = request
    if visible:
        result = _compute(project, key, cancelled=lambda: requested)
        assert result
    else:
        with pytest.raises(Cancelled):
            _compute(project, key, cancelled=lambda: requested)
    assert requested
    state = Project.open(project.root).snapshot()
    assert len(state["results"]) == 1 + visible
    assert original in state["results"]
    assert not list((project.root / "cache").glob("*.stage"))
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone() == (0,)


@pytest.mark.parametrize("fail_at", [0.5, 1.0])
def test_callback_failure_does_not_change_publication(seeded, fail_at, caplog):
    project, _, key = seeded

    def broken(fraction):
        if fraction >= fail_at:
            raise RuntimeError("private callback text")

    result = _compute(project, key, progress=broken)
    state = Project.open(project.root).snapshot()
    assert len(state["results"]) == 1
    assert state["results"][0]["id"] == result
    assert "Progress observer failed" in caplog.text
    assert "private callback text" not in caplog.text


def test_real_historical_project_survives_executable_upgrade(tmp_path, monkeypatch):
    from pathlib import Path
    from zipfile import ZipFile
    from lineament_core.infrastructure.data import provenance
    from lineament_core.science import hillshade

    root = tmp_path / "history"
    with ZipFile(Path(__file__).parents[1] / "fixtures/hillshade-2.0.0.zip") as archive:
        archive.extractall(root)
    original = (root / "project.lspx").read_bytes()
    with closing(sqlite3.connect(root / "project.sqlite")) as db:
        stored = db.execute("SELECT provenance FROM results").fetchall()
    monkeypatch.setattr(hillshade, "run", lambda *a, **k: pytest.fail("recomputation"))
    project = Project.open(root)
    result = project.snapshot()["results"][0]
    assert result["provenance"]["algorithm_version"] == "2.0.0"
    assert not provenance.executable_supported("hillshade", "2.0.0")
    assert provenance.executable_supported("hillshade", hillshade.VERSION)
    assert (root / "project.lspx").read_bytes() == original
    assert checksum(root / result["path"]) == result["checksum"]
    with closing(sqlite3.connect(root / "project.sqlite")) as db:
        assert db.execute("SELECT provenance FROM results").fetchall() == stored
    saved = copy.deepcopy(result)
    assert Project.open(root).snapshot()["results"] == [saved]
    bad = copy.deepcopy(result["provenance"])
    bad["algorithm_version"] = "999.0.0"
    with pytest.raises(ProjectError):
        validate_provenance(
            bad, source_id=result["source_id"], output_checksum=result["checksum"]
        )


@pytest.mark.parametrize("operation", ["copy_stream", "digest_file", "inspect_dem"])
def test_execution_cancellation_preserves_previous_results(
    seeded, monkeypatch, operation
):
    from lineament_core.infrastructure.data import project as module
    from lineament_core.science.hillshade import Cancelled

    project, _, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"]
    requested = False
    real = getattr(module, operation)

    def interrupt(*args, **kwargs):
        nonlocal requested
        requested = True
        return real(*args, **kwargs)

    monkeypatch.setattr(module, operation, interrupt)
    with pytest.raises(Cancelled):
        _compute(project, key, cancelled=lambda: requested)
    assert Project.open(project.root).snapshot()["results"] == original
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone() == (0,)


def test_sqlite_failure_confirmed_rollback_cleans_stage(seeded):
    project, _, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"]

    def fail(point):
        if point == "before_prepared_commit":
            raise sqlite3.OperationalError("injected transaction failure")

    project.checkpoint = fail
    with pytest.raises(sqlite3.OperationalError, match="injected"):
        _compute(project, key)
    assert not list((project.root / "cache").glob("*.stage"))
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone() == (0,)
    assert Project.open(project.root).snapshot()["results"] == original


def test_repeated_prepared_cancellation_leaves_no_stages(seeded):
    from lineament_core.science.hillshade import Cancelled

    project, _, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"]
    for _ in range(4):
        requested = False

        def request(point):
            nonlocal requested
            if point == "before_prepared_commit":
                requested = True

        project.checkpoint = request
        with pytest.raises(Cancelled):
            _compute(project, key, cancelled=lambda: requested)
        assert not list((project.root / "cache").glob("*.stage"))
        assert Project.open(project.root).snapshot()["results"] == original


def test_committed_intent_retains_stage_until_recovery(seeded):
    project, _, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"]
    requested = False

    def stop(point):
        nonlocal requested
        if point == "prepared_committed":
            requested = True
            assert len(list((project.root / "cache").glob("*.stage"))) == 1
            with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
                assert db.execute("SELECT count(*) FROM pending").fetchone() == (1,)
            raise RuntimeError("interrupt before recovery")

    project.checkpoint = stop
    with pytest.raises(RuntimeError, match="interrupt"):
        _compute(project, key, cancelled=lambda: requested)
    assert len(list((project.root / "cache").glob("*.stage"))) == 1
    state = Project.open(project.root).snapshot()
    assert len(state["results"]) == 2
    assert original[0] in state["results"]
    for result in state["results"]:
        assert checksum(project.root / result["path"]) == result["checksum"]
    assert Project.open(project.root).snapshot() == state
    assert not list((project.root / "cache").glob("*.stage"))


def test_unknown_commit_outcome_retains_stage(seeded, monkeypatch, caplog):
    project, _, key = seeded
    _compute(project, key)
    original = project.snapshot()["results"]
    real_connect = sqlite3.connect
    armed = False
    probe_failed = False

    class UncertainConnection(sqlite3.Connection):
        def __exit__(self, *args):
            nonlocal armed
            result = super().__exit__(*args)
            if armed:
                armed = False
                raise sqlite3.OperationalError("lost commit acknowledgement")
            return result

        def execute(self, sql, *args, **kwargs):
            nonlocal probe_failed
            if sql.startswith("SELECT 1 FROM pending WHERE") and not probe_failed:
                probe_failed = True
                raise sqlite3.OperationalError("outcome probe unavailable")
            return super().execute(sql, *args, **kwargs)

    def connect(*args, **kwargs):
        return real_connect(*args, **kwargs, factory=UncertainConnection)

    def arm(point):
        nonlocal armed
        if point == "before_prepared_commit":
            armed = True

    monkeypatch.setattr(sqlite3, "connect", connect)
    project.checkpoint = arm
    with pytest.raises(sqlite3.OperationalError, match="lost commit"):
        _compute(project, key)
    assert probe_failed
    assert len(list((project.root / "cache").glob("*.stage"))) == 1
    assert "outcome unknown" in caplog.text
    with closing(real_connect(project.root / "project.sqlite")) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone() == (1,)
    state = Project.open(project.root).snapshot()
    assert len(state["results"]) == 2 and original[0] in state["results"]
    assert Project.open(project.root).snapshot() == state
    assert not list((project.root / "cache").glob("*.stage"))


def test_cleanup_failure_preserves_cancellation(seeded, monkeypatch, caplog):
    from lineament_core.science.hillshade import Cancelled

    project, _, key = seeded
    original_cleanup = project._cleanup
    requested = False

    def request(point):
        nonlocal requested
        if point == "before_prepared_commit":
            requested = True

    def cannot_cleanup(operation, expected):
        raise OSError("private cleanup detail")

    project.checkpoint = request
    monkeypatch.setattr(project, "_cleanup", cannot_cleanup)
    with pytest.raises(Cancelled):
        _compute(project, key, cancelled=lambda: requested)
    assert len(list((project.root / "cache").glob("*.stage"))) == 1
    assert "staging cleanup failed" in caplog.text
    assert "private cleanup detail" not in caplog.text
    assert not Project.open(project.root).snapshot()["results"]
    monkeypatch.setattr(project, "_cleanup", original_cleanup)


@pytest.mark.parametrize("suffix", ["stage", "manifest"])
def test_publication_preserves_unowned_cache_entry(seeded, monkeypatch, suffix):
    from lineament_core.infrastructure.data import project as storage

    project, _, key = seeded
    operation = uuid4()
    previous = project.root / "cache" / f"{operation}.{suffix}"
    previous.write_bytes(b"unrelated data")
    before = project.snapshot()
    monkeypatch.setattr(storage, "uuid4", lambda: operation)
    with pytest.raises(FileExistsError):
        _compute(project, key)
    assert previous.read_bytes() == b"unrelated data"
    assert Project.open(project.root).snapshot() == before


@pytest.mark.parametrize("recover", [False, True])
def test_locked_stage_does_not_reverse_catalog_commit(
    seeded, monkeypatch, caplog, recover, request
):
    from pathlib import Path

    project, _, key = seeded
    original = Path.unlink
    cache = project.root / "cache"

    def deny_cleanup(path, *args, **kwargs):
        if path.parent == cache and path.suffix == ".stage" and path.exists():
            raise PermissionError("private locked staging path")
        return original(path, *args, **kwargs)

    def hold_stage(point):
        if point == "catalog_committed" and sys.platform == "win32":
            (stage,) = cache.glob("*.stage")
            handle = stage.open("rb")
            request.addfinalizer(handle.close)

    if sys.platform != "win32":
        monkeypatch.setattr(Path, "unlink", deny_cleanup)
    if recover:

        def interrupt(point):
            if point == "prepared_committed":
                raise RuntimeError("interrupted")

        project.checkpoint = interrupt
        with pytest.raises(RuntimeError, match="interrupted"):
            _compute(project, key)
        project = Project.open(project.root, checkpoint=hold_stage)
    else:
        project.checkpoint = hold_stage
        result_id = _compute(project, key)
    state = project.snapshot()
    (result,) = state["results"]
    if not recover:
        assert result["id"] == result_id
    (retained,) = cache.glob("*.stage")
    assert checksum(retained) == result["checksum"]
    assert "Committed publication staging cleanup failed" in caplog.text
    assert "private locked staging path" not in caplog.text
    assert Project.open(project.root).snapshot() == state
    with closing(sqlite3.connect(project.root / "project.sqlite")) as db:
        assert db.execute("SELECT COUNT(*) FROM pending").fetchone() == (0,)
        assert db.execute(
            "SELECT COUNT(*) FROM receipts WHERE result_id=?", (result["id"],)
        ).fetchone() == (1,)


def test_stage_created_by_another_writer_is_not_rolled_back(seeded, monkeypatch):
    from pathlib import Path

    project, _, key = seeded
    original = Path.open
    cache = project.root / "cache"

    def competing_create(path, mode="r", *args, **kwargs):
        if path.parent == cache and path.suffix == ".stage" and mode == "xb":
            with original(path, "xb") as other:
                other.write(b"other writer")
        return original(path, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", competing_create)
    with pytest.raises(FileExistsError):
        _compute(project, key)
    (other,) = cache.glob("*.stage")
    assert other.read_bytes() == b"other writer"
    assert not Project.open(project.root).snapshot()["results"]


@pytest.mark.parametrize("suffix", ["manifest", "stage"])
def test_resume_preserves_reused_cache_name_after_promotion(seeded, suffix, caplog):
    project, _, key = seeded

    def stop(point):
        if point == "artifact_promoted":
            raise RuntimeError("interrupted")

    project.checkpoint = stop
    with pytest.raises(RuntimeError, match="interrupted"):
        _compute(project, key)
    (stage,) = (project.root / "cache").glob("*.stage")
    path = stage.with_suffix("." + suffix)
    if suffix == "stage":
        # The promoted result still owns the original bytes via the other link.
        stage.unlink()
    with path.open("xb") as stream:
        stream.write(b"other writer")
    state = Project.open(project.root).snapshot()
    assert path.read_bytes() == b"other writer"
    assert "cache" in caplog.text
    (saved,) = state["results"]
    assert checksum(project.root / saved["path"]) == saved["checksum"]
    assert Project.open(project.root).snapshot() == state
    assert path.read_bytes() == b"other writer"


def test_rollback_keeps_unrelated_replacement_of_staged_copy(seeded, caplog):
    project, _, key = seeded
    cache = project.root / "cache"

    def interrupt(point):
        if point == "staged":
            (path,) = cache.glob("*.stage")
            path.rename(cache / "moved")
            with path.open("xb") as stream:
                stream.write(b"other writer")
            raise RuntimeError("interrupted")

    project.checkpoint = interrupt
    with pytest.raises(RuntimeError, match="interrupted"):
        _compute(project, key)
    (retained,) = cache.glob("*.stage")
    assert retained.read_bytes() == b"other writer"
    assert "cache" in caplog.text
    assert not Project.open(project.root).snapshot()["results"]
