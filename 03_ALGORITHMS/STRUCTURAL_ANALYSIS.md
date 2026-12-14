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

## Bounded physical density profile

Proposed local disk kernel. Use the same projected affine analysis grid and
explicit radius R in metres. At each valid pixel centre, intersect each
finite candidate segment with the physical disk. The length product is
the sum of clipped lengths in metres divided by πR², in m/m². The count
product counts segments with positive clipped length divided by πR², in
1/m². Tangency contributes zero to both. Treat radial or intersection-length
differences within 16 Float64 epsilons of the maximum input coordinate
magnitude (including affine coverage) as contact without positive
length. Reject a radius below that precision. Preserve candidate provenance
and note that the selected cohort can contain overlapping detections
from different algorithms. Do not silently deduplicate them.

The source footprint is the half-open pixel-cell coverage rectangle
measured at pixel edges in raster coordinates. Use full inverse affine row
norms for projected margins. A valid centre with its entire disk observed
has zero density if no segment intersects it. A centre with any unobserved
disk support is masked, including outer coverage collars. An internal DEM
NoData or nonfinite cell rejects the whole input in this development
profile. Use an opt-in Desktop
archive with both Float32 GeoTIFFs, native CRS/affine, an internal mask
and metadata with observed coverage, kernel, radius, resolution and
eligible runs. Reject an unbounded line/grid workload. Test analytic
single/crossing segments, tangency, empty candidates, NoData at coverage
edges, equivalent metres and feet, rotated/sheared affine and resolution.

## Bounded intersection and convergence profile

Candidate for scientific review. Find finite segment intersections in the
original projected CRS. Exclude collinear and geometrically parallel pairs
from node evidence. Require an explicit minimum acute axial angle to reduce
unstable intersections of nearly parallel segments. For nonintersecting
pairs, emit a convergence point at the midpoint of the closest finite
points only when their physical distance is within a user-provided
tolerance. Zero convergence tolerance disables near misses. Do not extend
segment endpoints. In two dimensions the closest points of distinct
nonintersecting nonparallel segments include at least one endpoint.

Sort pair evidence by location and immutable (result UUID, FID) identity.
Group nearby evidence only when every pair of evidence locations is within
the explicit merge radius, inclusive. Use the first eligible group in the
stable order, so a sequence of close neighbours cannot merge distant
points by transitivity. Report the first observed evidence location as
the representative, the distinct line IDs and count, min/max acute
intersection angles, separation and evidence type. A group with at least
three distinct canonical endpoint pairs also has junction evidence. Collapse
exact endpoint pair duplicates irrespective of line direction, while
preserving all result UUID/FID references and recording candidate and
distinct trace counts. The minimum angle is inclusive up to 1e-12°
arithmetic tolerance. Treat parametric intersections within coordinate
roundoff of segment endpoints as endpoint contact and do not extrapolate
further. Convergence and complete-link distances are inclusive up to a
physical rounding allowance of 16 Float64 epsilons times the largest
absolute input coordinate, converted to metres. Record this allowance.
Keep projected coordinates
for metric analysis. A WGS84 GeoJSON export is an interchange representation.
LSM support is absent unless explicitly available on an aligned verified
grid. Potential geometric nodes require independent geological
interpretation. Bound input lines, pair events and clustering work.

Validate crossing and endpoint contact, collinear overlap, disjoint
near misses, shallow-angle rejection, three-way junction, a duplicated two-trace crossing, input reversal,
nontransitive grouping, translated projected coordinates, feet-to-metre
equivalence and output projection. Record tolerances and generating runs.
