"""Package an audited development Onedir tree as a Windows x64 portable ZIP."""

import argparse
import hashlib
import json
import os
import re
import stat
import struct
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from urllib.parse import quote
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

_BUILD_DIR = "LineamentStudio"
_REQUIRED = {
    "numpy",
    "rasterio",
    "pyside6",
    "pyside6-addons",
    "pyside6-essentials",
    "shiboken6",
    "opencv-contrib-python-headless",
    "pyogrio",
}
_SECRET_NAME = re.compile(
    r"^(?:\.env(?:\..*)?|id_(?:rsa|ed25519)|credentials(?:\..*)?|token\.json)$", re.I
)
_RESERVED = {
    "build.json",
    "sbom.cdx.json",
    "licenses.json",
    "sha256sums",
    "start_ru.txt",
    "user_guide_ru.md",
}


def _windows_x64(exe):
    with exe.open("rb") as stream:
        if stream.read(2) != b"MZ":
            return False
        stream.seek(60)
        pointer = stream.read(4)
        if len(pointer) != 4:
            return False
        stream.seek(struct.unpack("<I", pointer)[0])
        return stream.read(6) == b"PE\0\0\x64\x86"


def _bundle_files(root):
    paths = []
    seen = set()
    for path in sorted(
        root.rglob("*"), key=lambda item: item.relative_to(root).as_posix().casefold()
    ):
        relative = path.relative_to(root)
        if relative.parts[0].casefold() in _RESERVED:
            raise ValueError(
                f"Bundle conflicts with a portable metadata file: {relative}"
            )
        info = path.lstat()
        if path.is_symlink() or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError(f"Portable bundle may not include a link: {relative}")
        if any(
            PureWindowsPath(part).is_reserved()
            or part.endswith((" ", "."))
            or re.search(r'[<>:"\\|?*\x00-\x1f]', part)
            or _SECRET_NAME.fullmatch(part)
            for part in relative.parts
        ):
            raise ValueError(f"Unsafe name in portable bundle: {relative}")
        folded = relative.as_posix().casefold()
        if folded in seen:
            raise ValueError(f"Windows path collision in portable bundle: {relative}")
        seen.add(folded)
        if stat.S_ISREG(info.st_mode):
            paths.append(path)
        elif not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Portable bundle contains a special file: {relative}")
    if not any(path.name.casefold() == "proj.db" for path in paths):
        raise ValueError("Portable bundle requires the packaged PROJ database")
    if not any(path.name.casefold() == "python311.dll" for path in paths):
        raise ValueError("Portable bundle requires the packaged CPython 3.11 runtime")
    return paths


def _entry(name):
    item = ZipInfo(f"{_BUILD_DIR}/{name}", date_time=(1980, 1, 1, 0, 0, 0))
    item.compress_type = ZIP_DEFLATED
    item.external_attr = (stat.S_IFREG | 0o644) << 16
    return item


def _json(value):
    return (
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False
        ).encode("utf-8")
        + b"\n"
    )


def _native_file(relative):
    path = PureWindowsPath(relative)
    return (
        path.suffix.casefold() in {".dll", ".exe", ".pyd"}
        or path.name.casefold() == "proj.db"
    )


def _bom(inventory, commit, version, native_digests, native_versions):
    components = []
    seen = set()
    for item in inventory:
        name, installed = item["name"], item["version"]
        if (
            type(name) is not str
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name)
            or name in seen
            or type(installed) is not str
            or not re.fullmatch(r"[A-Za-z0-9.!+_-]+", installed)
        ):
            raise ValueError("Invalid runtime distribution inventory")
        seen.add(name)
        component = {
            "type": "library",
            "name": name,
            "version": installed,
            "bom-ref": f"pkg:pypi/{name}@{installed}",
            "purl": f"pkg:pypi/{name}@{installed}",
        }
        license_name = item.get("license")
        if type(license_name) is str and license_name != "UNDECLARED":
            component["licenses"] = [{"license": {"name": license_name}}]
        components.append(component)
    if not _REQUIRED <= seen:
        raise ValueError("Runtime inventory lacks required distributions")
    if native_versions is not None and (
        not isinstance(native_versions, dict)
        or set(native_versions) != set(native_digests)
        or any(type(value) is not str for value in native_versions.values())
    ):
        raise ValueError(
            "Windows version inventory does not match packaged native files"
        )
    for relative, digest in sorted(native_digests.items()):
        component = {
            "type": "file",
            "name": relative,
            "bom-ref": f"bundle-file:{quote(relative)}",
            "hashes": [{"alg": "SHA-256", "content": digest}],
        }
        file_version = (native_versions or {}).get(relative, "").strip()
        if file_version:
            component["version"] = file_version
        components.append(component)
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {
            "component": {
                "type": "application",
                "name": "Lineament Studio",
                "version": version,
                "bom-ref": f"lineament-studio@{commit}",
            },
            "properties": [
                {"name": "lineament:commit", "value": commit},
                {
                    "name": "lineament:scope",
                    "value": "declared-python-distributions-and-packaged-native-files",
                },
            ],
        },
        "components": sorted(components, key=lambda row: row["name"]),
    }


