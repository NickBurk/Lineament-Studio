# G2 · фактические функции Lineament Studio

Срез `ad6370b4ad26d4a6d15d30fd41c1e6fd038916c3` ветки integration/phase-2-3-baseline. [Проба Qt](tools/probe.py) запускалась в Ubuntu offscreen с настоящим ProjectWindow в двух локалях ([Actions 50696482588](https://github.com/NickBurk/Lineament-Studio/actions/runs/50696482588)). Статическая трассировка дополнена измерениями виджетов. Запуск окна не доказывает прохождение каждого пользовательского маршрута.

[Машиночитаемые данные](UI_PARAMETER_CATALOG.json) содержат в evidence дескрипторы по id@version, обе локали, bindings с местами объявления диалогов, контролов и сигналов, а также хеши исходников. Сопоставление выполнено по [MASTER_TZ](../../MASTER_TZ.md), [FR](../../01_REQUIREMENTS/FUNCTIONAL_REQUIREMENTS.md), [NFR](../../01_REQUIREMENTS/NON_FUNCTIONAL_REQUIREMENTS.md), [матрице](../../12_PROJECT_CONTROL/REQUIREMENTS_TRACEABILITY.md), [рабочим пространствам](../../05_INTERFACE/WORKSPACES.md), [справке](../../05_INTERFACE/PARAMETER_GUIDE.md), [ADR-0002](../architecture/adr/ADR-0002-IPC-AND-JOB-LIFECYCLE.md) и [реестру CCR](../parallel/CONTRACT_CHANGE_REQUESTS.md). Связь с тестом обозначает область проверки, не доказательство полного покрытия.

## Реализация после среза макета

Исполняемый срез `5db6882aa5247dcc7abac6868c6dc889b0366f9b` (#117), включая #105–107, UI-INT-01–07 и исправление ENS-001. Контрольные суммы исходников в evidence.source_sha256, команды в menus, десять фактических переходов в routes, пятая панель panel.assistant. Итого 122 ID аудита, включая 23 локальные записи. Новые локальные функции в local не создают заданий Worker. Включение утверждённой оболочки не утверждает содержимое страниц. Исходные выводы по архиву ниже остаются привязаны к прежнему срезу.

## Навигация

| Ключ | Раздел | Контекстные команды |
|---|---|---|
| Dashboard | Обзор проекта | new, open, import, upgrade, run, batch |
| Data | Данные | import, relink, geology_raster, osm_import, osm_open, osm_online |
| Detection Studio | Детекция | run, detection_window, batch, ensemble, standard_ensemble, export_guarded, export_global |
| LSM Explorer | Карты поддержки | support, ensemble, standard_ensemble |
| Structural Analysis | Структурный анализ | statistics, nodes, density, custom_rank, rank_profile_editor |
| Review Studio | Экспертная проверка | review_snapshot, review_advice, consensus_preview, artifact_catalog |
| Dataset Studio | Наборы данных | artifact_catalog, dataset_export, forest_train |
| Smart Workflow | Помощь в анализе | tuning_preview, review_advice, consensus_preview |
| Reports | Отчёты и экспорт | scientific_report, export, statistics |
| Settings | Настройки | Preferences |

Группа меняет projectToolbar. Повторно используются действия окна, а не новые экземпляры. Отмена доступна отдельно с проверкой состояния. Именованные панели layers, properties, processing, reviewStudio. Нельзя приравнивать их число к числу страниц.

## 32 действия ProjectWindow.actions

Ключ в таблице дополняется префиксом desktop.action. Это ID аудита. У всех этих QAction objectName пуст. Сигнал окна ведёт в [ProjectController](../../src/lineament_desktop/controller.py). В скобках указана следующая точка вызова. Worker использует JSONL 1.0, executor выполняет вызов без IPC. Привязка по тексту перевода ненадёжна.

| Ключ QAction / клавиши | Зона | Сигнал → обработчик (вызов) | Исполнение | Операции / версии |
|---|---|---|---|---|
| new Ctrl+N | ProjectWindow / Project | new_requested → _new_dialog (new_project) | executor | Project.create |
| open Ctrl+O | ProjectWindow / Project | open_requested → _open_dialog (open_project) | executor | Project.open |
| upgrade  | ProjectWindow / Project | upgrade_requested → _upgrade_dialog (_start) | executor | Project.migrate |
| import Ctrl+I | ProjectWindow / Data | import_requested → _import_dialog (import_dem) | executor | Project.add_dem |
| relink  | ProjectWindow / Data | relink_requested → _relink_dialog (_start) | executor | Project.relink |
| geology_raster  | ProjectWindow / Data | geology_raster_requested → _geology_raster_dialog (open_geological_raster / open_geological_faults) | executor | inspect_geological_raster / read_fault_traces |
| run F5 | ProjectWindow / Detection | run_requested → _run_from_view (run_selected) | worker | canny_hough@1.0.0, canny_hough@1.1.0, canny_hough@1.2.0, canny_hough@1.3.0, canny_hough@1.4.0, canny_hough@1.5.0, curvature_laplacian@1.0.0, edlines@1.0.0, local_relief@1.0.0, log_hough@1.0.0, log_hough@1.1.0, lsd@1.0.0, multidirectional_hillshade@1.0.0, slope@1.0.0, tpi@1.0.0, hillshade@2.0.1 |
| batch  | ProjectWindow / Smart | batch_requested → _batch_from_view (run_batch) | worker | canny_hough@1.0.0, canny_hough@1.1.0, canny_hough@1.2.0, canny_hough@1.3.0, canny_hough@1.4.0, canny_hough@1.5.0, curvature_laplacian@1.0.0, edlines@1.0.0, local_relief@1.0.0, log_hough@1.0.0, log_hough@1.1.0, lsd@1.0.0, multidirectional_hillshade@1.0.0, slope@1.0.0, tpi@1.0.0, hillshade@2.0.1 |
| cancel Ctrl+. | ProjectWindow / Detection | cancel_requested → cancel (cancel) | worker | cancel |
| detection_window  | ProjectWindow / Detection | detection_window_requested → _run_detection_window (run_selected) | worker | canny_hough@1.0.0, canny_hough@1.1.0, canny_hough@1.2.0, canny_hough@1.3.0, edlines@1.0.0, log_hough@1.0.0, log_hough@1.1.0, lsd@1.0.0 |
| export_guarded  | ProjectWindow / Reports | export_guarded_requested → _export_guarded_dialog (export_guarded_detection) | worker | guarded_canny_geojson@1.0.0 |
| export_global  | ProjectWindow / Reports | export_global_requested → _export_global_dialog (export_global_detection) | worker | global_canny_geopackage@1.0.0 |
| export Ctrl+Shift+E | ProjectWindow / Reports | export_requested → _export_dialog (export_selected) | executor | export_project_detection |
| ensemble  | ProjectWindow / Detection | ensemble_requested → _ensemble_dialog (export_ensemble) | executor | export_project_ensemble |
| standard_ensemble  | ProjectWindow / Detection | standard_ensemble_requested → _standard_ensemble_dialog (run_standard_ensemble) | worker | standard_ensemble_export@1.0.0 |
| support  | ProjectWindow / LSM | support_requested → _support_dialog (export_support) | executor | export_project_support |
| statistics  | ProjectWindow / Analysis | statistics_requested → _statistics_dialog (export_statistics) | executor | export_project_statistics |
| density  | ProjectWindow / Analysis | density_requested → _density_dialog (export_density) | executor | export_project_density |
| nodes  | ProjectWindow / Analysis | nodes_requested → _nodes_dialog (export_nodes) | executor | export_project_nodes |
| custom_rank  | ProjectWindow / Analysis | custom_rank_requested → _custom_rank_dialog (export_statistics) | executor | export_project_statistics |
| rank_profile_editor  | ProjectWindow / Analysis | rank_profile_requested → _rank_profile_dialog (_rank_profile_dialog) | executor | save_profile |
| review_snapshot  | ProjectWindow / Review | review_requested → _review_dialog (save_review) | worker | expert_review_snapshot@1.1.0 |
| dataset_export  | ProjectWindow / Dataset | dataset_requested → _dataset_dialog (export_review_dataset) | worker | review_dataset_export@1.0.0 |
| artifact_catalog  | ProjectWindow / Project | catalog_requested → _catalog_dialog (_start / _select_catalog_entry) | executor | register_review_history / select_review_revision / register_model / model_provenance |
| tuning_preview  | ProjectWindow / Smart | tuning_requested → _tuning_dialog (export_tuning_preview) | worker | dem_tuning_preview@1.0.0 |
| review_advice  | ProjectWindow / Review | review_advice_requested → _review_advice_dialog (export_review_advice) | worker | review_candidate_advice@1.0.0 |
| scientific_report  | ProjectWindow / Reports | report_requested → _report_dialog (export_scientific_report) | worker | export_scientific_report@1.0.0, export_scientific_report_pdf@1.0.0 |
| osm_import  | ProjectWindow / Data | osm_import_requested → _osm_import_dialog (import_osm_context) | worker | import_osm_context@1.0.0, import_osm_geopackage@1.0.0, import_osm_pbf@1.0.0 |
| osm_open  | ProjectWindow / Data | osm_open_requested → _osm_open_dialog (open_osm_context) | executor | read_osm_lines |
| osm_online  | ProjectWindow / Data | osm_online_requested → _osm_online_dialog (_osm_online_dialog) | worker | query_osm_overpass@1.0.0 |
| forest_train  | ProjectWindow / Dataset | forest_requested → _forest_dialog (train_review_forest) | worker | train_review_extra_trees@1.0.0, train_review_forest@1.0.0, train_review_gradient_boost@1.0.0 |
| consensus_preview  | ProjectWindow / Review | consensus_requested → _consensus_dialog (_consensus_dialog / _finish_consensus_preview) | worker | compare_expert_snapshots@1.0.0, export_expert_consensus@1.0.0 |

## Ограничения, требования и проверки

Все строки имеют статус implemented_profile. Поддержка конкретных профилей ограничена [таблицей методов](UI_CORE_COMPATIBILITY.md). Для полей см. fields[].technical и parameter_cards, для параметров сериализации evidence.descriptors и legacy_worker. Файлы тестов указаны относительно tests/desktop/ при совпадении пути.

| Ключ | Вход → выход | Ограничение | FR / NFR | Тесты |
|---|---|---|---|---|
| new | Новая папка → project.lspx + catalog | Не перезаписывать проект | PROJ-001, PROJ-006, NFR-PERF-003 | test_controller.py |
| open | Папка проекта → Снимок, дерево, карта | Без автообновления схемы | PROJ-001, PROJ-002, NFR-PERF-003 | test_controller.py |
| upgrade | Совместимая старая версия → Резервная копия + следующий формат | Только по подтверждению | PROJ-007, NFR-PERF-003 | test_controller.py |
| import | GeoTIFF + copy/reference → DEM, metadata, checksum | Явный режим, проверка CRS, маски, единиц | DATA-001, DATA-002, DATA-008, DATA-009, PROJ-003, NFR-PERF-003 | test_controller.py |
| relink | Asset ID + файл → Обновлённая связь | Новое содержимое требует подтверждения checksum и версии источника. Сохранять выбранный DEM и отделять результаты предыдущей версии | PROJ-004, PROJ-008, NFR-PERF-003 | test_relink.py |
| geology_raster | GeoTIFF, GeoJSON, GPKG или SHP → Внешний слой карты | CRS обязателен для проекции. Контекст сеанса, не каталог | DATA-003, DATA-004, DATA-006, NFR-PERF-003 | test_geological_overlay.py |
| run | Один DEM + настройки → Растр или вектор в проекте | Одна выбранная операция. Профили см. ниже | PRE-001, PRE-002, PRE-003, DET-001, DET-002, DET-003, DET-004, DET-005, POST-001, POST-002, POST-003, MSC-001, NFR-REL-001, NFR-REPRO-001 | test_controller.py |
| batch | Все DEM + одна конфигурация → Результаты по источникам | 2–32, последовательно. Сохранить уже опубликованное. Все исходные DEM должны быть доступны | BAT-001, NFR-REL-001, NFR-REPRO-001 | test_controller.py |
| cancel | Активный job_id → Запрос отмены | Один раз до commit, ждать финального события | BAT-001, NFR-REL-002, NFR-REL-001, NFR-REPRO-001 | test_controller.py |
| detection_window | DEM + col,row,width,height → Линии в проекте | Окно в пикселях текущего масштаба, ≤10⁶ ячеек | DET-001, DET-002, DET-003, DET-004, MSC-001, NFR-REL-001, NFR-REPRO-001 | test_controller.py |
| export_guarded | DEM + профиль с маской → GeoJSON | Внешний файл, без повышения формата проекта | DET-001, EXP-001, NFR-REL-001, NFR-REPRO-001 | test_controller.py |
| export_global | DEM + глобальный профиль → GeoPackage | Весь DEM, проекция источника, отдельный файл | DET-001, DET-005, EXP-001, NFR-REL-001, NFR-REPRO-001 | test_controller.py |
| export | Выбранный векторный результат → GeoJSON WGS84 | Проверить привязку и сохранённую provenance | EXP-001, DATA-006, NFR-PERF-003 | test_controller.py |
| ensemble | Результаты DEM + distance_m → GeoJSON | Положительное расстояние, м. Совместимые прогоны | ENS-001, ENS-002, NFR-PERF-003 | test_controller.py |
| standard_ensemble | DEM + distance_m → GeoJSON | 8 направлений × 3 масштаба, ограниченная область | ENS-001, ENS-002, MSC-001, NFR-REL-001, NFR-REPRO-001 | test_standard_ensemble.py |
| support | Результаты DEM, sigma_m, cutoff_m, full → ZIP с LSM | Оба расстояния положительные. Проверить полноту компонентов. Нужен доступный DEM текущей версии | LSM-001, LSM-002, NFR-PERF-003 | test_controller.py, tests/science/test_support_map.py |
| statistics | DEM и его результаты → ZIP статистики и рангов | Нет выбора ревизии Annotation Set | STR-001, STR-002, RANK-001, NFR-PERF-003 | test_controller.py |
| density | DEM, результаты и радиус м → ZIP плотности | Радиус строго положителен | STR-003, NFR-PERF-003 | test_controller.py, tests/science/test_density.py |
| nodes | DEM, угол и расстояния → GeoJSON узлов | Угол в градусах, расстояния в метрах | STR-004, NFR-PERF-003 | test_controller.py, tests/science/test_nodes.py |
| custom_rank | DEM + JSON профиля → ZIP с пользовательским рангом | Только валидный профиль, отдельно от Geological Order | RANK-002, NFR-PERF-003 | test_ranking_profiles.py |
| rank_profile_editor | Веса, пороги и идентификатор → JSON профиля | Отдельный профиль, не менять научный default | RANK-002, NFR-PERF-003 | test_ranking_profiles.py |
| review_snapshot | Результат, FID, эксперт, решение, предыдущий снимок при продолжении → Новый JSON снимка | Один эксперт, неизменяемая история, G1–G3 отдельно от порядка | REV-001, REV-002, REV-003, REV-006, RANK-003, NFR-REL-001, NFR-REPRO-001 | test_review_dataset.py |
| dataset_export | Снимок ревизии, размер и шаг → ZIP chips, masks, manifest | Пространственное разделение. Проверять источник | DS-001, DS-002, DS-003, NFR-REL-001, NFR-REPRO-001 | test_review_dataset.py |
| artifact_catalog | Снимки, модель и набор данных → Ревизии, сведения о модели, выбор данных | Требуется схема 6. Для экспорта dataset отдельный Worker | REV-003, REV-006, ML-002, NFR-PERF-003 | test_review_dataset.py |
| tuning_preview | DEM + band → JSON сравнения | Предварительная оценка, без автоприменения | ENS-001, UI-001, NFR-REL-001, NFR-REPRO-001 | test_controller.py, tests/science/test_tuning.py |
| review_advice | Результат, расстояние, снимок → JSON рекомендаций | Никакого автоматического экспертного решения | REV-002, UI-001, NFR-REL-001, NFR-REPRO-001 | test_review_dataset.py, tests/science/test_review_advice.py |
| scientific_report | DEM + язык → HTML или PDF | Проверенные результаты источника, без выбранной экспертной ревизии | REP-001, NFR-REL-001, NFR-REPRO-001 | test_bundle_smoke.py |
| osm_import | GeoJSON, GPKG со слоем или PBF → GeoJSON контекста | Явная атрибуция, лимиты адаптера | DATA-005, OSM-001, NFR-REL-001, NFR-REPRO-001 | test_geological_overlay.py |
| osm_open | Подготовленный GeoJSON → Слой карты | Локально, проверка источника | OSM-001, NFR-PERF-003 | test_geological_overlay.py |
| osm_online | Область, типы объектов → GeoJSON OSM | Только явный запрос с сетью | OSM-001, NFR-OFF-001, NFR-REL-001, NFR-REPRO-001 | test_osm_online.py |
| forest_train | Dataset, снимок и seed → ZIP классической модели | Разделение выборок, привязка модели к данным | ML-001, ML-002, NFR-REL-001, NFR-REPRO-001 | test_classical_model_workflow.py |
| consensus_preview | 2–8 снимков, решения арбитра → Предпросмотр и отдельный JSON | Проверка источника и подтверждение digest | REV-004, REV-005, NFR-REL-001, NFR-REPRO-001 | test_review_dataset.py |

## Взаимодействия вне actions

Префикс desktop.local. UI_ONLY, Worker не требуется, версия алгоритма неприменима. Указана точка обработки, не вымышленное имя QAction. Выбор кандидата ещё не записывает решение. Внутренние кнопки диалогов относятся к родительскому маршруту. Инвентарь bindings служит указателем, он не даёт отдельный ID каждому динамическому элементу.

| ID | Зона | Обработчик | Эффект | Требования | Связанный тест |
|---|---|---|---|---|---|
| workspace | ProjectWindow | _select_workspace | workspace key → projectToolbar / Settings | UI-001, NFR-UX-001 | test_workspace.py |
| preferences | Settings | Preferences._save | language + workspace → QSettings | UI-002, NFR-UX-001 | test_workspace.py |
| algorithm | processing | _algorithm_changed | method key → поля и tile | UI-004, NFR-UX-001 | test_workspace.py |
| whats_this | ProjectWindow | QWhatsThis.createAction | Shift+F1 → текст поля | UI-003, NFR-UX-001 | test_workspace.py |
| length | processing | _length_example | порог → схема | UI-003, NFR-UX-001 | test_workspace.py |
| support | processing | _support_example | σ и отсечение → схема | UI-003, NFR-UX-001 | test_workspace.py |
| error | ProjectWindow | _show_job_error | ошибка задания → подробности | UI-004, NFR-UX-001 | test_workspace.py |
| select | layers | _show_layer + _layer_selected | элемент дерева → свойства и выбор | UI-001, NFR-UX-001 | test_controller.py |
| visible | layers | _layer_changed | флажок → видимость слоя | UI-001, NFR-UX-001 | test_controller.py |
| opacity | properties | _opacity_changed | 0…100 % → перерисовка | UI-001, NFR-UX-001 | test_controller.py |
| zoom | MapCanvas | wheelEvent | колесо → масштаб вида | UI-001, NFR-UX-001 | test_map_canvas.py |
| pan | MapCanvas | ScrollHandDrag | перетаскивание → область вида | UI-001, NFR-UX-001 | test_map_canvas.py |
| candidate | MapCanvas | mousePressEvent → _pick_candidate | Shift + ЛКМ на видимом слое → кандидат | REV-001, NFR-UX-001 | test_map_canvas.py |
| dock.layers | layers | toggleViewAction | меню → видимость панели | UI-001, NFR-UX-001 | test_workspace.py |
| dock.processing | processing | toggleViewAction | меню → видимость панели | UI-001, NFR-UX-001 | test_workspace.py |
| dock.properties | properties | toggleViewAction | меню → видимость панели | UI-001, NFR-UX-001 | test_workspace.py |
| dock.reviewStudio | reviewStudio | toggleViewAction | меню → видимость панели | UI-001, NFR-UX-001 | test_workspace.py |

## Обратное покрытие Core

| Дескриптор | Вход → выход | Действие |
|---|---|---|
| canny_hough@1.0.0 | source → vector | run, batch, detection_window |
| canny_hough@1.1.0 | source → vector | run, batch, detection_window |
| canny_hough@1.2.0 | source → vector | run, batch, detection_window |
| canny_hough@1.3.0 | source → vector | run, batch, detection_window |
| canny_hough@1.4.0 | source → vector | run, batch |
| canny_hough@1.5.0 | source → vector | run, batch |
| compare_expert_snapshots@1.0.0 |  → consensus_preview | consensus_preview |
| curvature_laplacian@1.0.0 | source → raster | run, batch |
| dem_tuning_preview@1.0.0 | source → tuning_preview | tuning_preview |
| edlines@1.0.0 | source → vector | run, batch, detection_window |
| expert_review_snapshot@1.0.0 |  → annotation_snapshot | Нет прямой команды в этом срезе |
| expert_review_snapshot@1.1.0 |  → annotation_snapshot | review_snapshot |
| export_expert_consensus@1.0.0 |  → consensus_snapshot | consensus_preview |
| export_scientific_report@1.0.0 | source → scientific_report | scientific_report |
| export_scientific_report_pdf@1.0.0 | source → scientific_report | scientific_report |
| global_canny_geopackage@1.0.0 | source → global_detection_geopackage | export_global |
| guarded_canny_geojson@1.0.0 | source → detection_geojson | export_guarded |
| import_osm_context@1.0.0 |  → osm_context | osm_import |
| import_osm_geopackage@1.0.0 |  → osm_context | osm_import |
| import_osm_pbf@1.0.0 |  → osm_context | osm_import |
| local_relief@1.0.0 | source → raster | run, batch |
| log_hough@1.0.0 | source → vector | run, batch, detection_window |
| log_hough@1.1.0 | source → vector | run, batch, detection_window |
| lsd@1.0.0 | source → vector | run, batch, detection_window |
| multidirectional_hillshade@1.0.0 | source → raster | run, batch |
| query_osm_overpass@1.0.0 |  → osm_context | osm_online |
| review_candidate_advice@1.0.0 |  → review_advice | review_advice |
| review_dataset_export@1.0.0 |  → dataset_archive | dataset_export |
| slope@1.0.0 | dem → raster | run, batch |
| standard_ensemble_export@1.0.0 | source → standard_ensemble | standard_ensemble |
| tpi@1.0.0 | source → raster | run, batch |
| train_review_extra_trees@1.0.0 |  → classical_model | forest_train |
| train_review_forest@1.0.0 |  → forest_model | forest_train |
| train_review_gradient_boost@1.0.0 |  → classical_model | forest_train |

Hillshade 2.0.1 вынесен в legacy_worker. Граница инвентаризации охватывает Desktop и доступные оттуда вызовы, а также опубликованные в исследованных модулях дескрипторы. Внутренние математические функции, CLI и команды внешнего QGIS не становятся QAction автоматически.

## Сопоставление команд оригинала 0.10.0

125 уникальных ID. В design_crosswalk для каждого указаны область требований, статус и связанные команды. related_actions означает соседний маршрут, не автоматическую замену. 31 запись с непустыми refs, 94 без прямых связей, включая ws.smart. Для них audit_context — предложенная область проверки. 77 пар parameter_id/help_id сверены с карточками. Схемы архива не требуют полной трассировки. Внутренние 116 ключей аудита учитываются отдельно.

| ID макета | Ссылка | Связанные QAction | Статус |
|---|---|---|---|
| cmd.detection.window.canny_hough | canny_hough@1.0.0 | run, batch, detection_window | PARTIAL |
| cmd.detection.global | canny_hough@1.5.0 | run, batch | PARTIAL |
| cmd.detection.window.log_hough | log_hough@1.0.0 | run, batch, detection_window | PARTIAL |
| cmd.detection.window.lsd | lsd@1.0.0 | run, batch, detection_window | PARTIAL |
| cmd.detection.window.edlines | edlines@1.0.0 | run, batch, detection_window | PARTIAL |
| cmd.ensemble | standard_ensemble_export@1.0.0 | standard_ensemble | PARTIAL |
| cmd.review.compare | compare_expert_snapshots@1.0.0 | consensus_preview | PARTIAL |
| cmd.dataset.export | review_dataset_export@1.0.0 | dataset_export | PARTIAL |
| cmd.report.dem | export_scientific_report@1.0.0 | scientific_report | PARTIAL |
| cmd.report.pdf | export_scientific_report_pdf@1.0.0 | scientific_report | PARTIAL |
| cmd.report.accepted | — | — | CCR_REQUIRED |
| cmd.help.open | — | — | UI_ONLY |

## Изменения 0.11.0

137 ID, включая 78 параметров, 32 страницы, 23 команды, 3 панели, 1 окно. Все прежние строки сохранены. Новые команды не декларируют operation. Указанные ниже действия относятся к демо, не к дополнительным QAction. Связи с FR/NFR по каждому ID приведены в [каталоге](UI_PARAMETER_CATALOG.json).

| Новые ID | Граница |
|---|---|
| cmd.menu.post, cmd.detection.guide, cmd.states | Навигация и объяснения без Worker |
| cmd.ensemble.matrix, cmd.match.example, cmd.post.pairs | Учебное сравнение без пересчёта Core |
| cmd.review.original, cmd.export.viewport | Просмотр оригинала и снимок вида, без публикации результата |
| cmd.review.endpoint, cmd.str.disk, cmd.session.backup | Для переноса семантики нужен контракт |
| param.component | Частичное соответствие LSM, локальный выбор представления |

## Дифференциальная проверка 0.11.1

На SHA ad6370b4ad26d4a6d15d30fd41c1e6fd038916c3 подтверждены 116 уникальных аудиторских ID (32 действия, 17 локальных взаимодействий, 24 поля, 43 карточки). Это другая система имён, чем 145 ID оригинала. Сверка текущих исходников, обеих локалей, привязок и списка дескрипторов не выявила изменения приложения. 32 страницы/этапа, 78 параметров, 31 команда, три панели и одно окно макета. Сохранились все 137 ID предыдущей версии. Изменились технические поля 13 карточек (check, sun, alt, z, vertical, scale, logSigma, logThreshold, votes, angle, support, cut, radiusTPI).

Каждая строка design_crosswalk содержит исходный список requirements и review в trace_review. Критерий direct — конкретная функция контролирует предмет требования. context_only — родительский сценарий или непрямая связь, не доказывающая реализацию. proposed — отсутствующая в оригинале предметная ссылка для обсуждения. Объединение первых двух точно восстанавливает refs, третья группа с ними не пересекается. Оценка относится к назначению поля, не к приёмке FR. У cmd.session.backup нет прямого требования совместимости учебного файла с проектом.

Из 1039 исходных ссылок 225 прямых у 134 ID, 814 контекстных у 130 ID. Дублей внутри refs нет. Для 26 ID предложены 33 дополнения. У 12 ID исходный набор точно соответствует предложенному. Например, logSigma относится к DET-002, однако наследует и DET-003/004. Панель помощника с UI-003 требует ещё UI-002 для справки. Для cmd.states нужен UI-004 вместо восьми требований проекта. ws.dashboard с 16 NFR не подтверждает ни безопасность хранения, ни независимость Core от Qt.

| Новая ссылка | Фактический маршрут Desktop | Ограничение |
|---|---|---|
| cmd.guarded | run → canny_hough 1.4.0 | Проверка схемы и размеров |
| cmd.refine | run → canny_hough 1.2.0 | Только допустимый профиль постобработки |
| cmd.scale | run → canny_hough 1.3.0 | Фактор 1…16, без refine и метрического порога |
| cmd.upgrade | upgrade | Явное обновление, резервная копия, никакой автоконверсии |
| cmd.relink | relink | Проверка checksum и ревизии |
| cmd.catalog | artifact_catalog | Доступность каталога по формату |
| cmd.export_guarded | export_guarded | Отдельный GeoPackage, без публикации в проекте |
| cmd.export_global | export_global | Аналогично, глобальная обработка |

Все восемь имеют execution=reference_only, без пары operation/revision. Не добавлять восемь транспортных команд по их именам. Поле execution макета и выполнение действия в Qt проверяются отдельно. 10 точных имён и версий не доказывают совместимость параметров. [Ограничения](UI_CORE_COMPATIBILITY.md).
