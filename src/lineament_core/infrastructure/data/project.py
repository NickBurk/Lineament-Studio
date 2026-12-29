"""Project storage with a persisted, replayable publication intent."""

from ..execution import check_cancelled, copy_stream, digest_file, notify

import errno
import logging
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path
from uuid import uuid4

from ..gis.raster import SidecarError, inspect_dem, require_self_contained
from .provenance import (
    GLOBAL_DETECTION_VERSION,
    is_global_detection,
    is_masked_detection,
    is_vector_result,
    raster_metadata,
    result_suffix,
    validate_provenance,
)

from .manifest import (
    DIRECTORIES,
    FORMAT,
    CATALOG_SCHEMA,
    GLOBAL_SCHEMAS,
    GUARDED_SCHEMAS,
    MIGRATION_TARGETS,
    LIMIT,
    SCHEMA,
    VERSION,
    ProjectError,
    checksum,
    decode,
    encode,
    external,
    identity,
    internal,
    read,
)


def now():
    return datetime.now(UTC).isoformat()


def write(path, data):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


@contextmanager
def project_lock(path):
    with path.open("r+b") as stream:
        if os.name == "nt":
            import msvcrt

            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except PermissionError as exc:
                # The Windows CRT reports a conflicting byte lock as EACCES.
                # Never translate access failures opening or using the project.
                winerror = getattr(exc, "winerror", None)
                if exc.errno != errno.EACCES or winerror not in (None, 33):
                    raise
                raise BlockingIOError(errno.EAGAIN, "Project busy", path) from exc
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield  # Closing the handle also releases the lock after process termination.


def connect(path, *, create=False):
    uri = path.resolve().as_uri() + ("?mode=rwc" if create else "?mode=rw")
    db = sqlite3.connect(uri, uri=True, timeout=3)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if create:
            db.execute("PRAGMA journal_mode=WAL")
        else:
            _check_catalog(db)
        if db.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
            raise ProjectError("Unexpected SQLite journal mode")
        db.execute("PRAGMA synchronous=FULL")
        return db
    except BaseException:
        db.close()
        raise


DDL = """
CREATE TABLE project(id TEXT PRIMARY KEY, manifest BLOB NOT NULL);
CREATE TABLE assets(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES project(id));
CREATE TABLE results(id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES project(id),
                     source_id TEXT NOT NULL REFERENCES assets(id), job_id TEXT NOT NULL,
                     path TEXT NOT NULL UNIQUE, checksum TEXT NOT NULL, provenance TEXT NOT NULL);
CREATE TABLE pending(slot INTEGER PRIMARY KEY CHECK(slot=1), publication_id TEXT NOT NULL,
                     before BLOB NOT NULL, after BLOB NOT NULL, payload TEXT NOT NULL);
CREATE TABLE receipts(publication_id TEXT PRIMARY KEY, relink_json TEXT,
                      result_id TEXT UNIQUE REFERENCES results(id));
CREATE TABLE migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);

"""


_SCHEMA_QUERY = (
    "SELECT type, name, tbl_name, sql FROM main.sqlite_schema ORDER BY type, name"
)


@lru_cache(maxsize=2)
def _expected_catalog(with_artifacts: bool):
    # Generate SQLite's own canonical declarations, including automatic indexes.
    with closing(sqlite3.connect(":memory:")) as reference:
        reference.executescript(DDL)
        if with_artifacts:
            from .artifact_catalog import DDL as ARTIFACT_DDL

            reference.execute(ARTIFACT_DDL)
        return tuple(reference.execute(_SCHEMA_QUERY))


def _check_catalog(db):
    db.execute("PRAGMA trusted_schema=OFF")
    schema = db.execute("PRAGMA user_version").fetchone()[0]
    if str(schema) not in (*MIGRATION_TARGETS, CATALOG_SCHEMA):
        raise ProjectError("Unsupported catalog version")
    expected = _expected_catalog(str(schema) == CATALOG_SCHEMA)
    if db.execute("PRAGMA application_id").fetchone() != (0,) or any(
        row != wanted
        for row, wanted in zip_longest(db.execute(_SCHEMA_QUERY), expected)
    ):
        raise ProjectError("Unexpected project catalog structure")


def _supports_result(schema, provenance):
    if is_global_detection(provenance):
        return schema in GLOBAL_SCHEMAS
    if is_masked_detection(provenance):
        return schema in GUARDED_SCHEMAS
    return not is_vector_result(provenance) or schema in (SCHEMA, *GUARDED_SCHEMAS)


def _validate_result_file(path, provenance):
    if not is_vector_result(provenance):
        require_self_contained(path)
        return
    from rasterio.crs import CRS

    from ..gis.vector import read_candidate_lines

    crs, segments = read_candidate_lines(path)
    metadata = provenance["output"]
    if (
        CRS.from_wkt(crs) != CRS.from_wkt(metadata["crs"])
        or len(segments) != metadata["feature_count"]
    ):
        raise ProjectError("Published vector differs from provenance")
    if is_global_detection(provenance):
        from pyogrio import read_info

        metadata = read_info(path)["dataset_metadata"] or {}
        try:
            embedded = json.loads(metadata["LINEAMENT_GLOBAL_DETECTION"])
        except (KeyError, ValueError, TypeError) as exc:
            raise ProjectError("Missing or invalid global detection metadata") from exc
        if embedded != provenance["parameters"]:
            raise ProjectError("Global detection metadata differs from provenance")


class RelinkConfirmationRequired(ProjectError):
    """The inspected replacement differs from the declared source version."""

    def __init__(self, candidate_checksum, source_version_id):
        super().__init__("Relink checksum differs and requires confirmation")
        self.candidate_checksum = candidate_checksum
        self.source_version_id = source_version_id


