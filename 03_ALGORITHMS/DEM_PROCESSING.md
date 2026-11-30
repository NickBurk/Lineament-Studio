# DEM Processing Specification

## 1. Preflight — обязательные проверки
До обработки проверить и зарегистрировать:
- формат и фактическую читаемость файла;
- число bands и выбранную band;
- CRS, тип CRS, наличие/отсутствие CRS и единицы координат;
- affine/geotransform, включая rotation/skew;
- pixel size X/Y, физическое resolution, width/height и extent/bounds;
- NoData value и mask band;
- dtype, NaN/Inf, nodata-only и константные данные;
- вертикальные единицы и совместимость с горизонтальными единицами;
- диапазон высот, долю валидных пикселей;
- доступность файла, права, свободное место и оценку RAM.

Нельзя считать любой GeoTIFF корректной DEM. Отсутствующий CRS и неизвестный CRS — разные
состояния. CRS нельзя назначать наугад.

## 2. Изменение входных данных
Программа не изменяет исходный DEM. Reprojection, resampling, изменение resolution,
назначение CRS, vertical unit conversion и исправление NoData выполняются только на
производной копии с явным действием пользователя и записью provenance.

## 3. Производные
Нормативный источник приоритетов — `01_REQUIREMENTS/FUNCTIONAL_REQUIREMENTS.md`
(DEC-A35, Option A, TASK-AG01-10):

- PRE-001 — P0: Hillshade.
- PRE-002 — P1: Multi-directional Hillshade.
- PRE-003 — P1: Slope, Curvature, TPI, Local Relief Model (LRM), единое требование.
  Реализация одного Slope не закрывает PRE-003.

Gaussian smoothing и Median filtering — незарегистрированные кандидаты, не входят
в текущий разрешённый объём реализации. Их прежние профильные метки P0/P1 не
являются зарегистрированными FR-приоритетами. Нужны отдельная регистрация и criteria.
OQ-30 остаётся OPEN по остальным вопросам MVP/Balanced/OSM/release scope.

## 4. Единицы и CRS
Расстояния рассчитываются в подходящих линейных единицах или геодезически. Метрические
пороги нельзя применять напрямую к координатам в градусах. Вертикальные и горизонтальные
единицы согласуются при slope/hillshade. Для векторных данных проверяются CRS, валидность,
пустые геометрии и правила преобразования.

## 5. Hillshade
Параметры: azimuth, altitude, z-factor, scale/units, multidirectional option.
Конвенция азимута фиксируется в metadata/UI. Проверяется соответствие реализации GDAL/QGIS;
скрытый сдвиг направления недопустим.

## 6. Tile processing
Каждый блок получает halo, соответствующий максимальному радиусу фильтров/операторов.
Финальная область тайла не включает halo. NoData boundaries и краевые зоны обрабатываются
явно. Тестируются rotated transform, частичные тайлы и размеры меньше kernel.

## 7. Выход
Каждый производный растр сопровождается metadata: источник, band, параметры, версия алгоритма,
CRS, transform, bounds, resolution, dtype, NoData, дата и checksum.

## 8. Обязательные fixtures
Плоскость с известным уклоном; синусоидальная поверхность; константа; импульс; ступень;
NoData mask; NaN/Inf; rotated transform; разные dtype и масштабы значений; пустой/повреждённый
файл; разные разрешения; Unicode и длинный Windows path.

## 9. Научная проверка
Для численных методов заранее определить математическое ожидание, допуск, поведение на
вырожденных входах, среднюю/максимальную ошибку и локальные артефакты. Визуально правдоподобный
результат не считается доказательством математической корректности.

## 10. Slope 1.0.0 — authorized contract, integration prerequisite pending

Owner integrated PR #10 at `d958322bdc95e51001a6d6d037d736c0a391a272`.
The hardening baseline requires successful Core CI and JUnit verification on Ubuntu
and Windows for that merge SHA on the integration ref. Publish the verified baseline
after those checks. Slope implementation also requires acceptance of the Phase 3 contract.

Rasterio `Affine(a,b,c,d,e,f)` maps `(column,row)` through `A=[[a,b],[d,e]]`.
Horn raw pixel derivatives `p_raw,q_raw` become `p_m=p_raw*s*v`, `q_m=q_raw*s*v`,
where s is band scale, v is vertical metres/unit. With h horizontal metres/unit,
`A_m=h*A`, `g=inverse(transpose(A_m))@[p_m,q_m]` and
`slope_deg=degrees(atan(hypot(gx,gy)))`. Constant band offset cancels before
arithmetic but remains in provenance. No vertical exaggeration in Slope v1.0.0.
Reject unknown/incompatible units, missing/unknown/geographic CRS and singular
or nonfinite affine. No implicit reprojection or CRS assignment.

Output: algorithm `slope`, version `1.0.0`, Horn 3×3, degrees, single-band float32
GeoTIFF, NoData -1 and internal validity mask; input CRS/affine unchanged. Full
stencil with invalid/nonfinite data or outside-raster neighbors yields invalid output.
Initial tile 1024×1024, halo 1, CPU-only, bounded memory. Worker 6 GB is a starting
profile, not a proven guarantee. Only existing NumPy/Rasterio dependencies allowed.

