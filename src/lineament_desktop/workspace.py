"""Project presentation with controller-owned IO and Core-owned job lifecycle.

A controller supplies display records after validating the project in the Worker.
Intent signals do no IO. Keep actions disabled until a controller is connected.
"""

from collections import Counter
from dataclasses import dataclass
from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QComboBox,
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWhatsThis,
    QWidget,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
)

from lineament_core.diagnostics import ErrorCode, explanation
from lineament_core.domain import ProjectRef
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.science.detection import DETECTORS

from .assistant import FieldAssistant
from .length_example import show_length_example
from .layouts import DockLayouts
from .preferences import Preferences, startup_theme
from .shell_language import ROUTES
from .themes import apply_theme
from .support_example import show_support_example

GLOBAL_MIN_LENGTH_M = 20

_TEXT = {
    "en": {
        "geology_order": "Geological order",
        "geology_keep": "Keep current",
        "geology_assign": "Assign explicitly",
        "geology_clear": "Clear assignment",
        "geology_label": "Order label",
        "geology_scheme": "Classification scheme",
        "geology_evidence": "Evidence source",
        "geology_confidence": "Expert confidence",
        "geology_notes": "Geological notes",
        "geology_required": "Enter an order label, classification scheme and evidence source.",
        "review_advice": "Labeling and QA suggestions",
        "review_advice_use_snapshot": "Use a saved expert Annotation Set to identify pending candidates?",
        "review_advice_summary": "Pending: {pending}. Flagged: {flagged}. Showing {shown} rows. Save decisions in Review Studio.",
        "review_advice_flags": "QA flags",
        "review_advice_stability": "Run stability",
        "review_advice_agreement": "Detector-family agreement",
        "review_advice_outside_coverage": "Outside the recorded footprint",
        "review_advice_duplicate_geometry": "Exact duplicate",
        "review_advice_window_edge": "Near the experiment window border",
        "review_advice_ambiguous_cluster": "Ambiguous match cluster",
        "tuning_advisory": "Same DEM window. Results are advisory.",
        "tuning_sensitive": "Sensitive",
        "tuning_balanced": "Balanced",
        "tuning_conservative": "Conservative",
        "tuning_metrics": "{count} lines · {length:.1f} m · {density:.1f} m/km²",
        "tuning_preview": "Export parameter preview",
        "rank_profile_editor": "Edit ranking profile",
        "rank_title": "Profile title",
        "rank_load": "Open a prior revision",
        "rank_new_revision": "New profile, revision 1",
        "rank_edit_revision": "Profile {id}, new revision {revision}",
        "rank_feature": "Feature",
        "rank_direction": "Direction",
        "rank_weight": "Weight",
        "rank_normalization": "Normalization",
        "rank_min": "Fixed lower bound",
        "rank_max": "Fixed upper bound",
        "rank_length_m": "Length (m)",
        "rank_straightness": "Straightness",
        "rank_deflection_deg": "Deflection (°)",
        "rank_deflection_deg_per_m": "Deflection per metre",
        "rank_benefit": "Benefit",
        "rank_cost": "Cost",
        "rank_cohort": "Cohort",
        "rank_fixed": "Fixed",
        "rank_middle_threshold": "Middle class threshold",
        "rank_high_threshold": "High class threshold",
        "geology_raster": "Import geological map",
        "geology_requires_dem": "Open a project with a DEM to align the geological map.",
        "geology_layer": "Geological map: {name}",
        "geology_faults": "Reading geological faults",
        "geology_fault_layer": "Geological faults: {name}",
        "relink": "Locate / relink DEM",
        "relink_confirm": "The replacement differs from the original DEM. Create a new source version? Prior results keep their original provenance.\nOriginal: {previous}\nReplacement: {path}\n{digest}",
        "source_missing": "{name} · Missing",
        "source_unavailable": "{name} · Unavailable",
        "source_changed": "{name} · Changed checksum",
        "source_unsupported_sidecars": "{name} · External sidecar",
        "scientific_report": "Export scientific report",
        "canny_guarded": "Canny/Hough with NoData mask",
        "canny_global": "Whole-DEM Canny/Hough",
        "global_project_required": "Upgrade this project to format 2.2 to save whole-DEM results.",
        "upgrade": "Upgrade project format",
        "export_guarded": "Export masked Canny/Hough to GeoJSON",
        "export_global": "Export whole-DEM lineaments",
        "global_projected_required": "Select a projected DEM for whole-raster detection.",
        "upgrade_confirm": "Upgrade this project by one format version? A verified catalog and manifest backup will be created before the upgrade.",
        "guarded_project_required": "Upgrade the project to format 2.1 to save masked Canny/Hough results.",
        "upgrade_backup": "Project upgraded. Backup saved to {path}",
        "osm_import": "Import local OSM",
        "osm_open": "Open OSM context",
        "osm_online": "Query OSM online",
        "osm_bounds": "WGS84 bounds: south west north east",
        "osm_bounds_hint": "Four numbers separated by spaces",
        "osm_online_consent": "Send the selected bounds and categories to overpass-api.de?",
        "osm_online_invalid": "Enter four WGS84 bounds spanning up to 0.2° per axis and select categories.",
        "osm_source": "Original data source",
        "osm_layer": "GeoPackage layer name",
        "osm_layer_hint": "Required when the file has multiple spatial layers",
        "osm_date": "Acquisition date",
        "osm_roads": "Roads",
        "osm_railways": "Railways",
        "osm_waterways": "Waterways",
        "osm_power": "Power",
        "osm_buildings": "Buildings",
        "osm_required": "Enter the source and choose categories.",
        "forest_train": "Train classical model",
        "forest_method": "Model",
        "train_review_forest": "Random Forest",
        "train_review_extra_trees": "Extra Trees",
        "train_review_gradient_boost": "Gradient Boosting",
        "forest_dataset": "Select verified training dataset",
        "forest_seed": "Random seed",
        "standard_ensemble": "Run standard Ensemble",
        "standard_distance_required": "Enter a positive matching tolerance in metres.",
        "standard_estimate": "24 runs: 8 azimuths and scales 1×/2×/4× at 45°. Source window {width}×{height}. Working budget: {memory} MiB RAM and up to {disk} MiB temporary disk. {timing} Large source files, dense terrain or slower hardware may take longer.",
        "standard_reference": "Time estimate on small stepped test surfaces (96–512 px per side, Windows/Linux CI): 0.39–0.89 s.",
        "standard_previous": "Last run with this DEM version and tolerance took {seconds:.2f} s.",
        "consensus_preview": "Compare expert snapshots",
        "consensus_show_geometry": "Double-click to inspect the full projected geometry",
        "consensus_vertices": "Projected vertices",
        "consensus_adjudicator": "Adjudicator UUID",
        "consensus_choice": "Resolution",
        "consensus_reason": "Reason",
        "consensus_select": "Select resolution",
        "consensus_agreed": "Agreement",
        "consensus_absent": "No decision",
        "consensus_unresolved": "Leave unresolved",
        "consensus_required": "Choose a resolution and reason for each dispute.",
        "consensus_count": "Select two to eight independent snapshots.",
        "consensus_confirm": "Publish the displayed choices and reasons as a separate consensus?",
        "consensus_save": "Save consensus",
        "review_studio": "Review Studio",
        "review_pick_candidate": "Select a candidate layer, then Shift+click a line on the map.",
        "review_map_candidate": "Selected candidate FID {fid}",
        "review_snapshot": "Save expert decision",
        "review_previous": "Open review snapshot",
        "review_title": "New set title",
        "review_author": "Reviewer UUID (optional)",
        "review_fid": "Candidate FID",
        "review_status": "Decision",
        "review_notes": "Notes",
        "review_field": "Needs field check",
        "review_pending": "Pending",
        "review_unreviewed": "No expert decision",
        "review_accepted": "Accepted",
        "review_rejected": "Rejected",
        "review_uncertain": "Uncertain",
        "review_title_required": "Enter a title for the new review set.",
        "artifact_catalog": "Project artifact catalog",
        "catalog_add_review": "Register an expert snapshot",
        "catalog_dataset": "Export dataset from a stored revision",
        "catalog_add_model": "Register a trained model",
        "catalog_models": "View registered model metadata",
        "catalog_select": "Select an immutable artifact",
        "catalog_empty": "The catalog contains no matching artifacts.",
        "catalog_upgrade": "Upgrade this project to format 2.3 to use the catalog.",
        "dataset_export": "Export training dataset",
        "dataset_inspecting": "Verifying the selected review snapshot",
        "dataset_snapshot": "{title}\n{filename} · revision {revision}",
        "chip_plan": "{width} × {height} DEM. Planned chips by territory (70/15/15)\nTraining {train} · Validation {validation} · Test {test}\nThe Worker checks labels and masks during export.",
        "chip_invalid": "This grid does not fit the {width} × {height} DEM or exceeds export limits. Reduce the chip size for narrow territories. Increase the stride for fewer chips.",
        "dataset_size": "Chip size (pixels)",
        "dataset_stride": "Stride (pixels)",
        "artifact_saved": "Artifact saved",
        "new": "New project",
        "open": "Open project",
        "import": "Import DEM",
        "cancel": "Cancel",
        "layers": "Layers and results",
        "properties": "Properties",
        "empty": "Open or create a project",
        "project": "Select a layer to inspect its metadata",
        "field": "Property",
        "value": "Value",
        "crs": "CRS",
        "horizontal": "Horizontal unit",
        "vertical": "Vertical unit",
        "nodata": "NoData",
        "dtype": "Data type",
        "busy": "Wait for the active task to finish before closing",
        "pending": "Waiting",
        "running": "Running",
        "cancel_requested": "Cancellation requested",
        "committing": "Saving result",
        "cancelled": "Cancelled",
        "failed": "Failed",
        "completed": "Completed",
        "warning": "Warning",
        "error": "Error",
        "unavailable": "Controller connection required",
        "missing": "Not specified",
        "run": "Run algorithm",
        "batch": "Run on all project DEMs",
        "batch_position": "Batch {index}/{total}",
        "batch_limit": "Select a project with 2–{limit} DEMs.",
        "batch_completed": "Batch completed ({done}/{total})",
        "batch_stopped": "Batch stopped ({done}/{total})",
        "batch_failed": "Batch failed ({done}/{total})",
        "export": "Export GeoJSON",
        "ensemble": "Export ensemble",
        "support": "Export support maps",
        "statistics": "Export line statistics",
        "nodes": "Export geometric nodes",
        "nodes_angle": "Minimum node angle (°)",
        "nodes_convergence": "Convergence distance (m)",
        "nodes_merge": "Node grouping distance (m)",
        "density": "Export line density",
        "density_radius": "Density radius (m)",
        "density_required": "Enter a positive density radius in metres.",
        "custom_rank": "Export with ranking profile",
        "support_sigma": "Support sigma (m)",
        "support_cutoff": "Support cutoff (m)",
        "support_full": "Include directional and morphometric support",
        "support_required": "Enter a positive support sigma and cutoff in metres.",
        "ensemble_distance": "Ensemble matching distance (m)",
        "algorithm": "Algorithm",
        "hillshade": "Hillshade",
        "slope": "Slope",
        "tpi": "Topographic Position Index (m)",
        "local_relief": "Local quadratic relief (m)",
        "tpi_radius": "Neighbourhood radius (m)",
        "tpi_radius_required": "Enter a positive radius in metres for TPI or local relief.",
        "curvature_laplacian": "Terrain Laplacian (1/m)",
        "canny_hough": "Canny/Hough candidate lines",
        "log_hough": "LoG/Hough candidate lines",
        "lsd": "LSD candidate lines",
        "edlines": "EDLines candidate lines",
        "detection_limit": "Select an in-bounds detection window of at most one million pixels.",
        "detection_window": "Run detection window",
        "detection_coordinates": "Pixel coordinates are zero-based at scale {factor}×.",
        "detection_column": "Starting column",
        "detection_row": "Starting row",
        "detection_width": "Width (pixels)",
        "detection_height": "Height (pixels)",
        "multidirectional_hillshade": "Multidirectional Hillshade",
        "method": "Method",
        "azimuth": "Azimuth",
        "altitude": "Altitude",
        "z_factor": "Z factor",
        "vertical_factor": "Vertical m/unit",
        "vertical_unit": "Vertical unit",
        "tile": "Tile",
        "hough_length": "Hough minimum length (m)",
        "global_percentile": "Whole-DEM Canny percentiles",
        "global_percentile_help": "Off by default. Use the 20th and 80th percentiles of positive gradients across the DEM. Off uses fixed thresholds of 20 and 80. If the peak limit is reached, increase the minimum Hough votes.",
        "candidate_count": "Candidate lines",
        "result_id": "Result ID",
        "no_candidates": "no candidates",
        "votes_short": "min. votes",
        "global_min_votes": "Whole-DEM Hough minimum votes",
        "global_min_votes_help": "From 1 to 2147483647 votes, default 20. Increase the threshold if detection reaches the Hough peak limit. Higher values can exclude weaker lines.",
        "hough_disabled": "Off",
        "global_default": "Default ({metres} m)",
        "azimuth_help": "Direction of light clockwise from north, 0 to 359.99°. Start at 315°. Rotate it to highlight differently oriented slopes.",
        "altitude_help": "Light elevation above the horizon, 0.01 to 90°. Start at 45°. Lower light emphasizes relief and can leave more slopes dark.",
        "vertical_unit_help": "If blank, use the DEM band unit. For missing metadata enter m, ft or us survey foot and set the matching conversion. A conflicting unit stops processing.",
        "scale_factor_help": "0 disables aggregation. Values 1 to 16 select the side of a complete square block in pixels. Larger blocks lose detail. Incomplete edges are dropped. Disable refinement and metric length first.",
        "ensemble_distance_help": "Matching tolerance in metres, above 0 up to 10⁹. Set it before running. Larger values can group distinct lines. Zero initially means unset.",
        "support_sigma_help": "Spread of spatial support in metres, above 0 up to 10⁹. Increasing it slows decay within the cutoff. Enter both distances instead of the initial zeros.",
        "support_cutoff_help": "Outer limit of spatial support in metres, above 0 up to 10⁹. Larger distances extend the search and increase work. Zero initially means unset.",
        "nodes_angle_help": "Minimum angle between line axes, 0.01 to 90°. Start at 15°. Increasing it excludes more near-parallel pairs.",
        "nodes_convergence_help": "Maximum separation in metres, 0 to 10⁹. Start at 0 for intersections. Raising it admits nearby lines that do not cross.",
        "nodes_merge_help": "Node grouping tolerance in metres, 0 to 10⁹. Start at 0. A large value can combine distinct junctions.",
        "density_radius_help": "Search radius in metres, above 0 up to 10⁹. Replace the initial zero. A larger area smooths local variations in line density.",
        "support_full_help": "Off by default. Enable to add directional and morphometric evidence. The selected results must support both components.",
        "refine_lines_help": "Off by default. Enable filtering, merging and duplicate removal for windowed Canny. Nearby separate candidates may merge. Keep block scale at 0.",
        "tpi_radius_help": "Neighbourhood radius in metres, above 0 up to 10⁹. Replace the initial zero. Include neighbouring cells and at least six for a stable quadratic LRM fit. Large windows can exceed processing limits.",
        "tile_help": "Tile side in pixels, 1 to 32768. Start at {size}. Reduce it to lower memory use. Very small tiles add overhead.",
        "window_length_help": "0 keeps the 20 pixel Hough threshold. Positive lengths up to 10⁹ m exclude shorter lines. In refinement mode the metric threshold applies after detection. Set block scale to 0.",
        "z_help": "Hillshade only. Unitless exaggeration from 0.001 to 1000, default 1. Higher values emphasize relief. Do not use this to convert units.",
        "vertical_help": "Metres per elevation unit, 0.000001 to 10000. Default 1 for metres. Use 0.3048 for international feet or 0.3048006096012 for US survey feet. Increasing this factor scales heights, not horizontal distances.",
        "global_length_help": "Minimum whole-DEM segment length in metres from 0 to 10⁹. Zero selects {metres} m. Increase it to exclude short segments. Lower it to retain shorter, potentially noisy features.",
        "refine_lines": "Refine Canny candidates (development profile)",
        "scale_factor": "Block scale",
        "scale_conflict": "Turn off refinement and metre filtering before selecting a block scale.",
        "processing": "Processing",
        "opacity": "Layer opacity",
        "copy_question": "Copy DEM into the project?",
        "starting_worker": "Starting Worker",
        "worker_failed_start": "Worker failed to start",
        "job_error": "Job details",
        "result_display_failed": "Job {id} completed, but the result could not be displayed. Check the output before retrying.",
        "job_help": "Check the source, parameters, available disk space and output permissions before retrying.",
        "transport_help": "Check the installation and reopen the project to verify saved results before retrying.",
    },
    "ru": {
        "geology_order": "Геологический порядок",
        "geology_keep": "Сохранить текущий",
        "geology_assign": "Назначить явно",
        "geology_clear": "Снять назначение",
        "geology_label": "Метка порядка",
        "geology_scheme": "Схема классификации",
        "geology_evidence": "Источник свидетельств",
        "geology_confidence": "Уверенность эксперта",
        "geology_notes": "Геологические заметки",
        "geology_required": "Укажите метку порядка, схему классификации и источник свидетельств.",
        "review_advice": "Подсказки разметки и QA",
        "review_advice_use_snapshot": "Использовать сохранённый экспертный набор для отбора кандидатов на проверку?",
        "review_advice_summary": "Ожидают проверки: {pending}. С замечаниями: {flagged}. Показано строк: {shown}. Решения сохраняются в окне экспертной проверки.",
        "review_advice_flags": "Замечания QA",
        "review_advice_stability": "Устойчивость по прогонам",
        "review_advice_agreement": "Согласие семейств детекторов",
        "review_advice_outside_coverage": "Вне области прогона",
        "review_advice_duplicate_geometry": "Точный дубликат",
        "review_advice_window_edge": "У границы окна прогона",
        "review_advice_ambiguous_cluster": "Неоднозначная группа сопоставления",
        "tuning_advisory": "Одно окно DEM. Результаты для сравнения.",
        "tuning_sensitive": "Чувствительный",
        "tuning_balanced": "Сбалансированный",
        "tuning_conservative": "Консервативный",
        "tuning_metrics": "{count} линий · {length:.1f} м · {density:.1f} м/км²",
        "tuning_preview": "Экспорт предпросмотра параметров",
        "rank_profile_editor": "Редактор профиля ранжирования",
        "rank_title": "Название профиля",
        "rank_load": "Открыть предыдущую ревизию",
        "rank_new_revision": "Новый профиль, ревизия 1",
        "rank_edit_revision": "Профиль {id}, новая ревизия {revision}",
        "rank_feature": "Признак",
        "rank_direction": "Направление",
        "rank_weight": "Вес",
        "rank_normalization": "Нормализация",
        "rank_min": "Нижняя граница",
        "rank_max": "Верхняя граница",
        "rank_length_m": "Длина (м)",
        "rank_straightness": "Прямолинейность",
        "rank_deflection_deg": "Отклонение (°)",
        "rank_deflection_deg_per_m": "Отклонение на метр",
        "rank_benefit": "Больше — лучше",
        "rank_cost": "Меньше — лучше",
        "rank_cohort": "По выборке",
        "rank_fixed": "Фиксированная",
        "rank_middle_threshold": "Порог среднего класса",
        "rank_high_threshold": "Порог высокого класса",
        "geology_raster": "Импорт геологической карты",
        "geology_requires_dem": "Откройте проект с DEM для совмещения геологической карты.",
        "geology_layer": "Геологическая карта: {name}",
        "geology_faults": "Чтение геологических разломов",
        "geology_fault_layer": "Геологические разломы: {name}",
        "relink": "Найти / перепривязать DEM",
        "relink_confirm": "Файл отличается от исходного DEM. Создать новую версию источника? У прежних результатов сохранятся исходные сведения об источнике.\nИсходный файл: {previous}\nЗамена: {path}\n{digest}",
        "source_missing": "{name} · Файл отсутствует",
        "source_unavailable": "{name} · Файл недоступен",
        "source_changed": "{name} · Checksum изменился",
        "source_unsupported_sidecars": "{name} · Внешний sidecar",
        "scientific_report": "Экспорт научного отчёта",
        "canny_guarded": "Canny/Hough с маской NoData",
        "canny_global": "Canny/Hough для всей ЦМР",
        "global_project_required": "Обновите проект до формата 2.2 для сохранения полнорастровых результатов.",
        "upgrade": "Обновить формат проекта",
        "export_guarded": "Экспорт Canny/Hough с маской в GeoJSON",
        "export_global": "Экспорт линеаментов всей ЦМР",
        "global_projected_required": "Для полнорастровой детекции выберите ЦМР в проекционной системе координат.",
        "upgrade_confirm": "Обновить формат этого проекта на одну версию? Перед обновлением будет создана проверенная резервная копия каталога и манифеста.",
        "guarded_project_required": "Обновите проект до формата 2.1, чтобы сохранять результаты Canny/Hough с маской.",
        "upgrade_backup": "Формат проекта обновлён. Резервная копия в {path}",
        "osm_import": "Импорт локальных данных OSM",
        "osm_open": "Открыть слой OSM",
        "osm_online": "Запросить OSM онлайн",
        "osm_bounds": "Границы WGS84: юг запад север восток",
        "osm_bounds_hint": "Четыре числа через пробел",
        "osm_online_consent": "Отправить выбранные границы и категории на overpass-api.de?",
        "osm_online_invalid": "Укажите четыре границы WGS84 с размером до 0,2° по каждой оси и выберите категории.",
        "osm_source": "Источник исходных данных",
        "osm_layer": "Имя слоя GeoPackage",
        "osm_layer_hint": "Обязательно для файла с несколькими пространственными слоями",
        "osm_date": "Дата получения",
        "osm_roads": "Дороги",
        "osm_railways": "Железные дороги",
        "osm_waterways": "Водотоки",
        "osm_power": "Электросети",
        "osm_buildings": "Здания",
        "osm_required": "Укажите источник и выберите категории.",
        "forest_train": "Обучить классическую модель",
        "forest_method": "Модель",
        "train_review_forest": "Случайный лес",
        "train_review_extra_trees": "Extra Trees",
        "train_review_gradient_boost": "Градиентный бустинг",
        "forest_dataset": "Выберите проверенный обучающий архив",
        "forest_seed": "Начальное число генератора",
        "standard_ensemble": "Запустить стандартный Ensemble",
        "standard_distance_required": "Укажите положительный допуск сопоставления в метрах.",
        "standard_estimate": "24 прогона: 8 азимутов и масштабы 1×/2×/4× при 45°. Окно {width}×{height}. Рабочий бюджет: {memory} МиБ памяти и до {disk} МиБ временного диска. {timing} Для больших файлов, сложного рельефа или медленного компьютера может потребоваться больше времени.",
        "standard_reference": "Ориентир на небольших ступенчатых тестовых поверхностях (96–512 пикселей по стороне, Windows/Linux CI) — 0,39–0,89 с.",
        "standard_previous": "Прошлый запуск для этой версии ЦМР и этого допуска занял {seconds:.2f} с.",
        "consensus_preview": "Сравнить экспертные снимки",
        "consensus_show_geometry": "Дважды нажмите, чтобы увидеть все вершины в проекционных координатах",
        "consensus_vertices": "Вершины в проекционных координатах",
        "consensus_adjudicator": "UUID арбитра",
        "consensus_choice": "Решение",
        "consensus_reason": "Причина",
        "consensus_select": "Выберите решение",
        "consensus_agreed": "Согласие",
        "consensus_absent": "Нет решения",
        "consensus_unresolved": "Оставить нерешённым",
        "consensus_required": "Укажите решение и причину для каждого расхождения.",
        "consensus_count": "Выберите от двух до восьми независимых снимков.",
        "consensus_confirm": "Сохранить показанные решения и причины в отдельном наборе консенсуса?",
        "consensus_save": "Сохранить консенсус",
        "review_studio": "Экспертная проверка",
        "review_pick_candidate": "Выберите слой кандидатов и щёлкните по линии на карте с Shift.",
        "review_map_candidate": "Выбран кандидат FID {fid}",
        "review_snapshot": "Сохранить экспертное решение",
        "review_previous": "Открыть снимок разметки",
        "review_title": "Название нового набора",
        "review_author": "UUID эксперта (необязательно)",
        "review_fid": "FID кандидата",
        "review_status": "Решение",
        "review_notes": "Заметки",
        "review_field": "Нужна полевая проверка",
        "review_pending": "Ожидает проверки",
        "review_unreviewed": "Без экспертного решения",
        "review_accepted": "Принят",
        "review_rejected": "Отклонён",
        "review_uncertain": "Неопределён",
        "review_title_required": "Введите название нового набора разметки.",
        "artifact_catalog": "Каталог артефактов проекта",
        "catalog_add_review": "Зарегистрировать экспертный снимок",
        "catalog_dataset": "Экспортировать датасет из сохранённой ревизии",
        "catalog_add_model": "Зарегистрировать обученную модель",
        "catalog_models": "Просмотреть метаданные зарегистрированной модели",
        "catalog_select": "Выберите неизменяемый артефакт",
        "catalog_empty": "В каталоге нет подходящих артефактов.",
        "catalog_upgrade": "Для каталога обновите проект до формата 2.3.",
        "dataset_export": "Экспорт обучающего набора",
        "dataset_inspecting": "Проверка выбранного снимка разметки",
        "dataset_snapshot": "{title}\n{filename} · ревизия {revision}",
        "chip_plan": "ЦМР {width} × {height}. Чипы по областям (70/15/15)\nОбучение {train} · Валидация {validation} · Тест {test}\nПри экспорте выполняется проверка разметки и масок.",
        "chip_invalid": "Сетка не помещается на ЦМР {width} × {height} или превышает лимит экспорта. Для узких областей уменьшите размер чипа. Для сокращения числа чипов увеличьте шаг.",
        "dataset_size": "Размер чипа (пиксели)",
        "dataset_stride": "Шаг (пиксели)",
        "artifact_saved": "Файл сохранён",
        "new": "Новый проект",
        "open": "Открыть проект",
        "import": "Импорт DEM",
        "cancel": "Отмена",
        "layers": "Слои и результаты",
        "properties": "Свойства",
        "empty": "Откройте или создайте проект",
        "project": "Выберите слой для просмотра метаданных",
        "field": "Свойство",
        "value": "Значение",
        "crs": "CRS",
        "horizontal": "Горизонтальные единицы",
        "vertical": "Вертикальные единицы",
        "nodata": "NoData",
        "dtype": "Тип данных",
        "busy": "Дождитесь завершения активного задания перед закрытием",
        "pending": "Ожидание",
        "running": "Выполняется",
        "cancel_requested": "Запрошена отмена",
        "committing": "Сохранение результата",
        "cancelled": "Отменено",
        "failed": "Ошибка задания",
        "completed": "Завершено",
        "warning": "Предупреждение",
        "error": "Ошибка",
        "unavailable": "Требуется подключение контроллера",
        "missing": "Не указано",
        "run": "Запустить алгоритм",
        "batch": "Запустить для всех DEM проекта",
        "batch_position": "Пакет {index}/{total}",
        "batch_limit": "Откройте проект с 2–{limit} DEM.",
        "batch_completed": "Пакет завершён ({done}/{total})",
        "batch_stopped": "Пакет остановлен ({done}/{total})",
        "batch_failed": "Ошибка пакета ({done}/{total})",
        "algorithm": "Алгоритм",
        "hillshade": "Отмывка рельефа",
        "slope": "Уклон",
        "tpi": "Индекс топографической позиции (м)",
        "local_relief": "Локальный квадратичный рельеф (м)",
        "tpi_radius": "Радиус окрестности (м)",
        "tpi_radius_required": "Укажите положительный радиус для TPI или локального рельефа в метрах.",
        "curvature_laplacian": "Лапласиан рельефа (1/м)",
        "canny_hough": "Линии-кандидаты Canny/Hough",
        "log_hough": "Линии-кандидаты LoG/Hough",
        "lsd": "Линии-кандидаты LSD",
        "edlines": "Линии-кандидаты EDLines",
        "export": "Экспорт GeoJSON",
        "ensemble": "Экспорт ансамбля",
        "support": "Экспорт карт поддержки",
        "statistics": "Экспорт статистики линий",
        "nodes": "Экспорт геометрических узлов",
        "nodes_angle": "Минимальный угол узла (°)",
        "nodes_convergence": "Расстояние сближения (м)",
        "nodes_merge": "Расстояние группировки узлов (м)",
        "density": "Экспорт плотности линий",
        "density_radius": "Радиус плотности (м)",
        "density_required": "Укажите положительный радиус плотности в метрах.",
        "custom_rank": "Экспорт с профилем ранжирования",
        "support_sigma": "Сигма поддержки (м)",
        "support_cutoff": "Отсечка поддержки (м)",
        "support_full": "Включить направленную и морфометрическую поддержку",
        "support_required": "Укажите положительные сигму и отсечку поддержки в метрах.",
        "ensemble_distance": "Дистанция сопоставления ансамбля (м)",
        "detection_limit": "Выберите окно до миллиона пикселей внутри растра.",
        "detection_window": "Детекция в окне",
        "detection_coordinates": "Координаты пикселей с нуля на масштабе {factor}×.",
        "detection_column": "Начальный столбец",
        "detection_row": "Начальная строка",
        "detection_width": "Ширина (пиксели)",
        "detection_height": "Высота (пиксели)",
        "multidirectional_hillshade": "Многонаправленная отмывка",
        "method": "Метод",
        "azimuth": "Азимут",
        "altitude": "Высота солнца",
        "z_factor": "Коэффициент Z",
        "vertical_factor": "Вертикальные м/ед.",
        "vertical_unit": "Вертикальные единицы",
        "tile": "Размер блока",
        "hough_length": "Минимальная длина Hough (м)",
        "global_percentile": "Процентили Canny для всей ЦМР",
        "global_percentile_help": "По умолчанию выключено. Использовать 20-й и 80-й процентили положительных градиентов по всей ЦМР. При выключенной опции пороги фиксированы на уровнях 20 и 80. Если достигнут лимит пиков, увеличьте минимум голосов Hough.",
        "candidate_count": "Линии-кандидаты",
        "result_id": "ID результата",
        "no_candidates": "кандидатов нет",
        "votes_short": "мин. голосов",
        "global_min_votes": "Минимум голосов Hough для всей ЦМР",
        "global_min_votes_help": "От 1 до 2147483647 голосов, по умолчанию 20. Увеличьте порог, если детекция достигает лимита пиков Hough. Более высокий порог может исключить слабые линии.",
        "hough_disabled": "Выкл.",
        "global_default": "По умолчанию ({metres} м)",
        "azimuth_help": "Направление света по часовой стрелке от севера, от 0 до 359,99°. Начните с 315°. Поворот меняет контраст склонов разной ориентации.",
        "altitude_help": "Высота света над горизонтом, от 0,01 до 90°. Начните с 45°. Низкий свет подчёркивает рельеф, но больше склонов остаётся в тени.",
        "vertical_unit_help": "Пустое поле берёт единицы из канала ЦМР. Если их нет, введите m, ft или us survey foot и задайте соответствующий коэффициент. При противоречии расчёт остановится.",
        "scale_factor_help": "0 отключает агрегацию. От 1 до 16 задаёт сторону полного блока в пикселях. Крупные блоки скрывают детали. Неполные края отбрасываются. Сначала отключите уточнение и порог длины в метрах.",
        "ensemble_distance_help": "Допуск сопоставления в метрах, больше 0 и до 10⁹. До запуска замените исходный ноль. Слишком большой допуск может объединить разные линии.",
        "support_sigma_help": "Ширина зоны поддержки в метрах, больше 0 и до 10⁹. Чем шире зона, тем медленнее спад до отсечки. Замените начальные нули в обоих полях расстояния.",
        "support_cutoff_help": "Предел поиска поддержки в метрах, больше 0 и до 10⁹. Увеличение расширяет поиск и замедляет расчёт. Исходный ноль требует замены.",
        "nodes_angle_help": "Минимальный угол между осями линий, от 0,01 до 90°. Начните с 15°. Увеличение исключает больше почти параллельных пар.",
        "nodes_convergence_help": "Максимальное сближение в метрах, от 0 до 10⁹. Начните с 0 для пересечений. При увеличении учитываются близкие линии без пересечения.",
        "nodes_merge_help": "Допуск группировки узлов в метрах, от 0 до 10⁹. Начните с 0. Большое значение может объединить разные пересечения.",
        "density_radius_help": "Радиус поиска в метрах, больше 0 и до 10⁹. Замените исходный ноль. Большая область сглаживает местные различия плотности линий.",
        "support_full_help": "По умолчанию выключено. Добавляет направленную и морфометрическую поддержку. Оба компонента требуют подходящих результатов.",
        "refine_lines_help": "По умолчанию выключено. Включает фильтрацию, объединение и удаление дублей для оконного Canny. Близкие линии могут слиться. Оставьте масштаб блока равным 0.",
        "tpi_radius_help": "Радиус окрестности в метрах, больше 0 и до 10⁹. Замените исходный ноль. Нужны соседние ячейки, для квадратичной модели LRM как минимум шесть. Слишком большая область может превысить лимит расчёта.",
        "tile_help": "Сторона блока в пикселях, от 1 до 32768. Начните с {size}. Уменьшение экономит память. Слишком мелкие блоки замедляют расчёт.",
        "window_length_help": "0 сохраняет порог Hough в 20 пикселей. Положительные длины до 10⁹ м исключают короткие линии. При уточнении порог в метрах применяется после детекции. Установите масштаб блока 0.",
        "z_help": "Только для отмывки. Безразмерное преувеличение рельефа от 0,001 до 1000, по умолчанию 1. Увеличение подчёркивает рельеф. Для перевода единиц используйте отдельное поле.",
        "vertical_help": "Метров на единицу высоты, от 0,000001 до 10000. По умолчанию 1 для метров. Для международных футов введите 0,3048, для геодезических футов США 0,3048006096012. Коэффициент меняет масштаб высот и сохраняет горизонтальные расстояния.",
        "global_length_help": "Минимальная длина отрезка на всей ЦМР в метрах, от 0 до 10⁹. Ноль означает {metres} м. Увеличение исключает короткие отрезки. Уменьшение сохраняет больше коротких линий, включая шум.",
        "refine_lines": "Уточнять линии Canny (профиль разработки)",
        "scale_factor": "Масштаб агрегации",
        "scale_conflict": "Отключите уточнение линий и порог в метрах перед выбором масштаба.",
        "processing": "Обработка",
        "opacity": "Прозрачность слоя",
        "copy_question": "Скопировать DEM в проект?",
        "starting_worker": "Запуск Worker",
        "worker_failed_start": "Не удалось запустить Worker",
        "job_error": "Детали ошибки",
        "result_display_failed": "Задание {id} завершено, но показать результат не удалось. Проверьте результат перед повторным запуском.",
        "job_help": "Проверьте исходные данные, параметры, свободное место и права на запись перед повторным запуском.",
        "transport_help": "Проверьте установку программы и заново откройте проект. Перед повторным запуском проверьте сохранённые результаты.",
    },
}


