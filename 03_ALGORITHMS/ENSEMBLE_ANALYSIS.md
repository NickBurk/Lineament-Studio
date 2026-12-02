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
