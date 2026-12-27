# Реестр решений для навигации

Источники — [Decision Register](../../12_PROJECT_CONTROL/DECISION_REGISTER.md), [OQ](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md), [ADR](../architecture/adr), [CCR](../parallel/CONTRACT_CHANGE_REQUESTS.md) и [процесс](../parallel/CONTRACT_CHANGE_PROCESS.md). Ниже индекс с привязкой к исходным строкам, не новое утверждение. При конфликте сверить последующее решение и зарегистрировать запрос.

Owner разрешил подготовку OpenCode, обратимые ветки, PR, проверку и продолжение V1.0. Разрешены [независимые AI-проверки](AGENT_HANDOVER.md), интеграция в integration при прохождении gates и [частичная фиксация оболочки A–F](UI_STATUS.md). Фактическое переключение, полная замена Desktop и публичный выпуск пока не разрешены. Закрытое хранение wheels разрешено только в Lineament-Studio-Dependencies. Не публиковать секреты и закрытые артефакты. Сохранить историю и существующую среду. Требуется независимое одобрение точного кандидата до merge. Не расширять P2/P3, не понижать P1. По DEC-A35 PRE-001 P0, PRE-002/003 P1, Gaussian/Median вне регистрации.

## Статус архитектуры

- ADR-0001 Accepted в рамках architect-selected. ADR-0002 Proposed, реализованный Wire 1.0 сохраняется. ADR-0003 и ADR-0004 Proposed с выбранным ограниченным профилем хранения и Windows. ADR-0005 Proposed, научный вопрос OQ-04 открыт.
- CCR-001/002 описывают решения Phase 1 (UUID и порядок событий), не вводить вторую схему. ACR-003 — доказательства ограниченного профиля recovery. ACR-004 закрыт только по приоритетам PRE. Не присваивать отсутствующие номера.
- [CCR-005](../science/SLOPE_IMPLEMENTATION_CONTRACT.md) — контракт Slope независимо принят на f605f895fcc9df68d21fc9393248d1171c67f518, без переноса статуса на новые SHA. [PRE-002](../architecture/MULTIDIRECTIONAL_HILLSHADE.md) — выбран Weighted Lambertian Average.
- CCR-006 утверждён для векторов, CCR-007 утверждён для каталога и моделей, реализованы. CCR-008 в тексте candidate, реализация Geological Order интегрирована #45, статус полного согласования проверять отдельно.
- CCR-009 — закрытая квалификация TLS и нативных компонентов, [ограничения](../security/RELIABILITY_SECURITY_REMEDIATION_PLAN.md) открыты. CCR-010 авторизован для mixed NoData. CCR-011 в реестре Proposed, отдельный экспорт реализован. CCR-012 утверждён для публикации полнорастрового результата. Не путать внедрение со статусом независимого согласования. CCR-UI-01/02/03 предложения, см. [UI](UI_STATUS.md).
- Неподтверждённые решения — лицензирование и распространение, точные пороги научной приёмки, целевая среда QGIS, независимое одобрение нового дизайна и фактическая передача управления. Не закрывать OQ автоматически на основании тестов.

## DECISION_REGISTER

