import sqlite3
import subprocess
import sys

import pytest

from lineament_core.infrastructure.data.manifest import ProjectError, internal
from lineament_core.infrastructure.data.project import Project, project_lock


@pytest.mark.parametrize(
    "point,published",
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
def test_process_death_and_repeated_reopen(tmp_path, point, published):
    source = tmp_path / "terrain.tif"
    source.write_bytes(b"independent storage fixture")
    root = tmp_path / "project"
    key = Project.create(root).snapshot()["project_id"]
    code = """
import os
import sys
from lineament_core.infrastructure.data.project import Project
def fault(name):
    if name == sys.argv[3]:
        os._exit(71)
Project.open(sys.argv[1], checkpoint=fault).add_dem(sys.argv[2], "copy", lambda _: {})
"""
    result = subprocess.run([sys.executable, "-c", code, str(root), str(source), point])
    assert result.returncode == 71
    first = Project.open(root).snapshot()
    assert first == Project.open(root).snapshot()
    assert first["project_id"] == key
    assert len(first["assets"]) == published
    assert len(list((root / "inputs/dem").iterdir())) == published
    assert source.read_bytes() == b"independent storage fixture"


def test_missing_drift_and_relink(tmp_path):
    source = tmp_path / "élevation.tif"
    source.write_bytes(b"source")
    project = Project.create(tmp_path / "project")
    key = project.add_dem(source, "reference", lambda _: {"band": 1})
    moved = source.rename(tmp_path / "new.tif")
    assert project.source(key)[1] == "missing"
    moved.write_bytes(b"changed")
    with pytest.raises(ProjectError, match="confirmation"):
        project.relink(key, moved, lambda _: {"band": 1})
    project.relink(key, moved, lambda _: {"band": 1}, accept_changed=True)
    assert project.source(key) == (moved, "available")
    moved.write_bytes(b"changed again")
    assert project.source(key)[1] == "changed"
    project.close()
    with pytest.raises(ProjectError, match="closed"):
        project.snapshot()


@pytest.mark.parametrize(
    "uri", ["../escape", "a/../../b", "C:/x", "x:stream", "aux.txt", "x\\y"]
)
def test_unsafe_internal_paths(tmp_path, uri):
    with pytest.raises(ProjectError):
        internal(tmp_path, uri)


def test_unsupported_manifest_is_preserved(tmp_path):
    root = tmp_path / "project"
    Project.create(root)
    path = root / "project.lspx"
    payload = path.read_bytes().replace(
        b'"format_version":"2.0"', b'"format_version":"9.0"'
    )
    path.write_bytes(payload)
    with pytest.raises(ProjectError, match="Unsupported"):
        Project.open(root)
    assert path.read_bytes() == payload


def test_concurrent_access_is_rejected(tmp_path):
    root = tmp_path / "project"
    Project.create(root)
    with project_lock(root / ".project.lock"), pytest.raises(BlockingIOError):
        Project.open(root)
    Project.open(root).close()


def test_project_lock_preserves_access_errors(tmp_path, monkeypatch):
    path = tmp_path / ".project.lock"
    path.write_bytes(b"\0")
    denied = PermissionError(13, "Access denied")

    with pytest.raises(PermissionError) as body_failure, project_lock(path):
        raise denied
    assert body_failure.value is denied

    def deny_open(self, mode):
        raise denied

    with monkeypatch.context() as patch:
        patch.setattr(type(path), "open", deny_open)
        with pytest.raises(PermissionError) as open_failure, project_lock(path):
            pytest.fail("A failed open must not enter the critical section")
    assert open_failure.value is denied


def test_catalog_damage_fails_closed(tmp_path):
    root = tmp_path / "project"
    project = Project.create(root)
    manifest = (root / "project.lspx").read_bytes()
    project.close()
    (root / "project.sqlite").write_bytes(b"not sqlite")
    with pytest.raises(sqlite3.DatabaseError):
        Project.open(root)
    assert (root / "project.lspx").read_bytes() == manifest


def test_failed_recovery_is_replayable(tmp_path):
    root = tmp_path / "project"
    source = tmp_path / "source.tif"
    source.write_bytes(b"source")
    Project.create(root)

    def stop(name):
        if name == "prepared_committed":
            raise OSError("boundary")

    with pytest.raises(OSError, match="boundary"):
        Project.open(root, checkpoint=stop).add_dem(source, "copy", lambda _: {})

    def sharing(name):
        if name == "manifest_staged":
            raise PermissionError("sharing violation")

    with pytest.raises(PermissionError):
        Project.open(root, checkpoint=sharing)
    assert len(Project.open(root).snapshot()["assets"]) == 1


def test_no_space_leaves_old_manifest(tmp_path, monkeypatch):
    root = tmp_path / "project"
    source = tmp_path / "source.tif"
    source.write_bytes(b"source")
    project = Project.create(root)
    # Supply a disk usage result with zero free bytes.
    from types import SimpleNamespace

    monkeypatch.setattr("shutil.disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(OSError, match="disk space"):
        project.add_dem(source, "copy", lambda _: {})
    assert Project.open(root).snapshot()["assets"] == []


def _legacy_project(tmp_path):
    import sqlite3
    from contextlib import closing

    root = tmp_path / "legacy"
    Project.create(root).close()
    path = root / "project.lspx"
    legacy = (
        path.read_bytes()
        .replace(b'"format_version":"2.0"', b'"format_version":"1.1"')
        .replace(b'"schema_version":"3"', b'"schema_version":"2"')
    )
    path.write_bytes(legacy)
    with closing(sqlite3.connect(root / "project.sqlite")) as db, db:
        db.execute("UPDATE project SET manifest=?", (legacy,))
        db.execute("UPDATE migrations SET version=2")
        db.execute("PRAGMA user_version=2")
    return root, path, legacy


def test_supported_legacy_pair_opens_without_upgrade(tmp_path):
    import sqlite3
    from contextlib import closing

    root, path, legacy = _legacy_project(tmp_path)
    project = Project.open(root)
    assert project.snapshot()["schema_version"] == "2"
    project.close()
    assert path.read_bytes() == legacy
    with closing(sqlite3.connect(root / "project.sqlite")) as db, db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        db.execute("PRAGMA user_version=3")
    with pytest.raises(ProjectError, match="Unsupported catalog version"):
        Project.open(root)
    assert path.read_bytes() == legacy


@pytest.mark.parametrize(
    "phase",
    ["migration_intent", "migration_catalog_committed", "migration_manifest_replaced"],
)
def test_explicit_migration_resumes_after_interruption(tmp_path, phase):
    root, _, legacy = _legacy_project(tmp_path)

    def interrupt(point):
        if point == phase:
            raise RuntimeError(point)

    project = Project.open(root, checkpoint=interrupt)
    with pytest.raises(ProjectError, match="confirmation"):
        project.migrate()
    with pytest.raises(RuntimeError, match=phase):
        project.migrate(confirmed=True)
    with pytest.raises(ProjectError, match="resume"):
        Project.open(root)
    backup = Project(root).migrate(confirmed=True)
    assert (backup / "project.lspx").read_bytes() == legacy
    assert Project.open(root).snapshot()["schema_version"] == "3"


def test_abort_only_before_catalog_gate_preserves_live_legacy(tmp_path):
    root, path, before = _legacy_project(tmp_path)

    def interrupt(point):
        if point == "migration_intent":
            raise RuntimeError(point)

    with pytest.raises(RuntimeError, match="migration_intent"):
        Project.open(root, checkpoint=interrupt).migrate(confirmed=True)
    Project(root).abort_unstarted_migration(confirmed=True)
    assert path.read_bytes() == before
    assert Project.open(root).snapshot()["schema_version"] == "2"


@pytest.mark.parametrize("operation", ["migrate", "abort_unstarted_migration"])
def test_closed_project_cannot_change_pending_migration(tmp_path, operation):
    root, _, _ = _legacy_project(tmp_path)

    def interrupt(point):
        if point == "migration_intent":
            raise RuntimeError(point)

    project = Project.open(root, checkpoint=interrupt)
    with pytest.raises(RuntimeError, match="migration_intent"):
        project.migrate(confirmed=True)
    project.close()

    def contents():
        return {
            p.relative_to(root): p.read_bytes() for p in root.rglob("*") if p.is_file()
        }

    before = contents()
    with pytest.raises(ProjectError, match="closed"):
        getattr(project, operation)(confirmed=True)
    assert contents() == before
    with pytest.raises(ProjectError, match="resume"):
        Project.open(root)
    getattr(Project(root), operation)(confirmed=True)
    expected = "3" if operation == "migrate" else "2"
    assert Project.open(root).snapshot()["schema_version"] == expected


def test_explicit_migration_chain_preserves_identity_and_backups(tmp_path):
    from contextlib import closing

    root, path, _ = _legacy_project(tmp_path)
    pairs = [("1.1", "2"), ("2.0", "3"), ("2.1", "4"), ("2.2", "5"), ("2.3", "6")]
    identity = Project.open(root).snapshot()["project_id"]
    for index, pair in enumerate(pairs):
        previous = path.read_bytes()
        with closing(Project.open(root)) as project:
            snapshot = project.snapshot()
            assert path.read_bytes() == previous
            assert snapshot["project_id"] == identity
            assert (snapshot["format_version"], snapshot["schema_version"]) == pair
            if index == len(pairs) - 1:
                with pytest.raises(ProjectError, match="latest"):
                    project.migrate(confirmed=True)
                assert path.read_bytes() == previous
                break
            with pytest.raises(ProjectError, match="confirmation"):
                project.migrate()
            assert path.read_bytes() == previous
            backup = project.migrate(confirmed=True)
            assert (backup / "project.lspx").read_bytes() == previous
            with closing(sqlite3.connect(backup / "project.sqlite")) as db:
                assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
                assert db.execute("PRAGMA user_version").fetchone() == (int(pair[1]),)
                assert db.execute("SELECT manifest FROM project").fetchone() == (
                    previous,
                )


@pytest.mark.parametrize(
    "name",
    [
        ".project.lock",
        "project.lspx",
        "project.sqlite",
        "project.sqlite-wal",
        "project.sqlite-shm",
        "project.sqlite-journal",
    ],
)
def test_shared_control_files_refused_before_sqlite(tmp_path, monkeypatch, name):
    root = tmp_path / "Проект"
    project = Project.create(root)
    target = root / name
    if not target.exists():
        target.write_bytes(b"fixture")
    alias = tmp_path / "shared"
    alias.hardlink_to(target)
    original = alias.read_bytes()

    def unexpected_connect(*args, **kwargs):
        pytest.fail("shared control file reached SQLite")

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", unexpected_connect)
        for action in (
            lambda: Project.open(root),
            project.snapshot,
            lambda: project.save(default_profiles={}),
        ):
            with pytest.raises(ProjectError, match="control file"):
                action()
        assert target.samefile(alias) and original == alias.read_bytes()
    project.close()


@pytest.mark.parametrize("operation", ["migrate", "abort_unstarted_migration"])
def test_shared_catalog_refused_at_migration_resume(tmp_path, operation):
    root, path, before = _legacy_project(tmp_path)

    def interrupt(point):
        if point == "migration_intent":
            raise RuntimeError(point)

    with pytest.raises(RuntimeError, match="migration_intent"):
        Project.open(root, checkpoint=interrupt).migrate(confirmed=True)
    intent = root / ".migration-intent"
    pending = intent.read_bytes()
    alias = tmp_path / "shared"
    alias.hardlink_to(root / "project.sqlite")
    catalog = alias.read_bytes()
    with pytest.raises(ProjectError, match="control file"):
        getattr(Project(root), operation)(confirmed=True)
    assert alias.read_bytes() == catalog
    assert path.read_bytes() == before and intent.read_bytes() == pending
    alias.unlink()
    # The migration marker itself legitimately shares the staged intent inode.
    backup = Project(root).migrate(confirmed=True)
    assert (backup / "project.lspx").read_bytes() == before


@pytest.mark.parametrize(
    "name", ["project.lspx", ".project.lock", "project.sqlite-shm", ".migration-intent"]
)
def test_project_control_files_must_be_regular(tmp_path, name):
    (tmp_path / name).mkdir()
    with pytest.raises(ProjectError, match="control file"):
        internal(tmp_path, name)


def test_reparse_tag_on_parent_refused_before_descent(tmp_path, monkeypatch):
    import stat
    from types import SimpleNamespace

    directory = tmp_path / "cache"
    directory.mkdir()
    original = type(directory).lstat

    def marked(path):
        if path == directory:
            return SimpleNamespace(
                st_mode=stat.S_IFDIR,
                st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT,
            )
        return original(path)

    monkeypatch.setattr(type(directory), "lstat", marked)
    with pytest.raises(ProjectError, match="links or reparse"):
        internal(tmp_path, "cache/unpublished.stage")
