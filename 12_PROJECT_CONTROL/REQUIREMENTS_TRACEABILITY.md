# Requirements Traceability Matrix

Матрица связывает требование, спецификацию, модуль и приёмочный тест.
Implementation/test evidence заполняются только по фактическим результатам.
Статус реализации определяется словарём ниже; проектный приёмочный тест в нормативном каталоге не является evidence.

Актуальный статус относится к текущему интеграционному профилю. Матрица
содержит 62 функциональных и 16 нефункциональных требований. Принятые
профили и ограничения описаны в существующих разделах evidence ниже и
в [журнале интеграции](https://github.com/NickBurk/Lineament-Studio/pull/15).
Результаты открытых PR засчитываются как работа в процессе до их
принятия и точной проверки интеграционного SHA.

| Requirement ID | Спецификация | Модуль | Приоритет | Приёмочный тест | Текущий статус |
|---|---|---|---:|---|---|
| PROJ-001 | PROJECT_STORAGE | project | P0 | create/save/reopen E2E | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-002 | PROJECT_STORAGE | project | P0 | create/save/reopen E2E | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-003 | PROJECT_STORAGE | source resolver | P0 | reference/copy/missing/relink | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-004 | PROJECT_STORAGE | source resolver | P0 | reference/copy/missing/relink | `IN_PROGRESS` |
| PROJ-008 | PROJECT_STORAGE | source resolver | P0 | reference/copy/missing/relink | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-005 | DATA_MODEL | catalog.jobs/events | P1 | журнал эксперимента и событий, сохранение связей | `IN_PROGRESS` |
| PROJ-006 | METADATA_SCHEMA | project manifest | P0 | Project manifest schema | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PROJ-007 | METADATA_SCHEMA | project manifest | P1 | Project schema migration | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-001 | DEM_PROCESSING | data.raster/preflight | P0 | raster fixture matrix | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-002 | DEM_PROCESSING | data.raster/preflight | P0 | raster fixture matrix | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-008 | DEM_PROCESSING | data.raster/preflight | P0 | raster fixture matrix | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-009 | DEM_PROCESSING | data.raster/preflight | P0 | raster fixture matrix | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-003 | INPUT_OUTPUT_FORMATS | data.adapters | P1 | Raster import integration | `NOT_STARTED` |
| DATA-004 | INPUT_OUTPUT_FORMATS | data.adapters | P1 | Vector import integration | `IN_PROGRESS` |
| DATA-006 | INPUT_OUTPUT_FORMATS | data.adapters | P0 | CRS regression with source unchanged | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DATA-005 | OSM_INTEGRATION | integrations.osm | P1 | local/online provenance | `IN_PROGRESS` |
| OSM-001 | OSM_INTEGRATION | integrations.osm | P1 | local/online provenance | `IN_PROGRESS` |
| DATA-007 | PERFORMANCE_REQUIREMENTS | data.windowed | P0 | large-raster benchmark | `IN_PROGRESS` |
| PRE-001 | DEM_PROCESSING | preprocessing | P0 | analytic surface fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PRE-002 | DEM_PROCESSING | preprocessing | P1 | analytic surface fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| PRE-003 | DEM_PROCESSING | preprocessing | P1 | analytic surface fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-001 | DETECTION_ENGINE | detection.canny/log | P0 | synthetic edge/step/impulse | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-002 | DETECTION_ENGINE | detection.canny/log | P0 | synthetic edge/step/impulse | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-003 | DETECTION_ENGINE | detection.lsd/edlines/hough | P1 | synthetic line fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-004 | DETECTION_ENGINE | detection.lsd/edlines/hough | P1 | synthetic line fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-005 | DETECTION_ENGINE | detection.lsd/edlines/hough | P1 | synthetic line fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DET-006 | CORE_ARCHITECTURE | algorithm registry | P2 | adapter version/parameter contract | `IN_PROGRESS` |
| POST-001 | DETECTION_ENGINE | postprocessing | P0 | geometry/merge regression | `VERIFIED_IN_SUPPORTED_PROFILE` |
| POST-002 | DETECTION_ENGINE | postprocessing | P0 | geometry/merge regression | `VERIFIED_IN_SUPPORTED_PROFILE` |
| POST-003 | DETECTION_ENGINE | postprocessing | P0 | geometry/merge regression | `VERIFIED_IN_SUPPORTED_PROFILE` |
| ENS-001 | ENSEMBLE_ANALYSIS | ensemble | P0 | partial: Desktop/Worker runs bounded fixed 24-direction/scale plan; pre-run duration estimate and regional acceptance pending | `IN_PROGRESS` |
| ENS-002 | ENSEMBLE_ANALYSIS | ensemble | P0 | single/matching tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| MSC-001 | MULTISCALE_ANALYSIS | multiscale | P0 | resolution/matching tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| LSM-001 | LSM_SPECIFICATION | support | P0 | partial: bounded I/D/S/M archive on a common projected grid, independent calibration and regional validation pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| LSM-002 | LSM_SPECIFICATION | support | P1 | range/NoData/ablation | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-001 | STRUCTURAL_ANALYSIS | structural | P0 | geometry/circular/density tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-002 | STRUCTURAL_ANALYSIS | structural | P1 | geometry/circular/density tests | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-003 | STRUCTURAL_ANALYSIS | structural | P1 | bounded projected physical density via Worker and Desktop; exact integration CI [47488684905](https://github.com/NickBurk/Lineament-Studio/actions/runs/47488684905) | `VERIFIED_IN_SUPPORTED_PROFILE` |
| STR-004 | STRUCTURAL_ANALYSIS | structural | P1 | bounded geometric node/intersection analysis; exact integration CI [47489731565](https://github.com/NickBurk/Lineament-Studio/actions/runs/47489731565) | `VERIFIED_IN_SUPPORTED_PROFILE` |
| RANK-001 | RANKING_SYSTEM | ranking | P0 | profile/geological separation | `VERIFIED_IN_SUPPORTED_PROFILE` |
| RANK-002 | RANKING_SYSTEM | ranking | P1 | versioned user-defined weighted profile; exact integration CI [47423156913](https://github.com/NickBurk/Lineament-Studio/actions/runs/47423156913) | `VERIFIED_IN_SUPPORTED_PROFILE` |
| RANK-003 | RANKING_SYSTEM | ranking | P1 | profile/geological separation | `IN_PROGRESS` |
| REV-001 | INDEPENDENT_ANNOTATION | review | P1 | partial: detached snapshots with immutable revisions, project/result binding, import and comparison. Desktop can record detached decisions; in-project catalog and full Review Studio pending. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-002 | INDEPENDENT_ANNOTATION | review | P1 | independent import/compare/consensus | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-003 | INDEPENDENT_ANNOTATION | review | P1 | independent import/compare/consensus | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-004 | INDEPENDENT_ANNOTATION | review | P1 | independent import/compare/consensus | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-005 | INDEPENDENT_ANNOTATION | review | P1 | independent import/compare/consensus | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REV-006 | INDEPENDENT_ANNOTATION | review | P1 | partial: Desktop/Worker preview and confirmed separate consensus with exact snapshot digests; production catalog pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DS-001 | DATASET_BUILDER | datasets | P1 | partial: Desktop/Worker offline GeoTIFF chip/mask export from one verified snapshot; full Dataset Builder UI pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DS-002 | DATASET_BUILDER | datasets | P1 | partial: separated territories with guard strips within one source raster; independent-survey validation pending | `VERIFIED_IN_SUPPORTED_PROFILE` |
| DS-003 | DATASET_BUILDER | datasets | P1 | partial: source, review/candidate revisions and checksums recorded per dataset and chip | `VERIFIED_IN_SUPPORTED_PROFILE` |
| ML-001 | ML_ENGINE | ml | P1 | Random Forest, Extra Trees and Gradient Boosting trained and evaluated in the supported tabular profile. See classical ML evidence below. | `VERIFIED_IN_SUPPORTED_PROFILE` |
| ML-002 | ML_ENGINE | ml | P1 | Archives preserve input digests, feature schema, runtime/version and split metrics. Project model registry pending. | `IN_PROGRESS` |
| UI-001 | UI_UX_SPECIFICATION | desktop.ui | P0 | GUI state/accessibility | `IN_PROGRESS` |
| UI-002 | UI_UX_SPECIFICATION | desktop.ui | P1 | GUI state/accessibility | `IN_PROGRESS` |
| UI-003 | UI_UX_SPECIFICATION | desktop.ui | P1 | GUI state/accessibility | `IN_PROGRESS` |
| UI-004 | UI_UX_SPECIFICATION | desktop.ui | P0 | GUI state/accessibility | `IN_PROGRESS` |
| BAT-001 | FUNCTIONAL_REQUIREMENTS | workflow.batch | P1 | partial: Desktop serial batch over project DEMs, shared algorithm options, progress, stop-on-failure and commit-safe cancellation | `VERIFIED_IN_SUPPORTED_PROFILE` |
| QGIS-001 | QGIS_PLUGIN | qgis_adapter | P1 | clean QGIS execution | `IN_PROGRESS` |
| GEE-001 | GEE_INTEGRATION | integrations.gee | P2 | optional adapter test | `NOT_STARTED` |
| EXP-001 | INPUT_OUTPUT_FORMATS | export/report | P0 | Export round-trip | `VERIFIED_IN_SUPPORTED_PROFILE` |
| REP-001 | FUNCTIONAL_REQUIREMENTS | reports | P1 | Report fixture | `IN_PROGRESS` |
| NFR-REL-001 | NON_FUNCTIONAL_REQUIREMENTS | jobs/worker | — | crash isolation, cancel/restart | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-REL-002 | NON_FUNCTIONAL_REQUIREMENTS | jobs/worker | — | crash isolation, cancel/restart | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-DATA-001 | PROJECT_STORAGE | storage/catalog | — | write recovery, traversal rejection | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-DATA-002 | PROJECT_STORAGE | storage/catalog | — | write recovery, traversal rejection | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-PERF-001 | PERFORMANCE_REQUIREMENTS | resources/desktop | — | 1k–20k, RAM, event-loop latency | `IN_PROGRESS` |
| NFR-PERF-002 | PERFORMANCE_REQUIREMENTS | resources/desktop | — | 1k–20k, RAM, event-loop latency | `IN_PROGRESS` |
| NFR-PERF-003 | PERFORMANCE_REQUIREMENTS | resources/desktop | — | 1k–20k, RAM, event-loop latency | `IN_PROGRESS` |
| NFR-REPRO-001 | METADATA_SCHEMA / SCIENTIFIC_VALIDATION | provenance | — | manifest completeness, repeatability | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-REPRO-002 | METADATA_SCHEMA / SCIENTIFIC_VALIDATION | provenance | — | manifest completeness, repeatability | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-COMP-001 | CORE_ARCHITECTURE / API_CONTRACTS | contracts/worker | — | запрет GUI imports, IPC compatibility | `VERIFIED_IN_SUPPORTED_PROFILE` |
| NFR-COMP-002 | CORE_ARCHITECTURE / API_CONTRACTS | contracts/worker | — | запрет GUI imports, IPC compatibility | `IN_PROGRESS` |
| NFR-UX-001 | UI_UX_SPECIFICATION | desktop | — | error states, keyboard/focus inspection | `IN_PROGRESS` |
| NFR-UX-002 | UI_UX_SPECIFICATION | desktop | — | error states, keyboard/focus inspection | `IN_PROGRESS` |
| NFR-OFF-001 | MASTER_TZ / NON_FUNCTIONAL_REQUIREMENTS | core/adapters | — | network-disabled E2E | `IN_PROGRESS` |
| NFR-SEC-001 | NON_FUNCTIONAL_REQUIREMENTS | contracts/storage | — | secret scan, malformed manifest/archive fixtures | `IN_PROGRESS` |
| NFR-SEC-002 | NON_FUNCTIONAL_REQUIREMENTS | contracts/storage | — | secret scan, malformed manifest/archive fixtures | `VERIFIED_IN_SUPPORTED_PROFILE` |

`—` в колонке приоритета NFR означает, что нормативный каталог не присваивает priority.
[OQ-33](OPEN_QUESTIONS.md)

`AC-REL-001` — сценарий приёмки bundle из [Acceptance Criteria](../01_REQUIREMENTS/ACCEPTANCE_CRITERIA.md)
и [Release Requirements](../10_DELIVERY/RELEASE_REQUIREMENTS.md). Отдельный нормативный ID
`BUILD-001` в каталоге требований отсутствует. Вопрос регистрации релизных требований — OQ-33.

FR priorities come from the [functional requirements catalogue](../01_REQUIREMENTS/FUNCTIONAL_REQUIREMENTS.md).
The PRE priority discrepancy is resolved by DEC-A35 / ACR-004 (Option A); broader OQ-30 remains OPEN.
[Change requests](../docs/parallel/CONTRACT_CHANGE_REQUESTS.md)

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
reference, status и evidence. Текущая матрица использует четыре статуса. `NOT_STARTED` означает отсутствие
реализации, `IN_PROGRESS` означает незавершённую разработку или проверку,
`VERIFIED_IN_SUPPORTED_PROFILE` означает подтверждённый ограниченный
профиль, а `VERIFIED` означает полную приёмку нормативного требования.
Исторические разделы сохраняют свои первоначальные термины и результаты.
Изменение требования обновляет матрицу.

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
| DATA-004 | P1 | GeoPackage driver smoke | — (production vector import adapter not implemented) | tests/gis/test_runtime.py::test_vector_geopackage_with_same_gdal | Previous Push/PR CI JUnit | Geology vector project import | IN_PROGRESS |
| DATA-005 | P1 | No OSM import | — | — | — | Local and online OSM import | NOT_STARTED |
| DATA-006 | P0 | Hillshade keeps CRS; candidate coordinate transform verified only in runtime tests | src/lineament_core/science/hillshade.py | tests/gis/test_runtime.py::test_offline_runtime_inventory_and_geopackage | Previous Push/PR CI JUnit | Explicit product reprojection/grid cases | IN_PROGRESS |
| DATA-007 | P0 | Bounded window and halo processing | src/lineament_core/science/hillshade.py | tests/science/test_hillshade.py::test_analytic_oracle_and_tile_equivalence | Previous Push/PR CI JUnit | 20k × 20k performance/peak RAM | IN_PROGRESS |
| DATA-008 | P0 | Band, dtype, transform, mask and nonfinite checks | src/lineament_core/infrastructure/gis/raster.py | tests/gis/test_raster.py::test_preflight | Previous Push/PR CI JUnit | Additional driver profiles | VERIFIED_IN_SUPPORTED_PROFILE |
| DATA-009 | P0 | Absent/unknown/angular CRS classification | src/lineament_core/infrastructure/gis/raster.py | tests/gis/test_raster.py::test_crs_classification | Previous Push/PR CI JUnit | Additional CRS profiles | VERIFIED_IN_SUPPORTED_PROFILE |
| PRE-001 | P0 | Calibrated Horn Hillshade 2.0.1 executable; 2.0.0 historical validation/fixture | src/lineament_core/science/hillshade.py | tests/science/test_hillshade.py::test_analytic_oracle_and_tile_equivalence | Previous Push/PR CI JUnit | Terrain/cross-engine validation | VERIFIED_IN_SUPPORTED_PROFILE |
| PRE-002 | P1 | Weighted Lambertian Average 1.0.0 candidate | src/lineament_core/science/hillshade.py | tests/science/test_multidirectional.py | Local numerical and tiled GeoTIFF tests | Independent implementation review, platform CI, representative terrain and performance | IN_PROGRESS |
| PRE-003 | P1 | Slope 1.0.0 candidate | src/lineament_core/science/slope.py | tests/science/test_slope.py | Local scientific and project tests | Platform CI, independent review, large-raster benchmarks and Curvature/TPI/LRM pending | IN_PROGRESS |
| NFR-REL-002 | — | Prior result survives crash/cancel in local profile | src/lineament_core/infrastructure/data/project.py | tests/data/test_result_provenance.py::test_result_process_death | Previous Push/PR CI JUnit | Worker/bundle tests | VERIFIED_IN_SUPPORTED_PROFILE |
| NFR-DATA-001 | — | Local manifest/catalog recovery | src/lineament_core/infrastructure/data/project.py | tests/data/test_project.py::test_process_death_and_repeated_reopen | Previous Push/PR CI JUnit | Power-loss durability | VERIFIED_IN_SUPPORTED_PROFILE |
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

### Integrated detection and OSM evidence

DET-001 remains `VERIFIED_IN_SUPPORTED_PROFILE`. The masked, bounded
project workflow passed both platforms at #70 merge `d2e18cf` (816
tests per OS). The full-raster kernel and detached GeoPackage path
passed at #71 `edbe224` and #72 `7452c5b` (840 and 842 per OS).
A 20,000 × 20,000 analytical mixed-NoData DEM exercised the detached
path on hosted Windows. Project publication, map, export and reopen
were integrated in #73 at `aa830b3cb537f242d60d9b307c26b13ce7b6b532`.
Both exact-merge JUnit archives reported 916 tests, zero failures, errors
and skips. Regional scientific acceptance remains open.
[CI #70](https://github.com/NickBurk/Lineament-Studio/actions/runs/49011678275) ·
[CI #71](https://github.com/NickBurk/Lineament-Studio/actions/runs/49013146852) ·
[CI #72](https://github.com/NickBurk/Lineament-Studio/actions/runs/49046987277) ·
[CI #73](https://github.com/NickBurk/Lineament-Studio/actions/runs/49278525124)

DATA-005 local import supports GeoJSON, GeoPackage and PBF through
#50, #58 and #59. OSM-001 Online integrated at `9b4de48` with
865 clean tests per OS and a deterministic Overpass fixture.
Keep both requirements in progress pending live-service acceptance.
[CI #60](https://github.com/NickBurk/Lineament-Studio/actions/runs/49048387785)

REP-001 HTML/PDF Reports merged at `74985a4`. Both JUnit archives
reported 866 tests with zero failures, errors or skips. This confirms
the supported report profile. Keep REP-001 in progress until all
mandatory formats and report content are accepted.
[CI #49](https://github.com/NickBurk/Lineament-Studio/actions/runs/49066881489)

### Detached Geological Order

RANK-003 remains `IN_PROGRESS`. PR #45 integrated the versioned
detached annotation workflow at `5bfe3b31a7f389402fac210abd564ee6d5287099`.
Its candidate passed 921 tests on each OS and 62 frozen tests. The
verified frozen tree matches that merge. Exact merge CI and the
in-project annotation catalog remain open.
[Candidate Core CI](https://github.com/NickBurk/Lineament-Studio/actions/runs/49275669839) ·
[Candidate Windows](https://github.com/NickBurk/Lineament-Studio/actions/runs/49275669792) ·
[Exact merge CI](https://github.com/NickBurk/Lineament-Studio/actions/runs/49380051653)

### Classical ML evidence

Random Forest was integrated at `1f105f140e7ce8a38d7970857daf099f00a4a55e`
with [exact Core CI](https://github.com/NickBurk/Lineament-Studio/actions/runs/47554824045).
Extra Trees and Gradient Boosting were integrated at `84ddde656e405ae492c27f133509c0e3abf6e01d`.
[Exact Core CI](https://github.com/NickBurk/Lineament-Studio/actions/runs/47585244323)
passed on Ubuntu and Windows; JUnit artifacts 15959988007 and 15961120897 each
report 707 tests with zero failures, errors or skips. The [frozen candidate](https://github.com/NickBurk/Lineament-Studio/actions/runs/47552590807)
has the same Git tree and ran all three models through the bundled Worker.
Evidence artifact 15946813962 has 38 passing frozen tests. This evidence covers
the supported tabular profile and model persistence. Final native security
qualification and clean Windows 10 acceptance remain open.