class Project:
    """Each operation acquires the same project lock and verifies current state."""

    def __init__(self, root, *, checkpoint=None):
        supplied = Path(root).absolute()
        if (
            supplied.is_symlink()
            or getattr(supplied.stat(), "st_file_attributes", 0) & 0x400
        ):
            raise ProjectError("Project root cannot be a link")
        self.root = supplied.resolve()
        self.closed = False
        self.checkpoint = checkpoint or (lambda name: None)

    @classmethod
    def create(cls, root, *, project_crs=None, storage_policy="mixed"):
        root = Path(root).absolute()
        if root.exists() or root.is_symlink():
            raise FileExistsError(root)
        with tempfile.TemporaryDirectory(
            dir=root.parent, prefix=".lineament-create-"
        ) as temp:
            stage = Path(temp) / "project"
            stage.mkdir()
            for name in DIRECTORIES:
                (stage / name).mkdir(parents=True, exist_ok=True)
            write(stage / ".project.lock", b"\0")
            ts = now()
            manifest = encode(
                dict(
                    format_id=FORMAT,
                    format_version=VERSION,
                    schema_version=SCHEMA,
                    project_id=str(uuid4()),
                    application_version="0.1.0",
                    created_at=ts,
                    modified_at=ts,
                    project_crs=project_crs,
                    storage_policy=storage_policy,
                    catalog_uri="project.sqlite",
                    assets=[],
                    default_profiles={},
                )
            )
            project = decode(manifest, stage)
            write(stage / "project.lspx", manifest)
            with closing(connect(stage / "project.sqlite", create=True)) as db, db:
                db.executescript(DDL)
                db.execute(f"PRAGMA user_version={int(SCHEMA)}")
                db.execute(
                    "INSERT INTO project VALUES(?,?)", (project["project_id"], manifest)
                )
                db.execute("INSERT INTO migrations VALUES(?,?)", (int(SCHEMA), ts))
            stage.rename(root)
        return cls.open(root)

    @classmethod
    def open(cls, root, *, checkpoint=None):
        project = cls(root, checkpoint=checkpoint)
        with project._access():
            pass
        return project

    def close(self):
        self.closed = True

    def _require_open(self):
        if self.closed:
            raise ProjectError("Project is closed")

    @contextmanager
    def _access(self, *, detached=False):
        self._require_open()
        for name in DIRECTORIES:
            if not internal(self.root, name).is_dir():
                raise ProjectError(f"Missing project directory: {name}")
        manifest = internal(self.root, "project.lspx")
        with project_lock(internal(self.root, ".project.lock")):
            if internal(self.root, ".migration-intent").exists():
                raise ProjectError("Explicit migration resume required")
            current = read(manifest, self.root)
            project = decode(current, self.root)
            catalog = internal(self.root, "project.sqlite")
            for suffix in ("-wal", "-shm", "-journal"):
                sidecar = internal(self.root, "project.sqlite" + suffix)
                if detached and sidecar.exists():
                    raise ProjectError(
                        "Detached export requires a clean SQLite catalog"
                    )
            connection = (
                sqlite3.connect(catalog.as_uri() + "?mode=ro&immutable=1", uri=True)
                if detached
                else connect(catalog)
            )
            with closing(connection) as db:
                if detached:
                    _check_catalog(db)
                if db.execute("PRAGMA user_version").fetchone() != (
                    int(project["schema_version"]),
                ):
                    raise ProjectError("Unsupported catalog version")
                row = db.execute("SELECT id, manifest FROM project").fetchall()
                if len(row) != 1 or row[0][0] != project["project_id"]:
                    raise ProjectError(
                        "Manifest and catalog project identities disagree"
                    )
                pending = db.execute(
                    "SELECT publication_id,before,after,payload FROM pending"
                ).fetchone()
                if pending:
                    if detached:
                        raise ProjectError(
                            "Resolve pending publication before detached export"
                        )
                    self._recover(db, row[0][1], current, *pending)
                    current = read(manifest, self.root)
                    project = decode(current, self.root)
                elif row[0][1] != current:
                    raise ProjectError(
                        "Manifest and catalog disagree without recovery intent"
                    )
                indexed = {
                    row[0]
                    for row in db.execute(
                        "SELECT id FROM assets WHERE project_id=?",
                        (project["project_id"],),
                    )
                }
                if (
                    indexed != {asset["asset_id"] for asset in project["assets"]}
                    or db.execute("PRAGMA foreign_key_check").fetchone()
                    or db.execute(
                        "SELECT 1 FROM results r LEFT JOIN receipts p ON p.result_id=r.id "
                        "WHERE p.result_id IS NULL LIMIT 1"
                    ).fetchone()
                ):
                    raise ProjectError("Catalog projection is inconsistent")
                yield db, current, project

    def abort_unstarted_migration(self, *, confirmed=False):
        """Clear a prepared migration while retaining live legacy state."""
        self._require_open()
        if confirmed is not True:
            raise ProjectError("Migration abort requires explicit confirmation")
        with project_lock(internal(self.root, ".project.lock")):
            intent = internal(self.root, ".migration-intent")
            _, before, _, old, _ = self._read_migration_intent(intent)
            manifest = read(internal(self.root, "project.lspx"), self.root)
            with closing(self._migration_catalog()) as db:
                if manifest != before or db.execute(
                    "PRAGMA user_version"
                ).fetchone() != (int(old["schema_version"]),):
                    raise ProjectError("Cannot abort after the migration version gate")
                intent.unlink()

    def _migration_catalog(self):
        for suffix in ("-wal", "-shm", "-journal"):
            internal(self.root, "project.sqlite" + suffix)
        return connect(internal(self.root, "project.sqlite"))

    def migrate(self, *, confirmed=False):
        """Explicitly upgrade a legacy project, returning its backup directory."""
        self._require_open()
        if confirmed is not True:
            raise ProjectError("Migration requires explicit confirmation")
        intent = internal(self.root, ".migration-intent")
        if not intent.exists():
            with self._access() as (db, before, project):
                target = MIGRATION_TARGETS.get(project["schema_version"])
                if target is None:
                    raise ProjectError("Project is already at the latest format")
                format_version, schema_version = target
                if schema_version in GUARDED_SCHEMAS:
                    self._read_results(db, project)
                backup = internal(self.root, f"cache/migration-{uuid4()}")
                backup.mkdir()
                write(backup / "project.lspx", before)
                with closing(sqlite3.connect(backup / "project.sqlite")) as target:
                    db.backup(target)
                    if target.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise ProjectError("Invalid migration backup")
                with (backup / "project.sqlite").open("r+b") as stream:
                    os.fsync(stream.fileno())
                after = encode(
                    dict(
                        project,
                        format_version=format_version,
                        schema_version=schema_version,
                    )
                )
                data = encode(
                    {
                        "backup": backup.relative_to(self.root).as_posix(),
                        "catalog_checksum": checksum(backup / "project.sqlite"),
                        "before": before.decode(),
                        "after": after.decode(),
                    }
                )
                staged = backup / "intent.stage"
                write(staged, data)
                os.link(staged, intent)
                self.checkpoint("migration_intent")
                return self._finish_migration(db, intent)
        with project_lock(internal(self.root, ".project.lock")):
            with closing(self._migration_catalog()) as db:
                return self._finish_migration(db, intent)

    def _read_migration_intent(self, intent):
        with intent.open("rb") as stream:
            raw = stream.read(12 * LIMIT + 4097)
        if len(raw) > 12 * LIMIT + 4096:
            raise ProjectError("Migration intent exceeds size limit")
        try:
            data = json.loads(raw)
            if (
                type(data) is not dict
                or set(data) != {"backup", "catalog_checksum", "before", "after"}
                or any(type(value) is not str for value in data.values())
                or encode(data) != raw
            ):
                raise ValueError("Noncanonical intent")
        except (ValueError, UnicodeError) as exc:
            raise ProjectError("Invalid migration intent") from exc
        before, after = data["before"].encode(), data["after"].encode()
        old, new = decode(before, self.root), decode(after, self.root)
        target = MIGRATION_TARGETS.get(old["schema_version"])
        if (
            target is None
            or new != dict(old, format_version=target[0], schema_version=target[1])
            or not data["backup"].startswith("cache/migration-")
            or len(Path(data["backup"]).parts) != 2
        ):
            raise ProjectError("Invalid migration intent")
        return data, before, after, old, new

    def _finish_migration(self, db, intent):
        data, before, after, old, new = self._read_migration_intent(intent)
        source_schema = int(old["schema_version"])
        target_schema = int(new["schema_version"])
        backup = internal(self.root, data["backup"])
        backup_db = internal(self.root, data["backup"] + "/project.sqlite")
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = internal(self.root, data["backup"] + "/project.sqlite" + suffix)
            if sidecar.exists():
                raise ProjectError("Migration backup has SQLite sidecars")
        if (
            read(internal(self.root, data["backup"] + "/project.lspx"), self.root)
            != before
            or checksum(backup_db) != data["catalog_checksum"]
        ):
            raise ProjectError("Migration backup differs from intent")
        path = internal(self.root, "project.lspx")
        manifest = read(path, self.root)
        schema = db.execute("PRAGMA user_version").fetchone()[0]
        rows = db.execute("SELECT id, manifest FROM project").fetchall()
        if db.execute("SELECT 1 FROM pending").fetchone():
            raise ProjectError("Unexpected publication intent during migration")
        if (
            schema == source_schema
            and manifest == before
            and rows == [(old["project_id"], before)]
        ):
            with closing(
                sqlite3.connect(backup_db.as_uri() + "?mode=ro&immutable=1", uri=True)
            ) as saved:
                _check_catalog(saved)
                if any(a != b for a, b in zip_longest(saved.iterdump(), db.iterdump())):
                    raise ProjectError("Legacy project changed after migration backup")
            if new["schema_version"] in GUARDED_SCHEMAS:
                self._read_results(db, old)
            with db:
                db.execute("UPDATE project SET manifest=?", (after,))
                if new["schema_version"] == CATALOG_SCHEMA:
                    from .artifact_catalog import DDL as ARTIFACT_DDL

                    db.execute(ARTIFACT_DDL)
                db.execute(
                    "INSERT INTO migrations VALUES (?, ?)", (target_schema, now())
                )
                db.execute(f"PRAGMA user_version={target_schema}")
            self.checkpoint("migration_catalog_committed")
        elif (
            schema != target_schema
            or rows != [(old["project_id"], after)]
            or manifest not in (before, after)
        ):
            raise ProjectError("Unrecognized migration state")
        if manifest == before:
            with tempfile.TemporaryDirectory(dir=self.root) as directory:
                staged = Path(directory) / "project.lspx"
                write(staged, after)
                staged.replace(path)
            self.checkpoint("migration_manifest_replaced")
        intent.unlink()
        return backup

    def _recover(self, db, indexed, current, operation, before, after, data):
        identity(operation)
        old = decode(before, self.root)
        new = decode(after, self.root)
        if (
            old["project_id"] != new["project_id"]
            or old["schema_version"] != new["schema_version"]
            or indexed != before
            or current not in (before, after)
        ):
            raise ProjectError("Unrecognized publication state")
        item = json.loads(data)
        if encode(item).decode() != data:
            raise ProjectError("Noncanonical publication intent")
        result = item.get("result")
        if result is not None:
            source_id = identity(result["source_id"])
            identity(result["job_id"])
            asset = next((a for a in new["assets"] if a["asset_id"] == source_id), None)
            if (
                asset is None
                or item["file"][0]
                != f"results/{identity(result['id'])}{result_suffix(result['provenance'])}"
                or not _supports_result(new["schema_version"], result["provenance"])
            ):
                raise ProjectError("Inconsistent result publication intent")
            validate_provenance(
                result["provenance"],
                source_id=source_id,
                output_checksum=item["file"][1],
                bound_asset=asset,
            )
        artifact = item.get("catalog_artifact")
        if artifact is not None and (
            new["schema_version"] != CATALOG_SCHEMA
            or result is not None
            or item.get("relink") is not None
            or not item.get("file")
        ):
            raise ProjectError("Inconsistent catalog artifact intent")
        if item.get("file"):
            uri, digest = item["file"]
            if artifact is None and not uri.startswith(("inputs/dem/", "results/")):
                raise ProjectError("Unsafe publication destination")
            final = internal(self.root, uri)
            stage = internal(self.root, f"cache/{operation}.stage")
            vector = result and is_vector_result(result["provenance"])
            if artifact is None and not vector:
                require_self_contained(final)
                require_self_contained(stage)
            existing = final.exists()
            candidate = final if existing else stage
            if not candidate.is_file() or checksum(candidate) != digest:
                raise ProjectError(
                    "Publication target differs from intent"
                    if existing
                    else "Publication staging is missing or damaged"
                )
            if vector:
                _validate_result_file(candidate, result["provenance"])
            if artifact is not None:
                from .artifact_catalog import validate_intent

                validate_intent(self, db, new, artifact, candidate, uri, digest)
            if not existing:
                os.link(stage, final)
            self.checkpoint("artifact_promoted")
        if current != after:
            temp = internal(self.root, f"cache/{operation}.manifest")
            try:
                write(temp, after)
            except FileExistsError:
                # A crash can leave a partial manifest. Its name alone cannot
                # establish ownership. Replay the durable bytes exclusively.
                logging.getLogger(__name__).warning(
                    "Occupied manifest cache entry retained during recovery"
                )
                temp = internal(self.root, f"cache/{uuid4()}.manifest")
                write(temp, after)
            self.checkpoint("manifest_staged")
            temp.replace(internal(self.root, "project.lspx"))
        self.checkpoint("manifest_installed")
        with db:
            for asset in new["assets"]:
                db.execute(
                    "INSERT OR IGNORE INTO assets VALUES(?,?)",
                    (asset["asset_id"], new["project_id"]),
                )
            if (result := item.get("result")) is not None:
                db.execute(
                    "INSERT INTO results VALUES(?,?,?,?,?,?,?)",
                    (
                        result["id"],
                        new["project_id"],
                        result["source_id"],
                        result["job_id"],
                        *item["file"],
                        encode(result["provenance"]).decode(),
                    ),
                )
            db.execute(
                "UPDATE project SET manifest=? WHERE id=?", (after, new["project_id"])
            )
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?)",
                (
                    operation,
                    json.dumps(item.get("relink")),
                    result["id"] if result else None,
                ),
            )
            if artifact is not None:
                from .artifact_catalog import insert

                insert(db, operation, artifact, uri, digest)
            db.execute("DELETE FROM pending")
            self.checkpoint("catalog_transaction")
        self.checkpoint("catalog_committed")
        if item.get("file"):
            try:
                # After replay, only the promoted hard link is ours to remove.
                self._cleanup(operation, final.stat())
            except OSError:
                # The receipt is durable. A failed unlink must not invite a retry.
                logging.getLogger(__name__).warning(
                    "Committed publication staging cleanup failed"
                )

    def _cleanup(self, operation, expected):
        path = internal(self.root, f"cache/{operation}.stage")
        try:
            current = path.lstat()
        except FileNotFoundError:
            return
        if not current.st_ino or not os.path.samestat(current, expected):
            logging.getLogger(__name__).warning(
                "Unrelated publication cache entry retained"
            )
            return
        path.unlink(missing_ok=True)

    def _publish(
        self,
        db,
        before,
        project,
        *,
        source=None,
        uri=None,
        validator=None,
        result=None,
        relink=None,
        catalog_artifact=None,
        expected=None,
        before_intent=None,
        cancelled=lambda: False,
    ):
        project["modified_at"] = now()
        after = encode(project)
        decode(after, self.root)
        operation = str(uuid4())
        stage = internal(self.root, f"cache/{operation}.stage")
        if (
            stage.exists()
            or internal(self.root, f"cache/{operation}.manifest").exists()
        ):
            raise FileExistsError("Publication cache entry already exists")
        stage_identity = None
        item = {"result": result, "relink": relink}
        if catalog_artifact is not None:
            item["catalog_artifact"] = catalog_artifact
        intent_state = "NOT_STARTED"
        try:
            if source is not None:
                if source.stat().st_size > shutil.disk_usage(self.root).free:
                    raise OSError("Insufficient disk space for staged copy")
                with source.open("rb") as inp, stage.open("xb") as out:
                    stage_identity = os.fstat(out.fileno())
                    copy_stream(inp, out, cancelled)
                    out.flush()
                    os.fsync(out.fileno())
                digest = digest_file(stage, cancelled)
                if expected is not None and expected != digest:
                    raise ProjectError("Source changed while copying")
                if validator:
                    validator(stage)
                item["file"] = [uri, digest]
            self.checkpoint("staged")
            if result is not None:
                validate_provenance(
                    result["provenance"],
                    source_id=result["source_id"],
                    output_checksum=item["file"][1],
                )
            check_cancelled(cancelled)
            if before_intent:
                before_intent()
            intent_state = "ATTEMPTED"
            with db:
                db.execute(
                    "INSERT INTO pending VALUES(1,?,?,?,?)",
                    (operation, before, after, encode(item).decode()),
                )
                self.checkpoint("before_prepared_commit")
                check_cancelled(cancelled)
            intent_state = "COMMITTED"
            self.checkpoint("prepared_committed")
            observed = db.execute(
                "SELECT publication_id,before,after,payload FROM pending"
            ).fetchone()
            if observed != (operation, before, after, encode(item).decode()):
                raise ProjectError("Committed intent could not be verified")
            self._recover(db, before, before, *observed)
        except BaseException:
            if intent_state == "ATTEMPTED":
                # A context-manager exception alone cannot establish rollback.
                intent_state = "UNKNOWN"
                try:
                    if db.in_transaction:
                        db.rollback()
                    if (
                        not db.in_transaction
                        and db.execute(
                            "SELECT 1 FROM pending WHERE publication_id=?", (operation,)
                        ).fetchone()
                        is None
                    ):
                        intent_state = "ROLLED_BACK"
                except Exception:
                    logging.getLogger(__name__).warning(
                        "Prepared transaction outcome unknown; staging retained"
                    )
            if stage_identity is not None and intent_state in (
                "NOT_STARTED",
                "ROLLED_BACK",
            ):
                try:
                    self._cleanup(operation, stage_identity)
                except Exception:
                    logging.getLogger(__name__).warning(
                        "Operation staging cleanup failed"
                    )
            raise

    def snapshot(self, *, detached=False):
        with self._access(detached=detached) as (db, _, project):
            project["results"] = self._read_results(db, project)
            return project

    def _read_results(self, db, project, *, result_id=None):
        query = "SELECT id,source_id,job_id,path,checksum,provenance FROM results"
        parameters = ()
        if result_id is not None:
            query += " WHERE id=?"
            parameters = (result_id,)
        results = db.execute(query + " ORDER BY id", parameters)
        validated = [
            dict(
                id=i,
                source_id=s,
                job_id=j,
                path=p,
                checksum=c,
                provenance=self._read_provenance(v, s, c),
            )
            for i, s, j, p, c, v in results
        ]
        for result in validated:
            path = internal(self.root, result["path"])
            provenance = result["provenance"]
            if (
                result["path"]
                != f"results/{identity(result['id'])}{result_suffix(provenance)}"
                or not _supports_result(project["schema_version"], provenance)
            ):
                raise ProjectError("Unexpected published result path or version")
            if not path.is_file() or checksum(path) != result["checksum"]:
                raise ProjectError("Published result is missing or damaged")
            _validate_result_file(path, provenance)
        return validated

    @staticmethod
    def _read_provenance(raw, source_id, digest):
        record = json.loads(raw)
        if (
            validate_provenance(
                record, source_id=source_id, output_checksum=digest
            ).decode()
            != raw
        ):
            raise ProjectError("Noncanonical result provenance")
        return record

    def save(self, *, default_profiles):
        with self._access() as (db, before, project):
            project["default_profiles"] = default_profiles
            self._publish(db, before, project)

    def add_dem(self, source, mode, inspect=inspect_dem):
        if mode not in ("reference", "copy"):
            raise ProjectError("Expected Reference or Copy")
        source = external(str(Path(source).absolute()))
        with self._access() as (db, before, project):
            key = str(uuid4())
            uri = str(source) if mode == "reference" else f"inputs/dem/{key}.tif"
            require_self_contained(source)
            digest = checksum(source)
            metadata = inspect(source)
            require_self_contained(source)
            if checksum(source) != digest:
                raise ProjectError("Source changed during inspection")
            if metadata.get("sidecars"):
                raise ProjectError("A self-contained GeoTIFF is required")
            project["assets"].append(
                dict(
                    asset_id=key,
                    source_version_id=str(uuid4()),
                    role="primary_dem",
                    storage_mode=mode,
                    uri=uri,
                    checksum=digest,
                    metadata=metadata,
                )
            )
            self._publish(
                db,
                before,
                project,
                source=source if mode == "copy" else None,
                uri=uri,
                validator=inspect,
                expected=digest,
            )
            return key

    def _asset_path(self, asset):
        if asset["storage_mode"] == "reference":
            return external(asset["uri"])
        return internal(self.root, asset["uri"])

    def source(self, key):
        with self._access() as (_, _, project):
            asset = next((a for a in project["assets"] if a["asset_id"] == key), None)
            if asset is None:
                raise ProjectError("Unknown asset")
            path = self._asset_path(asset)
            try:
                digest = checksum(path)
                require_self_contained(path)
            except SidecarError:
                return path, "unsupported_sidecars"
            except FileNotFoundError:
                return path, "missing"
            except OSError:
                return path, "unavailable"
            return path, "changed" if asset["checksum"] not in (
                None,
                digest,
            ) else "available"

    def relink(
        self,
        key,
        path,
        inspect=inspect_dem,
        *,
        accept_changed=False,
        expected_checksum=None,
        expected_source_version=None,
    ):
        path = external(str(Path(path).absolute()))
        with self._access() as (db, before, project):
            asset = next((a for a in project["assets"] if a["asset_id"] == key), None)
            if asset is None or asset["storage_mode"] != "reference":
                raise ProjectError("Only external references can be relinked")
            if (
                expected_source_version is not None
                and asset["source_version_id"] != expected_source_version
            ):
                raise ProjectError("Project source version changed after confirmation")
            require_self_contained(path)
            digest = checksum(path)
            metadata = inspect(path)
            require_self_contained(path)
            if metadata.get("sidecars"):
                raise SidecarError("A self-contained GeoTIFF is required")
            if checksum(path) != digest:
                raise ProjectError("Candidate changed during inspection")
            if expected_checksum is not None and digest != expected_checksum:
                raise ProjectError("Replacement bytes changed after confirmation")
            if digest != asset["checksum"] and not accept_changed:
                raise RelinkConfirmationRequired(digest, asset["source_version_id"])
            version = (
                asset["source_version_id"]
                if digest == asset["checksum"]
                else str(uuid4())
            )
            event = dict(
                previous_source_version_id=asset["source_version_id"],
                source_version_id=version,
                asset_id=key,
                previous_uri=asset["uri"],
                previous_checksum=asset["checksum"],
                uri=str(path),
                checksum=digest,
            )
            asset.update(
                uri=str(path),
                checksum=digest,
                metadata=metadata,
                source_version_id=version,
            )
            self._publish(db, before, project, relink=event)

    def _copy_verified_dem(self, asset, original, snapshot, cancelled):
        require_self_contained(original)
        if original.stat().st_size > shutil.disk_usage(snapshot.parent).free:
            raise OSError("Insufficient disk space for verified DEM snapshot")
        with original.open("rb") as inp, snapshot.open("xb") as out:
            copy_stream(inp, out, cancelled)
        if digest_file(snapshot, cancelled) != asset["checksum"]:
            raise ProjectError("Input snapshot differs from declared source content")
        self._verify_source(asset, cancelled=cancelled)

    def _detached_source(self, source_id, source_version_id, source_checksum):
        with self._access(detached=True) as (_, _, project):
            asset = self._find_asset(project, source_id)
            if (asset["source_version_id"], asset["checksum"]) != (
                source_version_id,
                source_checksum,
            ):
                raise ProjectError("Selected DEM source version changed")
            return asset, self._asset_path(asset)

    def export_guarded_detection(
        self,
        source_id,
        destination,
        options,
        *,
        source_version_id,
        source_checksum,
        band,
        cancelled,
        progress,
        on_commit_started,
    ):
        from rasterio.windows import Window

        from lineament_core.science.detection import (
            MASKED_DESCRIPTOR,
            detect_dem_window,
            export_window_geojson,
        )

        if Path(destination).suffix.casefold() != ".geojson":
            raise ValueError("Guarded detection export requires a GeoJSON destination")
        asset, original = self._detached_source(
            source_id, source_version_id, source_checksum
        )
        with tempfile.TemporaryDirectory(prefix="lineament-dem-") as temp:
            snapshot = Path(temp) / "input.tif"
            self._copy_verified_dem(asset, original, snapshot, cancelled)
            params = dict(options)
            window = Window(*params.pop("window"))
            result = detect_dem_window(
                snapshot,
                window,
                band=band,
                cancelled=cancelled,
                progress=lambda fraction: notify(progress, 0.9 * fraction),
                **params,
            )
            if digest_file(snapshot, cancelled) != asset["checksum"]:
                raise ProjectError("Input snapshot changed during processing")
            export_window_geojson(
                result,
                destination,
                cancelled=cancelled,
                on_commit_started=on_commit_started,
                source_evidence={
                    "asset_id": source_id,
                    "source_version_id": asset["source_version_id"],
                    "checksum": asset["checksum"],
                    "algorithm_version": MASKED_DESCRIPTOR.algorithm.version,
                },
            )

    def export_global_detection(
        self,
        source_id,
        destination,
        *,
        source_version_id,
        source_checksum,
        band,
        tile,
        canny,
        hough,
        cancelled,
        progress,
        on_commit_started,
    ):
        from lineament_core.science.global_hough import write_global_lineaments

        _, original = self._detached_source(
            source_id, source_version_id, source_checksum
        )
        return write_global_lineaments(
            original,
            destination,
            source_checksum=source_checksum,
            band=band,
            tile=tile,
            canny=canny,
            hough=hough,
            cancelled=cancelled,
            progress=progress,
            on_commit_started=on_commit_started,
            project_source={
                "asset_id": source_id,
                "source_version_id": source_version_id,
                "checksum": source_checksum,
            },
        )

    def register_global_detection(
        self,
        *,
        source_id,
        job_id,
        band,
        tile,
        canny,
        hough,
        cancelled=lambda: False,
        progress=lambda fraction: None,
        on_commit_started=lambda: None,
    ):
        from lineament_core.science.global_hough import write_global_lineaments

        identity(source_id)
        identity(job_id)
        with self._access() as (_, _, project):
            if project["schema_version"] not in GLOBAL_SCHEMAS:
                raise ProjectError(
                    "Full-raster results require explicit project migration"
                )
            asset = self._find_asset(project, source_id)
            original = self._asset_path(asset)
        source = {}

        def inspect_snapshot(path):
            source.update(
                raster_metadata(inspect_dem(path, band=band, cancelled=cancelled))
            )

        with tempfile.TemporaryDirectory(prefix="lineament-global-") as tmp:
            output = Path(tmp) / "lines.gpkg"
            evidence = write_global_lineaments(
                original,
                output,
                source_checksum=asset["checksum"],
                band=band,
                tile=tile,
                canny=canny,
                hough=hough,
                cancelled=cancelled,
                progress=lambda fraction: notify(progress, 0.9 * fraction),
                inspect_snapshot=inspect_snapshot,
                project_source={
                    "asset_id": source_id,
                    "source_version_id": asset["source_version_id"],
                    "checksum": asset["checksum"],
                },
            )
            evidence = json.loads(json.dumps(evidence, allow_nan=False))
            provenance = dict(
                schema_version="2",
                source_asset_id=source_id,
                source_checksum=asset["checksum"],
                source_version_id=asset["source_version_id"],
                source=source,
                band=band,
                created_at=now(),
                algorithm="canny_hough",
                algorithm_version=GLOBAL_DETECTION_VERSION,
                parameters=evidence,
                output=dict(
                    crs=evidence["coordinate_reference"],
                    feature_count=evidence["feature_count"],
                ),
                output_checksum=digest_file(output, cancelled),
                dependencies={
                    **{
                        key: evidence["edge_grid"][key]
                        for key in ("rasterio", "gdal", "proj", "numpy", "opencv")
                    },
                    "pyogrio": evidence["pyogrio"],
                },
            )
            key = self._publish_computed_result(
                output, provenance, source_id, job_id, cancelled, on_commit_started
            )
        notify(progress, 1.0)
        return key

    def register_result(
        self,
        *,
        source_id,
        job_id,
        light=None,
        slope=None,
        curvature=None,
        tpi=None,
        local_relief=None,
        detection=None,
        band=1,
        tile=None,
        cancelled=lambda: False,
        progress=lambda fraction: None,
        on_commit_started=lambda: None,
    ):
        """Compute and publish Hillshade from a verified private byte snapshot."""
        from dataclasses import asdict

        import numpy
        import rasterio

        from lineament_core.science.hillshade import (
            MULTIDIRECTIONAL_ID,
            MULTIDIRECTIONAL_VERSION,
            VERSION,
            Illumination,
            MultidirectionalIllumination,
            run,
        )

        from lineament_core.science import slope as slope_method

        identity(source_id)
        identity(job_id)
        if (
            sum(
                value is not None
                for value in (light, slope, curvature, tpi, local_relief, detection)
            )
            != 1
        ):
            raise ProjectError("Select exactly one algorithm parameter object")
        algorithm = "slope" if slope is not None else "hillshade"
        from lineament_core.science import curvature as curvature_method

        from lineament_core.science import tpi as tpi_method
        from lineament_core.science import lrm as relief_method

        derivative = (
            slope
            if slope is not None
            else curvature
            if curvature is not None
            else tpi
            if tpi is not None
            else local_relief
        )
        parameters = derivative if derivative is not None else light
        expected_type = (
            (tpi_method.TPIParameters,)
            if tpi is not None or local_relief is not None
            else (slope_method.SlopeParameters,)
            if derivative is not None
            else (Illumination, MultidirectionalIllumination)
        )
        if detection is None and type(parameters) not in expected_type:
            raise ProjectError("Expected normalized algorithm parameters")
        tile = (
            (
                tpi_method.DEFAULT_TILE
                if tpi is not None or local_relief is not None
                else 1024
                if derivative is not None
                else 512
            )
            if tile is None
            else tile
        )
        if type(tile) is not int or tile <= 0:
            raise ProjectError("Tile size must be a positive integer")
        if derivative is not None:
            selected = (
                slope_method
                if slope is not None
                else curvature_method
                if curvature is not None
                else tpi_method
                if tpi is not None
                else relief_method
            )
            algorithm = selected.DESCRIPTOR.algorithm.id
            VERSION, run = selected.VERSION, selected.run
        if isinstance(light, MultidirectionalIllumination):
            algorithm, VERSION = MULTIDIRECTIONAL_ID, MULTIDIRECTIONAL_VERSION
        if detection is not None:
            from lineament_core.science.detection import (
                DETECTORS,
                DIRECT_METHODS,
                DESCRIPTOR,
                LOG_DESCRIPTOR,
                MASKED_DESCRIPTOR,
                METRIC_HOUGH_DESCRIPTORS,
                POST_DESCRIPTOR,
                SCALE_DESCRIPTOR,
                hough_options,
            )

            direct = next((key for key in DIRECT_METHODS if key in detection), None)
            descriptor = (
                DETECTORS[direct]
                if direct is not None
                else (LOG_DESCRIPTOR if "log" in detection else DESCRIPTOR)
            )
            if direct is None and hough_options(detection["hough"])[1] is not None:
                descriptor = METRIC_HOUGH_DESCRIPTORS[descriptor.algorithm.id]
            if "postprocess" in detection:
                descriptor = POST_DESCRIPTOR
            if "scale_factor" in detection:
                descriptor = SCALE_DESCRIPTOR
            if detection.get("mixed_validity"):
                descriptor = MASKED_DESCRIPTOR
            algorithm, VERSION = descriptor.algorithm.id, descriptor.algorithm.version
        with self._access() as (_, _, project):
            selection = {"algorithm": algorithm, "algorithm_version": VERSION}
            if detection is not None and not _supports_result(
                project["schema_version"], selection
            ):
                raise ProjectError("Vector results require explicit project migration")
            asset = self._find_asset(project, source_id)
            original = self._asset_path(asset)
        # The temporary workspace is private to this run. GDAL only reads this copy.
        with tempfile.TemporaryDirectory(prefix="lineament-dem-") as tmp:
            snapshot = Path(tmp) / "input.tif"
            self._copy_verified_dem(asset, original, snapshot, cancelled)
            source = raster_metadata(
                inspect_dem(snapshot, band=band, cancelled=cancelled)
            )
            if detection is not None:
                import pyogrio
                from rasterio.windows import Window
                from ..gis.vector import write_candidate_lines
                from lineament_core.science.detection import detect_dem_window
                from lineament_core.science.log import method_evidence

                options = dict(detection)
                window = Window(*options.pop("window"))
                result = detect_dem_window(
                    snapshot,
                    window,
                    **options,
                    band=band,
                    cancelled=cancelled,
                    progress=lambda fraction: notify(progress, 0.9 * fraction),
                )
                output = Path(tmp) / "detection.gpkg"
                write_candidate_lines(output, result.crs_wkt, result.segments)
                result_metadata = dict(
                    crs=result.crs_wkt, feature_count=len(result.segments)
                )
                direct_result = result.direct_method()
                result_parameters = dict(
                    window=list(result.window),
                    **(
                        {
                            "log": dict(result.log),
                            "log_method": method_evidence(dict(result.log)["sigma"]),
                        }
                        if result.log is not None
                        else {
                            direct: dict(result.direct_method()[1]),
                            f"{direct}_method": DIRECT_METHODS[
                                direct
                            ].method_evidence(),
                        }
                        if direct_result is not None
                        else {"canny": dict(result.canny)}
                    ),
                    hough=dict(result.hough),
                    percentile=result.thresholds is not None,
                    thresholds=asdict(result.thresholds) if result.thresholds else None,
                    elevation_min=result.elevation_min,
                    elevation_max=result.elevation_max,
                )
                if result.mask is not None:
                    result_parameters["mask"] = asdict(result.mask)
                if result.scale is not None:
                    result_parameters["scale"] = result.scale
                if result.postprocess is not None:
                    result_parameters.update(
                        postprocess=dict(result.postprocess),
                        raw_count=result.raw_count,
                        lineage=result.lineage(),
                    )
                extra_dependencies = dict(
                    opencv=result.opencv_version, pyogrio=pyogrio.__version__
                )
            else:
                if derivative is not None:
                    source["vertical_unit"] = derivative.resolve_unit(
                        source["vertical_unit"]
                    )
                elif not source["vertical_unit"]:
                    source["vertical_unit"] = "explicit metres-per-unit"
                output = Path(tmp) / "hillshade.tif"
                run(
                    snapshot,
                    output,
                    parameters,
                    band=band,
                    tile=tile,
                    cancelled=cancelled,
                    progress=lambda fraction: (
                        notify(progress, fraction) if fraction < 1 else None
                    ),
                )
                if derivative is not None:
                    selected.validate_output(output, cancelled=cancelled)
                else:
                    with rasterio.open(output, "r+") as dataset:
                        dataset.update_tags(tile_size=tile)
                result_metadata = raster_metadata(
                    inspect_dem(output, cancelled=cancelled)
                )
                result_parameters = (
                    slope.provenance(tile)
                    if slope is not None
                    else curvature_method.provenance(curvature, tile)
                    if curvature is not None
                    else tpi_method.provenance(tpi, tile)
                    if tpi is not None
                    else relief_method.provenance(local_relief, tile)
                    if local_relief is not None
                    else light.provenance(tile)
                    if isinstance(light, MultidirectionalIllumination)
                    else asdict(light)
                )
                extra_dependencies = {}
            if digest_file(snapshot, cancelled) != asset["checksum"]:
                raise ProjectError("Input snapshot changed during processing")
            digest = digest_file(output, cancelled)
            provenance = dict(
                schema_version="2" if detection is not None else "1",
                source_asset_id=source_id,
                source_checksum=asset["checksum"],
                source_version_id=asset["source_version_id"],
                source=source,
                band=band,
                created_at=now(),
                algorithm=algorithm,
                algorithm_version=VERSION,
                parameters=result_parameters,
                output=result_metadata,
                output_checksum=digest,
                dependencies=dict(
                    rasterio=rasterio.__version__,
                    gdal=rasterio.__gdal_version__,
                    proj=rasterio.__proj_version__,
                    numpy=numpy.__version__,
                    **extra_dependencies,
                ),
            )
            key = self._publish_computed_result(
                output, provenance, source_id, job_id, cancelled, on_commit_started
            )
        notify(progress, 1.0)
        return key

    def _publish_computed_result(
        self, output, provenance, source_id, job_id, cancelled, on_commit_started
    ):
        from lineament_core.science.hillshade import Cancelled

        digest = provenance["output_checksum"]
        with self._access() as (db, before, project):
            if not _supports_result(project["schema_version"], provenance):
                raise ProjectError("Vector results require explicit project migration")
            current = self._find_asset(project, source_id)
            validate_provenance(
                provenance,
                source_id=source_id,
                output_checksum=digest,
                bound_asset=current,
            )

            def check_before_intent():
                if cancelled():
                    raise Cancelled()
                self._verify_source(current, cancelled=cancelled)
                self.checkpoint("before_commit_boundary")
                check_cancelled(cancelled)
                on_commit_started()

            key = str(uuid4())
            self._publish(
                db,
                before,
                project,
                source=output,
                uri=f"results/{key}{result_suffix(provenance)}",
                expected=digest,
                validator=lambda path: _validate_result_file(path, provenance),
                before_intent=check_before_intent,
                cancelled=cancelled,
                result=dict(
                    id=key,
                    source_id=source_id,
                    job_id=job_id,
                    provenance=provenance,
                ),
            )
        return key

    @staticmethod
    def _find_asset(project, source_id):
        for asset in project["assets"]:
            if asset["asset_id"] == source_id:
                return asset
        raise ProjectError("Unknown source asset")

    def _verify_source(self, asset, *, cancelled=lambda: False):
        path = self._asset_path(asset)
        require_self_contained(path)
        if digest_file(path, cancelled) != asset["checksum"]:
            raise ProjectError("Source content changed during processing")
        require_self_contained(path)
