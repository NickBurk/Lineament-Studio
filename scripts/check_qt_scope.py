"""Check Qt dependencies and trim optional plugins and staged test inputs."""

import stat
from pathlib import Path

# QPdfWriter lives in QtGui. The PDF input plugin and the Qt on-screen
# keyboard are optional plugin roots pulled in by the platform hooks.
OPTIONAL = {
    "qt6virtualkeyboard.dll",
    "qtvirtualkeyboardplugin.dll",
    "qt6pdf.dll",
    "qpdf.dll",
}
BLOCKED = (
    "qt6charts",
    "qt6datavisualization",
    "qt6graphs",
    "qt6quick3d",
    "qt6webengine",
)
REQUIRED = {
    "qt6core.dll",
    "qt6gui.dll",
    "qt6widgets.dll",
    "qwindows.dll",
    "qoffscreen.dll",
}

# PyInstaller collects these third-party test inputs as data. They include
# sample GIS layers and OpenML fixtures outside the runtime distribution.
TEST_TREES = ("_internal/pyogrio/tests", "_internal/sklearn/datasets/tests")
TEST_SUFFIXES = {
    ".cpg",
    ".dbf",
    ".gpkg",
    ".gz",
    ".md",
    ".parquet",
    ".pbf",
    ".prj",
    ".py",
    ".shp",
    ".shx",
    ".txt",
}


def _test_inputs(root):
    for tree in TEST_TREES:
        folder = root
        for part in Path(tree).parts:
            folder /= part
            try:
                info = folder.lstat()
            except FileNotFoundError:
                break
            if not stat.S_ISDIR(info.st_mode) or _reparse(info):
                raise ValueError(f"Unexpected test directory in bundle: {folder}")
        else:
            pending = [folder]
            while pending:
                for path in pending.pop().iterdir():
                    info = path.lstat()
                    if _reparse(info):
                        raise ValueError(f"Unexpected link in bundle: {path}")
                    if stat.S_ISDIR(info.st_mode):
                        pending.append(path)
                    elif (
                        stat.S_ISREG(info.st_mode)
                        and path.suffix.casefold() in TEST_SUFFIXES
                        and not path.stem.casefold().startswith(
                            ("license", "notice", "copying")
                        )
                    ):
                        yield path
                    else:
                        raise ValueError(f"Unexpected test payload in bundle: {path}")


def _reparse(info):
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def imports(path):
    import pefile

    tables = ("IMAGE_DIRECTORY_ENTRY_IMPORT", "IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT")
    with pefile.PE(str(path), fast_load=True) as image:
        image.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY[k] for k in tables]
        )
        for table in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
            for entry in getattr(image, table, []):
                yield entry.dll.decode("ascii").casefold()


def plan(root, dependencies=imports):
    test_inputs = set(_test_inputs(root))
    files = [
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.casefold() in {".dll", ".exe", ".pyd"}
    ]
    excluded = set()
    for path in files:
        name = path.name.casefold()
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"Unexpected link in bundle: {path}")
        if name.startswith(BLOCKED):
            raise ValueError(f"Unexpected Qt module needs review: {path}")
        if name in OPTIONAL:
            if "pyside6" not in {
                part.casefold() for part in path.relative_to(root).parts
            }:
                raise ValueError(f"Unexpected optional module outside PySide6: {path}")
            excluded.add(path)
    retained = set(files) - excluded
    missing = REQUIRED - {path.name.casefold() for path in retained}
    if missing:
        raise ValueError(f"Missing Qt runtime files: {sorted(missing)}")
    for path in sorted(retained):
        conflict = OPTIONAL.intersection(dependencies(path))
        if conflict:
            raise ValueError(
                f"{path} imports excluded Qt components: {sorted(conflict)}"
            )
    return sorted(excluded | test_inputs)


if __name__ == "__main__":
    bundle = Path("dist/LineamentStudio")
    if bundle.is_symlink() or bundle.resolve() != Path.cwd() / bundle:
        raise ValueError("Expected a fresh local PyInstaller tree")
    for optional in plan(bundle):
        print("Exclude", optional)
        optional.unlink()
