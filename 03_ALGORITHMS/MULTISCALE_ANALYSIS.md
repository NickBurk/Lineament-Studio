# Multi-scale Analysis

## Базовая конфигурация
- S0 = 1× исходное разрешение;
- S1 = 2× размер пикселя;
- S2 = 4× размер пикселя.

Для DEM 30 м это 30/60/120 м; для DEM 1 м — 1/2/4 м.

## Правила
1. Перед downsampling применяется сглаживание/агрегация.
2. Метод ресэмплинга сохраняется.
3. Масштаб не является геологическим порядком.
4. Результаты приводятся к согласованной географической основе.
5. Сохраняется связь с исходным DEM.
6. Радиусы фильтров задаются с явными единицами.

## Выходы
Отдельные кандидатные слои по масштабам, Scale Persistence, статистика длины/плотности, сопоставление структур между масштабами. Пользователь может менять число уровней и коэффициенты.

## MSC-001 bounded grid aggregation profile

Candidate for independent review. A scale is an integer block factor in
[1, 16]. Preserve the prescribed 1×, 2× and 4× profile. Compute the mean
of calibrated finite elevation samples across each factor-by-factor source
block before decimation. All source samples must be valid. Preserve
the original vertical band unit, CRS and grid origin. The output affine
is the original affine composed with the factor on both pixel axes.
Crop incomplete trailing rows and columns rather than shifting the grid
or averaging incomparable partial support. Record the crop and valid mask.
An input smaller than a full block is an error.

Write bounded Float64 GeoTIFF windows with the signed derivative NoData
sentinel and a self-contained internal mask. Scale identity, source grid
width/height and calibration, factor, aggregation and support are recorded
explicitly. Test a rotated affine, 1× identity after calibration, block
oracles at factors 2 and 4, insufficient support, trailing crop, cancellation,
and identical output for different processing tiles. Multi-scale matching,
persistence and field validation remain separate from this grid profile.

Read windows aligned to the global factor grid. Output calibration is identity
(scale 1, offset 0). Averaging divides samples by block area before summation.
Nonfinite valid results and NoData sentinel collisions are rejected.

The initial candidate detection profile uses Canny/Hough 1.3.0 with required
`scale_factor` and native Hough pixel parameters. Earlier profiles do not
accept this key. The region is expressed in cells of the globally aligned,
cropped scale grid. Only that region is aggregated. Worker provenance retains
the original DEM asset/hash, scale method and factor, full scaled grid,
trailing crop and effective affine. The projected vector and GeoJSON retain
their existing CRS roles. Selecting and running factors separately produces
individual candidate layers. Matching and persistence are a separate step.
