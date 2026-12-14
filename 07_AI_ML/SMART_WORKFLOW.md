# Smart Workflow

## Уровни
1. Rule-based Intelligence — полностью offline.
2. Local Classical ML — CPU, без обязательной GPU.
3. Optional AI Services — внешние API только по явному включению.

## Tuning Agent
Анализирует DEM и параметры; выбирает Preview Window; запускает ограниченный Preview Grid; рассчитывает эвристические метрики; выдаёт до трёх компромиссных конфигураций; объясняет различия. Без Ground Truth не объявляет вариант научно правильным.

## Labeling Agent
Ранжирует Pending кандидатов, показывает причины приоритета, использует расхождения/нестабильность/ML uncertainty. Не принимает и не отклоняет без подтверждения человека.

## QA Agent
Ищет дубликаты, аномальную геометрию, артефакты границ тайлов, ошибки CRS/provenance и несогласованность прогонов. Предлагает исправления.

## Исполнение
Агенты вызывают только зарегистрированные Core operations с валидированными параметрами. Нет произвольного доступа к файловой системе и запуска произвольного кода.

## Логи
Каждое действие имеет job_id, actor, input references, suggested action, user approval, output references, timestamp.

## Bounded offline tuning preview

Use one verified current projected DEM band. Consider up to nine
deterministic windows by left/centre/right and top/centre/bottom
alignment. Each dimension is bounded at 256 pixels and each window
requires at least sixteen pixels per side. Reject windows with internal
NoData or nonfinite samples. Choose the largest calibrated P95–P05
sample range, with ties preferring the central window and then a stable
top-left ordering. This is a repeatable preview location heuristic, not
a representative or scientifically ideal terrain claim.

Preview three documented Canny/Hough percentile presets over precisely
the same window. Derive line count, total physical line length and
length density from the shared finite projected detection output.
Include actual resolved Canny thresholds, original native line
coordinates, algorithm version, source snapshot checksum, affine and
band. Keep the three trade-offs visible even when a run yields no
segments. Do not select one as scientifically correct or execute the
suggested production operation without a separate explicit submission.
The offline preview writes a new advisory artifact via the registered
Worker. It records actor/job, selected inputs, suggestions, UTC time
and null approval because the preview itself is not approval to apply
a preset. Labeling and QA suggestions still need independent validation.

The starter presets use Canny percentile pairs 20/60, 25/75 and 45/90
with sigma 1 px. The corresponding Hough votes and minimum lengths are
12, 20 and 28 (lengths in pixels). All use rho 1 px, theta π/180 and gap
2 px. The current Desktop opens three trace views on the same pixel grid
after exporting the advice. It does not enqueue a detection. The first
profile deliberately has fewer votes and a shorter cutoff to show the
trade-off in candidate count and length.

## Offline labeling and QA advice

Select a published candidate layer from the current DEM and optionally a
verified detached Annotation Set bound to that exact layer. Build one
report in the Worker. Reuse completed Ensemble runs from the same
source version, original-pixel footprint and band. Use the existing
ENS-002 matcher with the user's metre tolerance, 15° axial tolerance
and 0.5 minimum overlap. Report observed agreement and stability only
when their denominators offer comparison with other runs. Retain the
source, candidate, optional review checksums and all contributing runs.

For each selected candidate, count its actual match cluster, including
singleton support. Stability is available only with two comparable
runs, and family agreement only with two eligible detector families.
An ENS-002 ambiguity flag describes cluster membership, since the
matcher retains its ambiguity count at cluster level.

Apply the inverse source affine to each published endpoint. Treat the
original coverage as the half-open pixel rectangle
`[left, right) × [top, bottom)`. Flag outside endpoints separately.
For an endpoint inside that rectangle, flag a window edge when any
distance to its four borders is at most one source pixel. This check
uses the experiment window. Tile seam detection requires separate tile
evidence. Also flag exact reversed-or-forward duplicate endpoints
within the selected run. The storage and Ensemble readers validate
CRS, checksums and cohort compatibility before producing suggestions.

Rank candidates with no independent decision or latest Pending
decision. Record absent decisions as null and display them separately from
explicit Pending. Sort by presence of each flag in this order: outside
coverage, exact duplicate, window edge, ambiguous cluster. Next sort
by ascending available stability and then ascending available family
agreement. For each statistic, place null after available values.
Break all remaining ties by ascending FID. Training scores are
outside this rule-based profile.

The Desktop shows a bounded advisory table and saves a complete JSON
report with actor, job ID, UTC time and null approval. Applying or
discarding a decision remains a separate Review Studio action. The
Worker preserves the existing cancellation and publication boundary.
