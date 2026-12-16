"""Probe the actual 2.2 reader against committed and interrupted 2.3 projects."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from lineament_core.infrastructure.data.project import Project

PROBE = """
from contextlib import closing
from pathlib import Path
import sys
from lineament_core.infrastructure.data.project import Project

assert Path(sys.modules[Project.__module__].__file__).is_relative_to(Path(sys.argv[2]))
root = Path(sys.argv[1])
expected = tuple(sys.argv[3:])
with closing(Project(root)) as project:
    for operation, message in zip(
        (lambda: Project.open(root), lambda: project.save(default_profiles={}),
         lambda: project.migrate(confirmed=True)),
        expected, strict=True
    ):
        try:
            operation()
        except ValueError as error:
            assert message in str(error), str(error)
        else:
            raise AssertionError("Predecessor accepted incompatible catalog state")
"""


def fingerprints(root):
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in root.rglob("*")
        if path.is_file() and path.name != ".project.lock"
    }


def exercise(predecessor):
    outcomes = {}
    unsupported = "Unsupported project format or catalog schema"
    interrupted = "Explicit migration resume required"
    with TemporaryDirectory(prefix="lineament-catalog-predecessor-") as directory:
        for phase in (
            "committed",
            "migration_intent",
            "migration_catalog_committed",
            "migration_manifest_replaced",
        ):
            root = Path(directory) / phase
            with closing(Project.create(root)) as project:
                project.migrate(confirmed=True)
                project.migrate(confirmed=True)

                def checkpoint(value):
                    if value == phase:
                        raise InterruptedError(value)

                project.checkpoint = checkpoint
                try:
                    project.migrate(confirmed=True)
                except InterruptedError as error:
                    assert str(error) == phase
                    assert phase != "committed"
                else:
                    assert phase == "committed"
            before = fingerprints(root)
            rejection = unsupported if phase == "committed" else interrupted
            subprocess.run(
                [
                    sys.executable,
                    "-c",
                    PROBE,
                    str(root),
                    str(predecessor),
                    rejection,
                    rejection,
                    unsupported,
                ],
                cwd=directory,
                env={**os.environ, "PYTHONPATH": str(predecessor)},
                check=True,
                timeout=60,
            )
            assert fingerprints(root) == before
            outcomes[phase] = "open/save/resume refused; bytes unchanged"
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("predecessor", type=Path)
    parser.add_argument("evidence", type=Path)
    options = parser.parse_args()
    evidence = exercise(options.predecessor.resolve(strict=True))
    options.evidence.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
