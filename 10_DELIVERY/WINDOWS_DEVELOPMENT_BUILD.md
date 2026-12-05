# Windows x64 development build

This is an internal PyInstaller Onedir candidate, not Lineament Studio V1.0.
The build workflow publishes `LineamentStudio-Windows-x64-development-<SHA>`
only after the Windows runner passes the targeted tests, copied-bundle Worker
smoke, bundled Qt Controller project create/copy-import/Hillshade/Slope/reopen
and map preview checks, and bundled `proj.db` inventory. Its companion evidence artifact has
JUnit, SHA-256 of `LineamentStudio.exe`, and a bundle file inventory.

## Run

Download and extract the entire artifact into a writable directory. Run
`LineamentStudio.exe` from that directory. The first development build uses
the console subsystem because the same executable also hosts the JSONL Core
Worker. The console window is expected. The app uses no QGIS installation or
network connection for its project and local raster operations. Keep the
entire Onedir directory together when moving the build.

Use **New project** to create a folder containing `project.lspx`, **Import
DEM** to choose a GeoTIFF and Reference or Copy, then select Hillshade or
Slope in the Processing panel. Results appear in the project layer tree and
map preview after Worker completion. Close and reopen the project by selecting
its `project.lspx` file. Unicode paths and offline operation require separate
target-machine verification beyond the CI runner.

## Scope and limits

The GitHub `windows-latest` runner is not evidence of a clean Windows 10
machine. The automated Qt smoke runs offscreen and checks nonempty map previews;
it does not validate rendering or interaction visually on a native display.
Large DEM latency, memory, native license notices, signature, installer,
Windows 10 clean-machine acceptance, and OQ-29 remain open. Do not publish
this artifact as a release or claim Windows 10 compatibility from CI alone.

## Portable archive

The portable option packages the already-built Onedir tree with fixed ZIP
timestamps. The developer build workflow checks the whole ZIP SHA-256,
extracts it into a new temporary directory and probes Worker Wire 1.0.
The archive includes build SHA and lockfile digest, SHA-256 for bundled
files, Python distribution license declarations, and a CycloneDX SBOM
with declared Python distributions and the exact DLL, PYD, EXE and
PROJ database files. Each file entry uses the SHA-256 from the archive
byte stream. Windows adds the version string where the binary reports
one. File names and version strings alone do not identify statically
linked transitive components or establish redistribution rights.

The build copies supplied notice texts from the installed runtime wheels
and the CPython notice when available. `THIRD_PARTY_NOTICES/NOTICE_INDEX.json`
records exact file hashes and distributions lacking supplied notices.
Portable ZIPs checksum those files alongside the runtime. Installer
packaging includes the same notice directory when built from this tree.
Complete Qt/native attribution and redistribution verification remain
release gates.

`START_RU.txt` describes portable startup and recovery. The portable ZIP
development profile leaves the installer, full native license notice
inventory, signing, and testing on clean Windows 10 under release gates.

The Installer option compiles the verified portable tree with the approved
Inno Setup family. The development workflow records the exact compiler
version and SHA-256. It checks a per-user silent install into a Unicode
path, the installed Worker handshake, silent uninstall and preservation
of user-owned files. The development installer is unsigned and does not
claim a clean Windows 10 upgrade result.
