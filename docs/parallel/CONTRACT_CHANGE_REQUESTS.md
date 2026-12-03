# Architecture and Contract Change Requests

These requests are submitted with Phase 1 for owner review.

| ID | Finding | Candidate and review required |
|---|---|---|
| CCR-001 | The Phase 0 job example used path-shaped inputs and an output directory. The Phase 1 brief requires neutral domain references and reserves path policy for Phase 2. | In Phase 1 Job 1.0 use UUID references per input slot and return artifact UUIDs. Keep file resolution and destination policy within OQ-25–27. Review the wire representation with Agent01 and the project owner. |
| CCR-002 | The Phase 0 event list does not expose the finalization boundary needed to replay cancel vs. commit, or a sequence to detect missing/reordered events. | Add `commit_started` and per-job `sequence` to the initial protocol, with explicit replay cases. Review event ordering and exact version negotiation under OQ-21–24. |
| ACR-003 (P1, Phase 2 gate) | PR #1 identified a crash gap if the manifest is replaced before a durable PREPARED intent: a new manifest and old projection can survive without a recovery record. | Require durability of PREPARED before manifest replacement, with agreed ordering and fault evidence. The authorized development profile and remaining product gate are recorded below. |
| ACR-004 | FR PRE-002 assigns multidirectional hillshade P1 while DEM Processing calls it P0. The material also lists slope in different priority contexts. | RESOLVED for the PRE priority conflict by DEC-A35 / delegated Owner authorization TASK-AG01-10 (2026-11-28): Option A, FR priorities authoritative, PRE-003 remains bundled. DEM Processing aligned; Gaussian/Median excluded pending registration. Broader OQ-30 remains OPEN. |

The candidate wire choices are implemented for review and do not approve storage design. [Contract change procedure](CONTRACT_CHANGE_PROCESS.md) · [ADR-0002](../architecture/adr/ADR-0002-IPC-AND-JOB-LIFECYCLE.md) · [ADR-0003](../architecture/adr/ADR-0003-PROJECT-DATA-OWNERSHIP.md) · [Open Questions](../../12_PROJECT_CONTROL/OPEN_QUESTIONS.md)

## ACR-003 restricted profile evidence

TASK-AG01-08 authorizes implementation and verification for the development slice. The [state machine](../PHASE_2_3_VERTICAL_SLICE.md#acr-003-process-failure-state-machine) records the create boundary, locks, PREPARED readback, artifact promotion, transactional receipt and interruption tests. The verified class is abrupt process termination on the supported local profile. ACR-003 stays open for the product durability scope. Physical power loss is NOT VERIFIED.

## CCR-006 — DET-001 vector result publication

Owner: Agent01. Architecture approved by [CHAT01](https://github.com/NickBurk/Lineament-Studio/pull/24#issuecomment-7260334295).
Independent review of this contract precedes implementation.

- New projects use Manifest 2.0 and SQLite schema/user_version 3. New readers
  recognize the exact legacy 1.1/2 pair and preserve raster paths, provenance,
  receipts and checksums. Opening never upgrades. Unknown or mixed versions
  fail closed except through explicit migration recovery.
- Explicit migration requires confirmation, exclusive lock, validated legacy
  identity and recovery of legacy pending operations before backup. Create a
  verified backup and durable migration intent before changing either version.
  Set the SQLite version gate first. Then atomically replace the manifest and
  update its catalog projection. Clear the intent only once both versions
  and projection agree. Reject ordinary access while intent exists. Resume
  explicitly from recorded and verified state, or restore the verified backup
  before enabling writes. Old readers must fail before semantic writes from
  the first changed version onward. Test actual historical reader behavior at
  each boundary. No automatic downgrade or power-loss assurance.
- Use existing publication and recovery. No vector intent until the new
  format pair and projection are established. Resolve result kind and suffix
  from trusted algorithm/version both in snapshot and recovery. Validate CRS,
  kind, path and checksum. Publish a closed self-contained projected GeoPackage
  per result, without SQLite sidecars. WGS84 is for GeoJSON export.
- Keep Wire 1.0 if actual Worker and Desktop consumers pass vector artifact
  round trip. Verify cancellation before commit, repeated recovery, migration
  and publication fault injection, legacy reopen, malicious paths, sidecars,
  CRS and checksum mismatches, feature limits, offline transform and Desktop
  map/export/reopen. Confirm Rasterio, Pyogrio and OpenCV in the Windows frozen
  bundle without broad dependency upgrades.

## CCR-007 — versioned expert annotation catalog

Status: proposed. Requirements REV-001–006, RANK-003, DS-003; sources:
Independent Annotation, Review Studio, Data Model, ADR-0003 and OQ-35.
Manifest 2.0/catalog 3 currently lacks annotation sets and revision metadata.
Do not store expert state in detection provenance or overwrite detector results.
Proposed production extension: keep immutable annotation set revisions, with
catalog ownership of set UUID, current revision and checksum. Use the existing
Project lock and publication/recovery mechanism. Determine the catalog/schema
compatibility gate before integrating. A separate mutable sidecar catalog
would duplicate recovery and is rejected as a production design.

Independent development profile: detached canonical JSON snapshots with
explicit version, UUID ownership, source project/result/hash, feature ID,
reviewer attribution and append-only decision history. Import writes an
independent artifact and never replaces an existing path or matches by name.
Use the four documented statuses, an independent Needs Field Check flag and
optional confidence 1–5. Geometry edits preserve the original source and
carry version, author, timestamp and reason. Missing labels stay absent.
Comparison reports status agreement separately from geometry; consensus
requires explicit confirmed decisions and a separate derived set. Geological
Order and class dictionary choices remain under their existing requirements
and OQ-35. Detached exports do not authorize a new Project format.

## CCR-008 — geological order in detached review snapshots

Status: proposed for reviewable spike. Agent01 owns RANK-003, REV-001/006.
Source: Ranking System §Geological Order and Independent Annotation.
Consumers: detached review, Desktop, Dataset Builder provenance. The
canonical version 1 review snapshot lacks a geological order field.
Encoding it in notes or feature_type would prevent structural validation
and confuse the classification with other expert evidence.

Proposed detached version 2 extends each decision with a separate
optional geological assignment. It records scheme, label, assigning
reviewer UUID, evidence source, optional confidence 1–5, notes and UTC
assignment time. Normal decision revisions carry the assignment without
changing its attribution or timestamp. Assignment and explicit clearing
are human actions. The original source result and geometric rank remain
unchanged. No algorithm derives a Geological Order. Version 1 remains
readable with exactly its original canonical encoding and digest.
Version 2 is written only after an explicit assignment uses the new
contract. Old readers reject the unknown snapshot version. Opening a
project or v1 snapshot does not upgrade it, and there is no rewrite of a
prior file. Dataset Builder accepts both and retains exact snapshot identity
and digest. Keep Wire 1.0 envelope, manifest 2.0 and SQLite 3.
Production catalog ownership stays under CCR-007 and OQ-35 remains open.
Verify old/new checksum and round trips, attribution, immutable revision
history, type/confidence/mode validation, explicit clear, mismatch
rejection, non-overwrite, and Windows development bundle.
