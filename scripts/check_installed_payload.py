"""Compare a fresh Inno installation to the verified portable input, before use."""

import hashlib
import re
import stat
import sys
from pathlib import Path


def _inventory(root):
    paths = {}
    pending = [root]
    while pending:
        path = pending.pop()
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError(f"Unexpected link in payload: {path}")
        if stat.S_ISDIR(info.st_mode):
            pending.extend(path.iterdir())
            continue
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"Unexpected entry in payload: {path}")
        name = path.relative_to(root).as_posix()
        with path.open("rb") as stream:
            paths[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    if len(paths) != len({name.casefold() for name in paths}):
        raise ValueError("Ambiguous Windows file names")
    return paths


def verify_installation(portable, installed):
    expected = _inventory(portable)
    if not {"LineamentStudio.exe", "BUILD.json", "SHA256SUMS"} <= expected.keys():
        raise ValueError("Incomplete portable package")
    sums = "".join(
        f"{digest}  {name}\n"
        for name, digest in sorted(expected.items())
        if name != "SHA256SUMS"
    )
    if hashlib.sha256(sums.encode()).hexdigest() != expected["SHA256SUMS"]:
        raise ValueError("Portable manifest does not match contents")

    actual = _inventory(installed)
    extra = actual.keys() - expected.keys()
    uninstallers = [name for name in extra if re.fullmatch(r"unins[0-9]{3}\.exe", name)]
    if len(uninstallers) != 1:
        raise ValueError("Expected one generated Inno uninstaller")
    stem = Path(uninstallers[0]).stem
    log = stem + ".dat"
    if log not in extra:
        raise ValueError("Missing matching Inno uninstall log")
    empty = hashlib.sha256(b"").hexdigest()
    if empty in (actual[uninstallers[0]], actual[log]):
        raise ValueError("Empty Inno uninstaller or uninstall log")
    if extra - {stem + suffix for suffix in (".exe", ".dat", ".msg")}:
        raise ValueError("Unexpected installed files")
    for name, digest in expected.items():
        if actual.get(name) != digest:
            raise ValueError(f"Installed file missing or changed: {name}")
    return len(expected)


if __name__ == "__main__":
    print(verify_installation(Path(sys.argv[1]), Path(sys.argv[2])))
