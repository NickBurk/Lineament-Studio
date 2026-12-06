# OSM Integration

## Режимы
Online query через доступный сервис; offline import из PBF; импорт GeoPackage/GeoJSON.

## Категории
roads; railways; buildings; waterways/linear infrastructure при релевантности; power lines; пользовательские категории.

## Использование
OSM — контекстный слой для интерпретации и QA. Совпадение кандидата с дорогой или сооружением не является автоматическим основанием для удаления. Фильтр должен быть объяснимым и обратимым.

## Метаданные
Дата загрузки, источник, запрос/фильтр, версия локального файла и условия лицензии/атрибуции, если доступны.

## Ограничения
Соблюдать условия выбранного сервиса, rate limits и атрибуцию OpenStreetMap. Не использовать публичный endpoint для массовой загрузки без проверки его политики.

## Bounded local context profile

The first offline profile imports an RFC 7946 OpenStreetMap GeoJSON
FeatureCollection. Users declare the source and acquisition date and
select road, rail, waterway, power or building tags. It opens only
finite WGS84 line and polygon geometries with bounded counts and byte
sizes. Polygon outlines display as context. The normalized overlay
records source bytes checksum, date, import time, selected categories,
ODbL attribution and retained feature/segment counts. It writes a new
GeoJSON without altering the input or project results. Open a generated
overlay with a project to display it in that project's reference grid.
The file stays external until the contextual-layer catalog contract is
approved. This profile does not query an online service or read raw PBF.


## GeoPackage input

The offline Worker also accepts a standalone GeoPackage up to 16 MiB.
Choose one explicitly named spatial layer if multiple layers are present.
A single spatial layer can be detected automatically. The source must have
a geographic or projected CRS and no SQLite journal, WAL or SHM sidecar.
The Worker copies and hashes the original file, rejects observable changes
during the copy, and uses the bundled GDAL GeoJSON driver to transform the
selected geometry to RFC 7946 longitude and latitude. PROJ network access
is disabled during conversion. Coordinate output precision is nine decimal
places. Category tags come from the original layer's highway, railway,
waterway, power and building columns; other properties are excluded.

The overlay records the original GeoPackage checksum, layer name, date,
attribution and filtered counts. It reopens in the same Desktop workflow.
New GeoPackage-derived overlays use provenance version 2. Existing
GeoJSON-derived version 1 overlays and jobs remain supported. The source
and project remain unchanged. PBF, online queries and contextual-layer
catalog integration remain separate.