# Only present the stored inspection. Do not reopen, recalibrate or infer missing units.
_DEM_PROPERTIES = (
    ("format", "Формат", "Format"),
    ("width", "Ширина, пикс.", "Width, px"),
    ("height", "Высота, пикс.", "Height, px"),
    ("resolution", "Размер пикселя X, Y", "Pixel size X, Y"),
    ("transform", "Аффинное преобразование", "Affine transform"),
    ("bounds", "Границы Xmin, Ymin, Xmax, Ymax", "Bounds Xmin, Ymin, Xmax, Ymax"),
    ("rotated", "Поворот или сдвиг осей", "Rotation or shear"),
    ("crs_state", "Статус CRS", "CRS status"),
    ("projected", "Проекционная CRS", "Projected CRS"),
    (
        "horizontal_metres_per_unit",
        "Метров в горизонтальной единице",
        "Metres per horizontal unit",
    ),
    ("bands", "Количество каналов", "Band count"),
    ("band", "Канал", "Band"),
    ("band_scale", "Множитель канала", "Band scale"),
    ("band_offset", "Смещение канала", "Band offset"),
    ("raw_minimum", "Исходный минимум", "Raw minimum"),
    ("raw_maximum", "Исходный максимум", "Raw maximum"),
    ("minimum", "Минимум с калибровкой", "Calibrated minimum"),
    ("maximum", "Максимум с калибровкой", "Calibrated maximum"),
    ("mask", "Флаги маски", "Mask flags"),
    ("valid_pixels", "Валидные пиксели", "Valid pixels"),
    ("valid_percent", "Доля валидных, %", "Valid share, %"),
    ("nan_count", "Количество NaN", "NaN count"),
    ("inf_count", "Бесконечные значения", "Infinite values"),
    ("empty", "Нет валидных пикселей", "No valid pixels"),
    ("constant", "Постоянное значение", "Constant value"),
    ("full_array_bytes", "Размер массива, байт", "Array size, bytes"),
    (
        "window_working_bytes",
        "Оценка памяти окна, байт",
        "Estimated window memory, bytes",
    ),
    (
        "available_disk_bytes",
        "Свободно при проверке, байт",
        "Free at inspection, bytes",
    ),
    ("sidecars", "Сопутствующие файлы", "Sidecars"),
)


