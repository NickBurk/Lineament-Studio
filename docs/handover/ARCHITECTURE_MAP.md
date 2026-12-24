# Зависимости и границы

```mermaid
flowchart TD
 Desktop[Desktop PySide6] -->|JSONL 1.0| Worker
 Desktop -->|executor| Services[Project and exchange services]
 QGIS[Processing adapter] --> Bridge[qgis_bridge]
 Bridge --> Application
 Worker --> Application
 Worker --> Services
 Worker --> Science
 Services --> Review[Expert revisions and consensus]
 Services --> Dataset
 Dataset --> ML
 Services --> Storage[Manifest and SQLite catalog]
 Services --> GIS
 Storage --> GIS
 Application --> Domain
 Science --> Domain
 ML --> Science
 Packaging[PyInstaller Onedir] --> Desktop
 Packaging --> Worker
```

Это карта маршрутов, не граф всех импортов. [Core](../../02_ARCHITECTURE/CORE_ARCHITECTURE.md) не зависит от Qt, HTML или запущенного QGIS. Qt предоставляет адаптер PDF на точке входа. Научные расчёты в science, длительные задания вне GUI-потока. Работа без интернета обязательна кроме явных сетевых запросов.

Wire 1.0, корреляция job_id, progress и одно терминальное событие. После запроса отмены ждать исхода. До commit убрать только свой staging согласно журналу, после commit не откатывать опубликованное. Не удалять неизвестные файлы. Сохранять identity источника, checksum, CRS, affine, единицы, параметры, маску и версию алгоритма.

Поддерживаемые пары Manifest/SQLite: 1.1/2, 2.0/3, 2.1/4, 2.2/5, 2.3/6. Отказ при неизвестной паре до записи. Обновление только явно с backup и проверкой. Открытие без автоматического upgrade и downgrade. Повторно использовать единый механизм журналирования и recovery. Ревизии экспертов неизменяемы, модель привязана к набору. Не использовать пользовательский сериализованный исполняемый код. См. [решения](OWNER_DECISIONS.md).
