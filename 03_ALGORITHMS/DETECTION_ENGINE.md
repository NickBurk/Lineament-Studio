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

### DET-001 mixed-validity window profile candidate

Proposed for independent scientific review before implementation. This is a
new version of the bounded Canny/Hough operation. Keep the existing
all-valid versions, options, outputs and provenance. The candidate defines
a boolean edge grid and native projected line segments for a projected,
mixed-validity DEM window of no more than one million cells.

1. Apply the source band scale and offset in float64. Treat masked or
   nonfinite values as invalid. Map the min/max of all observed samples
   within the window to uint8 by the existing round-to-nearest formula.
   A constant observed population maps to zero. Reject a window without
   observed samples. Invalid entries do not participate in normalization.
2. Smooth the uint8 grid to uint8 with OpenCV Gaussian smoothing of
   explicit radius `ceil(3 × sigma)` and `BORDER_REFLECT_101`. Compute
   signed int16 Sobel derivatives with `BORDER_REPLICATE`, scaling
   aperture 7 by 1/16 as in the existing percentile path. The mask
   guard is conservative square erosion by Gaussian radius plus
   `aperture // 2`. Mask erosion treats exterior cells as observed.
   Every in-window cell in that square must be observed. This guard
   bounds the composed reflected/replicated sample footprint, including
   narrow windows. Only masked-out implementation storage can be filled
   with zero, and usable derivatives cannot depend on that fill.
3. Compute L1 or L2 magnitude in float64. Derive linear percentiles from
   positive usable magnitudes when requested. With `t = tan(pi/8)`,
   choose the horizontal axis when `abs(dy) <= t * abs(dx)`, including
   equality, and vertical when `abs(dx) <= t * abs(dy)`, including
   equality. A zero gradient is ineligible. Otherwise choose the
   diagonal descending to the right in row/column coordinates for equal
   derivative signs, or ascending to the right for opposite signs.
   The positive canonical offsets (row, column) are respectively
   `(0,1)`, `(1,0)`, `(1,1)`, `(-1,1)`. Direction reversal leaves the
   axis and comparison order unchanged. Compare strictly against the
   negative offset and inclusively against the positive offset. Exclude
   centers with a missing or unusable neighbor. Out-of-window neighbors
   are missing, so an aliased outer-border plateau is never promoted.
4. Retain the 8-connected weak components (`magnitude > low`) with at
   least one strong pixel (`magnitude > high`), after suppression.
   A diagonal connection only needs its two edge pixels to be eligible,
   regardless of the adjacent corner-touch cells. Compare with an
   independent scalar flood-fill oracle. Equal percentiles retain the
   same derived thresholds. An empty positive population yields no edges
   and, for percentile mode, thresholds 0/0 and count 0. Derive Hough
   geometry using the existing options and native projected pixel
   centers. Reject each segment touching an invalid supercover cell,
   including either side at an exact corner crossing. This geometric
   constraint is separate from connectivity between edge pixels.
5. Record calibrated min/max, valid sample count, usable gradient count,
   filter and mask policy, threshold evidence and OpenCV/runtime versions.
   Existing Project publication and its commit boundary remain the same.
   The new algorithm/version and validated provenance shape require
   review before activation in Worker, Desktop and QGIS.

Validate an edge-free constant site with a hole, a known step interrupted
by a mask, invariance to different NoData payloads, diagonal weak chains
with and without an observed bridge, plateau tie behavior, empty mask
and empty observed population, safe native CRS projection and Hough
segments across gaps. Require bit-exact equality with the scalar
reference on small fixtures and no invalid cells in accepted line
supercovers. Preserve historical behavior with its existing tests.

### DET-001 full-raster edge connectivity candidate

Proposed for independent scientific review. This candidate specifies the
edge bitmap up to global hysteresis. It does not activate a Worker version,
change a project format, or define tile-local Hough line consolidation.

1. Run every pass against one private, checksum-verified GeoTIFF snapshot
   with the existing self-contained-source policy. Reverify its digest
   before accepting output, so a change during the run rejects the result.
   Scan calibrated finite observed samples in row-major core tiles with no
   halo read in this pass. Compute one float64 min/max and valid count for
   the source. Reject an empty population or nonfinite span. Apply the
   bounded profile's uint8 conversion to all later halo reads with this
   same min/max. A tile with no observed samples still contributes its
   extent and an empty core.
