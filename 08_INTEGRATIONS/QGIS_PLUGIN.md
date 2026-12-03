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

## Local SINGLE bridge development profile

The first provider runs the existing bounded SINGLE Canny/Hough profile
against a local projected GeoTIFF and publishes a new native GeoPackage.
The QGIS plugin calls a versioned launcher operation in the selected
standalone runtime. The launcher creates an isolated short-lived project
so the same JSONL Worker handles validation, execution, progress and
cancellation. It publishes only a completed, verified self-contained
result. The plugin and QGIS do not import the Core or PySide6 modules.
The bounded detection and NoData restrictions of Canny 1.0 remain.
The current input cap is one million source cells and 256 MiB.
The development test checks a clean-profile Linux QGIS with a separate
CPython runtime. Windows LTR selection, Ensemble and GeoTIFF Processing
outputs remain to be verified under OQ-02.

For a development installation, ZIP the `integrations/qgis/lineament_studio`
folder and use **Install from ZIP**. Set the algorithm's Runtime parameter
to `LineamentStudio.exe` or configure `LINEAMENT_STUDIO_RUNTIME` before
starting QGIS. Select an eligible GeoTIFF and a new GeoPackage path.
`scripts/smoke_qgis_adapter.py` exercises provider enablement, help,
version handshake and `qgis_process run` with a fresh profile. On Windows,
pass the selected development bundle with `--runtime`.
