# Dataset Builder

## Источники меток
- Accepted — положительный класс в рамках выбранной экспертной схемы;
- Rejected — отрицательная метка только если объект явно проверен;
- Uncertain — не включается в стандартное обучение;
- Artifact — отдельная категория помех, если размечена.

Отсутствие кандидата/метки не означает отрицательную метку.

## Chips
Стартовые значения: 256×256 px, overlap 50%. Настраиваемо. Размеры привязываются к разрешению DEM;
manifest содержит физический размер области, разрешение и CRS.

## Splitting
По умолчанию 70/15/15, но разделение выполняется spatial blocks или по независимым территориям.
Случайное распределение соседних chips между Train и Test не используется по умолчанию из-за
spatial leakage. Процентные доли — стартовый профиль, а не обязательная научная константа.

## Provenance
Каждый sample связан с исходным DEM/checksum, candidate/annotation, Annotation Set/version,
автором/критериями разметки, chip transform, CRS, физическим размером области и split.

## Выход
Raster chips; masks; labels; metadata; split manifest; source provenance; annotation set/version;
dataset version; checksums.

## Форматы
GeoTIFF/PNG для chips по выбранному профилю, GeoPackage/GeoJSON для векторных labels,
JSON/CSV manifest. Импорт/экспорт и versioning не должны перезаписывать исходные наборы.

## Bounded spatial chip development profile

Candidate for independent review. Use three contiguous source-pixel
territories along the longer raster axis (columns on a tie); defaults are
70/15/15. Round cumulative thresholds down, with the final boundary at
the full source dimension. Center a chip-width exclusion strip on each
internal territory boundary. Enumerate square, fixed-stride interior chips
using half-open pixel windows. No chip crosses a split or enters either
exclusion strip. Overlap is allowed within a split. Reject dimensions or
parameters that cannot produce at least one full chip per split. Preserve
the source affine in each chip. Ratios describe territory assignment, so
the realized chip percentages may differ. This establishes spatial
isolation in one raster; it does not demonstrate independence between
different surveys, geological sites or source rasters.

The offline ZIP profile exports raw GeoTIFF elevations with band scale,
offset, CRS, a chip affine and an internal source-validity mask. Its label
GeoTIFF codes are 0 unknown or conflicting, 1 accepted-line pixels, 2
explicitly rejected-line pixels, and 255 invalid DEM pixels. Each line uses
its latest immutable geometry version. Skip Pending, Uncertain and Needs
Field Check. Exclude a label if its pixel-space bounding box overlaps more
than one realized split extent, so one annotation cannot label multiple
splits. Report excluded candidate identities and retain painted
annotation IDs/revisions per chip. Conflicting labels remain unknown.
The manifest records source/artifact digests, set and reviewer, native
transform, resolution and size in metres, split and chip checksums.
The original review and project remain untouched. This profile does not
resolve class dictionaries, polygon masks, multisurvey splits or the
production Dataset Builder UI.