2. Use a halo of `ceil(3 × sigma) + aperture // 2 + 1`. The final cell is
   needed for the non-maximum-suppression comparison. Clip expanded reads
   only at real raster borders. There, apply the same Gaussian, Sobel, mask
   guard and missing-NMS-neighbor rules as the bounded Canny profile. Crop
   to the owning tile before accumulating statistics or edge candidates.
   Each cell has exactly one owner even at shortened right/bottom tiles.
3. For percentile thresholds, select the two order statistics for each
   linear percentile over positive, usable, core-owned gradients before
   suppression. Use the same nonnegative float64 magnitudes as in the
   bounded profile. A candidate bounded-memory implementation stores
   those magnitudes in temporary runs and performs radix selection on
   their ordered IEEE-754 binary64 bit patterns. Match NumPy 2.4.6
   `percentile(method="linear")`: calculate binary64 `q = p / 100`, then
   `r = (n - 1) * q`, then `t = r - floor(r)`. Find the samples `a` and
   `b` at the clipped floor/ceil ranks. With `d = b - a`, use
   `a + d * t` for `t < 0.5` and `b - d * (1 - t)` otherwise,
   rounding each operation in binary64 without fused arithmetic. Never
   replace the endpoint-directed interpolation with an algebraic rewrite.
   Preserve 0/0/count 0 for an empty population. No tile-local quantiles.
   Alongside tied and empty cases, test `a=0x1.a8cd2a22dd5a0p+9`,
   `b=0x1.59aa042bf3390p+15`, `p=0x1.8ffffffffffffp+6`: the bounded
   implementation returns `0x1.59aa042bf338fp+15`. An unconditional
   interpolation from `a` returns `b` and would drop `b` from the strict
   strong population.
4. Calculate weak and strong candidates at the shared thresholds after
   suppression. Label 8-connected weak components inside each core.
   Union every adjacent pair of weak pixels on opposite seams, including
   the pairs sharing only a corner at a four-tile junction. Mark a global
   component as seeded if any member is strong. Emit a core's pixel
   exactly once iff its component is seeded. Per-tile labels and frontier
   metadata can spill to temporary storage. If memory or disk budgets
   cannot be met, fail the job instead of silently truncating links.
5. Check cancellation between reads, passes, seam unions and output
   tiles. Close readers and remove temporary data on failure or cancel.
   Evidence includes global sample/gradient counts, calibrated range,
   thresholds, core tile size, halo, input fingerprint and dependency
   versions. Record elapsed time, peak RSS and temporary disk high-water
   mark for large synthetic DEMs.

Acceptance: identical edge bitmaps against the approved guarded bounded
oracle on overlapping-size inputs. Exercise a step through seams, a weak
chain seeded across multiple seams, corner-only connectivity, a NoData
hole that cuts a weak chain, distinct local elevation ranges, a constant
site, partial/small tiles and an injected snapshot change. Vary core size
and offsets. Compare gradient bits and NMS bitmaps at seams, clipped
corners, shortened tiles and real outer borders. Quantile evidence must
match all threshold bits from the whole positive population. Permute the
scheduling and union order without changing core ownership and require
the same edge bitmap. Tile-local Hough needs separately reviewed cross-tile line
consolidation with native metre tolerances, duplicates and confidence
evidence before claiming full-raster line extraction. Regional scientific
acceptance remains separate.

Linux development evidence for the implementation on tile 512, projected
Int16 synthetic DEM with masked interruption, sigma 1 and exact percentile
thresholds 25/84. A 16 GiB process address-space limit was applied. At
5,000 × 5,000 cells the 128 MiB internal budget completed in 5.63 s with
151.2 MiB process peak RSS and 191.3 MiB sampled scratch (50 ms interval).
At 20,000 × 20,000, that internal budget rejected seam state as designed.
The 512 MiB internal budget completed the same 400 million cell case
in 98.15 s with 498.8 MiB peak process RSS, 3,062.9 MiB sampled scratch
and 7,142,782 emitted edge pixels. The evidence covers the edge grid
and scratch profile on Linux. Line extraction and native Windows remain
separate acceptance work.

### DET-001 global line assembly candidate

Proposed for independent scientific review. This operation consumes the
globally connected guarded edge grid and observed-cell mask created with
one verified source digest in the private job workspace. Bind their
digests to that source before voting. Require equal shape, all six affine
coefficients and equal CRS definitions, and exactly binary cells. Reject
any edge in an unobserved cell. Recheck all bound digests before accepting
vectors. The bounded probabilistic OpenCV method remains unchanged.

