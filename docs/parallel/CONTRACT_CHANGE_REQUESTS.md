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

Status: architect approved by CHAT01 in comment 7713085472 for proposal
`8f7e446902cc489b340ecd12f9ad1476722bccd5`. Acceptance evidence is required.
Requirements REV-001–006, RANK-003, DS-003; sources:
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

Status: implementation candidate under the final release directive; review and CI pending. Agent01 owns RANK-003, REV-001/006.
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
and digest. Keep Wire 1.0 and the existing project format.
When any input is v2, the comparison includes separate Geological Order
evidence. The status/geometry confirmation binds the full comparison and
does not make a new geological assignment. A disagreement remains
unresolved. Old v1-only comparison artifacts retain their encoding.
Production catalog ownership stays under CCR-007 and OQ-35 remains open.
Verify old/new checksum and round trips, attribution, immutable revision
history, type/confidence/mode validation, explicit clear, mismatch
rejection, non-overwrite, and Windows development bundle.

## CCR-010 — guarded Canny/Hough and project compatibility

Status: AUTHORIZED by CHAT01, 2026-12-11. Requirements: DET-001, PROJ-002,
PROJ-007. This decision covers bounded mixed-NoData Canny/Hough 1.4.0.
Independent contract review, historical reader evidence and implementation
gates remain required.

A predecessor with Core source identical to
`8b4a86d63e5307444b9c512109c32e980211d21d` accepted `Project.open` on a
committed Manifest 2.0 / SQLite 3 project with a synthetic 1.4.0 result.
Its snapshot rejected the result, but the same reader successfully changed
`default_profiles` through `Project.save`. The unmodified storage version
therefore fails the gate before semantic writes. A PREPARED fixture at the
same version was rejected during recovery. Use Manifest 2.1 / SQLite 4;
the catalog layout can stay the same because 4 is also a reader gate.

- Read existing 1.1/2 and 2.0/3 projects without migration. Keep their
  historical algorithms, result metadata, recovery and writes. Existing
  create defaults to 2.0/3. Upgrade by explicit confirmation. Keep the
  existing 1.1/2 to 2.0/3 step, then use a second explicitly confirmed
  2.0/3 to 2.1/4 step when needed. This retains the supported legacy
  migration path and keeps the new compatibility gate opt-in.
- Reuse the CCR-006 lock, catalog integrity and backup checksum, prepared
  migration intent, schema-first commit and atomic manifest replacement.
  The backup holds the exact original manifest and SQLite catalog.
  Check referenced artifact integrity before upgrading; leave input and
  output assets in place. Resume explicit migration from the same
  immutable backup. Allow explicit abort only before the catalog gate.
- 1.4.0 publication, readback and recovery require the exact 2.1/4 pair.
  Earlier algorithms remain available there. Reject unknown or mixed
  pairs and new provenance in older formats. Prove real historical
  readers reject before publication recovery and semantic writes after
  the new gate, including catalog-first interruption. Check backup,
  manifest, catalog, pending state and result hashes. Opening alone
  never migrates. No downgrade or implicit result omission.
- Register `canny_hough` 1.4.0 with the existing job fields in Wire 1.0.
  Infer the mask profile from the algorithm version. Use native-pixel
  Hough and absolute or percentile thresholds. Existing 1.1.0 metric
  length, 1.2.0 postprocessing and 1.3.0 scaling stay separate. Reject
  combined options in 1.4.0 until separately validated.
- Keep vector provenance schema 2. Require the exact 1.4.0
  `parameters.mask` keys `valid_sample_count`, `usable_gradient_count`,
  `gaussian_radius`, `guard_radius` and `policy` (`square-guard-supercover`).
  Require integer counts, at least one valid cell, the usable count no
  larger than the valid count and the valid count within the window.
  Recompute radii from job parameters and bound the positive percentile
  count by the usable count. Preserve existing source, dependency and
  output checks. Earlier versions reject the new field.
- Desktop exposes the profile and a separate explicit upgrade with a
  backup path. Detached export may use the same guarded kernel against
  a verified source snapshot without changing the project's format or
  catalog. Keep native projected geometry and reproject only for RFC
  7946 export. QGIS activation uses its existing external-project
  adapter and the same compatibility gate when it publishes a result.

Ubuntu/Windows acceptance covers old-format open and historical results,
migration faults and resume, tampered backup, 1.4.0 job and recovery,
invalid combinations, NoData payload invariance, no false mask edges,
cancellation before commit, and Desktop reopen and export. Verify old
executable source/SHA independently and retain the Windows frozen evidence.

Linux historical-reader experiment used unmodified source from
`7f926ffe4cdb2292fb80d7ce79418f1f5c6e5dff` and
`8b4a86d63e5307444b9c512109c32e980211d21d`. Both refused ordinary open
and semantic writes in committed 2.1/4, after catalog-first interruption,
and with a PREPARED 1.4.0 publication. The 2.0/3 reader also refused
its explicit resume and abort commands. All eight file hashes in each
fixture were unchanged after every attempt. The current reader resumed the
catalog-first state and recovered the PREPARED result. Historical frozen
Windows executables remain separate evidence.