def create_portable(
    bundle, destination, *, inventory, lockfile, commit, version, native_versions=None
):
    if not re.fullmatch(r"[a-f0-9]{40}", commit) or not re.fullmatch(
        r"[0-9]+\.[0-9]+\.[0-9]+", version
    ):
        raise ValueError("Record a full Git commit and package version")
    bundle = Path(bundle)
    destination = Path(destination)
    if (
        bundle.is_symlink()
        or not bundle.is_dir()
        or getattr(bundle.lstat(), "st_file_attributes", 0) & 0x400
    ):
        raise ValueError("Select the copied Onedir bundle directory")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if destination.resolve().is_relative_to(bundle.resolve()):
        raise ValueError("Portable output must be outside the input bundle")
    paths = _bundle_files(bundle)
    executable = bundle / "LineamentStudio.exe"
    if executable not in paths or not _windows_x64(executable):
        raise ValueError("Portable build requires a Windows x64 LineamentStudio.exe")
    with Path(lockfile).open("rb") as stream:
        lock_digest = hashlib.file_digest(stream, "sha256").hexdigest()
    name = f"LineamentStudio-Windows-x64-development-{commit[:12]}.zip"
    with TemporaryDirectory(dir=destination.parent) as temp:
        staging = Path(temp) / "publish"
        staging.mkdir()
        target = staging / name
        sums = {}
        with ZipFile(target, "x", ZIP_DEFLATED, compresslevel=6) as archive:
            for path in paths:
                relative = path.relative_to(bundle).as_posix()
                digest = hashlib.sha256()
                with (
                    path.open("rb") as source,
                    archive.open(_entry(relative), "w", force_zip64=True) as entry,
                ):
                    for part in iter(lambda: source.read(1024 * 1024), b""):
                        entry.write(part)
                        digest.update(part)
                sums[relative] = digest.hexdigest()
            bom = _bom(
                inventory,
                commit,
                version,
                {
                    relative: digest
                    for relative, digest in sums.items()
                    if _native_file(relative)
                },
                native_versions,
            )
            metadata = {
                "BUILD.json": _json(
                    {
                        "commit": commit,
                        "version": version,
                        "profile": "development",
                        "uv_lock_sha256": lock_digest,
                        "architecture": "windows-x64",
                    }
                ),
                "SBOM.cdx.json": _json(bom),
                "LICENSES.json": _json(sorted(inventory, key=lambda row: row["name"])),
                "USER_GUIDE_RU.md": (
                    Path(__file__).resolve().parents[1]
                    / "10_DELIVERY"
                    / "USER_GUIDE_RU.md"
                ).read_bytes(),
                "START_RU.txt": (
                    "Откройте USER_GUIDE_RU.md в текстовом редакторе для ознакомления.\n"
                    "Распакуйте весь архив в новую папку. Запустите LineamentStudio.exe.\n"
                    "Храните проекты и DEM вне папки программы. Для отката восстановите предыдущую сборку\n"
                    "в отдельной папке и используйте совместимую ручную резервную копию проекта.\n"
                    "Это сборка для разработки. Проверка чистой Windows 10 и полные native notices\n"
                    "остаются условиями выпуска.\n"
                ).encode("utf-8"),
            }
            for relative, content in metadata.items():
                archive.writestr(_entry(relative), content)
                sums[relative] = hashlib.sha256(content).hexdigest()
            manifest = "".join(
                f"{digest}  {path}\n" for path, digest in sorted(sums.items())
            )
            archive.writestr(_entry("SHA256SUMS"), manifest.encode("utf-8"))
        with target.open("rb") as source:
            archive_digest = hashlib.file_digest(source, "sha256").hexdigest()
        (staging / (name + ".sha256")).write_text(
            f"{archive_digest}  {name}\n", encoding="ascii"
        )
        destination.mkdir()
        created = []
        try:
            for artifact in staging.iterdir():
                published = destination / artifact.name
                os.link(artifact, published)
                created.append(published)
        except OSError:
            for published in created:
                published.unlink()
            if not any(destination.iterdir()):
                destination.rmdir()
            raise
    return destination / name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument("--licenses", type=Path, required=True)
    parser.add_argument("--lockfile", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--native-versions", type=Path)
    args = parser.parse_args()
    inventory = json.loads(args.licenses.read_text(encoding="utf-8-sig"))
    native_versions = (
        json.loads(args.native_versions.read_text(encoding="utf-8-sig"))
        if args.native_versions is not None
        else None
    )
    print(
        create_portable(
            args.bundle,
            args.destination,
            inventory=inventory,
            lockfile=args.lockfile,
            commit=args.commit,
            version=args.version,
            native_versions=native_versions,
        )
    )


if __name__ == "__main__":
    main()
