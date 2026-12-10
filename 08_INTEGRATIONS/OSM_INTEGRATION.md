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


## PBF input

The offline Worker accepts a small standalone `.osm.pbf` extract up to
16 MiB. It copies and hashes the original file, uses the installed GDAL
OSM driver with fixed category columns, and considers the lines,
multilinestrings and multipolygons layers. Building ways with closed
rings are imported as polygon outlines. Point-only tags and generic
geometry collections are outside this context profile. Before calling GDAL, verify PBF block framing, validate raw or zlib
blob lengths, and cap decoded data at 4 MiB per blob and 24 MiB overall.
Admit at most 1,024 blocks, 250,000 nodes, and 50,000 ways plus relations.
Allow 1,024 node references per way and 250,000 across all ways. Allow
256 members per relation and 1,024 across all relations. Nested relations
are outside this profile. These limits cap referenced way vertices in
relations at 1,048,576, including repeated references.
These admission limits bound the input available to the GDAL SQLite
index. GDAL spills its temporary index to the Worker staging directory
after 8 MiB. Peak disk and memory still depend on the GDAL runtime and
geometry. Use a small regional extract and a writable temporary directory.
Separate caps apply to aggregate exported features, segments and bytes.
Cancellation is checked between parser calls, filtering and publication.

The external overlay shares version 2 provenance with GeoPackage-derived
overlays and records the source format and fixed layer list. PBF import
uses a separate additive Worker algorithm without changing the existing
GeoJSON and GeoPackage jobs.


## Online context

Choose **Query OSM online**, enter bounds in WGS84 south/west/north/east
order, and choose categories. Confirm transmission of those coordinates
and category filters to the fixed public Overpass endpoint
`https://overpass-api.de/api/interpreter`. The request contains only
the selected bounds and category filters. It runs in the Worker.
Use a regional box up to 0.2° per axis without antimeridian crossing.
The server query requests tagged ways and their geometry. Closed building
ways display as outlines. Relation-derived and user-defined categories
remain separate.

Each confirmed operation makes one HTTPS request. The client refuses
redirects, uses a 12-second socket timeout and a 30-second deadline
checked between reads. It accepts up to 5,000 ways and 4 MiB of response
data. A provider timeout, rate limit or partial response aborts the
export. Follow the [Overpass public service limits](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html)
and use the offline profiles for large extracts or repeated queries.

Version 3 overlay provenance records the endpoint, exact query and box,
provider snapshot timestamp, raw response SHA-256, retrieval date and
OpenStreetMap attribution. Existing v1/v2 external overlays reopen
through the same map action. No ongoing network connection is needed
to reopen an exported context.