- [DEC-U01](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L16) USER_APPROVED — Назначение: поиск тектонических кандидатов, структурный анализ, линейные ф…
- [DEC-U02](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L17) USER_APPROVED — DEM-first как основной принцип с перспективой мультиисточникового анализа
- [DEC-U03](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L18) USER_APPROVED — Гибридная архитектура
- [DEC-U04](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L19) USER_APPROVED — Desktop Bundle
- [DEC-U05](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L20) USER_APPROVED — Геологические карты преимущественно как геопривязанные растры
- [DEC-U06](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L21) USER_APPROVED — Не разрабатывать georeferencing
- [DEC-U07](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L22) USER_APPROVED — Overlay основной; Swipe и Side-by-side дополнительные
- [DEC-U08](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L23) USER_APPROVED — Анализ профиля рельефа не является основной функцией
- [DEC-U09](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L24) USER_APPROVED — OSM import обязателен
- [DEC-U10](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L25) USER_APPROVED — Batch Processing обязателен
- [DEC-U11](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L26) USER_APPROVED — Хранение проекта — folder
- [DEC-U12](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L27) USER_APPROVED — DEM source — выбор Reference/Copy
- [DEC-U13](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L28) USER_APPROVED — Backup — manual
- [DEC-U14](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L29) USER_APPROVED — AI — Smart, без обязательных внешних API
- [DEC-U15](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L30) USER_APPROVED — Ranking — separate
- [DEC-U16](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L31) USER_APPROVED — User-defined ranking обязателен
- [DEC-U17](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L32) USER_APPROVED — Expert workflow — independent
- [DEC-U18](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L33) USER_APPROVED — Поддержка ноутбука с 16 ГБ RAM и встроенной графикой
- [DEC-U19](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L34) USER_APPROVED — Ядро должно быть переносимым между интерфейсами
- [DEC-U20](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L35) USER_APPROVED — В разработке использовать предоставленный Engineering Skills Pack как набо…
- [DEC-U21](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L36) USER_APPROVED — Lineament-Studio создаётся с нуля в новом GitHub-репозитории; код и Git-ис…
- [DEC-A01](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L41) ARCHITECT_SELECTED — Desktop GUI — PySide6
- [DEC-A02](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L42) ARCHITECT_SELECTED — Собственный облегчённый Qt Map Canvas
- [DEC-A03](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L43) ARCHITECT_SELECTED — Core Worker — отдельный процесс
- [DEC-A04](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L44) ARCHITECT_SELECTED — QGIS Plugin — тонкий адаптер к Worker
- [DEC-A05](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L45) ARCHITECT_SELECTED — JSON manifest + SQLite + GPKG + GeoTIFF
- [DEC-A06](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L46) ARCHITECT_SELECTED — Python 3.11 target
- [DEC-A07](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L47) ARCHITECT_SELECTED — PyInstaller Onedir
- [DEC-A08](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L48) ARCHITECT_SELECTED — Inno Setup
- [DEC-A09](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L49) ARCHITECT_SELECTED — Multi-scale 1×/2×/4×
- [DEC-A10](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L50) ARCHITECT_SELECTED — 8 azimuths с шагом 45°
- [DEC-A11](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L51) ARCHITECT_SELECTED — Sun altitude 45°
- [DEC-A12](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L52) ARCHITECT_SELECTED — Balanced profile: Canny + LoG + LSD
- [DEC-A13](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L53) ARCHITECT_SELECTED — EDLines/Hough как дополнительные методы
- [DEC-A14](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L54) ARCHITECT_SELECTED — LSM groups: directional, detector, scale, morphometric
- [DEC-A15](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L55) ARCHITECT_SELECTED — Начальные LSM weights 0.25 each
- [DEC-A16](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L56) ARCHITECT_SELECTED — Geometric score 0.7 length / 0.3 straightness
- [DEC-A17](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L57) ARCHITECT_SELECTED — G1/G2/G3 как tertiles
- [DEC-A18](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L58) ARCHITECT_SELECTED — Annotation confidence optional 1–5
- [DEC-A19](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L59) ARCHITECT_SELECTED — Dataset chips 256 px, overlap 50%
- [DEC-A20](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L60) ARCHITECT_SELECTED — Dataset split 70/15/15 spatial
- [DEC-A21](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L61) ARCHITECT_SELECTED — Classical ML first
- [DEC-A22](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L62) ARCHITECT_SELECTED — Smart agents use registered operations only
- [DEC-A23](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L63) ARCHITECT_SELECTED — Worker memory budget initial 6 GB on 16 GB system
- [DEC-A24](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L64) ARCHITECT_SELECTED — Tile 1024×1024 initial
- [DEC-A25](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L65) ARCHITECT_SELECTED — MIT as initial Core license target
- [DEC-A26](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L66) ARCHITECT_SELECTED — GPL-compatible QGIS plugin
- [DEC-A27](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L67) ARCHITECT_SELECTED — Portable ZIP + Installer
- [DEC-A28](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L68) ARCHITECT_SELECTED — OSM is context, not automatic deletion
- [DEC-A29](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L69) ARCHITECT_SELECTED — GEE initially connector/script/export adapter
- [DEC-A30](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L70) ARCHITECT_SELECTED — Главный файл проекта — `project.lspx`, UTF-8 JSON manifest; `project.sqlit…
- [DEC-A31](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L71) ARCHITECT_SELECTED — Skills Pack v1.0 встроен в `.agents/skills`, `AGENTS.md`, `docs/SKILL_ROUT…
- [DEC-A32](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L72) ARCHITECT_SELECTED — Для межслойных/публичных архитектурных изменений требуется ADR
- [DEC-A33](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L73) ARCHITECT_SELECTED — Restricted Phase 2–3 development storage profile. Manifest owns source ver…
- [DEC-A34](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L74) ARCHITECT_SELECTED — Retain Rasterio 1.4.4 / NumPy 2.4.6 for the candidate development environm…
- [DEC-A35](../../12_PROJECT_CONTROL/DECISION_REGISTER.md#L75) ARCHITECT_SELECTED — Phase 3 Option A: FUNCTIONAL_REQUIREMENTS.md is normative for priorities. …
## OPEN_QUESTIONS

- [OQ-01](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L8) OPEN — Производительность собственного Map Canvas
- [OQ-02](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L9) OPEN — Минимальная QGIS LTR
- [OQ-03](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L10) OPEN, выполнена проверка wheel metadata — Совместимые GDAL/PROJ версии
- [OQ-04](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L11) OPEN — LoG zero-crossing и шум
- [OQ-05](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L12) OPEN — Matching thresholds
- [OQ-06](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L13) OPEN — LSM weights
- [OQ-07](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L14) OPEN — Радиус пространственной поддержки
- [OQ-08](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L15) OPEN — Переносимые геометрические пороги
- [OQ-09](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L16) OPEN — Геологические классы
- [OQ-10](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L17) OPEN — OSM endpoints/providers
- [OQ-11](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L18) OPEN — Приоритетные GEE datasets
- [OQ-12](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L19) OPEN — Лицензии bundle
- [OQ-13](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L20) OPEN — Поддерживаемые Windows versions
- [OQ-14](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L21) OPEN — Оптимальные tile/halo
- [OQ-15](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L22) DEFERRED — Нужна ли GPU в будущем
- [OQ-16](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L23) OPEN — Экспорт labels для целевых ML frameworks
- [OQ-17](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L24) DEFERRED — Потребуется ли в будущем импорт ранее созданных пользовательских project f…
- [OQ-18](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L25) OPEN — Какие дополнительные проверки новой `.lspx` schema нужны после реализации
- [OQ-19](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L26) OPEN, чтение вручную подтверждено — Обнаруживает ли выбранный coding agent `.agents/skills` автоматически
- [OQ-20](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L27) OPEN — Точные численные допуски каждого научного алгоритма
- [OQ-21](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L28) PROPOSED — Framing, transport binding, handshake, версии и лимиты JSON/JSONL
- [OQ-22](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L29) OPEN — Error taxonomy, event payloads, exit codes, UTC timestamps и неизвестные п…
- [OQ-23](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L30) PROPOSED — Cancel/close/crash semantics, lifecycle процесса и семантика terminal stat…
- [OQ-24](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L31) OPEN — Job ID, retry/idempotency и lock для конкурентных заданий
- [OQ-25](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L32) PROPOSED — Владелец asset records и правило проекции в SQLite
- [OQ-26](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L33) PROPOSED — Оркестрация publish/recovery, concurrent writers и границы транзакций
- [OQ-27](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L34) OPEN — Schema `.lspx`, grammar paths/URI, `mixed`, nullable fields, неизвестные п…
- [OQ-28](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L35) PROPOSED — Источник native runtime, vector I/O, изоляция от QGIS и подход к data dirs
- [OQ-29](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L36) OPEN — Оконное чтение Desktop, канал preview и критерии Map Canvas
- [OQ-30](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L37) OPEN — P0/MVP и P1/v1.0. PRE-приоритеты, Balanced, обязательные режимы OSM и рели…
- [OQ-31](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L38) OPEN — Научные release gates, benchmark corpus, метрики, независимость и ответств…
- [OQ-32](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L39) PROPOSED — Core tooling, locks, CI и база PR
- [OQ-33](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L40) OPEN — Недостающие GWT, NFR priorities и release IDs
- [OQ-34](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L41) OPEN — Формальное правило backup и релизных проверок для P0/P1
- [OQ-35](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L42) OPEN — Семантика expert labels: Artifact, Needs Field Check и разрешённый spatial…
- [OQ-36](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md#L43) OPEN — Точная семантика LSM при отсутствии всех групп и при частично недоступных …

[CCR-013 · PROJ-005](https://github.com/NickBurk/Lineament-Studio/pull/15#issuecomment-8052024680) — PROPOSED. Только чтение сохранённых результатов не закрывает P1. Для сохранения отменённых и незавершённых экспериментов предложен журнал SQLite с явной миграцией. Требуется решение Owner и рассмотрение контракта до реализации.
