# Ensemble Analysis

## Назначение
Объединять результаты разных освещений, масштабов и семейств детекторов, оценивая устойчивость обнаружения и пространственную поддержку.

## Режимы
- `SINGLE` — один конфиг, диагностика и калибровка.
- `ENSEMBLE` — набор прогонов, сопоставление и агрегация.

## Стандартный стартовый профиль
8 азимутов: 0°, 45°, 90°, 135°, 180°, 225°, 270°, 315°; одна высота освещения по умолчанию 45°; три масштаба 1×, 2×, 4×; всего 24 hillshade-scale конфигурации. Дополнительные высоты и детекторы увеличивают число прогонов. До запуска пользователь видит оценку задач, времени, RAM и временного диска.

## Matching
Начальные значения: angular tolerance 15°; distance tolerance 2.5 пикселя исходного DEM; minimum overlap 50%. Это инженерные стартовые параметры, не геологические константы. Порог в метрах и пикселях должен быть различим.

Для осевой ориентации направления сравниваются modulo 180°. Сопоставление использует угловое отличие, расстояние и перекрытие.

## Кластеризация
Запрещено неконтролируемое chain-merging: цепочка близких сегментов не должна соединять две удалённые структуры. Проверять согласованность с представителем/модельной геометрией и общий угловой разброс.

## Выходы
Объединённые кандидаты; происхождение по прогонам; stability; detector_agreement; scale_persistence; таблица соответствий; предупреждения о неоднозначном matching.

## K/N
Знаменатель включает только применимые и успешно завершённые прогоны. Ошибочные/отменённые прогоны не трактуются как отсутствие обнаружения.

## Ресурсы
Последовательная обработка — default. Параллельность ограничивается Resource Manager. Промежуточные результаты очищаются только по выбранному режиму хранения.

## ENS-002 bounded representative matching profile

Candidate for independent scientific review. Matching consumes projected,
already aligned two-point candidates with stable segment, run, scale and
detector-family IDs. Comparison distance is explicit metres. The caller
converts pixel-based presets from the source grid before invocation.
Defaults for angle and overlap are 15 degrees and 50 percent respectively.
Overlap is the intersection of intervals projected onto the representative
axis divided by the shorter projected interval length. Require positive
overlap. Compare axial orientation modulo 180 degrees and the maximum
candidate endpoint perpendicular distance to the original representative
axis. Tolerances are inclusive.

Process longest-first with stable run/segment IDs as ties. Compare each
candidate directly to retained representatives. One candidate per run
per cluster. Keep the representative unchanged. No transitive matching
between members. If multiple representatives qualify, select maximum
overlap, then minimum perpendicular offset, then minimum angle, then
representative order, and report ambiguity. Cap runs and lines.

Only applicable completed runs contribute to the denominator. Empty
completed runs count as zero detection support. Failed, cancelled and
inapplicable runs are excluded. Stability is matched/eligible runs.
Detector agreement counts distinct families and scale persistence counts
distinct scales against eligible denominators. They are support measures
without a geological confidence interpretation. Report raw counts and
membership alongside ratios. Validate overlap, modulo angles, different
units, deterministic chains, ambiguity, same-run duplicates and failure
denominators with synthetic fixtures.

Each accepted member must also be within the axial tolerance of every
existing member. Thus the maximum pairwise angular spread is bounded even
when members lie on opposite sides of the representative. Family and scale
denominators are the numbers of distinct eligible family and scale IDs.
Return no clusters or ratios when there are no eligible runs.

The initial project workflow exports an ensemble comparison of published
detections for the selected DEM and its current source version. Failed
or cancelled jobs have no selected artifact and are not included. Candidate
families are Canny/Hough, LoG/Hough, LSD and EDLines, with all versions of a
method sharing the same family. Scale 1× includes unscaled and explicitly
aggregated factor-one results. The exported WGS84 GeoJSON includes run IDs,
artifact checksums and support evidence. This workflow compares completed
results. It does not yet orchestrate the 24-run default profile or publish
the comparison as a new project artifact.

All selected runs must have identical coverage in the original DEM grid.
Compare the stored window times its scale factor. Reject selection with
different or trailing-cropped coverage rather than counting a run that did
not search the same area. Record original pixel coverage in the export.
The current cap applies after project snapshot integrity checks.

## Automatic 24-configuration development profile

Candidate for independent scientific review. An explicit user action
selects a current projected DEM with known vertical units, a metric
matching tolerance, and an external output. Before execution show the
24 runs, 8 azimuths, factors 1/2/4, one 45° altitude, the bounded source
footprint, conservative working memory/temporary disk estimates, and
an explicit unavailable time estimate until representative runtime
measurements are available. An actual-duration observation is retained
as execution evidence. Full ENS-001 acceptance still requires a
pre-execution duration estimate.
Progress and cancellation use the registered Worker.

Take one bounded verified source snapshot. Start at the original grid
origin. Cap footprint dimensions at 512 source cells, round each down
to a multiple of four, and require at least 96 aligned cells per side.
Read one fully valid band. Aggregate with the existing calibrated block
mean for each scale, then use Horn and fixed [0,1] to byte conversion
with the reviewed directional Canny/Hough kernel. To enforce identical
searched area, remove a four-source-pixel collar from each side. The
first Horn cell and extra inset are 1+3, 1+1 and 1+0 cells at factors
1, 2 and 4 respectively. Crop the Horn intensity before Canny/Hough
and threshold collection to this same half-open footprint in original
grid coordinates. Check the exact minimum 96-cell footprint, a source
with nondivisible edges, common searched coverage and shifted pixel
centre projection. Project candidates into the original CRS
with exact composed affines. Keep Canny settings identical in scale
pixels to the reviewed bounded I profile. This is one detector family.

Keep all 24 direction/scale groups in a successful experiment,
including empty completed runs. Fail or cancel the individual
experiment transparently if a prerequisite or computation fails.
Publish no partial aggregate. Use existing ENS-002 matching and its
explicit metre tolerance, 15° axial tolerance, minimum overlap 0.5
and distinct applicable denominators. Export WGS84 GeoJSON with original
projected representative coordinates, stable run/group IDs, candidate
provenance and source checksum. Do not write an alternative project
catalog or infer geological order. Calibration remains OQ-05.