- Work in pixel-centre grid coordinates for voting. Subtract integer
  `((width - 1) // 2, (height - 1) // 2)` before calculating offsets.
  For `2 <= N <= 720` normal angles `k × pi / N`, build a reproducible
  table with Python Decimal precision 80, ROUND_HALF_EVEN, and pi
  `3.141592653589793238462643383279502884197169399375105820974944592307816406286209`.
  Reduce to the first quadrant by reflection. Set both axis pairs
  exactly to (1, 0) and (0, 1). For other angles, use 128 Taylor terms
  starting with 1 and x for cosine and sine, respectively. Obtain each
  next term by multiplying the previous term by `-(x*x)`, then dividing
  by the next factorial factor pair's exact integer product. Add in
  increasing degree. Round the final entries to binary64. Apply reflected
  cosine signs after the conversion. Canonical encoding is the ordered
  concatenation of little-endian `(cosine, sine)` binary64 pairs, with
  positive zero on axes. The table fingerprint is `sha256:` plus the
  lowercase hex digest of those bytes.
- Each true edge contributes one count to
  `round_even((x × cos + y × sin) / rho_step_pixels)`. Compute each
  binary64 multiplication first, then a binary64 addition, then a
  binary64 division, with no contraction. The same operations bind the
  support membership and the tangent projection (`-x × sin + y × cos`).
  Use a symmetric grid of signed offsets large enough for all four
  corners, checked 64-bit counts, and explicit memory/work budgets.
  Accumulate in chunks, preserving one vote per edge per angle.
  Test a half-bin at angle zero with rho step 2 and signed coordinates
  +/-1 and +/-3, plus step values one binary64 ULP on either side of 2.
- A peak has at least the requested integer votes. Use a one-bin
  neighborhood in both axes. Across the 0/pi seam, negate the offset
  before comparing neighboring normal directions. Resolve equal counts
  by the smallest canonical (angle index, signed offset bin) among
  the compared cells. Order candidates by decreasing votes then canonical
  indices. If the peak-count or work limit is exceeded, report a
  resource error instead of silently omitting lines.
- Persist one compact stream of observed edge coordinates during the
  global vote. Reuse it for each retained peak without rescanning the
  dense raster. Charge support-record visits, traversed supercover cells,
  and duplicate comparisons to one cumulative work budget. For each
  retained peak, collect the global edge cells that cast a vote for it. Sort by binary64 tangential projection `-x × sin + y × cos`
  then by (row, column). Spill sorted runs as needed. Place each in its
  nearest-even integer tangent bin; keep the cell nearest the voted
  normal offset centre, with (row, column) as the tie-break. Split ordered
  support when the distance between successive cell centres is greater
  than the inclusive `max_step_m`, or their pixel-centre supercover
  touches any unobserved cell, including exact corner touches.
- Propose a segment from the first to last retained supporting pixel
  centre in each group. Require at least two support cells and native
  length at least `min_length_m`. Verify the complete segment's
  supercover. If it crosses an unobserved cell, split its ordered support
  at the offending cell's tangential projection using the first
  support index on or after the crossing. Clamp the split to the interior
  of the group, discard undersized groups and revalidate each surviving
  chord. Take the first crossing in the start-to-end direction by exact
  integer cross multiplication. If several invalid cells are touched at
  the same crossing parameter, use the smallest (row, column) among
  those cells before computing the split projection.
- Compute distances by applying the affine linear terms to the
  centre-to-centre pixel displacement and converting source horizontal
  CRS units to metres. Export native projected pixel-centre endpoints
  and axial grid bearing. Globally deduplicate segments using the existing
  undirected endpoint-distance criterion in metres. Rank candidate
  representatives by decreasing support count, decreasing metric length
  and lexicographic grid endpoints, then peak indices. In that order,
  keep a candidate only if it matches no already kept representative.
  Otherwise assign its ID to the first matching representative in
  rank order. This relation is nontransitive; with ranked A, B, C and
  A~B, B~C, A!~C, retain A and C and assign B only to A. Keep original
  representative geometry. No geometry fusion across unobserved cells.
- Report progress and check cancellation between vote chunks, peak
  extraction, support runs, crosses and publication. Preserve DEM and
  edge fingerprints, numerical profile, thresholds, resource budgets,
  counts through each stage, peak and support identities, and GDAL,
  PROJ, OpenCV and NumPy versions. Keep scratch private and publish
  only after final input validation and cooperative cancellation.

