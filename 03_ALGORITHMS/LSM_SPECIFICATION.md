# LSM — Lineament Support Map Specification

## Назначение
LSM_DEM — непрерывная пространственная карта поддержки кандидатов на линеаменты, основанная на DEM-свидетельствах. Это не карта вероятности тектонических разломов.

## Группы свидетельств
1. `I(x)` — Directional Support.
2. `D(x)` — Detector Agreement.
3. `S(x)` — Scale Persistence.
4. `M(x)` — Morphometric Support.

Каждая карта нормируется в [0,1] с документированным методом, областью оценки и обработкой NoData.

## Базовая формула

$$
LSM_{DEM}(x)=100\cdot\frac{w_I I(x)+w_D D(x)+w_S S(x)+w_M M(x)}{w_I+w_D+w_S+w_M}
$$

Начальные равные веса: `wI=wD=wS=wM=0.25`. Это начальный профиль, не эмпирически подтверждённый оптимум. Если группа отключена/недоступна, веса активных групп перенормируются, а список активных групп сохраняется.

## Пространственная поддержка линии

Предварительная модель затухания:

$$
E_r(x)=\exp\left(-\frac{d(x,L_r)^2}{2\sigma^2}\right)
$$

`d` — расстояние до линии, `sigma` — радиус поддержки, `L_r` — линия конкретного прогона. Радиус ограничивается; единицы и влияние разрешения явны.

## Detector Agreement
Согласие агрегируется по семействам детекторов, а не по числу всех конфигураций. Зависимые комбинации Canny→LSD и Canny→Hough не считаются автоматически независимыми детекторами без специальной модели зависимости.

## Directional Support
Измеряет устойчивость положения кандидата при изменении азимута. Учитывается, что освещение может усиливать или подавлять разные ориентировки рельефа.

## Scale Persistence
Измеряет сохранение структуры на разных масштабах после геометрического сопоставления. Длинная линия на грубом масштабе не равна доказанному высокому геологическому порядку.

## Morphometric Support
Строится из документированных морфометрических признаков. Разные производные нормируются отдельно; двойной учёт коррелирующих признаков следует минимизировать.

## Выходы
`LSM_DEM.tif` Float32 0–100; карты компонентов; `LSM_DISAGREEMENT.tif`; metadata JSON; статистика распределения; параметры нормализации и веса.

## Disagreement
Карта расхождения показывает, где группы свидетельств дают различающиеся оценки. Её нельзя называть статистической неопределённостью без вероятностной модели.

## LSM_Fused
Дополнительные источники в будущем формируют `LSM_Fused`. `LSM_DEM` остаётся неизменной базовой картой.

## Обязательные тесты
Диапазон 0–100; NoData; отключение группы и перенормировка; воспроизводимость; чувствительность к разрешению; двойной учёт зависимых детекторов; синтетические линии.

## Bounded component-combination development profile

Candidate for independent scientific review. An input grid supplies one or
more explicitly enabled normalized components I/D/S/M. Each component
retains a separate valid-data mask. A missing or zero-weight component
is disabled across the whole run. Renormalize weights across enabled
components. A pixel with missing or nonfinite samples in any enabled
component has NoData. Reject finite samples outside [0,1] and any enabled
weight that is negative, nonfinite or unknown. The default weight list is
the documented equal set. Use float64 accumulation and float32 output.
Disagreement for this bounded profile is the enabled range scaled to 0–100,
zero when one component is enabled. It is not a probability.
Keep the active component set and normalized weights in provenance.

Line-based evidence uses the specified Gaussian distance kernel with an
explicit physical sigma and cutoff. Samples beyond the cutoff contribute
zero, not NoData. Evaluate pixel-center distances to finite segments in a
projected CRS using the full affine horizontal scale, and use the maximum
within each eligible family/scale group to avoid duplicate reinforcement.
Denominators are the distinct selected eligible groups, including those
with empty completed detections. Preserve DEM validity. Test range,
equal/unequal weight math, omission, mismatched and partial validity,
resolution/rotation, cutoff, finite segments and duplicate family evidence.
OQ-06/OQ-07 remain open for scientific calibration.

Compute I by direction, D by detector family, and S by scale. Each component
uses a maximum over the lines in each eligible group, then the arithmetic
mean across the groups for that component. A completed empty group
contributes a zero surface. Do not mix group keys from different components.
Any enabled component must have exactly the same shape, affine and CRS.
Reject unknown, negative or nonfinite weights even when the corresponding
component is absent or disabled.