The separate `guarded_canny_geojson` 1.0.0 exchange uses the same input fields,
source version binding, and 1.4.0 calculation. The Worker publishes one
`detection_geojson` to an external new destination under the existing
commit/cancel lifecycle. The GeoJSON records the source asset/version and
checksum. An existing project can run this exchange without migration or
adding a result to its catalog. Select the source under the project lock
from a clean read-only catalog. Reject pending publication, migration intent,
inconsistent versions and live SQLite sidecars before any recovery or write.
Recheck the bound asset/version/checksum before copying the source.

## CCR-011 — detached full-raster vector extraction

Status: PROPOSED for independent review. Requirements: DET-001, DATA-007,
PROJ-008. The first production entry point delegates the independently
reviewed full-raster algorithm to the existing Worker exchange path.
`global_canny_geopackage` 1.0.0 is a versioned application operation on
the existing protocol. The output is a detached GeoPackage.

- Existing JSONL 1.0 Job uses one source asset, band and explicit Canny
  and Hough parameters. Only the approved metrics, grid votes and budget
  parameters are accepted. Default core tile is 512 with 512 MiB internal
  budget. Validate types, domains and limits before invoking the detector.
- Select the source asset ID, source version and checksum under the project
  lock using the existing immutable detached read introduced for CCR-010.
  Before reading the DEM, refuse pending publication, migration intent,
  live SQLite companions and inconsistent manifest/catalog versions. No
  recovery, migration, checkpoint or writes in this path. Recheck the
  bound source under the lock before taking the private DEM snapshot.
  Tests verify manifest, catalog, pending state and artifact hashes are
  unchanged for admitted clean projects and refused incomplete states.
- Use the selected source's checksum and version to bind the verified
  snapshot. Emit progress and cooperative cancellation, then one
  `global_detection_geopackage` artifact at the existing commit boundary.
  Select a new external .gpkg destination. Persist native projected
  geometry and existing scientific provenance plus the source asset ID
  and source version ID in the GeoPackage metadata.
- Desktop exposes the exchange as whole-DEM vector export. Keep the
  bounded 1.0–1.4 profiles and their actions intact. All supported project
  formats can export without upgrades, project writes or catalog entries.
  An older Worker safely rejects the unknown operation; previous Jobs use
  their existing semantics. Persisting a global result as a project
  artifact is outside this change and requires separate compatibility
  evidence before activation.
- Acceptance covers real mixed DEM transform and native geometry, alias
  and depth limits for options, missing and changed sources, cancellation
  and no partial output, whole-project bytes unchanged, native output
  reopen, and Ubuntu/Windows/frozen evidence.

The Desktop command uses absolute Canny thresholds 20/80 and a one-degree
normal step. The default 20 m minimum length is overridden by the existing
visible length setting. The maximum link step is two source-cell diagonals
in physical units, computed from the affine and source CRS. Use a new
GeoPackage in a writable external directory with room for temporary grids.
The operation returns an explicit resource error if the documented
budgets are exceeded.

## CCR-012 — full-raster DET-001 project publication

Status: ARCHITECT APPROVED for implementation. Requirements: DET-001, PROJ-002, PROJ-007, PROJ-008.
[PR #72](https://github.com/NickBurk/Lineament-Studio/pull/72) covers a detached
GeoPackage. The requested Project → Map → Export → Reopen scenario needs
a cataloged result and native projected geometry.

The tested 2.1/4 reader at `47f099b8a2805f5c6837179f8612d01569b1a58f`
opens a project containing a synthetic future algorithm version.
Snapshot rejects its provenance, but `Project.save` still changes
`default_profiles`. Persisting the new result under the same format would
therefore allow semantic writes by an incompatible reader.

Require Manifest 2.2 / SQLite 5 for full-raster publications.
Reuse the existing explicit migration, backup, WAL publication and
recovery. New readers preserve all previous algorithm records and
read 1.1/2, 2.0/3 and 2.1/4. The global publication operation uses Wire
1.0, native GeoPackage, existing locking and artifact receipts. Its
algorithm-specific provenance binds asset/version/checksum, source and
grid fingerprints, global thresholds, votes, resource budgets,
contributors, and output checksum. Adapt the existing vector map and
WGS84 export path to the recognized result. No new catalog or implicit
migration. Continue to offer the detached exchange without an upgrade.

Before activation, independently review the version gate, schema and
provenance. Test interrupted migration and publication, predecessor
refusal before writes, byte preservation, cancellation, actual projected
Desktop map, export and reopen on both operating systems. Regional
scientific acceptance remains separate.

[Architect approval](https://github.com/NickBurk/Lineament-Studio/pull/15#issuecomment-7665642322)
