# Project Storage Specification

## 1. Нормативная модель
Проект хранится в каталоге. Главный файл проекта — `project.lspx`.
`project.lspx` является UTF-8 JSON manifest, а не ZIP-контейнером. Это выбранная техническая
модель на основе существующего решения о JSON manifest и требования Skills Pack о `.lspx`.
Каталог SQLite и пространственные данные хранятся рядом с manifest.

Главный файл новой схемы закреплён [ADR-0001](../docs/architecture/adr/ADR-0001-LSPX-PROJECT-MANIFEST.md).

## 2. Структура каталога
```text
MyProject/
  project.lspx
  project.sqlite
  inputs/
    dem/
    geology/
    osm/
  processing/
  experiments/
    EXP_0001/
      manifest.json
      results/
      logs/
  results/
  annotations/
  datasets/
  reports/
  cache/
  logs/
```

## 3. Содержимое `.lspx`
Обязательные поля: `format_id`, `format_version`, `schema_version`, `project_id`,
`application_version`, `created_at`, `modified_at`, `project_crs`, `storage_policy`,
`assets`, `catalog_uri`, `default_profiles`.
Подробная схема приведена в `METADATA_SCHEMA.md`.

Поддерживаются только точные пары manifest/SQLite из [Metadata Schema](METADATA_SCHEMA.md).
Версия файла и версия каталога не взаимозаменяемы. `schema_version` — строка,
численно совпадающая с `PRAGMA user_version`. Открытие не повышает версию.

## 4. Reference / Copy
- **Reference**: DEM остаётся по внешнему native absolute path (без `file://`). В manifest
  сохраняются путь, checksum, stable asset ID, source-version ID и metadata. Отсутствие
  источника не удаляет результаты проекта.
- **Copy**: исходный файл копируется внутрь `inputs/`; путь в manifest хранится относительно
  каталога проекта. Исходник не перемещается и не удаляется.
- Выбор делается пользователем для каждого источника или по явно выбранному профилю.
- Требования к UI-подтверждению и проверке свободного места сохраняются для продукта;
  текущий backend не реализует UI.

## 5. Разрешение путей и повторное открытие
1. При открытии читается и валидируется `project.lspx`.
2. Внутренние пути разрешаются относительно каталога проекта.
3. Внешние пути проверяются на доступность.
4. Если источник отсутствует, приложение показывает имя источника, сохранённый путь и действие
   Locate/Relink. Оно не подменяет источник молча.
5. После relink проверяются формат, CRS, размеры, transform и checksum. Совпадение
   содержимого сохраняет `source_version_id`; подтверждённая смена содержимого создаёт
   новый `source_version_id` при стабильном `asset_id`. Исторический provenance результатов
   остаётся привязан к прежней версии. UI выбора остаётся продуктовым требованием.
6. Приложение не теряет остальные слои и результаты из-за отсутствия одного DEM.

Desktop проверяет доступность и checksum при явном открытии проекта
вне GUI-потока. Для выбранного Reference DEM действие **Найти /
перепривязать DEM** показывает сохранённый путь и позволяет выбрать
файл. При отличающемся содержимом приложение показывает checksum
кандидата и запрашивает подтверждение. Запись проверяет, что кандидат
и версия источника совпадают с показанными при подтверждении.
Недоступный слой скрыт из карты, а ранее опубликованные результаты
доступны для просмотра.
7. Повторное открытие приложения и проекта — обязательный regression сценарий.

## 6. Безопасная запись
Текущий local development profile использует SQLite WAL + FULL, один cooperating writer,
PREPARED_COMMITTED до замены manifest и recovery с проверкой publication receipt.
PREPARED_COMMITTED означает успешный SQLite commit; видимость intent и восстановление
после process crash проверены тестами. Требуемая физическая долговечность записи остаётся
продуктовым требованием. Physical power-loss durability: **NOT VERIFIED** на любой
файловой системе. Это не закрывает broader product gate или ACR-003.
Manifest валидируется до публикации; результат регистрируется после проверки артефакта.
Эти гарантии проверены для documented local profile, но не доказывают power-loss durability
на всех файловых системах. Project Storage — единственный write authority: manifest владеет
source declarations/versions, SQLite хранит их catalog projection и владеет results,
publication intents и receipts (DEC-A33). Исходный DEM не перемещается и не перезаписывается.

## 7. Backup
Backup запускается вручную. UI показывает дату последней резервной копии и предупреждает,
если проект изменён после неё. Кеш может исключаться. Автоматический backup не становится
обязательным поведением без отдельного решения пользователя.

