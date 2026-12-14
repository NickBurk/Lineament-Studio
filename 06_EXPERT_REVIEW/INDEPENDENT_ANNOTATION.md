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

### Detached Geological Order exchange candidate

CCR-008 adds detached schema 2 in the development candidate. Each decision holds its explicit
action `keep`, `assign` or `clear` and the resulting geological
assignment. The assigning UUID must match the set's expert. Assignment
time equals the decision time. Keep preserves the entire prior
assignment. Clear requires a prior assignment and the snapshot stays at
version 2 after clearing. A source change or author mismatch rejects the
snapshot. Plain review snapshots and their canonical version 1 encoding
remain supported. Consensus can compare mixed v1 and v2 inputs for the
same verified publication. It retains each source checksum, order,
scheme, assigning reviewer, evidence and UTC time. Missing or divergent
orders stay unresolved. Status and geometry adjudication cannot select a
Geological Order. The derived decision contains no new geological
assignment. The training archive fingerprints either schema without
treating Geological Order as a label. Project formats are unchanged by
this detached exchange.

### Confirmed consensus development profile

Candidate for independent review. Import two to eight distinct reviewer
snapshots for the same project and exact candidate artifact. Reject
duplicate set UUIDs and duplicate reviewer attribution. The comparison
lists the latest explicit decision and effective geometry per candidate
and per set. Keep missing entries visible as absence. Compare status,
feature type, field-check and native geometry independently. Canonicalize
whole line direction for equality only. Original geometry version zero
resolves to the verified source geometry. Any mismatch in status, feature type, field-check flag, or line vertices
requires adjudication. A unilateral decision or missing entry anywhere is
a dispute and carries no negative vote. Names, confidence and notes are
provenance and cannot cast a vote.

Create a separate versioned consensus artifact only after the user
confirms the exact preview and adjudication digest. The preview digest
binds the publication, annotation schema, ordered exact source digests
and revisions, and alternatives. For each disputed candidate require a
chosen source set with an existing decision or an explicit unresolved
choice, with reasons. Bind every choice and its reason to the confirmation
digest. If the source changes, rebuild the preview and obtain new
confirmation. Agreed candidates still require confirmation of the preview.
Record the adjudicator UUID, UTC time, every source set/revision/digest,
the alternatives and the adjudication rationale. Preserve source files
and reject overwriting any destination. An agreement is an expert
agreement within selected evidence and never a confirmed geological
feature. Production catalog and cross-artifact geometry matching remain
separate requirements.

Open an existing project and choose **Compare expert snapshots**. Review
the alternatives, enter a known adjudicator UUID and resolve each
disputed row or explicitly leave it unresolved. The Desktop displays
the draft and requests confirmation before the second Worker publishes
the result. The preview and publication both use the established local
Worker protocol and respect its 64 KiB command ceiling.