The initial project export uses the shared Ensemble input loader and only
components D and S, because this workflow has no directional or normalized
morphometric evidence. Select one current DEM version, band and common
coverage. The ZIP contains `LSM_DEM.tif`, `LSM_DISAGREEMENT.tif`, normalized
component TIFFs in 0–100 units, and metadata with run and radius evidence.
Explicit sigma and cutoff are in metres. The source window is at most one
million source-grid cells. This profile does not satisfy full LSM acceptance.

## Four-component bounded profile 1.1.0

Proposed for focused scientific review. Keep the 1.0 D/S export by default.
The full profile uses the same fixed current source snapshot, projected CRS,
physical units, band and common footprint, at most 1,000,000 cells. For I
and M use only the one-pixel interior of this footprint and mark its border
NoData. Require an all-valid DEM footprint for the current Canny profile.
Resolve the vertical unit through the same declaration and conversion check
as Slope. Apply band scale once before derivatives. Record the constant band offset
but omit it from derivative arithmetic, where it cancels mathematically.

For I render the eight PRE-002 azimuths separately with the existing Horn
Lambertian kernel, using altitude 45° and z-factor 1. Convert each bounded
[0,1] intensity to 8-bit by nearest-even rounding of 255 times intensity.
Keep the fixed conversion across all directions. Use the existing
Canny/Hough percentile profile with sigma 1 px, low/high 25/75,
rho 1 px, theta π/180, votes 20, minimum length 20 px, maximum gap 2 px.
Record the resolved Canny evidence per direction and one common Hough
setting. Translate affine origin by (1,1) before projecting segment
centres. Use the shared finite-segment support kernel, retaining completed
empty directions as zero. Each direction contributes equally and temporary
buffers may be reused after processing a direction.

For M use the mean of two separately normalized terms. Transform Horn slope
degrees to sin(slope), a dimensionless first-order term bounded in [0,1].
Normalize the absolute physical terrain Laplacian in inverse metres by its
95th percentile, with NumPy's linear quantile over the valid footprint.
Clip to [0,1]. Subtract the representational error bound before finding
the percentile. For valid raw sample magnitude max `R`, use
`max(eps_source*R, tiny_source)` for floating samples and zero for exact
integer samples. Scale this by the band scale and add `4*eps64*max(1,R*scale)`
as the calibrated Float64 arithmetic bound. Convert the sum to metres,
then multiply by `4*(G00+G11)+2*abs(G01)` from the absolute stencil
coefficients of the affine Hessian, where `G=A^-1 A^-T` and A is the
physical horizontal affine. Use `max(abs(laplacian)-bound,0)` as the
quantile input and normalized numerator. A nonpositive effective
percentile means the Laplacian term contributes zero everywhere,
including sparse spikes, and must be recorded explicitly. Record the
source dtype, bound, raw percentile and effective percentile. Reject
nonfinite representational bounds.
This second-order term keeps sign separately in the established terrain
product. Equal internal weights are a reproducible development choice.
The slope term can be uniform on an inclined plane and the M group is
contextual terrain support. Neither group is an independent proof of a
lineament. Do not mix directional Canny runs into detector-family D.
D and S keep their existing eligible denominators and provenance. Full
export rejects fewer than two distinct eligible detector families or two
scale factors. A lone family or factor cannot demonstrate agreement or
persistence. The legacy 1.0 D/S development export stays available.

Record formula/version, source units and checksums, azimuths, resolved
thresholds, quantile and zero policy, all active group weights and maps.
Use the same masked Float32 0–100 output and disagreement range, with
the 1.1 metadata version. Assert exact masks and grid transforms, scalar
M tolerance `≤ 1e-6` in normalized units on synthetic surfaces, and compare
directional support against a scalar finite-segment oracle with fixed
generated line evidence. Test zero surface, pitched plane, nonzero
quadratic curvature, a rotated affine plane with float32 elevation,
inexact band scale and nonzero offset, separate feet/metres conversion,
duplicate/empty directional cases, an actual render-to-segment alignment
fixture for the shifted affine, all four outputs and legacy archive.
One-off NumPy/OpenCV platform tolerance and OQ-06/OQ-07 scientific
calibration remain separate evidence.