## 8. Миграции
- Manifest 1.0 / SQLite catalog 1 текущей реализацией не поддерживаются: версии
  отвергаются до mutation. Автоматическая миграция 1.0/1 → 1.1/2 и rollback не реализованы.
- Для поддерживаемых пар реализован явный переход на одну ступень с подтверждением,
  резервной копией manifest и SQLite, проверкой целостности и журналом миграции.
  При наличии незавершённого намерения обычное открытие требует явного возобновления.
  Отмена допустима только до изменения каталога. Закрытый экземпляр Project не вправе
  возобновить или отменить миграцию. Требуется новый экземпляр и подтверждение.
- Критерии PROJ-007 для дальнейшей продуктовой приёмки:
- Валидировать `format_version` до загрузки.
- Поддерживать явные migration steps между версиями.
- Записывать migration history и результат.
- До изменения схемы проверять возможность rollback.
- Не удалять исходные поля/файлы до успешной проверки результата.
- Импорт пользовательских проектов из других форматов требует отдельного решения и спецификации.
  [ADR-0001](../docs/architecture/adr/ADR-0001-LSPX-PROJECT-MANIFEST.md) · [OQ-17](../12_PROJECT_CONTROL/OPEN_QUESTIONS.md)

## 9. Безопасность
Валидировать размер и структуру manifest и импортируемых файлов; запрещать path traversal;
не выполнять небезопасную десериализацию; учитывать права доступа, занятые файлы, длинные
Windows-пути, Unicode, нехватку диска и отключение носителя.

## Cancellable execution and notification

Snapshot/copy/digest/preflight and computations remain cancellable until the final
SQLite pre-commit gate. Source identity is rechecked before that gate. After entry
to committing, late cancellation cannot mask publication; reopen/recovery resolves
an uncertain outcome before any retry. Progress callbacks are observers with fixed
failure diagnostics; an ordinary callback exception does not cancel publication.
This does not establish a production Worker or close OQ-24 or durability gates.

### Explicit guarded-detection version gate

[CCR-010](../docs/parallel/CONTRACT_CHANGE_REQUESTS.md#ccr-010--guarded-cannyhough-and-project-compatibility)
adds Manifest 2.1 / SQLite schema 4 for Canny/Hough 1.4.0 publication.
Existing 1.1/2 and 2.0/3 projects open and retain their published results.
New projects start at 2.0/3. Use **Upgrade project format** and confirm
each step. An interrupted upgrade requires the same explicit operation
to resume. The application records the original manifest and SQLite
backup in the reported `cache/migration-*` directory. Project input
and result files stay in place. Readers without 2.1/4 support decline
such projects before loading or writing results.

### Whole-DEM result publication

[CCR-012](../docs/parallel/CONTRACT_CHANGE_REQUESTS.md#ccr-012--full-raster-det-001-project-publication)
requires Manifest 2.2 / SQLite schema 5 for stored Canny/Hough 1.5.0 results.
Upgrade a 2.1/4 project using the same explicit confirmation and backup
procedure. The saved GeoPackage retains projected geometry. The catalog
binds it to the input asset version, its checksum and the scientific run
evidence. Desktop GeoJSON export transforms the coordinates to WGS84.
Detached GeoPackage export remains available with a compatible older project.

## CCR-007 — Catalog of expert revisions and model archives

Manifest 2.3 / SQLite 6 adds the immutable artifact catalog. An existing
2.2/5 project advances through explicit confirmation, a verified backup and
the existing resumable migration. Earlier pairs remain readable. A 2.2 reader
must refuse 2.3 and must refuse an interrupted upgrade before publication
recovery. New projects continue to start at the compatible 2.0 format.

Expert snapshots keep their canonical v1/v2 format and stable reviewer,
candidate result and source checksum. Each admitted successor appends one
decision and must match the preceding revision checksum under the project
lock. Detached snapshots remain usable, including explicit export of a
selected historical catalog revision to Dataset Builder.

Model registry entries preserve archive UUID, SHA-256, exact method,
version, runtime, seed, split metrics and feature schema. Registration
checks the training dataset checksum and the exact cataloged expert
revision. Model state is kept in its original ZIP and is never loaded by
the registry. Reading metadata verifies the archive and catalog record.

The same Project staging, PREPARED intent, receipt and recovery transaction
publish both artifact kinds. Historical catalog files are immutable and
remain readable after a newer revision is saved. The filesystem paths are
relative to the project. Wire 1.0 and the detached exchange operations stay
unchanged. Desktop exposes registration, historical dataset selection and model
metadata in the project artifact catalog. Registering an existing detached
history publishes each validated prefix in order. A retry resumes from the
last matching committed revision.
