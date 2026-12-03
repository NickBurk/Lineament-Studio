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
