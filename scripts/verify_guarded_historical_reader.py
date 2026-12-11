"""Check actual published projects against a supplied predecessor executable."""

import hashlib
import json
import runpy
import subprocess
import sys
import tempfile
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from lineament_core.infrastructure.data.project import Project
from lineament_core.science.detection import DESCRIPTOR
from lineament_core.wire import encode_command


def file_hashes(root):
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file()
    }


def main():
    old = Path(sys.argv[1]).absolute()
    fixture = runpy.run_path("tests/data/test_guarded_project.py")
    report = {}
    with tempfile.TemporaryDirectory(prefix="lineament-совместимость-") as directory:
        sandbox = Path(directory)
        for stage in (
            "committed",
            "migration_catalog_committed",
            "publication_prepared",
        ):
            stage_root = sandbox / stage
            stage_root.mkdir()
            root, source, job = fixture["create_fixture"](stage_root)
            historical_job = replace(
                job,
                id=uuid4(),
                algorithm=DESCRIPTOR.algorithm,
                parameters={**job.parameters, "window": [0, 0, 64, 40]},
            )

            def run_old(request):
                return subprocess.run(
                    [str(old), "--worker", str(root)],
                    input=encode_command(request),
                    capture_output=True,
                    timeout=120,
                    check=False,
                )

            if stage == "committed":
                control = run_old(historical_job)
                assert control.returncode == 0, control.stderr.decode(errors="replace")
                assert b'"completed"' in control.stdout

            def checkpoint(point):
                if (
                    point == stage
                    or stage == "publication_prepared"
                    and point == "prepared_committed"
                ):
                    raise RuntimeError(point)

            with closing(Project.open(root, checkpoint=checkpoint)) as project:
                try:
                    project.migrate(confirmed=True)
                    if stage == "publication_prepared":
                        project.register_result(
                            source_id=source,
                            job_id=str(job.id),
                            detection={**job.parameters, "mixed_validity": True},
                        )
                except RuntimeError as error:
                    assert str(error) == (
                        "migration_catalog_committed"
                        if stage == "migration_catalog_committed"
                        else "prepared_committed"
                    )
                else:
                    assert (
                        stage == "committed" and int(fixture["run_job"](root, job)) == 0
                    )

            before = file_hashes(root)
            outcome = run_old(replace(historical_job, id=uuid4()))
            assert outcome.returncode == 2, (
                stage,
                outcome.returncode,
                outcome.stderr.decode(errors="replace"),
            )
            assert not outcome.stdout and file_hashes(root) == before
            if stage == "migration_catalog_committed":
                Project(root).migrate(confirmed=True)
            with closing(Project.open(root)) as project:
                reopened = project.snapshot()
            assert reopened["schema_version"] == "4"
            assert (
                len(reopened["results"])
                == {
                    "committed": 2,
                    "migration_catalog_committed": 0,
                    "publication_prepared": 1,
                }[stage]
            )
            report[stage] = {
                "historical_exit": outcome.returncode,
                "unchanged_file_count": len(before),
                "current_reader_results": len(reopened["results"]),
            }
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
