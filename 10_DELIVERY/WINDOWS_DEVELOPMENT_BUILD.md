# Windows x64 development build

This is an internal PyInstaller Onedir candidate, not Lineament Studio V1.0.
The build workflow publishes `LineamentStudio-Windows-x64-development-<SHA>`
only after the Windows runner passes the targeted tests, copied-bundle Worker
smoke, project create/copy-import/Hillshade/Slope/reopen checks, GUI process
startup, and bundled `proj.db` inventory. Its companion evidence artifact has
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
machine. The automated GUI smoke verifies only that the bundled process stays
alive during startup; it does not validate rendering or interaction visually.
Large DEM latency, memory, native license notices, signature, installer,
Windows 10 clean-machine acceptance, and OQ-29 remain open. Do not publish
this artifact as a release or claim Windows 10 compatibility from CI alone.
