# Detection Engine Specification

## Семейства
**Edge Detection:** Canny, LoG zero-crossing.  
**Line Segment Extraction:** LSD, EDLines, Hough Transform.  
**Adapters:** PyLineament — необязательный адаптер, не обязательная зависимость.

## Контракт результата
Каждый сегмент содержит segment_id, геометрию/координаты концов, длину и единицы, осевую ориентацию, detector_id/version/family, scale_id, preprocessing_id, параметры запуска, raster/run ID и диагностические признаки качества.

## Canny
Параметры: Gaussian sigma, low/high threshold, absolute или percentile threshold mode, aperture size, L2 gradient. Обязательна проверка `low < high`. Percentile mode сохраняет статистику, на основании которой рассчитаны пороги.

## LoG
Gaussian Laplacian с sigma и zero-crossing extraction. Сохраняются sigma, kernel, response threshold, noise suppression и нормализация. Конкретные правила zero-crossing и подавления шума фиксируются в ADR и тестах.

## LSD / EDLines
Работают с grayscale raster или edge map в зависимости от реализации. Сохраняются исходные параметры и score, если он предоставляется. Score разных детекторов нельзя считать напрямую сопоставимым без калибровки.

## Hough
Параметры: rho resolution, theta resolution, vote threshold, minimum line length, maximum gap.

## Важное правило
Canny/LoG — edge detectors; LSD/EDLines/Hough — line extraction. Несколько близких комбинаций одного семейства не должны искусственно увеличивать Detector Agreement.

## Preview
Preview Grid выполняется на выбранном репрезентативном окне, показывает вход, результат, число линий и метрики. Preview не должен незаметно использовать иной pipeline, чем полный запуск.

### DET-001 absolute threshold window profile

`lineament_core.science.canny.edges` accepts a complete valid uint8 grayscale
window. Gaussian sigma is in pixels. Thresholds are in OpenCV gradient units
for the selected Sobel aperture and L1/L2 norm. Edges are a boolean array on
the same pixel grid. Gaussian smoothing uses a reflected border. OpenCV Canny
applies gradient suppression and hysteresis to the complete window. Splitting
the input into independent tiles can break hysteresis connectivity. This
profile provides no equivalent tiled execution.

The synthetic step fixture checks localization within one pixel of the step
and the constant fixture checks an empty edge map. Raster normalization,
NoData handling, percentile thresholds and vector extraction are separate
parts of the DET-001 vertical slice.

Percentile mode takes linear quantiles of strictly positive Sobel gradient
magnitudes after smoothing, using the selected L1 or L2 norm. It reports the
requested percentiles, calculated thresholds and number of positive samples.
A window with no positive samples produces no edges. Equal derived thresholds
are retained as calculated for quantized input.

The current extraction step applies probabilistic Hough to the boolean edge
map and canonicalizes duplicate, reversed endpoint pairs. Endpoints denote
pixel centers. An invertible projected affine maps them to grid coordinates,
and the declared CRS unit factor converts length to metres. The reported
orientation is an axial grid bearing clockwise from grid north.

The GeoTIFF window adapter reads at most one million requested pixels from a
self-contained projected raster. It applies band scale and offset before
linear min/max quantization to uint8. Constant windows map to zero. A window
with any invalid samples is rejected to avoid inventing edges or hysteresis
links at a fill boundary. The window profile therefore requires a valid
selection and does not process a mixed-validity raster in one pass.
GeoJSON exports WGS84 line coordinates with projected lengths and grid
bearings, and records the source grid window and processing options.
