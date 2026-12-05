# ML Engine

## MVP
Random Forest; Extra Trees; Gradient Boosting / HistGradientBoosting при совместимости.

## Признаки
length; straightness; curvature; orientation family; detector agreement; stability; scale persistence; local LSM statistics; morphometric context; distance to infrastructure как контекстный признак.

## Обучение
Только на выбранной Dataset Version; spatial split; фиксированный seed; сохранение конфигурации; независимый test set; confusion matrix; calibration analysis, если выдаются вероятности.

## Вероятности
`ml_score` не называется вероятностью, если модель не откалибрована и не проверена на независимой выборке. Даже калиброванная вероятность относится к конкретной label schema, а не автоматически к существованию разлома.

## Deep Learning
Отложено. Базовая работа Dataset Studio не зависит от него.

## Bounded classical classification development profile

Candidate for independent scientific review. Use the existing offline
OpenCV RTrees runtime for the first Random Forest profile. Consume one
verified Dataset Builder ZIP and its exact detached Annotation Set.
Reconstruct one labeled example per annotated FID from the bound
project candidate layer and its latest geometry revision. Assign split
only when actual painted evidence belongs to exactly one recorded
territory. A manifest annotation ID is not sufficient: rasterize the
verified candidate revision with the Dataset Builder all-touched rule
against the checked chip affine. Require at least one intersection with a
valid pixel of that candidate's exact final mask class. A label whose
pixels all became unknown after conflicts contributes no sample. Rebuild
the deterministic half-open chip windows and split membership from the
verified project's source dimensions and recorded plan settings. Reject
unknown references, invalid/repeated windows, unmatched checksums, and
any FID declared or retained in multiple splits. Treat checksums as
binding evidence, not authentication. Exclude absent, pending, uncertain, field-check and
unpainted candidates. Accepted is class 1 and explicitly rejected class 0.
A snapshot with labels in only one territory or only one class is
insufficient. Require both classes independently in train, validation and
test. Do not select or adjust hyperparameters using held-out test data.

Feature schema v1 uses length in metres, straightness, total deflection,
deflection per metre and the sine and cosine of doubled grid bearing.
For a closed line, undefined bearing is the neutral pair (0,0).
Keep current candidate identity, exact artifact/annotation digests
and grouped spatial splits. Do not treat coincident duplicate feature
vectors as proof of the same trace; do reject the same canonical geometry
across splits, irrespective of FID. Use no resampling and do not claim a
given split is independent of other surveys.

Use a dedicated single-thread Worker, fixed user seed, 64 trees, depth
12 and minimum sample count 2. OpenCV RTrees produces binary class
predictions. Record confusion matrix, balanced accuracy, precision, recall
and F1 separately for train, validation and test. If precision or F1 has
a zero denominator, record a JSON null for that metric. Do not export
calibrated probability. Publish a new model archive with generated
OpenCV model data serialized in memory and written through the Unicode-capable
Python filesystem API, serialized parameters, feature schema/version,
dataset and snapshot digests, runtime version, split metrics and checksums.
Reject missing classes, leakage, malformed manifest/chip references,
model or input size overflow; honor cancellation before publication.
Check held-out class metrics, determinism in one runtime, strict
dataset binding, fully conflicting geometry, forged references, failed
validation and reopen from generated artifact.
Extra Trees, Gradient Boosting, additional contextual features, regional
validation and model registry integration remain requirements beyond
this bounded method. Do not infer geological validity from model scores.

Choose **Train Random Forest** in Desktop, then a verified dataset ZIP,
its original review JSON and the random seed. The local Worker revalidates
the supplied artifacts and writes a new model ZIP. This development
profile accepts the stored (uncompressed) Dataset Builder ZIP only,
up to 256 MiB in total, and a per-chip GeoTIFF member up to 16 MiB.
The generated forest is capped at 16 MiB before publication. The model stores class metrics and
the input digests. A fit without both classes in each split is refused.
