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

### Hosted Windows QGIS LTR evidence

QGIS LTR 3.44.15 x64 installed from the checksum-pinned vendor MSI.
The packaged provider ran SINGLE, Hillshade and Ensemble against the
frozen candidate `a0b2b2609dad015038c675c85497d5773a439a2d`. Native
Modeler reopened a saved Hillshade model and wrote GeoTIFF. Native Batch
completed both jobs and produced readable independent outputs. This
covers the hosted LTR profile. Clean Windows release installation and
other release gates are tracked separately.
[QGIS LTR evidence](https://github.com/NickBurk/Lineament-Studio/actions/runs/49184389793/artifacts/16705487093)
