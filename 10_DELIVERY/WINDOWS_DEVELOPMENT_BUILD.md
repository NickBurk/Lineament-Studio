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

## Candidate patched CPython build

Windows development packaging selects uv-managed CPython 3.11.18 in
the existing 3.11 runtime contract. The setup-python interpreter
bootstraps the pinned uv CLI. The build, tests and smoke use the
managed runtime. The copied-bundle smoke compares the interpreter
reported by the EXE with the build interpreter. The evidence archive
records the build platform, CPython, OpenSSL and SQLite versions.

The preceding frozen build reported CPython 3.11.9, the last CPython
3.11 release that provides python.org Windows installers. The native
inventory also measured OpenSSL 3.4.1 in the Rasterio 1.4.4 wheel and
OpenSSL 3.6.2 in the Pyogrio wheel. OpenSSL ended public support for
both branches on 1 November 2026. A CPython patch update leaves those
independently bundled libraries in place. Qualify supported native
dependencies before the public release.

- [CPython 3.11.18 release](https://www.python.org/downloads/release/python-31118/)
- [OpenSSL 3.4 and 3.6 end of life](https://mirror.openssl-library.org/post/2026-11-01-eol34-36/)
- [Windows inventory for the preceding candidate](https://github.com/NickBurk/Lineament-Studio/actions/runs/47552590807/artifacts/15946813962)

## Qualified TLS development profile

Select `qualified_tls` when dispatching Windows Development Build to produce
the checksum-pinned profile. For an exact integration commit, create a
`feature/build-windows-beta-<short SHA>` ref pointing directly at the
accepted commit. Its push runs the qualified profile at that SHA, with
no build-trigger commit on top. The workflow verifies the CPython archive and
both GIS wheels against `packaging/windows-qualified-runtime.json`. It
then verifies the six frozen TLS libraries, including both GIS copies,
against OpenSSL 3.5.10. The bundle records the input manifest in
`QUALIFIED_RUNTIME.json`. The build evidence also records paths, versions
and SHA-256 digests of the frozen TLS libraries. The qualified bundle
includes the exact OpenSSL 3.5.10 Apache-2.0 license in its indexed notices.

Original qualification artifacts are retained for seven days. The qualified build fails if
either artifact is unavailable or its checksum changes. A refresh requires
qualification and review of the new binary digests. The wheel recipe
rebuilds the same pinned source inputs. Independent builds can produce
different byte sequences. The qualified profile produces development
artifacts and still requires clean-machine acceptance for release.

- [Pinned wheel build and source recipe](https://github.com/NickBurk/Lineament-Studio/actions/runs/49203292163)
- [Combined Windows qualification](https://github.com/NickBurk/Lineament-Studio/actions/runs/49276113021)

- [OpenSSL 3.5.10 upstream license](https://github.com/openssl/openssl/blob/938b2b47eb2a7c2d12fd0f23aa14b560249883ca/LICENSE.txt)

## Private input preservation

The internal Windows builder can invoke this same workflow from the private
dependency repository. Its caller pins the workflow revision and the full
reviewed application commit. The caller grants read access to contents and
Actions only. No personal token or inherited secrets are required. The checkout
of the application and the separate private input checkout both disable
credential persistence. The private path uses the original wheel bytes pinned
to commit `d67e126b21d5c6a56c62366ad97011bbbd570acd`, checks the exact two filenames
and SHA-256 values against the application manifest, and fails before install on
a mismatch. It never falls back to a newly built wheel. Output names, BUILD.json
and installer evidence identify the application commit. The run belongs to
the private caller. Raw wheels are excluded from upload paths.

The original public qualification path still depends on the temporary
artifacts linked above. After expiry use the private Windows builder.
Do not place private credentials or wheels in a public pull request.
A preserved input remains subject to native license and advisory review.
