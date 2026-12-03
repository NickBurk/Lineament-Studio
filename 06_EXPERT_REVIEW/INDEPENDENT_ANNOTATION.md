# Independent Annotation

## Модель
Каждый эксперт работает в собственном Annotation Set. Наборы не перезаписывают друг друга.
Realtime co-editing не входит в обязательный scope v1.

## Поля Annotation
`annotation_id`; `candidate_id`; `annotation_set_id`; `reviewer_id`; `status`; `feature_type`;
`expert_confidence` (optional, 1–5); `notes`; `geometry_version`; `created_at`; `modified_at`.

## Импорт и сопоставление
- Каждый набор имеет устойчивый ID, автора, дату/версию, provenance и schema version.
- Импорт не перезаписывает набор по совпадению имени.
- Сопоставление учитывает версии схем, словари классов и геометрию.
- Согласие по геометрии отделяется от согласия по геологической интерпретации.
- Отсутствие метки не трактуется как отрицательная метка.

## Геометрия
Исходная геометрия кандидата сохраняется. Изменённая геометрия создаёт новую версию с автором,
временем и причиной изменения.

## Consensus
Consensus Set — отдельный производный набор. Исходные Annotation Sets остаются неизменными.
Конфликт не исчезает без записи решения; объединение требует preview и подтверждения.

### Detached review snapshot development profile

Candidate for independent review. An annotation set UUID owns a single
reviewer's decisions for one immutable projected candidate result. Geometry
identity is the original GeoPackage FID in that result hash. Every edit
appends a global monotonically increasing revision, with UTC timestamp,
candidate FID and immutable geometry version. A decision without edited
geometry uses the current geometry version. An edit takes at least two
finite projected vertices and requires a reason. The snapshot is specific to
the immutable result and schema version. Do not equate notes or manual
reviewer attribution with authenticated access control.

Export a canonical JSON snapshot to a new path only. Compare snapshots of
the same project, immutable artifact and annotation schema. Absent decisions
remain absent. Independent snapshots with equal titles remain distinct by
UUID. The profile does not resolve a class dictionary, production
AnnotationSet catalog, authenticated access or Project format changes.

Version 1 requires canonical UTF-8 JSON (at most 16 MiB), exact project and
result UUIDs, checksums for both the result and the source version recorded
at publication, and the projected result CRS. Reopen or import against the
verified project candidate layer and reject unknown FIDs. Reject gaps in
revisions, time reversal and geometry references inconsistent with replay.
The exported file by itself cannot authenticate its author or prove
integrity of its history. A newer snapshot with the same set UUID
represents a revision of that set. Reject duplicate set UUIDs when comparing
independent decisions.

### Proposed Geological Order exchange extension

CCR-008 evaluates detached schema 2. Each decision holds its explicit
action `keep`, `assign` or `clear` and the resulting geological
assignment. The assigning UUID must match the set's expert. Assignment
time equals the decision time. Keep preserves the entire prior
assignment. Clear requires a prior assignment and the snapshot stays at
version 2 after clearing. A source change or author mismatch rejects the
snapshot. Plain review snapshots and their canonical version 1 encoding
remain supported. Compare snapshots of the same schema; the training
archive fingerprints either schema without treating Geological Order as a
label. This spike does not approve any in-project schema change.
