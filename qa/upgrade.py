"""Run in separate interpreters with explicitly selected release sources."""
import hashlib
import json
import shutil
import sys
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

mode = sys.argv[1]
here = Path.cwd()
old = here / "beta1"
new = here / "candidate"
tree = old if mode in ("create", "refuse") else new
sys.path[:0] = [str(tree / "src"), str(tree)]
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data import project

assert Path(project.__file__).resolve().is_relative_to(tree / "src")
assert __debug__
source = here / "legacy"
dest = here / "Проверка 2.3"
root = dest / "project"


def inventory(folder):
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*")) if p.is_file()
    }


if mode == "create":
    from scripts.qa_training_project import training_project
    from lineament_core.infrastructure.data.ml_dataset import export_trained_forest

    source.mkdir()
    with training_project(source) as (app, _, result, review, snapshot, dataset):
        export_trained_forest(app, dataset, snapshot, source / "forest.zip")
        for version in ("2.0", "2.1"):
            assert app.snapshot()["format_version"] == version
            app.migrate(confirmed=True)
        assert app.snapshot()["format_version"] == "2.2"
        assert str(app.snapshot()["schema_version"]) == "5"
        assert len(review.decisions) == 7
    shutil.copytree(source, dest)
    print("Beta.1 generated, schema 5, seven decisions")
elif mode == "upgrade":
    from lineament_core.infrastructure.data.artifact_catalog import (
        catalog_entries, model_provenance, register_model, register_review_history,
    )
    from lineament_core.infrastructure.data.dataset_export import export_dataset

    original = inventory(source)
    with closing(Project.open(root)) as app:
        state = app.snapshot()
        assert state["format_version"] == "2.2"
        assert inventory(dest) == original
        backup = app.migrate(confirmed=True)
        assert (backup / "project.lspx").read_bytes() == (source / "project/project.lspx").read_bytes()
        assert (backup / "project.sqlite").is_file()
        assert app.snapshot()["format_version"] == "2.3"
        assert str(app.snapshot()["schema_version"]) == "6"
        checksum = register_review_history(app, dest / "snapshot.json")
        key = register_model(app, dest / "forest.zip", dest / "dataset.zip")
    with closing(Project.open(root)) as reopened:
        current = reopened.snapshot()
        for field in ("assets", "results", "project_id"):
            assert current[field] == state[field]
        rows = catalog_entries(reopened, "review")
        assert sorted(row[1] for row in rows) == list(range(1, 8))
        assert len(catalog_entries(reopened, "model")) == 1
        report = model_provenance(reopened, key)
        assert report["annotation_snapshot_checksum"] == checksum
        assert report["annotation_set_revision"] == 7
        assert report["method"] == "opencv-random-forest"
        assert (root / f"experiments/{key}.zip").read_bytes() == (source / "forest.zip").read_bytes()
        output = dest / "revision-6.zip"
        export_dataset(reopened, None, output, catalog_revision=(rows[0][0], 6),
                       size=8, stride=8, ratios=(60, 20, 20))
        with ZipFile(output) as package:
            info = json.loads(package.read("manifest.json"))
            assert info["annotation_set_revision"] == 6
            assert info["annotation_snapshot_checksum"] == next(r[3] for r in rows if r[1] == 6)
    assert inventory(source) == original
    print("Explicit upgrade, verified backup, preserved assets/results, model 7, export 6 passed")
elif mode == "refuse":
    from lineament_core.infrastructure.data.manifest import ProjectError

    before = inventory(dest)
    try:
        Project.open(root)
    except ProjectError as err:
        assert "Unsupported" in str(err), err
    else:
        raise AssertionError("Beta.1 accepted the newer catalog")
    assert inventory(dest) == before
    print("Beta.1 refused 2.3 without writes")
    shutil.copyfile("qa/owner-acceptance.md", source / "README.md")
    hashes = inventory(source)
    (source / "SHA256SUMS").write_text("".join(f"{h}  {p}\n" for p, h in hashes.items()), encoding="utf-8")
    shutil.make_archive("Lineament-Beta1-Upgrade-Fixture", "zip", source)
else:
    raise ValueError(mode)
