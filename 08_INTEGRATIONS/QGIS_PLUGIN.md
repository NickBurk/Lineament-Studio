# QGIS Plugin Specification

## Назначение
Доступ к Lineament Core из QGIS Processing Toolbox.

## Обязательные возможности
Processing Provider; Single/Ensemble; DEM input; detector profiles; GPKG/GeoTIFF outputs; Batch Processing; Modeler support; progress; cancellation; Runtime diagnostics.

## Архитектура
Плагин остаётся тонким PyQGIS-адаптером. Он запускает Core Worker как отдельный процесс. Desktop PySide6 GUI не загружается внутрь процесса QGIS.

## Параметры
Названия и типы стабильны для Modeler и Batch. Изменение параметров требует versioning/migration policy.

## Установка
ZIP-плагин плюс совместимый Core Runtime, если он не обнаружен. Плагин объясняет отсутствие Runtime.

## Тесты
Загрузка Provider; запуск из Toolbox; Batch; Modeler; `qgis_process`, если поддерживается выбранной версией; отмена; CRS; ошибки Worker; чистый профиль QGIS.

## Development processing profile

The provider offers three Processing algorithms for a local projected GeoTIFF:

- `lineamentstudio:lineaments` runs the existing bounded SINGLE Canny/Hough
  profile and writes its native candidate GeoPackage.
- `lineamentstudio:hillshade` uses azimuth 315°, altitude 45°, and z-factor
  1 with the DEM's declared vertical units. It writes a masked Float32 GeoTIFF.
- `lineamentstudio:ensemble` runs the existing eight-azimuth, three-scale
  Canny/Hough cohort. Set a positive matching tolerance in metres. The
  GeoPackage preserves the native projected representative geometries,
  run/family/scale support and denominators, ambiguity counts, member
  identifiers, and cohort provenance.
  The source requires at least 96 cells per side and an observed search footprint.

All three use the versioned standalone launcher and the existing JSONL Worker
for validation, progress and cancellation in an isolated project. The common
input cap is one million source cells and 256 MiB. Select a new output file on
a filesystem that supports hard links. QGIS does not load Core, GDAL wheels or
PySide6 from the standalone runtime into its own process. Candidate traces
require independent interpretation.

Build the adapter with
`python scripts/package_qgis_plugin.py lineament_studio.zip`, then use
**Install from ZIP** in QGIS. Set the algorithm's Runtime parameter to
`LineamentStudio.exe` or configure `LINEAMENT_STUDIO_RUNTIME` before starting
QGIS. Use a standalone runtime from the same development version for all three
algorithms. The original SINGLE arguments remain compatible. The package
uses four UTF-8 text files with normalized LF endings, so Git checkout
newline settings do not alter its bytes.

`scripts/smoke_qgis_adapter.py` exercises provider enablement, help, version
handshake, and all three algorithms from the packaged ZIP in a clean Linux
QGIS 3.40.6 profile.
Add `--qgis-python /usr/bin/python3 --qgis-prefix /usr` on that installation
to run a saved/reopened Hillshade model and two rows through the QGIS Batch
Processing dialog. Both outputs must be published before the batch test ends.
Windows QGIS LTR and distribution installation still need acceptance evidence
under OQ-02. For Windows testing, pass the target standalone bundle with
`--runtime` and use the Python environment of the target QGIS installation.

**Detect candidate lineaments with a NoData mask** runs guarded Canny/Hough
1.4.0 on a projected GeoTIFF of at most one million cells. The adapter opens
no existing Lineament Studio project. It produces a new GeoPackage in the
native projected CRS, with source and mask provenance in dataset metadata.
The operation uses the same bounded scientific profile as Desktop.
