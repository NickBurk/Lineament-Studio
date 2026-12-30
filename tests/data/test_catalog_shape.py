"""Refuse foreign catalogs before reading state or replaying operations."""

import sqlite3
from contextlib import closing

import pytest

from lineament_core.infrastructure.data.manifest import ProjectError
from lineament_core.infrastructure.data.project import Project


def _change(root, sql):
    with closing(sqlite3.connect(root / "project.sqlite")) as db, db:
        db.execute(sql)


@pytest.mark.parametrize("detached", [False, True])
@pytest.mark.parametrize(
    "change",
    [
        "PRAGMA application_id=1234",
        "ALTER TABLE receipts ADD COLUMN extra TEXT",
        "CREATE VIEW extra AS SELECT id FROM project",
        "CREATE INDEX extra ON pending(publication_id)",
        "DROP TABLE results",
    ],
)
def test_foreign_catalog_is_not_a_supported_project(tmp_path, change, detached):
    root = tmp_path / "project"
    project = Project.create(root)
    _change(root, change)
    before = (root / "project.lspx").read_bytes()
    with pytest.raises(ProjectError, match="catalog structure"):
        project.snapshot(detached=detached)
    assert (root / "project.lspx").read_bytes() == before


def test_recovery_refuses_modified_schema_without_consuming_intent(tmp_path):
    root = tmp_path / "project"
    source = tmp_path / "source.tif"
    source.write_bytes(b"fixture")
    Project.create(root).close()

    def interrupt(phase):
        if phase == "prepared_committed":
            raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError, match="interrupted"):
        Project.open(root, checkpoint=interrupt).add_dem(source, "copy", lambda _: {})
    before = (root / "project.lspx").read_bytes()
    _change(root, "CREATE TRIGGER extra AFTER UPDATE ON project BEGIN SELECT 1; END")
    with pytest.raises(ProjectError, match="catalog structure"):
        Project.open(root)
    assert (root / "project.lspx").read_bytes() == before
    with closing(sqlite3.connect(root / "project.sqlite")) as db:
        assert db.execute("SELECT COUNT(*) FROM pending").fetchone() == (1,)
    _change(root, "DROP TRIGGER extra")
    assert len(Project.open(root).snapshot()["assets"]) == 1


@pytest.mark.parametrize("abort", [False, True])
def test_migration_requires_matching_catalog_before_resuming(tmp_path, abort):
    root = tmp_path / "project"
    Project.create(root).close()

    def interrupt(phase):
        if phase == "migration_intent":
            raise RuntimeError("interrupted")

    with pytest.raises(RuntimeError, match="interrupted"):
        Project.open(root, checkpoint=interrupt).migrate(confirmed=True)
    before = (root / ".migration-intent").read_bytes()
    _change(root, "CREATE TABLE extra(id INTEGER)")
    project = Project(root)
    operation = project.abort_unstarted_migration if abort else project.migrate
    with pytest.raises(ProjectError, match="catalog structure"):
        operation(confirmed=True)
    assert (root / ".migration-intent").read_bytes() == before
    _change(root, "DROP TABLE extra")
    operation(confirmed=True)
    assert Project.open(root).snapshot()["schema_version"] == ("3" if abort else "4")


def test_catalog_gate_accounts_for_schema_six(tmp_path):
    root = tmp_path / "project"
    project = Project.create(root)
    for version in ("4", "5", "6"):
        project.migrate(confirmed=True)
        assert Project.open(root).snapshot()["schema_version"] == version
    _change(root, "DROP TABLE catalog_artifacts")
    with pytest.raises(ProjectError, match="catalog structure"):
        Project.open(root)