Analytical-plane engineering tolerance: maximum absolute error <=1e-5 degrees;
no relative error near zero. This fixture criterion does not close OQ-20/OQ-31.
Benchmark sizes 1k/5k/10k/20k squared require runtime, peak RSS, temporary disk and
cancellation measurements. No benchmark results are asserted by this contract.

Strict provenance and Project Storage publication are mandatory. Algorithm-specific
adapter/provenance changes require a proposed CCR and architecture review before
implementation; no manifest/catalog/public Wire contract change is approved here.

### PRE-003 bounded Laplacian curvature development profile

Candidate for independent scientific review under the existing PRE-003 P1.
Use signed terrain Laplacian, identified as `curvature_laplacian/1.0.0`.
Positive means locally bowl-shaped total second derivative; negative means
locally dome-shaped total second derivative. This quantity in inverse metres
does not represent profile curvature, plan curvature or mean curvature.

For pixel column/row coordinates, estimate the Hessian with central
differences on the full 3×3 calibrated DEM stencil. The diagonal terms use
opposite neighbors minus twice the center. The mixed term is the difference
of opposite corner pairs divided by four. Subtract the center from each
neighbor before scaling differences to vertical metres. Let A be the full
2×2 raster affine linear part times the projected CRS metres-per-unit.
The physical Hessian is A^(-T) H A^(-1); publish its trace. Reject singular
or numerically degenerate affine matrices and nonfinite physical results.
Use float64 for computation and output. Require all nine finite, unmasked
samples. Apply one-pixel halo and invalidate the outer raster border.
Persist signed samples with an internal validity mask and the lowest finite
float64 value reserved as the NoData sentinel. Reject a computed collision.

Acceptance includes flat and affine plane → zero, rotated and sheared
quadratic bowl/ridge with known mixed derivatives, opposite polarity, unequal
horizontal and vertical factors, constant offset invariance, nonfinite/masked
stencils and tile equivalence. On analytically constructed float64 fixtures
require absolute error ≤1e-10 inverse metres. Preserve CRS, grid, scales,
method version and processing parameters. OQ-20/OQ-31 remain open for
quantized inputs, representative terrain, cross-engine comparisons and
performance. TPI and LRM need their own method contracts.

For a saddle, the sign is the net trace of the two principal second
derivatives. It does not classify the point as a local minimum or maximum.
With offsets ordered (column, row), the mixed stencil is
`(z(+,+)-z(+,-)-z(-,+)+z(-,-))/4`. Reject if the smallest singular value
of the horizontal affine is less than 1e-8 times its largest singular value.

### PRE-003 raw Topographic Position Index development profile

Candidate for independent scientific review. Raw TPI is the center elevation
minus the mean of neighbors in a circular physical footprint, excluding the
center. A neighbor belongs when the Euclidean length of its column/row offset
through the full affine and horizontal CRS factor is at most the explicitly
provided radius in metres. No standardization or automatic radius selection.
Output is signed float64 metres. Compute centered differences before vertical
conversion and average only under complete support. A missing center or
neighbor, or a footprint extending off-raster, invalidates the output.
Use an internal validity mask and the signed derivative NoData sentinel.

Bound candidate offsets using the row norms of the inverse horizontal
affine times the radius. Reject degenerate or nonfinite transforms, empty
footprints and profiles with more than 4096 candidate offsets before
enumeration. Fit the kernel to the bounded tile writer with a footprint-derived
halo and memory estimate. Avoid a three-dimensional neighbor stack. Reject
computations above 100 million sample/neighbor pairs per tile; smaller tiles
are allowed. Treat these limits as development constraints, not field
calibration. Store explicit radius, support, unit factors, footprint and version.

Verify a hand-enumerated oblique affine footprint, an independent scalar
center-minus-neighbor mean, constant/plane→zero, impulse and masked support,
radius boundary inclusion, offset invariance, finite-range rejection and
tile equality. Use ≤1e-10 metre absolute error on controlled float64 fixtures.
OQ-20/OQ-31 stay open for real terrain and scale sensitivity. A local quadratic
background LRM is a separate profile.

### PRE-003 local quadratic relief development profile

Candidate for independent scientific review. In the same full affine physical
disk and bounded tile profile as raw TPI, fit a quadratic elevation background
to the valid neighbors, excluding the center. Express physical offsets in
metres divided by the explicit radius. Use the six columns `1, x, y, x², xy,
y²`. Require rank six and a smallest singular value at least 1e-8 of the
largest. Compute the center intercept weights from the first row of the
SVD pseudoinverse, once per raster grid and radius. The intercept is the
background elevation at the center.

Compute the signed residual from the weighted, centered elevation differences
in vertical metres. Require valid center and complete valid support. Preserve
the projected grid, signed float64 metre samples, explicit radius, fit order,
conditioning rule and internal validity mask with the signed sentinel. This
is a quadratic background residual, separate from TPI's neighbor mean.
Use the same offset and sample/neighbor budget as TPI. No automatic radius
selection or Gaussian/Median preprocessing.

Verify affine disk membership, an independent local scalar least-squares
oracle, constant/plane/quadratic residual zero within 1e-10 m on float64
fixtures, center impulse preservation, missing and ill-conditioned support,
tiles and stable constant offset removal. Representative terrain, radius
selection and comparison remain open under OQ-20/OQ-31.

The residual is `v * sum_j(w_j * (z_center - z_j))`, where v converts
vertical units to metres and the intercept weights sum to one in exact
arithmetic. Positive values are above the fitted background.
