# Structural Analysis

## Продукты
Rose diagram; orientation families; density map; intersections; convergence zones; potential
structural nodes; length/geometry statistics.

## Осевая ориентация
Линия не имеет обязательного направления от начала к концу. Ориентация анализируется modulo 180°.
Среднее направление и концентрация рассчитываются осевыми методами круговой статистики.

## Группировка
Ручное число семейств; автоматическое предложение числа кластеров; пользовательские угловые
границы. Автоматическое число кластеров — рекомендация, не геологический вывод.

## Плотность
Пользователь задаёт размер ячейки/радиус сглаживания в понятных единицах. Сохраняются метод
kernel density, радиус, разрешение и CRS. Длина линий и число линий — разные меры плотности.

## Узлы
Intersection; Convergence; Junction Cluster; Potential Structural Node. Геометрическое
пересечение само по себе не подтверждает тектонический узел. Сохраняются число линий,
угловое разнообразие, локальная LSM и provenance.

## Геоморфологическая интерпретация
Линейная форма может быть обусловлена тектоникой, литологией, эрозией, дренажом, антропогенными
объектами, артефактами DEM или визуализации. Программа должна отделять наблюдаемые признаки,
вычисленные метрики и гипотезы. Для геологического вывода могут требоваться независимые карты,
полевые наблюдения, геофизика, снимки и структурные измерения.

## Известные структуры
Импортированные геологические разломы хранятся отдельно от автоматически обнаруженных кандидатов
и визуально различаются.

## Bounded geometry and axial statistics profile

Candidate for independent review. Compute projected polyline length from
consecutive vertices and convert it to metres. Straightness is chord length
divided by polyline length. Use grid-north chord bearing modulo 180 degrees;
closed lines have zero straightness and undefined chord orientation. Ignore
consecutive repeated vertices. Reject fewer than two distinct vertices and
nonfinite or zero metric length. Curvature evidence in this profile is
cumulative absolute deflection between adjacent legs in degrees and that
deflection per metre. It does not claim differential curvature or geological
interpretation.

Rose bins are equal-width, left-inclusive in [0°,180°). Report counts
and total geometric lengths per bin as different measures. Use doubled
angles for mean orientation and concentration. Skip undefined orientations
and report their count. When the normalized resultant is ≤1e-12, mean
orientation is undefined. Validate reversal, 179°/1° wrap-around, orthogonal
cancellation, closed geometry, duplicate vertices and projected length units.

Use one vote per defined line for the doubled-angle mean/concentration.
A closed ring includes the last-to-first turn, so total deflection does
not depend on the chosen first vertex. Include a rotated start-vertex
fixture. The rose length totals are reported separately.

The project statistics archive uses all completed compatible detection
segments from one selected current DEM, shared coverage and band. It
preserves run and source evidence and reports per-segment geometry/rank
as CSV and rose-bin counts, lengths and axial summary as JSON. This cohort
includes repeated detections. Density, potential nodes and visual rose
rendering remain separate requirements.
