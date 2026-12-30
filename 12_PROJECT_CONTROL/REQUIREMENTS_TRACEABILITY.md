# Requirements Traceability Matrix

Матрица связывает требование, спецификацию, модуль и приёмочный тест.
Implementation/test evidence заполняются только по фактическим результатам.
Статус реализации определяется словарём ниже; проектный приёмочный тест в нормативном каталоге не является evidence.

Срез передачи на `61a6daa3bdc37570befd80b1b3500e593742c288` (#120), развитие таблицы #79. [62 FR и 16 NFR по слоям](../docs/handover/REQUIREMENTS_STATUS.md). Статусы нижеследующих исторических разделов относятся к указанным этапам. Полная приёмка V1.0 остаётся открытой.

| Requirement ID | Спецификация | Модуль | Приоритет | Приёмочный тест | Текущий статус |
|---|---|---|---:|---|---|
| PROJ-001 | PROJECT_STORAGE | project | P0 | create/save/reopen E2E | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-002 | PROJECT_STORAGE | project | P0 | create/save/reopen E2E | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-003 | PROJECT_STORAGE | source resolver | P0 | reference/copy/missing/relink | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-004 | PROJECT_STORAGE | source resolver | P0 | Desktop Locate/Relink for Reference, bound confirmation, preserved history and same-path map refit (#91), multi-DEM selection and revision isolation in tests/desktop/test_relink.py (UI-004, ENS-001, BAT-001). Two same-name missing sources: numbered tree/selector, original and replacement paths, cancellation, restore in reverse order, historical GeoJSON byte comparison. #119 coverage retained on #120 Ubuntu + Windows offscreen, AC-PROJ-002, runs 52768666961 and 52770529150. Native dialogs pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-008 | PROJECT_STORAGE | source resolver | P0 | reference/copy/missing/relink | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-005 | DATA_MODEL | catalog.jobs/events | P1 | журнал эксперимента и событий, сохранение связей | `IN_PROGRESS` |
| PROJ-006 | METADATA_SCHEMA | project manifest | P0 | Project manifest schema | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-007 | METADATA_SCHEMA | project manifest | P1 | Explicit upgrade to Manifest 2.3 / SQLite 6, verified backup and recovery. Actual predecessor refuses incompatible states before writing (#78). | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-001 | DEM_PROCESSING | data.raster/preflight | P0 | raster fixture matrix | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-002 | DEM_PROCESSING | data.raster/preflight | P0 | Raster fixtures. AC-DATA-001 stored DEM inspection in Properties (grid, units, calibration, mask, original inspection resource estimates), RU/EN missing Reference reopen in tests/desktop/test_controller.py::test_preflight_shows_grid_and_calibration_from_stored_dem | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-008 | DEM_PROCESSING | data.raster/preflight | P0 | raster fixture matrix | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-009 | DEM_PROCESSING | data.raster/preflight | P0 | raster fixture matrix | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-003 | INPUT_OUTPUT_FORMATS | data.adapters | P1 | Georeferenced palette and RGB(A) GeoTIFF overlays. Persistent context catalog and clean Windows acceptance pending. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-004 | INPUT_OUTPUT_FORMATS | data.adapters | P1 | Geological fault lines from a single spatial GeoPackage layer, Shapefile or RFC 7946 input (#77). Bounded local context only. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-006 | INPUT_OUTPUT_FORMATS | data.adapters | P0 | CRS regression with source unchanged | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-005 | OSM_INTEGRATION | integrations.osm | P1 | local/online provenance | `IN_PROGRESS` |
| OSM-001 | OSM_INTEGRATION | integrations.osm | P1 | partial: local GeoJSON, GeoPackage, bounded PBF and explicit Overpass ways candidate with Qt overlay and attribution; live service/runtime evidence, richer queries and catalog pending | `IN_PROGRESS` |
| DATA-007 | PERFORMANCE_REQUIREMENTS | data.windowed | P0 | Slope 1.0.0, 1024 px windows on 1k/5k/10k/20k masked analytic DEM, Worker from 57a3408. [Windows 52770028451](https://github.com/NickBurk/Lineament-Studio-Dependencies/actions/runs/52770028451) and [metrics](../V1_RELEASE_COMPLETION.md#slope-119). Owner hardware and mosaic pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PRE-001 | DEM_PROCESSING | preprocessing | P0 | analytic surface fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PRE-002 | DEM_PROCESSING | preprocessing | P1 | analytic surface fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PRE-003 | DEM_PROCESSING | preprocessing | P1 | analytic surface fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-001 | DETECTION_ENGINE | detection.canny/log | P0 | Canny/Hough bounded and whole-DEM modes, mixed validity, global voting and persisted minimum-votes selection (#76). Regional and target hardware evidence pending. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-002 | DETECTION_ENGINE | detection.canny/log | P0 | synthetic edge/step/impulse | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-003 | DETECTION_ENGINE | detection.lsd/edlines/hough | P1 | synthetic line fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-004 | DETECTION_ENGINE | detection.lsd/edlines/hough | P1 | synthetic line fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-005 | DETECTION_ENGINE | detection.lsd/edlines/hough | P1 | synthetic line fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-006 | CORE_ARCHITECTURE | algorithm registry | P2 | adapter version/parameter contract | `IN_PROGRESS` |
| POST-001 | DETECTION_ENGINE | postprocessing | P0 | geometry/merge regression | `VERIFIED_IN_SUPPORTED_PROFILE` |
| POST-002 | DETECTION_ENGINE | postprocessing | P0 | geometry/merge regression | `VERIFIED_IN_SUPPORTED_PROFILE` |
| POST-003 | DETECTION_ENGINE | postprocessing | P0 | geometry/merge regression | `VERIFIED_IN_SUPPORTED_PROFILE` |
| ENS-001 | ENSEMBLE_ANALYSIS | ensemble | P0 | Desktop/Worker runs bounded fixed 24-direction/scale plan; Desktop reference timings (50265236812) and last matching session run. Single and matching-coverage comparisons now include full-DEM 1.5.0 results (tests/data/test_guarded_project.py). tests/desktop/test_bundle_smoke.py and scripts/smoke_windows_bundle.py cover Single followed by six inputs, refinement, two scales, full I/D/S/M and statistics. Qualified Windows smoke 52669547328 on 57a3408 plus tests/desktop/test_standard_ensemble.py. Regional acceptance pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| ENS-002 | ENSEMBLE_ANALYSIS | ensemble | P0 | single/matching tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| MSC-001 | MULTISCALE_ANALYSIS | multiscale | P0 | resolution/matching tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| LSM-001 | LSM_SPECIFICATION | support | P0 | partial: bounded I/D/S/M archive on a common projected grid, independent calibration and regional validation pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| LSM-002 | LSM_SPECIFICATION | support | P1 | range/NoData/ablation | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-001 | STRUCTURAL_ANALYSIS | structural | P0 | geometry/circular/density tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-002 | STRUCTURAL_ANALYSIS | structural | P1 | geometry/circular/density tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-003 | STRUCTURAL_ANALYSIS | structural | P1 | partial: Desktop uniform disk length/count GeoTIFF export, native affine and explicit coverage mask | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-004 | STRUCTURAL_ANALYSIS | structural | P1 | partial: bounded intersections, near-miss convergence and junction evidence in Desktop GeoJSON export; local LSM and geological interpretation excluded | `VERIFIED_IN_SUPPORTED_PROFILE` |
| RANK-001 | RANKING_SYSTEM | ranking | P0 | profile/geological separation | `VERIFIED_IN_SUPPORTED_PROFILE` |
| RANK-002 | RANKING_SYSTEM | ranking | P1 | partial: Desktop authoring and export of versioned JSON geometry profiles with metric, direction, weight, normalization and thresholds; broader cohort evidence pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| RANK-003 | RANKING_SYSTEM | ranking | P1 | Separate attributed Geological Order, independent of geometric ranking (#45). Broader import acceptance pending. | `IN_PROGRESS` |
| REV-001 | INDEPENDENT_ANNOTATION | review | P1 | Independent detached Annotation Sets and verified immutable project histories (#78). Complete review queue still pending. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-002 | INDEPENDENT_ANNOTATION | review | P1 | Status transitions and selection by mapped candidate, export from an exact historical revision (#78). | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-003 | INDEPENDENT_ANNOTATION | review | P1 | independent import/compare/consensus | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-004 | INDEPENDENT_ANNOTATION | review | P1 | independent import/compare/consensus | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-005 | INDEPENDENT_ANNOTATION | review | P1 | independent import/compare/consensus | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-006 | INDEPENDENT_ANNOTATION | review | P1 | Annotation identity and revision checksum checks on import. Existing histories must match the submitted prefix (#78). | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DS-001 | DATASET_BUILDER | datasets | P1 | Desktop and Worker export of GeoTIFF chips and masks from a detached snapshot or selected catalog revision (#78). Full studio UX pending. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DS-002 | DATASET_BUILDER | datasets | P1 | partial: separated territories with guard strips within one source raster; independent-survey validation pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DS-003 | DATASET_BUILDER | datasets | P1 | Dataset and chip source, review revision and candidate provenance (#78). | `VERIFIED_IN_SUPPORTED_PROFILE` |
| ML-001 | ML_ENGINE | ml | P1 | Random Forest, Extra Trees and Gradient Boosting, spatial split and held-out metrics. Independent regional validation pending. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| ML-002 | ML_ENGINE | ml | P1 | Archive validation (#74), immutable registry with source, dataset, selected annotation digest, version, features, split and metrics (#78). No execution of model state on registration. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| UI-001 | UI_UX_SPECIFICATION | desktop.ui | P0 | Nine workspace groups (50272665542), Settings for startup language and workspace (50275207812). UI-INT-01 win.main, ui-design/v0.11.1-shell.1, test_window_shell_preserves_workspace_and_project. UI-INT-03 ten shell.1 routes preserve the live map and job state (RU/EN). UI-INT-04 shell.1 UI-C user-local Qt profiles, map focus and detached panel recovery (test_layouts.py). Physical monitor removal and accessibility pending. UI-INT-05 window-local light and dark palettes (test_themes.py). UI-INT-06 shell.1 route captions, RU Qt controls (test_shell_language.py). Native Windows appearance and full workspace depth pending | `IN_PROGRESS` |
| UI-002 | UI_UX_SPECIFICATION | desktop.ui | P1 | UI-INT-07 shell.1 panel.assistant and cmd.help.open (test_assistant.py), UI-INT-08 offline RU/EN list of enabled processing fields from Qt help, keyboard focus and method-specific units (test_assistant.py). Full descriptor coverage and CCR-UI-02 pending | `IN_PROGRESS` |
| UI-003 | UI_UX_SPECIFICATION | desktop.ui | P1 | Hough length and LSM sigma/cutoff examples, RU/EN shared extent and contrast tests. Other parameter examples pending | `IN_PROGRESS` |
| UI-004 | UI_UX_SPECIFICATION | desktop.ui | P0 | UI-INT-02 shell.1 cmd.menu.post and Windows dock toggles (test_postprocessing_navigation_and_dock_menu). #79 covers parameter initialization, positive minima, method selection and keyboard navigation. Full accessibility and workspaces pending. | `IN_PROGRESS` |
| BAT-001 | FUNCTIONAL_REQUIREMENTS | workflow.batch | P1 | batch integration | `VERIFIED_IN_SUPPORTED_PROFILE` |
| QGIS-001 | QGIS_PLUGIN | qgis_adapter | P1 | partial: isolated SINGLE/Hillshade/24-configuration Ensemble Processing, native GeoPackage/GeoTIFF and clean-profile Linux QGIS 3.40.6 including saved Hillshade Modeler and two-row Batch; Windows QGIS and distributed installation pending | `IN_PROGRESS` |
| GEE-001 | GEE_INTEGRATION | integrations.gee | P2 | optional adapter test | `NOT_STARTED` |
| EXP-001 | INPUT_OUTPUT_FORMATS | export/report | P0 | Export round-trip | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REP-001 | FUNCTIONAL_REQUIREMENTS | reports | P1 | IN_PROGRESS: offline HTML and PDF export with projected DEM map, axial chart and verified detector parameters; release acceptance pending | `IN_PROGRESS` |
| NFR-REL-001 | NON_FUNCTIONAL_REQUIREMENTS | jobs/worker | — | crash isolation, cancel/restart | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-REL-002 | NON_FUNCTIONAL_REQUIREMENTS | jobs/worker | — | crash isolation, cancel/restart | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-DATA-001 | PROJECT_STORAGE | storage/catalog | — | write recovery, traversal rejection | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-DATA-002 | PROJECT_STORAGE | storage/catalog | — | Write recovery, traversal rejection, LS-AUD-007 live control file checks (test_project.py). External substitution and full untrusted-project acceptance open | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-PERF-001 | PERFORMANCE_REQUIREMENTS | resources/desktop | — | 1k–20k, RAM, event-loop latency. [Linux synthetic Slope 1k–20k](../docs/handover/ALGORITHM_STATUS.md) only. Target Windows hardware pending | `IN_PROGRESS` |
| NFR-PERF-002 | PERFORMANCE_REQUIREMENTS | resources/desktop | — | Slope 1.0.0, 1024 px windows on 1k/5k/10k/20k masked analytic DEM, Worker from 57a3408. [Windows 52770028451](https://github.com/NickBurk/Lineament-Studio-Dependencies/actions/runs/52770028451) and [metrics](../V1_RELEASE_COMPLETION.md#slope-119). Owner hardware and mosaic pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-PERF-003 | PERFORMANCE_REQUIREMENTS | resources/desktop | — | 1k–20k, RAM, event-loop latency | `IN_PROGRESS` |
| NFR-REPRO-001 | METADATA_SCHEMA / SCIENTIFIC_VALIDATION | provenance | — | manifest completeness, repeatability | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-REPRO-002 | METADATA_SCHEMA / SCIENTIFIC_VALIDATION | provenance | — | manifest completeness, repeatability | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-COMP-001 | CORE_ARCHITECTURE / API_CONTRACTS | contracts/worker | — | запрет GUI imports, IPC compatibility | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-COMP-002 | CORE_ARCHITECTURE / API_CONTRACTS | contracts/worker | — | запрет GUI imports, IPC compatibility | `IN_PROGRESS` |
| NFR-UX-001 | UI_UX_SPECIFICATION | desktop | — | #93 Worker job/batch diagnostics and immediate reopen (50271003311). Coverage of other errors pending | `IN_PROGRESS` |
| NFR-UX-002 | UI_UX_SPECIFICATION | desktop | — | shared keyboard menus (#90), manual focus inspection pending | `IN_PROGRESS` |
| NFR-OFF-001 | MASTER_TZ / NON_FUNCTIONAL_REQUIREMENTS | core/adapters | — | network-disabled Ubuntu Desktop/Worker, review, dataset, Ensemble and three ML paths (50265300071, 50265987004). Offline Windows pending | `IN_PROGRESS` |
| NFR-SEC-001 | NON_FUNCTIONAL_REQUIREMENTS | contracts/storage | — | #93 Desktop suppresses raw Worker stderr. test_worker_stream_limits_and_clean_retry covers live draining, bounded JSONL and retry (NFR-PERF-003, NFR-UX-001). Offline marker checks 50265300071/50265987004. Full secret scan pending | `IN_PROGRESS` |
| NFR-SEC-002 | NON_FUNCTIONAL_REQUIREMENTS | contracts/storage | — | secret scan, malformed manifest/archive fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |

`—` в колонке приоритета NFR означает, что нормативный каталог не присваивает priority.
[OQ-33](OPEN_QUESTIONS.md)

`AC-REL-001` — сценарий приёмки bundle из [Acceptance Criteria](../01_REQUIREMENTS/ACCEPTANCE_CRITERIA.md)
и [Release Requirements](../10_DELIVERY/RELEASE_REQUIREMENTS.md). Отдельный нормативный ID
`BUILD-001` в каталоге требований отсутствует. Вопрос регистрации релизных требований — OQ-33.

FR priorities come from the [functional requirements catalogue](../01_REQUIREMENTS/FUNCTIONAL_REQUIREMENTS.md).
The PRE priority discrepancy is resolved by DEC-A35 / ACR-004 (Option A); broader OQ-30 remains OPEN.
[Change requests](../docs/parallel/CONTRACT_CHANGE_REQUESTS.md)

## Интеграция каталога и форматов

[Core CI #79](https://github.com/NickBurk/Lineament-Studio/actions/runs/49932374851) и [JUnit и отказы исторического читателя](https://github.com/NickBurk/Lineament-Studio/actions/runs/50035418735) подтверждают интеграционный профиль. [Сборка Beta.2](https://github.com/NickBurk/Lineament-Studio-Dependencies/actions/runs/49927564151) и [проверка скачанных пакетов](https://github.com/NickBurk/Lineament-Studio-Dependencies/actions/runs/49932101667) относятся только к #78, до изменений интерфейса #79. Для доступа к этим двум запускам нужны права на приватный репозиторий.

- DATA-003/004 — `infrastructure/gis/geological_raster.py`, `geological_faults.py` и `tests/desktop/test_geological_overlay.py`.
- DET-001 и UI-004 — `lineament_desktop/controller.py`, `tests/desktop/test_controller.py`, `tests/desktop/test_workspace.py` и `tests/science/test_global_hough.py`.
- PROJ-007, REV, DS и ML — `infrastructure/data/artifact_catalog.py`, `model_archive.py`, `tests/data/test_ml_dataset.py`, `tests/desktop/test_review_dataset.py` и `scripts/check_catalog_predecessor.py`. [Проверка обновления проекта на Windows](https://github.com/NickBurk/Lineament-Studio/actions/runs/49831401742) охватывает переход с 2.2 на 2.3, экспорт из предыдущей ревизии и связь модели с выбранной разметкой.

Чистая Windows 10, безопасность нативных библиотек, региональная валидация и проверка на целевом ноутбуке остаются открытыми.

## Phase 1 evidence

The acceptance test column above describes full requirement verification. Product-level acceptance
remains pending for requirements whose behavior depends on later phases. The following rows
record the Phase 1 contribution without assigning a product-level VERIFIED status on that basis.
The wheel and contract results are recorded in the [Phase 1 report](../docs/PHASE_1_REPORT.md).

| Requirement | Phase 1 contribution and evidence | Full requirement status |
|---|---|---|
| NFR-COMP-001 | Stdlib-only Core and isolation smoke in Core CI | VERIFIED_IN_SUPPORTED_PROFILE; product packaging remains open |
| NFR-COMP-002 | Preflight, version matrix and job/event round-trips in test_wire_lifecycle and test_worker_exchange | IN_PROGRESS. Desktop and QGIS integration pending |
| NFR-REL-001 | Subprocess early exit detected by replay in test_worker_exchange | IN_PROGRESS. GUI fault-injection pending |
| NFR-REL-002 | Cancel vs. finalization and result visibility in test_wire_lifecycle | IN_PROGRESS. Durable recovery gate remains mandatory |
| NFR-SEC-001 | Fixed public diagnostics and unknown diagnostic field rejection in test_wire_lifecycle | IN_PROGRESS. Logs and product manifests pending |
| NFR-SEC-002 | Bounded strict JSONL framing in test_wire_lifecycle | IN_PROGRESS. Manifest/archive import remains pending |
| NFR-UX-001 | Stable codes with fixed explanations in test_wire_lifecycle | IN_PROGRESS. GUI error states pending |
| DET-006 | Versioned registry and parameter validation in test_domain_application | IN_PROGRESS. Detector adapter implementation pending |
| RANK-001 / RANK-003 | Distinct rank and geological values in test_domain_application | IN_PROGRESS. Calculation and expert assignment pending |
| DATA-002 / DATA-009 | Explicit CRS states and units in test_domain_application | IN_PROGRESS. Dataset preflight and transformations pending |
| PROJ-003 / PROJ-006 / PROJ-008 | Project/source UUID references in test_domain_application | NOT_STARTED at product level. Storage remains in Phase 2 |
| BAT-001 | One-job ordering and new UUID per retry documented in API Contracts | Partial development profile. One project, 2–32 DEMs, exact Worker lifecycle and durable reopen. Cross-project and persisted plan coverage pending |
| NFR-REPRO-001 | Exact algorithm and result versions in test_wire_lifecycle | IN_PROGRESS. Persistent provenance remains pending |

## Правило завершения
Ни одно требование не считается завершённым, пока не указаны implementation reference, test
reference, status и evidence. Статусы: `NOT_STARTED` — работы нет; `IN_PROGRESS` — часть требования реализуется или проверена;
`IMPLEMENTED_UNVERIFIED` — заявленная реализация не имеет выполненной проверки;
`VERIFIED_IN_SUPPORTED_PROFILE` — реализованный объём прошёл проверки в документированном
ограниченном development profile, но полное продуктовое требование не принято;
`VERIFIED` — полностью принято всё нормативное требование; `BLOCKED` — продолжение
зависит от открытого решения или внешнего условия; `DEFERRED` — явно перенесено.
Изменение требования обновляет матрицу. Ни одна строка ниже не имеет статуса `VERIFIED`.

## Phase 2–3 vertical slice evidence

Scope: CPython 3.11 candidate dependencies and supported local storage. Implementation
references are repository-root-relative paths; test evidence is listed separately. Test IDs refer to
actual repository files; parametrized tests include all collected cases. Historical
execution evidence: [Push CI 46027699055](https://github.com/NickBurk/Lineament-Studio/actions/runs/46027699055)
and [PR CI 46027707459](https://github.com/NickBurk/Lineament-Studio/actions/runs/46027707459),
each with Ubuntu/Windows JUnit artifacts for HEAD `23599407`. Corrective HEAD
`6bd83fa18dc11c30abc4b5f344ff0c6de04383f9` passed exact-head Ubuntu/Windows
PR and Push CI; see the hardening evidence below. The CI run does not establish
Windows standalone GIS bundle compatibility or product acceptance.

| Requirement ID | Normative priority | Implemented scope | Implementation reference | Exact test ID or command | Evidence reference | Remaining scope | Status |
|---|---|---|---|---|---|---|---|
| PROJ-001 | P0 | Backend create/open/save/close | src/lineament_core/infrastructure/data/project.py | tests/integration/test_vertical_slice.py::test_smoke_reopens_in_fresh_process | Previous Push/PR CI JUnit | Desktop workflow | IN_PROGRESS |
| PROJ-002 | P0 | Fresh process restores source and result | src/lineament_core/infrastructure/data/project.py | tests/integration/test_vertical_slice.py::test_smoke_reopens_in_fresh_process | Previous Push/PR CI JUnit | GUI restart/layer state | VERIFIED_IN_SUPPORTED_PROFILE |
| PROJ-003 | P0 | Reference/Copy backend choice | src/lineament_core/infrastructure/data/project.py | tests/gis/test_raster.py::test_external_dependencies_rejected_for_reference_and_copy | Previous Push/PR CI JUnit | User-facing choice | IN_PROGRESS |
| PROJ-004 | P0 | Missing, drift and confirmed relink backend | src/lineament_core/infrastructure/data/project.py | tests/data/test_project.py::test_missing_drift_and_relink | Previous Push/PR CI JUnit | Desktop Locate/Relink | IN_PROGRESS |
| PROJ-005 | P1 | Publication/relink receipts and job IDs | src/lineament_core/infrastructure/data/project.py | tests/data/test_result_provenance.py::test_result_process_death | Previous Push/PR CI JUnit | Experiment/event journal | IN_PROGRESS |
| PROJ-006 | P0 | Versioned UTF-8 .lspx and catalog witness | src/lineament_core/infrastructure/data/manifest.py; src/lineament_core/infrastructure/data/project.py | tests/data/test_project.py::test_unsupported_manifest_is_preserved | Previous Push/PR CI JUnit | Product format interoperability | VERIFIED_IN_SUPPORTED_PROFILE |
| PROJ-007 | P1 | Reject unsupported versions without mutation | src/lineament_core/infrastructure/data/manifest.py; src/lineament_core/infrastructure/data/project.py | tests/data/test_result_provenance.py::test_legacy_manifest_is_rejected_without_rewrite | Previous Push/PR CI JUnit | Migration and rollback | IN_PROGRESS |
| PROJ-008 | P0 | Missing/drift/sidecar detection | src/lineament_core/infrastructure/data/project.py; src/lineament_core/infrastructure/gis/raster.py | tests/data/test_project.py::test_missing_drift_and_relink | Previous Push/PR CI JUnit | GUI error surface | VERIFIED_IN_SUPPORTED_PROFILE |
| DATA-001 | P0 | Self-contained GeoTIFF DEM import | src/lineament_core/infrastructure/data/project.py; src/lineament_core/infrastructure/gis/raster.py | tests/integration/test_vertical_slice.py::test_smoke_reopens_in_fresh_process | Previous Push/PR CI JUnit | Other reader profiles | VERIFIED_IN_SUPPORTED_PROFILE |
| DATA-002 | P0 | Preflight grid, units, NoData, statistics | src/lineament_core/infrastructure/gis/raster.py | tests/gis/test_raster.py::test_preflight | Previous Push/PR CI JUnit | More CRS/unit profiles | VERIFIED_IN_SUPPORTED_PROFILE |
| DATA-003 | P1 | No geology raster importer | — | — | — | Full geologic raster import | NOT_STARTED |
| DATA-004 | P1 | Bounded fault GeoJSON overlay; GeoPackage driver smoke | src/lineament_core/infrastructure/gis/geological_faults.py | tests/gis/test_runtime.py::test_vector_geopackage_with_same_gdal | Previous Push/PR CI JUnit | Geology vector project import | IN_PROGRESS |
| DATA-005 | P1 | No OSM import | — | — | — | Local and online OSM import | NOT_STARTED |
| DATA-006 | P0 | Hillshade keeps CRS; candidate coordinate transform verified only in runtime tests | src/lineament_core/science/hillshade.py | tests/gis/test_runtime.py::test_offline_runtime_inventory_and_geopackage | Previous Push/PR CI JUnit | Explicit product reprojection/grid cases | IN_PROGRESS |
| DATA-007 | P0 | Bounded window and halo processing | src/lineament_core/science/hillshade.py | tests/science/test_hillshade.py::test_analytic_oracle_and_tile_equivalence | Previous Push/PR CI JUnit | 20k × 20k performance/peak RAM | IN_PROGRESS |
| DATA-008 | P0 | Band, dtype, transform, mask and nonfinite checks | src/lineament_core/infrastructure/gis/raster.py | tests/gis/test_raster.py::test_preflight | Previous Push/PR CI JUnit | Additional driver profiles | VERIFIED_IN_SUPPORTED_PROFILE |
| DATA-009 | P0 | Absent/unknown/angular CRS classification | src/lineament_core/infrastructure/gis/raster.py | tests/gis/test_raster.py::test_crs_classification | Previous Push/PR CI JUnit | Additional CRS profiles | VERIFIED_IN_SUPPORTED_PROFILE |
| PRE-001 | P0 | Calibrated Horn Hillshade 2.0.1 executable; 2.0.0 historical validation/fixture | src/lineament_core/science/hillshade.py | tests/science/test_hillshade.py::test_analytic_oracle_and_tile_equivalence | Previous Push/PR CI JUnit | Terrain/cross-engine validation | VERIFIED_IN_SUPPORTED_PROFILE |
| PRE-002 | P1 | Weighted Lambertian Average 1.0.0 candidate | src/lineament_core/science/hillshade.py | tests/science/test_multidirectional.py | Local numerical and tiled GeoTIFF tests | Independent implementation review, platform CI, representative terrain and performance | IN_PROGRESS |
| PRE-003 | P1 | Slope 1.0.0 candidate | src/lineament_core/science/slope.py | tests/science/test_slope.py | Local scientific and project tests | Platform CI, independent review, large-raster benchmarks and Curvature/TPI/LRM pending | IN_PROGRESS |
| NFR-REL-002 | — | Prior result survives crash/cancel in local profile | src/lineament_core/infrastructure/data/project.py | tests/data/test_result_provenance.py::test_result_process_death | Previous Push/PR CI JUnit | Worker/bundle tests | VERIFIED_IN_SUPPORTED_PROFILE |
| NFR-DATA-001 | — | Local manifest/catalog recovery and schema checks | src/lineament_core/infrastructure/data/project.py | tests/data/test_project.py::test_process_death_and_repeated_reopen, tests/data/test_catalog_shape.py | Previous Push/PR CI JUnit | Power-loss durability | VERIFIED_IN_SUPPORTED_PROFILE |
| NFR-DATA-002 | — | Contained Copy paths and link denial | src/lineament_core/infrastructure/data/manifest.py | tests/data/test_project.py::test_unsafe_internal_paths | Previous Push/PR CI JUnit | Other filesystem profiles | VERIFIED_IN_SUPPORTED_PROFILE |
| NFR-PERF-001 | — | Memory admission checks | src/lineament_core/infrastructure/gis/raster.py | tests/gis/test_raster.py::test_preflight | Previous Push/PR CI JUnit | Peak RAM on target laptop | IN_PROGRESS |
| NFR-PERF-002 | — | Bounded tiled Hillshade | src/lineament_core/science/hillshade.py | tests/science/test_hillshade.py::test_analytic_oracle_and_tile_equivalence | Previous Push/PR CI JUnit | Target large-raster benchmark | IN_PROGRESS |
| NFR-REPRO-001 | — | Canonical Hillshade provenance and source versions | src/lineament_core/infrastructure/data/provenance.py; src/lineament_core/infrastructure/data/project.py | tests/data/test_result_provenance.py::test_strict_provenance | Previous Push/PR CI JUnit | Other algorithms/export | VERIFIED_IN_SUPPORTED_PROFILE |
| NFR-REPRO-002 | — | Synthetic numerical/tile equivalence | src/lineament_core/science/hillshade.py | tests/science/test_hillshade.py::test_physical_scaled_integer_matches_float | Previous Push/PR CI JUnit | Field/cross-engine comparison | VERIFIED_IN_SUPPORTED_PROFILE |
| NFR-COMP-001 | — | Core wheel isolation | src/lineament_core | uv run --locked python scripts/check_wheel.py | Previous Push/PR CI wheel step | Standalone Windows delivery | VERIFIED_IN_SUPPORTED_PROFILE |
| NFR-COMP-002 | — | Versioned JSONL Core contract | src/lineament_core | tests/test_worker_exchange.py::test_subprocess_version_preflight_and_completed_exchange | Previous Push/PR CI JUnit | Desktop/QGIS integration | IN_PROGRESS |
| NFR-OFF-001 | — | Local processing; offline candidate control transform is test evidence | src/lineament_core/infrastructure/data/project.py | tests/gis/test_runtime.py::test_offline_runtime_inventory_and_geopackage | Previous Push/PR CI JUnit | Network-disabled product E2E | IN_PROGRESS |
| NFR-SEC-001 | — | Explicit provenance fields | src/lineament_core/infrastructure/data/provenance.py | tests/data/test_result_provenance.py::test_strict_provenance | Previous Push/PR CI JUnit | Full manifest/log secret scan | IN_PROGRESS |
| NFR-SEC-002 | — | Reject unsupported manifests/sidecars | src/lineament_core/infrastructure/data/manifest.py; src/lineament_core/infrastructure/gis/raster.py | tests/data/test_project.py::test_unsupported_manifest_is_preserved | Previous Push/PR CI JUnit | Archive import validation | IN_PROGRESS |

## Hardening contribution (product statuses unchanged)

- NFR-REPRO-001: `src/lineament_core/infrastructure/data/provenance.py` historical allowlist;
  `tests/data/test_result_provenance.py::test_real_historical_project_survives_executable_upgrade`.
- NFR-REL-002: internal cancellation and observers in
  `src/lineament_core/infrastructure/execution.py` and `src/lineament_core/infrastructure/data/project.py`;
  `tests/data/test_result_provenance.py::test_cancellation_publication_boundary`,
  `test_callback_failure_does_not_change_publication`; production Worker remains future scope.
- NFR-REPRO-002 / PRE-001: `src/lineament_core/science/hillshade.py` offset-free derivatives;
  `tests/science/test_offset_stability.py::test_large_offset_preserves_plane_gradient`.

Exact-head CI evidence is attached to the hardening PR. These contributions do not
promote any full normative requirement to VERIFIED or authorize new algorithms.

### Independently accepted storage adapter hardening

CHAT02 acceptance at `6bd83fa18dc11c30abc4b5f344ff0c6de04383f9` is recorded
from CHAT01's TASK-AG01-09-DOC-01. LS-AUD-004 covers cooperative cancellation
and the publication boundary within the storage adapter; production Worker remains
a separate gate. LS-AUD-011 covers staging cleanup after confirmed rollback and
retention after successful commit or uncertain outcome. Implementation:
[src/lineament_core/infrastructure/data/project.py](../src/lineament_core/infrastructure/data/project.py).

All six regression tests are in
[tests/data/test_result_provenance.py](../tests/data/test_result_provenance.py):

- `test_cancellation_publication_boundary`
- `test_sqlite_failure_confirmed_rollback_cleans_stage`
- `test_repeated_prepared_cancellation_leaves_no_stages`
- `test_committed_intent_retains_stage_until_recovery`
- `test_unknown_commit_outcome_retains_stage`
- `test_cleanup_failure_preserves_cancellation`

Exact-head evidence for `6bd83fa`:

| Trigger | Ubuntu | Windows |
|---|---|---|
| [PR CI](https://github.com/NickBurk/Lineament-Studio/actions/runs/46060962293) | PASS; [JUnit](https://github.com/NickBurk/Lineament-Studio/actions/runs/46060962293/artifacts/15228094149) | PASS; [JUnit](https://github.com/NickBurk/Lineament-Studio/actions/runs/46060962293/artifacts/15229041869) |
| [Push CI](https://github.com/NickBurk/Lineament-Studio/actions/runs/46060955062) | PASS; [JUnit](https://github.com/NickBurk/Lineament-Studio/actions/runs/46060955062/artifacts/15228751645) | PASS; [JUnit](https://github.com/NickBurk/Lineament-Studio/actions/runs/46060955062/artifacts/15228537177) |

Per platform: **194 passed**, Data **82**, Science **34**, GIS **12**, Integration
**1**. Zero failures, errors, skips and xfails. These counts include targeted reruns;
they are not added to the full-suite count. Supported development profile only;
product requirement statuses are unchanged. LS-AUD-006–008 remain OPEN and
LS-AUD-009 remains NOT VERIFIED. No product security/release gate is closed.
These CI results belong to `6bd83fa`, not automatically to later documentation commits.

## TASK-AG01-10 authorized Phase 3 scope

DEC-A35 selects Option A: PRE-001 P0, PRE-002 P1, PRE-003 P1 bundled. No FR ID or
priority changed. ACR-004's PRE priority conflict is resolved; OQ-30 remains OPEN
for remaining MVP/Balanced/OSM/release-minimum questions. Gaussian/Median remain
unregistered candidates outside current implementation scope.

Slope 1.0.0 contract and proposed test references are in
[scope package](../docs/PHASE_3_SCOPE_DECISION_PACKAGE.md). Analytical plane tolerance
<=1e-5 degrees is an authorized engineering fixture threshold, not full scientific
acceptance. No new scientific tests or benchmarks have run in this documentation
revision. PRE-003 is IN_PROGRESS with the Slope candidate. Curvature/TPI/LRM and their gates remain pending.
PRE-002 is integrated at c3b2662; exact post-merge CI evidence is pending. OQ-14, OQ-20 and OQ-31 remain OPEN.

Owner merged PR #10 at `d958322bdc95e51001a6d6d037d736c0a391a272`. Publication of the verified baseline awaits post-merge CI. Owner's manual Settings evidence supersedes the earlier interpretation
of 403 as an integration gate: no rulesets, no displayed classic protection rules,
zero collaborators and Owner-only direct access. HTTP 403 is an inspection limitation.
Manual independent CHAT02 review and Owner Merge are the authorized governance process;
no new rules or collaborators are to be created. Automatic enforcement remains a risk.
No implementation is permitted from the old preparation base f7a52f7.

DET-001 remains IN_PROGRESS. PR #24 at ff0639b passed the local bounded DEM → Canny → Hough → Project GeoPackage → Desktop map → WGS84 export/reopen scenario. Platform and frozen Windows evidence, mixed-validity DEMs, full-raster continuity and scientific validation remain open.