Acceptance includes a scalar whole-array accumulator oracle, identical
chunked votes and final vectors for multiple source block orders, lines
spanning multiple tiles in four directions, angular wrap/tie behavior,
collinear but disconnected segments, invalid strips and exact corner
contacts, parallel nearby lines, deliberate duplicates, rotated and
anisotropic affines, non-metre projected CRS and resource/cancel faults.
Run the same geometries at different tile sizes and verify numerical
differences by fixed tolerances for projected coordinates. Record time,
RSS and scratch for the 20,000-cell-per-side target under a 16 GiB limit.
Scientific evaluation on surveyed regional DEMs stays independent of
analytical equivalence. Public Worker, Project Storage and Desktop launch
require versioned provenance and a reviewed persistence contract.

Linux development benchmark: a 20,000 × 20,000 projected Int16 step DEM
with one mixed-NoData interruption. Tile 512, absolute Canny thresholds
20/84, 180 global normal angles and one-pixel rho bins. Under a 16 GiB
address-space cap and the 512 MiB internal budget, DEM-to-GeoPackage took
54.48 s, with 226.7 MiB peak process RSS and 1,529.6 MiB temporary files
sampled every 50 ms, plus a private coordinate spool of at most 0.16 MiB
for this input. The grid contained 19,853 edges. One global peak
produced two valid native projected line segments, 19,852 m and 19,850 m.
This measures one analytical fixture on Linux. Native Windows and diverse
regional DEMs require separate checks.

### DET-003 bounded LSD development profile

Candidate contract for independent scientific review. Use OpenCV's Line Segment
Detector with standard refinement (`LSD_REFINE_STD`) on the same valid,
one-million-pixel uint8 DEM window as Canny/LoG. LSD extracts segments directly
from the grayscale raster. Its result belongs to the LSD family. Running it
on an upstream detector's edge mask is outside this profile.

Expose a finite positive minimum segment length in pixels. Record the OpenCV
version and the explicit fixed LSD parameters (`scale=0.8`, `sigma_scale=0.6`,
`quant=2`, `ang_th=22.5`, `log_eps=0`, `density_th=0.7`, `n_bins=1024`).
OpenCV returns continuous coordinates in the pixel-center grid. Add 0.5 to
each row and column before applying the raster affine. Retain subpixel
endpoints. A locked OpenCV scale-1 stripe probe locates the column-24 boundary
at x=23.5 before conversion. Verify the half-pixel conversion independently
with known subpixel coordinates and a rotated affine. Store
undirected segments with canonical endpoint order and deterministic sorting.
Drop only duplicate endpoint pairs and segments shorter than the threshold.
Do not treat line width or detector precision as a calibrated confidence, and
do not assign an NFA score in the standard refinement profile.

Acceptance checks include empty output for constant intensity, both borders
of a synthetic stripe, an oblique stripe, stable endpoint order, invalid
parameters and masks, and projected length/orientation for a rotated affine.
Allow a one-pixel localization tolerance on analytic fixtures. Representative
terrain, scale sensitivity and detector agreement remain separate gates.

### DET-004 bounded EDLines development profile

Candidate contract for independent scientific review. Use
`cv2.ximgproc.createEdgeDrawing`, `detectEdges` and `detectLines` on
the same valid uint8 DEM window and normalization as LSD. The pinned
standard wheel lacks this API. The candidate uses the same-version
`opencv-contrib-python-headless` wheel **in place of** the standard
wheel. Keep exactly one distribution providing `cv2`. An isolated Linux
probe of NumPy 2.4.6 and contrib 4.14.0.94 returned two expected lines
on a synthetic stripe. Windows co-runtime and frozen testing are required
before changing the accepted delivery baseline.

Use the pinned EdgeDrawing profile with PREWITT gradients, gradient threshold
20, anchor threshold 0, scan interval 1, Gaussian sigma 1, minimum path 10,
line-fit error 1, maximum error 1.3, maximum merge distance 6, native automatic
minimum length, SumFlag enabled, parameter-free mode disabled and NFA
validation enabled. Record the complete profile, backend version and any
explicit post-filter minimum length in pixels. No calibrated numeric score
is exposed. EDLines is distinct from Hough and LSD and takes the grayscale
window directly. Preserve native continuous endpoint precision and use the
pixel-center-to-raster-corner half-pixel conversion before the projected affine.

Check constant and narrow windows, two edges of a synthetic stripe, minimum
length filtering, oblique geometry, invalid/masked input and negative paths.
Verify no unregistered native dependency in the Core wheel. Existing Canny,
LoG and LSD fixtures must pass against the candidate wheel; then verify
Windows Rasterio/Pyogrio/OpenCV and bundled detection with one cv2 provider.

