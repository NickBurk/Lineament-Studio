import os
import subprocess
import sys
import tempfile
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from runpy import run_path

fixture = run_path("tests/data/test_guarded_project.py")["create_fixture"]
from lineament_core.infrastructure.data.project import Project
from lineament_core.wire import encode_command

old_path = str(Path(sys.argv[1]).resolve())
old_executable = Path(sys.argv[2]).resolve()


def verify_frozen_worker(root, request):
    completed = subprocess.run(
        [str(old_executable), "--worker", str(root)],
        input=encode_command(request), capture_output=True, timeout=120, check=False,
    )
    assert completed.returncode == 2, (completed.returncode, completed.stderr)

def snapshot(root):
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}
for phase in (None, "migration_intent", "migration_catalog_committed", "migration_manifest_replaced"):
    with tempfile.TemporaryDirectory() as tmp:
        root, _, job = fixture(Path(tmp))
        with closing(Project.open(root)) as p:
            p.migrate(confirmed=True)
        def interrupt(point):
            if point == phase:
                raise RuntimeError(point)
        with closing(Project.open(root, checkpoint=interrupt)) as p:
            try:
                p.migrate(confirmed=True)
            except RuntimeError as err:
                assert str(err) == phase
        original = snapshot(root)
        subprocess.run(
            [sys.executable, "-c", """
from pathlib import Path
import sys
from lineament_core.infrastructure.data.project import Project, ProjectError
root = Path(sys.argv[1])
operations = (lambda: Project.open(root),
              lambda: Project(root).save(default_profiles={}),
              lambda: Project(root).migrate(confirmed=True))
if (root / ".migration-intent").exists():
    operations += (
              lambda: Project(root).abort_unstarted_migration(confirmed=True),)
for op in operations:
    try:
        op()
    except ProjectError:
        pass
    else:
        raise AssertionError('predecessor unexpectedly accepted operation')
""", str(root)],
            check=True, env={**os.environ, "PYTHONPATH": old_path}, cwd=tmp
        )
        verify_frozen_worker(root, job)
        assert snapshot(root) == original
        print(phase or "committed", "old operations rejected, identical bytes")

from dataclasses import replace
from lineament_core.infrastructure.data.exchange_jobs import GLOBAL_DETECTION_RESULT
from lineament_core.wire import encode_command

with tempfile.TemporaryDirectory() as tmp:
    root, source, job = fixture(Path(tmp))
    with closing(Project.open(root)) as p:
        p.migrate(confirmed=True)
        p.migrate(confirmed=True)
    params = dict(
        band=1, tile=32, canny=dict(sigma=1, low=20, high=80),
        hough=dict(angle_count=36, rho_step=1.0, min_votes=20, max_peaks=32,
                   max_votes=200_000, max_support_work=200_000, max_segments=64,
                   max_step_m=7.0, min_length_m=20.0, duplicate_tolerance_m=3.0),
    )
    def prepared(phase):
        if phase == "prepared_committed":
            raise RuntimeError(phase)
    with closing(Project.open(root, checkpoint=prepared)) as p:
        try:
            p.register_global_detection(source_id=source, job_id=str(job.id), **params)
        except RuntimeError as err:
            assert str(err) == "prepared_committed"
        else:
            raise AssertionError("fault not reached")
    original = snapshot(root)
    subprocess.run(
        [sys.executable, "-c", """
from pathlib import Path
import sys
from lineament_core.infrastructure.data.project import Project, ProjectError
from lineament_core.lifecycle import ExitCode
from lineament_core.worker import serve
root = Path(sys.argv[1])
try:
    Project.open(root)
except ProjectError:
    pass
else:
    raise AssertionError('predecessor recovered a future result')
assert serve(root, sys.stdin.buffer, sys.stdout.buffer) == ExitCode.INVALID_REQUEST
""", str(root)],
        check=True, input=encode_command(replace(
            job, algorithm=GLOBAL_DETECTION_RESULT.algorithm, parameters=params)),
        env={**os.environ, "PYTHONPATH": old_path}, cwd=tmp
    )
    verify_frozen_worker(root, job)
    verify_frozen_worker(root, replace(job, algorithm=GLOBAL_DETECTION_RESULT.algorithm, parameters=params))
    assert snapshot(root) == original
    print("prepared_committed old open and Worker rejected, identical bytes")
