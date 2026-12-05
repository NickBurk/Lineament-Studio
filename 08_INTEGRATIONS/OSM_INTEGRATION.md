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