### DET-005 opt-in metric Hough filtering

Candidate for independent review. Existing Hough callers retain their current
pixel-space search, vote, length and gap behavior. A separate optional
`min_length_m` filters the extracted candidates in projected metres after
transforming continuous endpoints. It never substitutes the native pixel
minimum and is in addition to that search setting. Persist the metre
threshold in the existing Hough parameter object when supplied; omitted
thresholds preserve existing behavior and provenance. The filter is inclusive,
finite and positive. It is independent of grid angle and unit declaration
because length is derived with the full affine and CRS metres-per-unit.

Verify two orientations and a rotated/sheared projected grid, equal threshold
retention, a feet CRS and provenance tampering. This option does not change
Hough vote, rho, theta or gap semantics, connect segments across tiles, or
identify geological structures.

For Canny/Hough and LoG/Hough the opt-in profile is algorithm version
`1.1.0`. Version `1.1.0` requires a positive `min_length_m`. Version
`1.0.0` rejects the new key, retains its original option shape and remains
executable and readable. Worker validates the specific algorithm version
before starting. Both profiles use Wire 1.0 and the existing vector
publication contract. Readers that do not know the new algorithm version
reject the result under the existing unknown-version policy. Verify a
historical 1.0.0 result reopens without rewritten provenance. Exclude zero
and nonfinite projected lengths before applying the inclusive metre threshold.

### POST-001 / POST-003 bounded candidate geometry pass

Candidate for independent review. The pass accepts at most 2000 finite,
nonzero, two-point lines from one projected CRS. Callers explicitly specify
the CRS metres-per-unit, minimum segment length, endpoint duplicate
tolerance, maximum merge gap, perpendicular merge tolerance and axial
angular tolerance. No geological classification or automatic threshold
selection.

Recalculate lengths and orientations from projected coordinates. Filter lines
shorter than the minimum. Canonicalize endpoint order; consider candidates
longest-first, then in coordinate order. Deduplicate only where both
corresponding endpoints are within the metric tolerance after checking
direct and reversed order. Test every discarded line against a retained
representative, never against another discarded candidate.

Merge each survivor at most once with an original survivor. Use the longer
segment's axis (coordinate order breaks ties). Require axial orientation
difference and both endpoints' perpendicular distances to that axis to pass
limits. The intervals on the axis must meet the maximum gap and extend the
representative rather than duplicating a contained line. Extend the
representative over the union in axis coordinates. Prefer the closest axial
gap, then the closest perpendicular fit, then canonical order. Never use a
synthetic output as a new merge input. Preserve original segment identities
in each retained, deduplicated or merged output. The bounded pair scan
does not define the later multi-scale or ensemble matching profile.

Verify duplicate reversal, short artifacts, collinear merge, parallel
offset rejection, crossing orientation rejection, three-link chain rejection,
ordering invariance and projected feet-to-metres equivalence. Preserve CRS
and input/output provenance when integrating into the project workflow.

Input labels must be distinct nonempty segment IDs. Use segment ID to break
otherwise identical geometry ties and sort the contributors. Visit
representatives in the same longest-first order used for deduplication.
For each, minimize gap then maximum perpendicular distance among eligible
later survivors. An overlap has zero axial gap.

The first project integration is Canny/Hough 1.2.0 with required postprocessing
options. Canny/Hough 1.0.0 and 1.1.0 remain executable and readable without
rewriting provenance. The existing projected DEM is the source. Each
unprocessed candidate receives a stable ordinal in normalized detector order.
The output GeoPackage contains the processed geometry in output order.
Provenance records raw count, filter and merge settings, and sorted source
ordinals per output. Ordinals are local to the job, not geological or global
segment identities. No new Wire input reference type or project schema is
needed for this profile. Reprocessing arbitrary prior vector artifacts is a
separate contract.

Version 1.2.0 forbids Hough `min_length_m` because the postprocessing
minimum supplies the physical filter. Bind each lineage record to a
contiguous persisted GeoPackage FID starting at 1. Store sorted numeric
contributor ordinals. An ordinal may appear in at most one output and must
be in [1, raw_count]. Export joins lineage to features by that FID.

The optional Desktop development profile uses the user-entered minimum length
and explicit preset tolerances of 0.15 m for duplicate endpoints, 0.2 m for
the axial gap, 0.1 m for perpendicular offset and 8° for axial difference.
These starter values are recorded in each result and still require
representative terrain calibration.
