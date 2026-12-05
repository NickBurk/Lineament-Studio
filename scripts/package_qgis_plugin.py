"""Package the small QGIS Processing adapter for Install from ZIP."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


PLUGIN_ROOT = (
    Path(__file__).resolve().parents[1] / "integrations" / "qgis" / "lineament_studio"
)
PLUGIN_FILES = ("__init__.py", "metadata.txt", "provider.py", "runtime.py")


def package_plugin(destination: Path) -> None:
    with ZipFile(destination, "x") as archive:
        for name in PLUGIN_FILES:
            entry = ZipInfo(f"{PLUGIN_ROOT.name}/{name}")
            entry.compress_type = ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, (PLUGIN_ROOT / name).read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    package_plugin(parser.parse_args().destination)


if __name__ == "__main__":
    main()