@dataclass(frozen=True, slots=True)
class LayerDisplay:
    """UI-only text fields supplied by the project controller, never persisted."""

    label: str
    crs: str | None = None
    horizontal_unit: str | None = None
    vertical_unit: str | None = None
    nodata: str | None = None
    dtype: str | None = None
    details: tuple[tuple[str, str], ...] = ()
    preflight: tuple[tuple[str, str], ...] = ()


class ProjectWindow(QMainWindow):
    """Thin Qt view. Bind intents before calling set_controller_ready(True)."""

    new_requested = Signal()
    open_requested = Signal()
    upgrade_requested = Signal()
    export_guarded_requested = Signal()
    export_global_requested = Signal()
    import_requested = Signal()
    geology_raster_requested = Signal()
    relink_requested = Signal()
    cancel_requested = Signal()
    run_requested = Signal()
    detection_window_requested = Signal()
    batch_requested = Signal()
    export_requested = Signal()
    ensemble_requested = Signal()
    standard_ensemble_requested = Signal()
    support_requested = Signal()
    statistics_requested = Signal()
    nodes_requested = Signal()
    density_requested = Signal()
    custom_rank_requested = Signal()
    rank_profile_requested = Signal()
    review_requested = Signal()
    dataset_requested = Signal()
    catalog_requested = Signal()
    tuning_requested = Signal()
    review_advice_requested = Signal()
    report_requested = Signal()
    osm_import_requested = Signal()
    osm_open_requested = Signal()
    osm_online_requested = Signal()
    forest_requested = Signal()
    consensus_requested = Signal()

    def __init__(self, language: str = "ru") -> None:
        super().__init__()
        self.language = language
        self.text = _TEXT[language]
        self.project: ProjectRef | None = None
        self._controller_ready = False
        self.relink_available = False
        self.source_available = True
        self.batch_sources_available = True
        self._busy = False
        self.vector_selected = False
        self.review_candidate_fid: int | None = None
        self.ensemble_available = False
        self._cancellable = False
        self._cancel_sent = False
        self.setObjectName("win.main")
        self.setWindowTitle("Lineament Studio")
        self.header = QToolBar("Проект" if language == "ru" else "Project", self)
        self.header.setObjectName("projectHeader")
        self.header.setMovable(False)
        self.header.setFloatable(False)
        self.addToolBar(self.header)
        self.addToolBarBreak()

        self.resize(1100, 720)
        self.toolbar = QToolBar("Команды" if language == "ru" else "Commands", self)
        self.toolbar.setObjectName("projectToolbar")
        self.addToolBar(self.toolbar)
        self.actions = {}
        for key, signal in (
            ("new", self.new_requested),
            ("open", self.open_requested),
            ("upgrade", self.upgrade_requested),
            ("import", self.import_requested),
            ("detection_window", self.detection_window_requested),
            ("geology_raster", self.geology_raster_requested),
            ("relink", self.relink_requested),
            ("export_guarded", self.export_guarded_requested),
            ("export_global", self.export_global_requested),
            ("export", self.export_requested),
            ("ensemble", self.ensemble_requested),
            ("standard_ensemble", self.standard_ensemble_requested),
            ("support", self.support_requested),
            ("statistics", self.statistics_requested),
            ("nodes", self.nodes_requested),
            ("density", self.density_requested),
            ("custom_rank", self.custom_rank_requested),
            ("rank_profile_editor", self.rank_profile_requested),
            ("review_snapshot", self.review_requested),
            ("dataset_export", self.dataset_requested),
            ("artifact_catalog", self.catalog_requested),
            ("tuning_preview", self.tuning_requested),
            ("review_advice", self.review_advice_requested),
            ("scientific_report", self.report_requested),
            ("osm_import", self.osm_import_requested),
            ("osm_open", self.osm_open_requested),
            ("osm_online", self.osm_online_requested),
            ("forest_train", self.forest_requested),
            ("consensus_preview", self.consensus_requested),
        ):
            action = QAction(self.text[key], self)
            action.triggered.connect(signal.emit)
            self.actions[key] = action
        self.actions["new"].setShortcut(QKeySequence.StandardKey.New)
        self.actions["open"].setShortcut(QKeySequence.StandardKey.Open)
        self.actions["cancel"] = QAction(self.text["cancel"], self)
        self.actions["cancel"].triggered.connect(self._request_cancel)
        self.actions["run"] = QAction(self.text["run"], self)
        self.actions["run"].triggered.connect(self.run_requested.emit)
        self.actions["batch"] = QAction(self.text["batch"], self)
        self.actions["batch"].triggered.connect(self.batch_requested.emit)
        self.message = QLabel(self.text["empty"])
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.central = QStackedWidget(self)
        self.central.addWidget(self.message)
        self.setCentralWidget(self.central)
        self.algorithm_options = QGroupBox(self.text["algorithm"])
        options = QFormLayout(self.algorithm_options)
        options.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.algorithm = QComboBox()
        self.algorithm.addItem(self.text["hillshade"], "hillshade")
        self.algorithm.addItem(self.text["slope"], "slope")
        self.algorithm.addItem(self.text["curvature_laplacian"], "curvature_laplacian")
        self.algorithm.addItem(self.text["tpi"], "tpi")
        self.algorithm.addItem(self.text["local_relief"], "local_relief")
        self.algorithm.addItem(self.text["canny_hough"], "canny_hough")
        self.algorithm.addItem(self.text["canny_guarded"], "canny_guarded")
        self.algorithm.addItem(self.text["canny_global"], "canny_global")
        self.algorithm.addItem(self.text["log_hough"], "log_hough")
        self.algorithm.addItem(self.text["lsd"], "lsd")
        self.algorithm.addItem(self.text["edlines"], "edlines")
        self.algorithm.addItem(
            self.text["multidirectional_hillshade"], "multidirectional_hillshade"
        )
        self.dem = QComboBox()
        for choice in (self.algorithm, self.dem):
            choice.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            choice.setMinimumContentsLength(12)
        self.azimuth = QDoubleSpinBox()
        self.azimuth.setRange(0, 359.99)
        self.azimuth.setValue(315)
        self.altitude = QDoubleSpinBox()
        self.altitude.setRange(0.01, 90)
        self.altitude.setValue(45)
        self.z_factor = QDoubleSpinBox()
        self.z_factor.setDecimals(3)
        self.z_factor.setRange(0.001, 1000)
        self.z_factor.setValue(1)
        self.vertical_factor = QDoubleSpinBox()
        self.vertical_factor.setDecimals(13)
        self.vertical_factor.setRange(0.000001, 10000)
        self.vertical_factor.setValue(1)
        self.vertical_unit = QLineEdit()
        self.tile = QSpinBox()
        self.tile.setRange(1, 32768)
        self.tile.setValue(512)
        self.hough_length = QDoubleSpinBox()
        self.hough_length.setRange(0, 1e9)
        self.hough_length.setDecimals(3)
        self.hough_length.setSpecialValueText(self.text["hough_disabled"])
        self.hough_length.setEnabled(False)
        self.length_example = QToolButton()
        self.length_example.setText(
            "Сравнить длины" if language == "ru" else "Compare lengths"
        )
        self.length_example.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.length_example.clicked.connect(self._length_example)
        self.global_percentile = QCheckBox()
        self.global_min_votes = QSpinBox()
        self.global_min_votes.setRange(1, 2**31 - 1)
        self.global_min_votes.setValue(20)
        self.addAction(QWhatsThis.createAction(self))
        self.global_percentile.setEnabled(False)
        self.global_min_votes.setEnabled(False)
        self.scale_factor = QSpinBox()
        self.scale_factor.setRange(0, 16)
        self.scale_factor.setSpecialValueText(self.text["hough_disabled"])
        self.scale_factor.setEnabled(False)
        self.ensemble_distance = QDoubleSpinBox()
        self.ensemble_distance.setRange(0, 1e9)
        self.ensemble_distance.setDecimals(3)
        self.support_sigma = QDoubleSpinBox()
        self.support_cutoff = QDoubleSpinBox()
        self.support_example = QToolButton()
        self.support_example.setText(
            "Сравнить зоны LSM" if language == "ru" else "Compare LSM support"
        )
        self.support_example.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.support_example.clicked.connect(self._support_example)
        self.nodes_angle = QDoubleSpinBox()
        self.nodes_angle.setRange(0.01, 90)
        self.nodes_angle.setValue(15)
        self.nodes_convergence = QDoubleSpinBox()
        self.nodes_merge = QDoubleSpinBox()
        for value in (self.nodes_convergence, self.nodes_merge):
            value.setRange(0, 1e9)
            value.setDecimals(3)
        self.density_radius = QDoubleSpinBox()
        self.density_radius.setRange(0, 1e9)
        self.density_radius.setDecimals(3)
        self.support_full = QCheckBox()
        for value in (self.support_sigma, self.support_cutoff):
            value.setRange(0, 1e9)
            value.setDecimals(3)
        self.refine_lines = QCheckBox()
        self.refine_lines.setEnabled(False)
        self.tpi_radius = QDoubleSpinBox()
        self.tpi_radius.setRange(0, 1e9)
        self.tpi_radius.setDecimals(3)
        self.tpi_radius.setEnabled(False)
        self.algorithm.currentIndexChanged.connect(self._algorithm_changed)
        for control, key in (
            (self.azimuth, "azimuth_help"),
            (self.altitude, "altitude_help"),
            (self.vertical_unit, "vertical_unit_help"),
            (self.scale_factor, "scale_factor_help"),
            (self.ensemble_distance, "ensemble_distance_help"),
            (self.support_sigma, "support_sigma_help"),
            (self.support_cutoff, "support_cutoff_help"),
            (self.nodes_angle, "nodes_angle_help"),
            (self.nodes_convergence, "nodes_convergence_help"),
            (self.nodes_merge, "nodes_merge_help"),
            (self.density_radius, "density_radius_help"),
            (self.support_full, "support_full_help"),
            (self.refine_lines, "refine_lines_help"),
            (self.tpi_radius, "tpi_radius_help"),
            (self.z_factor, "z_help"),
            (self.vertical_factor, "vertical_help"),
            (self.global_percentile, "global_percentile_help"),
            (self.global_min_votes, "global_min_votes_help"),
        ):
            self._parameter_help(control, self.text[key])
        for label, widget in (
            ("DEM", self.dem),
            (self.text["method"], self.algorithm),
            (self.text["azimuth"], self.azimuth),
            (self.text["altitude"], self.altitude),
            (self.text["z_factor"], self.z_factor),
            (self.text["vertical_factor"], self.vertical_factor),
            (self.text["vertical_unit"], self.vertical_unit),
            (self.text["tile"], self.tile),
            (self.text["hough_length"], self.hough_length),
            (self.text["global_percentile"], self.global_percentile),
            (self.text["global_min_votes"], self.global_min_votes),
            (self.text["refine_lines"], self.refine_lines),
            (self.text["scale_factor"], self.scale_factor),
            (self.text["ensemble_distance"], self.ensemble_distance),
            (self.text["support_sigma"], self.support_sigma),
            (self.text["support_cutoff"], self.support_cutoff),
            (self.text["nodes_angle"], self.nodes_angle),
            (self.text["nodes_convergence"], self.nodes_convergence),
            (self.text["nodes_merge"], self.nodes_merge),
            (self.text["density_radius"], self.density_radius),
            (self.text["support_full"], self.support_full),
            (self.text["tpi_radius"], self.tpi_radius),
        ):
            widget.setAccessibleName(label)
            caption = QLabel(label)
            caption.setWordWrap(True)
            caption.setBuddy(widget)
            options.addRow(caption, widget)
            if widget is self.hough_length:
                options.addRow(self.length_example)
            if widget is self.support_cutoff:
                options.addRow(self.support_example)
        controls = QDockWidget(self.text["processing"], self)
        controls.setObjectName("processing")
        scroll = QScrollArea(controls)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.algorithm_options)
        controls.setWidget(scroll)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, controls)
        self.processing_dock = controls
        self.layers = QTreeWidget()
        self.layers.setHeaderLabel(self.text["layers"])
        self.layers.currentItemChanged.connect(self._show_layer)
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(0, 100)
        self.opacity.setValue(100)
        self.opacity.setToolTip(self.text["opacity"])
        self.properties = QTableWidget(0, 2)
        self.properties.setHorizontalHeaderLabels(
            [self.text["field"], self.text["value"]]
        )
        self.properties.horizontalHeader().setStretchLastSection(True)
        self.properties.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        navigation = QWidget()
        layout = QVBoxLayout(navigation)
        layout.setContentsMargins(0, 0, 0, 0)
        self.workspace = QComboBox()
        label = QLabel("&Рабочая область" if language == "ru" else "&Workspace")
        label.setBuddy(self.workspace)
        layout.addWidget(label)
        layout.addWidget(self.workspace)
        self.navigation_layout = layout
        layout.addWidget(self.layers)
        for name, widget, area in (
            ("layers", navigation, Qt.DockWidgetArea.LeftDockWidgetArea),
            ("properties", self.properties, Qt.DockWidgetArea.RightDockWidgetArea),
        ):
            dock = QDockWidget(self.text[name], self)
            dock.setObjectName(name)
            if name == "layers":
                self.navigation_dock = dock
            else:
                self.properties_dock = dock
            dock.setWidget(widget)
            self.addDockWidget(area, dock)
        self.review_dock = review_dock = QDockWidget(self.text["review_studio"], self)
        review_dock.setObjectName("reviewStudio")
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, review_dock)
        review_panel = QWidget(review_dock)
        review_box = QVBoxLayout(review_panel)
        self.review_candidate = QLabel(self.text["review_pick_candidate"])
        self.review_candidate.setWordWrap(True)
        review_box.addWidget(self.review_candidate)
        for key in ("review_snapshot", "consensus_preview", "dataset_export"):
            button = QToolButton(review_panel)
            button.setDefaultAction(self.actions[key])
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            review_box.addWidget(button)
        review_dock.setWidget(review_panel)
        review_dock.hide()
        self._build_workspaces()
        self._build_header()
        self._build_menus()
        self.workspace.currentIndexChanged.connect(self.layouts.leave_map)
        self.workspace.currentIndexChanged.connect(self._select_workspace)
        self.progress = QProgressBar()
        self.progress.hide()
        self.job_error = QToolButton(self)
        self.job_error.setText(self.text["job_error"])
        self.job_error.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.job_error.clicked.connect(self._show_job_error)
        self.statusBar().addPermanentWidget(self.job_error)
        self.clear_job_error()
        self.statusBar().addPermanentWidget(self.progress)
        self.statusBar().addPermanentWidget(self.opacity)
        self.preferences.theme_saved.connect(self._set_theme)
        self._set_theme(startup_theme())
        self._algorithm_changed()

    def _set_theme(self, name):
        apply_theme(self, name)

    def _build_header(self) -> None:
        """win.main keeps project identity and navigation available above the map."""
        brand = QLabel("Lineament Studio")
        font = brand.font()
        font.setBold(True)
        brand.setFont(font)
        self.header.addWidget(brand)
        self.header.addSeparator()
        self.project_caption = QLabel(
            "Нет открытого проекта" if self.language == "ru" else "No open project"
        )
        self.project_caption.setTextFormat(Qt.TextFormat.PlainText)
        self.project_caption.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        self.project_caption.setMinimumWidth(40)
        self.header.addWidget(self.project_caption)
        self.header.addSeparator()
        self.workspace_link = self.header.addAction(self.workspace.currentText())
        self.workspace_link.triggered.connect(self._focus_workspace)
        # The existing selector owns state and dispatch. Keep its saved keys stable.
        button = self.header.widgetForAction(self.workspace_link)
        self.workspace_menu = QMenu(button)
        button.setMenu(self.workspace_menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        for index in range(self.workspace.count()):
            route_id = self.workspace.itemData(index, Qt.ItemDataRole.UserRole + 1)
            caption = ROUTES[route_id][0 if self.language == "ru" else 1]
            route = self.workspace_menu.addAction(caption)
            route.setObjectName(route_id)
            route.setToolTip(self.workspace.itemText(index))
            route.setCheckable(True)
            route.triggered.connect(lambda checked=False, i=index: self._navigate(i))
        self.workspace.currentIndexChanged.connect(self._sync_navigation)
        self._sync_navigation(self.workspace.currentIndex())
        self.settings_link = self.header.addAction(
            self.workspace.itemText(self.workspace.count() - 1)
        )
        self.settings_link.triggered.connect(self._open_settings)

    def _focus_workspace(self) -> None:
        self.layouts.leave_map()
        self.navigation_dock.show()
        self.navigation_dock.raise_()
        self.workspace.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _open_settings(self) -> None:
        self._navigate(self.workspace.count() - 1)

    def _sync_navigation(self, index: int) -> None:
        caption = self.workspace.currentText()
        if index == self.workspace.count() - 1:
            caption = "Рабочая область" if self.language == "ru" else "Workspace"
        self.workspace_link.setText(caption)
        for i, route in enumerate(self.workspace_menu.actions()):
            route.setChecked(i == index)

    def _navigate(self, index: int) -> None:
        if self.workspace.currentIndex() == index:
            self._sync_navigation(index)
        else:
            self.workspace.setCurrentIndex(index)
        self._focus_workspace()

    def _build_workspaces(self) -> None:
        choices = []
        for route, english, russian, commands in (
            (
                "ws.dashboard",
                "Dashboard",
                "Обзор проекта",
                "new open import upgrade run batch",
            ),
            (
                "ws.data",
                "Data",
                "Данные",
                "import relink geology_raster osm_import osm_open osm_online",
            ),
            (
                "ws.detect",
                "Detection Studio",
                "Детекция",
                "run detection_window batch ensemble standard_ensemble export_guarded export_global",
            ),
            (
                "ws.lsm",
                "LSM Explorer",
                "Карты поддержки",
                "support ensemble standard_ensemble",
            ),
            (
                "ws.overview",
                "Structural Analysis",
                "Структурный анализ",
                "statistics nodes density custom_rank rank_profile_editor",
            ),
            (
                "ws.review",
                "Review Studio",
                "Экспертная проверка",
                "review_snapshot review_advice consensus_preview artifact_catalog",
            ),
            (
                "ws.dataset",
                "Dataset Studio",
                "Наборы данных",
                "artifact_catalog dataset_export forest_train",
            ),
            (
                "ws.smart",
                "Smart Workflow",
                "Помощь в анализе",
                "tuning_preview review_advice consensus_preview",
            ),
            (
                "ws.report",
                "Reports",
                "Отчёты и экспорт",
                "scientific_report export statistics",
            ),
        ):
            title = russian if self.language == "ru" else english
            self.workspace.addItem(title, commands)
            self.workspace.setItemData(
                self.workspace.count() - 1, route, Qt.ItemDataRole.UserRole + 1
            )
            choices.append((title, english))
        self.preferences = Preferences(self.language, choices)
        self.navigation_layout.addWidget(self.preferences)
        self.workspace.addItem("Настройки" if self.language == "ru" else "Settings", "")
        self.workspace.setItemData(
            self.workspace.count() - 1, "ws.settings", Qt.ItemDataRole.UserRole + 1
        )
        self._select_workspace()

    def _select_workspace(self) -> None:
        # Keep menu shortcuts and job guards on the original window-owned actions.
        keys = self.workspace.currentData().split()
        self.layers.setVisible(bool(keys))
        self.preferences.setVisible(not keys)
        if not keys:
            self.preferences.load()
        self.toolbar.clear()
        self.toolbar.addAction(self.actions["cancel"])
        for key in keys:
            self.toolbar.addAction(self.actions[key])
        self.review_dock.setVisible("review_snapshot" in keys)
        if "run" in keys:
            self.processing_dock.show()

    def _build_menus(self) -> None:
        # Share controller connections and lifecycle guards with the toolbar.
        groups = (
            ("&Project", "&Проект", "new open upgrade artifact_catalog"),
            (
                "&Data",
                "&Данные",
                "import relink geology_raster osm_import osm_open osm_online",
            ),
            (
                "De&tection",
                "Детекци&я",
                "detection_window run cancel ensemble standard_ensemble",
            ),
            ("&LSM", "&LSM", "support"),
            (
                "&Analysis",
                "&Анализ",
                "statistics custom_rank rank_profile_editor density nodes",
            ),
            (
                "&Review",
                "&Экспертиза",
                "review_snapshot review_advice consensus_preview",
            ),
            ("Data&set", "Да&тасет", "dataset_export forest_train"),
            ("S&mart", "&Smart", "tuning_preview batch"),
            (
                "R&eports",
                "&Отчёты",
                "scientific_report export export_guarded export_global",
            ),
        )
        ru = self.language == "ru"
        for english, russian, keys in groups:
            menu = self.menuBar().addMenu(russian if ru else english)
            for key in keys.split():
                menu.addAction(self.actions[key])
            if "detection_window" in keys.split():
                post = menu.addMenu("Постобработка" if ru else "Post-processing")
                post.setObjectName("cmd.menu.post")
                self.post_links = {}
                # Filtering and merging share a single, opt-in Canny control.
                for label, control in (
                    ("Длина Hough" if ru else "Hough length", self.hough_length),
                    (
                        "Фильтрация и объединение Canny"
                        if ru
                        else "Canny filtering and merging",
                        self.refine_lines,
                    ),
                    (
                        "Допуск сопоставления" if ru else "Matching tolerance",
                        self.ensemble_distance,
                    ),
                ):
                    action = post.addAction(label)
                    action.triggered.connect(
                        lambda checked=False, target=control: self._focus_parameter(
                            target
                        )
                    )
                    self.post_links[control] = action
        windows = self.menuBar().addMenu("О&кна" if ru else "&Windows")
        windows.setObjectName("windowsMenu")
        self.assistant = FieldAssistant(self)
        docks = (
            self.navigation_dock,
            self.processing_dock,
            self.properties_dock,
            self.review_dock,
            self.assistant,
        )
        for dock in docks:
            windows.addAction(
                self.assistant.command
                if dock is self.assistant
                else dock.toggleViewAction()
            )
        windows.addSeparator()
        windows.addAction(self.settings_link)
        self.layouts = DockLayouts(self, windows, docks)
        self.actions["import"].setShortcut(QKeySequence("Ctrl+I"))
        self.actions["run"].setShortcut(QKeySequence("F5"))
        self.actions["cancel"].setShortcut(QKeySequence("Ctrl+."))
        self.actions["export"].setShortcut(QKeySequence("Ctrl+Shift+E"))

    def _focus_parameter(self, target) -> None:
        if self._busy or not target.isEnabled():
            return
        self.layouts.leave_map()
        self.processing_dock.show()
        self.processing_dock.raise_()
        self.processing_dock.widget().ensureWidgetVisible(target)
        target.setFocus(Qt.FocusReason.MenuBarFocusReason)

    @staticmethod
    def _parameter_help(control, text):
        control.setToolTip(text)
        control.setWhatsThis(text)
        control.setAccessibleDescription(text)

    def set_review_candidate(self, fid: int | None) -> None:
        self.review_candidate_fid = fid
        self.review_candidate.setText(
            self.text["review_map_candidate"].format(fid=fid)
            if fid is not None
            else self.text["review_pick_candidate"]
        )

    def set_map_canvas(self, canvas) -> None:
        self.central.addWidget(canvas)
        self.central.setCurrentWidget(canvas)

    def _support_example(self) -> None:
        show_support_example(
            self, self.language, self.support_sigma.value(), self.support_cutoff.value()
        )

    def _length_example(self) -> None:
        value = self.hough_length.value()
        if not value and self.algorithm.currentData() == "canny_global":
            value = GLOBAL_MIN_LENGTH_M
        show_length_example(self, self.language, value, self.hough_length.whatsThis())

    def _algorithm_changed(self) -> None:
        self.scale_factor.setEnabled(self.algorithm.currentData() == "canny_hough")
        self.refine_lines.setEnabled(self.algorithm.currentData() == "canny_hough")
        derivative = self.algorithm.currentData() in {
            "slope",
            "curvature_laplacian",
            "tpi",
            "local_relief",
        }
        method = self.algorithm.currentData()
        lighting = method in {"hillshade", "multidirectional_hillshade"}
        self.altitude.setEnabled(lighting)
        self.z_factor.setEnabled(lighting)
        self.azimuth.setEnabled(method == "hillshade")
        self.vertical_unit.setEnabled(derivative)
        detection = (
            self.algorithm.currentData() in DETECTORS
            or self.algorithm.currentData() in {"canny_guarded", "canny_global"}
        )
        self.hough_length.setEnabled(
            self.algorithm.currentData() in {"canny_hough", "canny_global", "log_hough"}
        )
        self.length_example.setVisible(self.hough_length.isEnabled())
        whole_dem = method == "canny_global"
        self.global_percentile.setEnabled(whole_dem)
        self.global_min_votes.setEnabled(whole_dem)
        self.hough_length.setSpecialValueText(
            self.text["global_default"].format(metres=GLOBAL_MIN_LENGTH_M)
            if whole_dem
            else self.text["hough_disabled"]
        )
        self._parameter_help(
            self.hough_length,
            self.text["global_length_help"].format(metres=GLOBAL_MIN_LENGTH_M)
            if whole_dem
            else self.text["window_length_help"],
        )
        self.tile.setEnabled(not detection)
        self.vertical_factor.setEnabled(not detection)
        use_tpi = self.algorithm.currentData() in {"tpi", "local_relief"}
        self.tpi_radius.setEnabled(use_tpi)
        size = 256 if use_tpi else 1024 if derivative else 512
        self.tile.setValue(size)
        self._parameter_help(self.tile, self.text["tile_help"].format(size=size))
        self._update_actions()

    def _job_message(self, message, batch):
        if batch is not None:
            prefix = self.text["batch_position"].format(index=batch[0], total=batch[1])
            return f"{prefix} — {message}"
        return message

    def show_busy(self, message: str, *, batch=None, can_cancel=False) -> None:
        self._busy = True
        self._cancellable = can_cancel
        self._cancel_sent = False
        self.statusBar().showMessage(self._job_message(message, batch))
        self.progress.setRange(0, 0)
        self.progress.show()
        self._update_actions()

    def finish_busy(self) -> None:
        self._busy = False
        self._cancellable = False
        self.progress.hide()
        self._update_actions()

    def set_controller_ready(self, ready: bool) -> None:
        self._controller_ready = ready
        self._update_actions()

    def show_project(
        self, project: ProjectRef, title: str, layers: tuple[LayerDisplay, ...]
    ) -> None:
        """Render a validated immutable display snapshot on the Qt thread."""
        self.project = project
        self.setWindowTitle(f"{title} — Lineament Studio")
        self.project_caption.setText(title)
        self.project_caption.setAccessibleName(title)
        self.layers.clear()
        self.layers.blockSignals(True)
        self.properties.setRowCount(0)
        result_counts = Counter(layer.label for layer in layers if layer.details)
        for layer in layers:
            label = layer.label
            details = dict(layer.details)
            repeated = "result_id" in details and result_counts[label] > 1
            if repeated and "global_min_votes" in details:
                label += f" · {self.text['votes_short']} {details['global_min_votes']}"
            if details.get("candidate_count") == "0":
                label += f" · {self.text['no_candidates']}"
            if repeated:
                label += f" · {details['result_id'][:8]}"
            item = QTreeWidgetItem([label])
            if layer.details:
                item.setToolTip(
                    0,
                    "\n".join(
                        f"{self.text[key]} — {value}" for key, value in layer.details
                    ),
                )
            item.setData(0, Qt.ItemDataRole.UserRole, layer)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Checked)
            self.layers.addTopLevelItem(item)
        self.layers.blockSignals(False)
        self.message.setText(self.text["project"])
        self._update_actions()

    def show_job(
        self,
        lifecycle: JobLifecycle,
        *,
        process_exited: bool = False,
        batch=None,
        can_stop_queue=False,
    ) -> None:
        """Render Core state; controller confirms process exit after lifecycle.finish()."""
        state = lifecycle.state
        terminal = state in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED)
        self._busy = not (terminal and process_exited)
        self._cancellable = state is JobState.RUNNING or can_stop_queue
        if terminal or state is JobState.PENDING:
            self._cancel_sent = False
        self.statusBar().showMessage(self._job_message(self.text[state.value], batch))
        self.progress.setVisible(self._busy)
        if lifecycle.progress is None:
            self.progress.setRange(0, 0)
        else:
            index, total = batch if batch else (1, 1)
            self.progress.setRange(0, 100 * total)
            self.progress.setValue(100 * (index - 1) + lifecycle.progress)
        self._update_actions()

    def clear_job_error(self) -> None:
        self.job_error.hide()
        self.job_error.setToolTip("")
        self.job_error.setAccessibleDescription("")

    def show_job_error(self, job, code: ErrorCode, *, whole_dem=False) -> None:
        # Never copy Worker stderr, command inputs or raw exceptions to this panel.
        help_key = (
            "transport_help" if code is ErrorCode.TRANSPORT_FAILURE else "job_help"
        )
        message = (
            f"{self.text[help_key]}\n\n{job.algorithm.id} {job.algorithm.version}\n"
            f"{code.value} — {explanation(code)}\nID {job.id}"
        )
        if whole_dem and code is ErrorCode.EXECUTION_FAILED:
            message += "\n\n" + self.text["global_min_votes_help"]
        self.job_error.setToolTip(message)
        self.job_error.setAccessibleDescription(message)
        self.job_error.show()

    def _show_job_error(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(self.text["job_error"])
        box.setIcon(QMessageBox.Icon.Warning)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(self.job_error.toolTip())
        box.exec()
        box.deleteLater()

    def show_transport_failure(self, message: str, *, process_exited: bool) -> None:
        """Controller reports a failed exchange and whether its process is reaped."""
        self._busy = not process_exited
        self._cancellable = False
        self.progress.setVisible(self._busy)
        self.show_problem(message)
        self._update_actions()

    def show_problem(self, message: str, *, warning: bool = False) -> None:
        kind = "warning" if warning else "error"
        self.statusBar().showMessage(f"{self.text[kind]} — {message}")

    def _request_cancel(self) -> None:
        if self._cancellable and not self._cancel_sent:
            self._cancel_sent = True
            self._update_actions()
            self.cancel_requested.emit()

    def _update_actions(self) -> None:
        ready = self._controller_ready and not self._busy
        can_process = (
            ready
            and self.project is not None
            and self.dem.count() > 0
            and self.source_available
        )
        self.actions["new"].setEnabled(ready)
        self.actions["open"].setEnabled(ready)
        self.actions["upgrade"].setEnabled(ready)
        self.actions["import"].setEnabled(ready and self.project is not None)
        self.actions["geology_raster"].setEnabled(
            ready and self.project is not None and self.dem.count() > 0
        )
        self.actions["relink"].setEnabled(ready and self.relink_available)
        self.actions["export"].setEnabled(ready and self.vector_selected)
        self.actions["export_global"].setEnabled(can_process)
        self.actions["export_guarded"].setEnabled(
            can_process and self.algorithm.currentData() == "canny_guarded"
        )
        self.actions["ensemble"].setEnabled(ready and self.ensemble_available)
        self.actions["support"].setEnabled(can_process and self.ensemble_available)
        self.actions["statistics"].setEnabled(ready and self.ensemble_available)
        self.actions["nodes"].setEnabled(ready and self.ensemble_available)
        for value in (self.nodes_angle, self.nodes_convergence, self.nodes_merge):
            value.setEnabled(ready and self.ensemble_available)
        self.actions["density"].setEnabled(ready and self.ensemble_available)
        self.density_radius.setEnabled(ready and self.ensemble_available)
        self.actions["custom_rank"].setEnabled(ready and self.ensemble_available)
        self.actions["rank_profile_editor"].setEnabled(ready)
        self.actions["review_snapshot"].setEnabled(ready and self.vector_selected)
        self.actions["review_advice"].setEnabled(ready and self.vector_selected)
        self.actions["dataset_export"].setEnabled(ready and self.project is not None)
        self.actions["artifact_catalog"].setEnabled(ready and self.project is not None)
        self.actions["tuning_preview"].setEnabled(can_process)
        self.actions["scientific_report"].setEnabled(ready and self.ensemble_available)
        for action in ("osm_import", "osm_open", "osm_online"):
            self.actions[action].setEnabled(
                ready and self.project is not None and self.dem.count() > 0
            )
        self.actions["forest_train"].setEnabled(ready and self.project is not None)
        self.actions["consensus_preview"].setEnabled(ready and self.project is not None)
        self.support_sigma.setEnabled(ready and self.ensemble_available)
        self.support_cutoff.setEnabled(ready and self.ensemble_available)
        self.support_example.setEnabled(ready and self.ensemble_available)
        self.support_full.setEnabled(ready and self.ensemble_available)
        self.ensemble_distance.setEnabled(
            ready and self.project is not None and self.dem.count() > 0
        )
        self.actions["standard_ensemble"].setEnabled(can_process)
        self.actions["detection_window"].setEnabled(
            can_process and self.algorithm.currentData() in DETECTORS
        )
        self.actions["run"].setEnabled(can_process)
        self.actions["batch"].setEnabled(
            can_process and self.dem.count() > 1 and self.batch_sources_available
        )
        self.actions["cancel"].setEnabled(
            self._controller_ready and self._cancellable and not self._cancel_sent
        )
        for control, link in self.post_links.items():
            link.setEnabled(not self._busy and control.isEnabled())
        for action in self.actions.values():
            action.setToolTip(
                action.text() if self._controller_ready else self.text["unavailable"]
            )

        if hasattr(self, "assistant"):
            self.assistant.refresh()

    def dem_properties(self, metadata):
        ru = self.language == "ru"

        def describe(value):
            if value is None:
                return self.text["missing"]
            if isinstance(value, bool):
                return ("Нет", "Да")[value] if ru else ("No", "Yes")[value]
            if isinstance(value, list):
                return ", ".join(map(str, value)) or "—"
            return str(value)

        return tuple(
            (russian if ru else english, describe(metadata[key]))
            for key, russian, english in _DEM_PROPERTIES
            if key in metadata
        )

    def _show_layer(self, current, previous) -> None:
        self.properties.setRowCount(0)
        if current is None:
            return
        layer = current.data(0, Qt.ItemDataRole.UserRole)
        fields = (
            ("crs", layer.crs),
            ("horizontal", layer.horizontal_unit),
            ("vertical", layer.vertical_unit),
            ("nodata", layer.nodata),
            ("dtype", layer.dtype),
            *layer.details,
        )
        rows = [(self.text[key], value) for key, value in fields]
        rows.extend(layer.preflight)
        self.properties.setRowCount(len(rows))
        for row, (caption, value) in enumerate(rows):
            for column, text in enumerate((caption, value)):
                item = QTableWidgetItem(
                    text if text is not None else self.text["missing"]
                )
                item.setToolTip(f"<qt>{escape(item.text())}</qt>")
                self.properties.setItem(row, column, item)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._busy:
            event.ignore()
            self.statusBar().showMessage(self.text["busy"])
        else:
            self.layouts.save_session()
            super().closeEvent(event)
