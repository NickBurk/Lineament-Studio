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

The existing PR #45 trial proposes a separately versioned detached annotation
snapshot. A version 1 snapshot remains byte-for-byte compatible. Only explicit
assignment creates version 2. Source CRS, project/result binding, reviewer,
evidence and assignment time remain independently verifiable. The project
format stays at Manifest 2.0 / SQLite 3 for this detached operation.

The trial predates the accepted Consensus implementation. Its current
Consensus comparison takes status, geometry and field-check evidence from
the snapshot. Geological Order needs a stated representation before a v2
candidate may enter that operation. Proposed: expose Geological Order as
separate review evidence and leave it unresolved when reviewers disagree.
Keep their original snapshots and exact checksums. A confirmed geological
selection needs distinct attribution and confirmation in any derived
consensus exchange. Existing v1 consensus documents retain their encoding.

The detached scope and production Catalog under CCR-007 have separate
approval and compatibility gates. OQ-35 remains open. Test v1/v2 readers,
assignment, carry, clear, conflict, preservation of reviewer attribution,
and preservation of revision/checksum in Dataset Builder. Verify the
exact current Worker, Desktop and Consensus candidate on both platforms.

## CCR-009 — supported native libraries in the Windows release bundle

Status: proposed for architecture review. Source: NFR-SEC-001, OQ-03,
ADR-0004 and Windows release acceptance.

Windows candidate `2a0881b8f833a5d600a691ac4f2a323a486e2241` contains
OpenSSL 3.4.1 in the Rasterio 1.4.4 wheel and 3.6.2 in Pyogrio 0.13.0.
Both branches stopped receiving public security fixes on 1 November 2026.
The inventory also found other OpenSSL copies. A Python package advisory
scan covers a different layer, and CPython patch 3.11.18 does not replace
wheel-owned DLLs. Rasterio 1.5+ requires Python 3.12+, so applying its
upstream release without review would change the approved Python contract.

Proposed evaluation: keep CPython 3.11 and build the existing Rasterio
and Pyogrio versions against an audited Windows GIS dependency set on a
supported TLS branch. Pin source versions, reviewed build recipes, toolchain,
licences, checksums and runtime data. Test GDAL and PROJ provenance and
actual DLL resolution for both import orders. Include GeoTIFF and
GeoPackage round trips, native masks and reprojection checks, offline
Worker and Desktop workflows, PyInstaller, Portable ZIP, Installer and
clean Windows 10. Run the existing independent scientific checks on the
new GIS build before adopting it. A Python 3.12+ migration would require
separate compatibility evidence and approval. The development profile
remains usable for integration while release acceptance is open.

- [Exact Windows inventory](https://github.com/NickBurk/Lineament-Studio/actions/runs/47552590807/artifacts/15946813962)
- [OpenSSL support notice](https://mirror.openssl-library.org/post/2026-11-01-eol34-36/)
- [Rasterio build and compatibility requirements](https://rasterio.readthedocs.io/en/latest/installation.html)

## CCR-010 — activate guarded Canny/Hough in project jobs

Status: PROPOSED. Owner coordination: Agent01. Requirements: DET-001, PROJ-002,
PROJ-007. Affected consumers: Worker registry, Project Storage validation and
recovery, Desktop, and QGIS. The independently reviewed
[mixed-validity kernel](https://github.com/NickBurk/Lineament-Studio/pull/68)
can already run against a bounded GeoTIFF window.

Propose explicit selection of `canny_hough` version `1.4.0` using the existing
Canny job fields and window limit. Derive guarded execution from the algorithm
version. Retain all earlier versions and their defaults. For this profile,
accept the native-pixel Hough options and absolute or percentile thresholds.
Keep optional metric-length filtering, scaling and postprocessing attached to
their existing versions. Desktop and QGIS expose the new profile explicitly.

Use existing GeoPackage publication, provenance schema 2, Manifest 2.0,
SQLite schema 3 and Wire 1.0. Only artifacts from 1.4.0 carry the additional
`parameters.mask` object comprising `valid_sample_count`,
`usable_gradient_count`, `gaussian_radius`, `guard_radius` and policy
`square-guard-supercover`. Require integral counts with
`0 <= usable_gradient_count <= valid_sample_count <= width * height` and at
least one observed sample. Recompute the radii from validated Canny options.
When using percentiles, bound the positive-gradient count by the usable count.
Reuse the existing finite min/max, threshold, dependency, source and output
checksum validation. Export retains stored mask evidence with native geometry
converted only for RFC 7946 output.

Older applications recognize persisted vectors by algorithm and version.
The older reader can reject the entire project once it encounters 1.4.0
provenance, even when Manifest and SQLite schema numbers match. Before
activating this profile, verify a real historical reader against a project
containing a 1.4.0 result, including read and recovery paths and unchanged
manifest, catalog and artifact bytes. Approve an explicit compatibility
policy before enabling publication. Options are to accept safe older-reader
rejection with an explicit compatibility notice and pre-publication backup,
or defer project publication and retain standalone export until a versioned
storage compatibility policy is approved. Silent omission of the result
would alter the project view and is outside this proposal.

Acceptance also requires valid and forged mask provenance, a mixed-validity
job with no remaining edges, cancellation before commit, checksum tampering,
the oldest supported vector fixture, and Worker → Project → Desktop map →
GeoJSON → reopen on Ubuntu and Windows. Whole-raster detection and scientific
validation on regional DEMs remain separate. No runtime is enabled by this CCR.

Independent review approved the proposal at `6ca974292bb8eed5a0776fee956b32128ec50eb3`.
A Linux experiment with Core source identical to integration
`8b4a86d63e5307444b9c512109c32e980211d21d` generated real 1.0 vector fixtures
and then injected synthetic 1.4.0 mask provenance. For a committed result,
`Project.open` succeeded and `snapshot` rejected the provenance. For an
interrupted PREPARED publication, `Project.open` rejected the recovery intent.
All five persisted file hashes in each fixture were unchanged after rejection.
This exercises the predecessor reader's two rejection paths. A complete
mixed-validity publication fixture and a real historical Windows bundle
remain required before approving downgrade behavior.
