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


### Revision catalog and Model Registry compatibility proposal

Scope is REV-001–006, DS-003 and ML-002. The proposed next project pair
is Manifest 2.3 / SQLite 6, reached from 2.2/5 through explicit
confirmation and the existing verified backup. Keep all four historical
pairs readable and preserve detached review and model export. An old
reader must refuse the new pair and its migration intent before
recovery or any semantic write.

Each cataloged annotation set binds one permanent UUID and expert to
one exact source result checksum. Each immutable revision stores the
snapshot format, revision number, canonical checksum and prior revision
checksum. Publication must match the current revision under the Project
lock; stale or divergent revisions cannot replace it. A revision
continues the exact prior history including status, geometry and
geological attribution. Derived consensus retains source checksums and
independent attribution. Dataset export resolves and records the
selected immutable revision, including historical revisions.

The Model Registry will record immutable model archive UUIDs and
checksums, exact ML method/version, feature schema, training dataset and
annotation revision/checksums, source binding, runtime, seed and split
metrics. Registration validates bounded archives before publishing; it
does not execute model payloads or activate a model. Keep the existing
trainer and versioned model archive. Reuse the current Project stage,
intent, lock, receipt and recovery model for both artifact kinds. Keep
Wire 1.0 where additive operations preserve existing readers.

Review before activation: stale concurrent publication, explicit
migration and rollback, failure before/after PREPARED, predecessor
refusal with unchanged bytes, detached import/export compatibility,
model metadata tampering, Dataset export after reopen and cataloged
revision history on both operating systems. Catalog schema and the
release acceptance gates remain pending.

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

### Windows patched-wheel feasibility

Both upstream Windows release recipes already build GDAL with vcpkg.
Rasterio 1.4.4 uses baseline `5fe984bb224cb875c17ba26af24354eaba2a28c9`;
Pyogrio v0.13.0 uses `89dac9685f8d0ebd0a07d8b93ed51215c3a2fb2c` with its
dynamic release triplet. Keep each recipe's GDAL and triplet and evaluate
a pinned supported OpenSSL port, then rebuild and inspect both wheels.
The vcpkg registry at `d07e37a8b507a250a09696253b41e1a82df0240e` lists
OpenSSL 3.5.10 as one candidate. Compatibility, driver preservation,
Windows loading and advisory checks are pending. [Rasterio recipe](https://github.com/rasterio/rasterio/blob/1.4.4/.github/workflows/build-wheels.yaml) · [Pyogrio recipe](https://github.com/geopandas/pyogrio/blob/v0.13.0/.github/workflows/release.yml) · [OpenSSL port registry](https://github.com/microsoft/vcpkg/blob/d07e37a8b507a250a09696253b41e1a82df0240e/versions/o-/openssl.json)


### Combined Windows development evidence

The combined frozen tree `a0b2b2609dad015038c675c85497d5773a439a2d`
passed Worker smoke for cataloged full-raster output. Repackaging
verified Portable ZIP, Inno Setup installation/uninstallation and
user-file preservation on a hosted Windows runner. Its CycloneDX
inventory identifies three distinct OpenSSL copies: CPython 3.5.9,
Rasterio 3.4.1 and Pyogrio 3.6.2. The two wheel-owned branches remain
out of public support. The same candidate's 27 pinned Windows Python
packages reported zero PyPI advisories and zero skips. That scan
covers Python package advisories; the native runtime still requires
supported builds and separate validation. The hosted development probe
does not satisfy clean Windows or release acceptance.
[Frozen run](https://github.com/NickBurk/Lineament-Studio/actions/runs/49130297497) ·
[Package verification and SBOM](https://github.com/NickBurk/Lineament-Studio/actions/runs/49183733626/artifacts/16705766231)


Both original GDAL dependency plans resolved with OpenSSL 3.5.10
(Rasterio/GDAL 3.10.3 and Pyogrio/GDAL 3.12.4). The experimental wheel
build uses the same pinned recipes and the verified OpenSSL overlay.
Loading, GIS regression tests and final DLL inventory remain required.
[Resolution evidence](https://github.com/NickBurk/Lineament-Studio/actions/runs/49184770069/artifacts/16705543187) ·
[Experimental wheel build](https://github.com/NickBurk/Lineament-Studio/actions/runs/49185088667)


Both repaired experimental wheels built successfully and each contained
an OpenSSL 3.5.10 DLL pair. Loading them together, GIS regression tests
and frozen Windows smoke are in progress. The combined development
bundle used CPython OpenSSL 3.5.9. OpenSSL also published security
fixes in 3.5.10, so the exact December standalone build of CPython 3.11.18
is checked separately before selecting a toolchain for the candidate.
[Wheel inventory](https://github.com/NickBurk/Lineament-Studio/actions/runs/49185088667) ·
[Compatibility run](https://github.com/NickBurk/Lineament-Studio/actions/runs/49203292163) ·
[OpenSSL security release](https://github.com/openssl/openssl/releases/tag/openssl-3.5.10) ·
[Pinned Windows CPython probe](https://github.com/NickBurk/Lineament-Studio/actions/runs/49203466751)

## CCR-012 — full-raster DET-001 project publication

Status: PROPOSED. Requirements: DET-001, PROJ-002, PROJ-007, PROJ-008.
[PR #72](https://github.com/NickBurk/Lineament-Studio/pull/72) covers a detached
GeoPackage. The requested Project → Map → Export → Reopen scenario needs
a cataloged result and native projected geometry.

The tested 2.1/4 reader at `47f099b8a2805f5c6837179f8612d01569b1a58f`
opens a project containing a synthetic future algorithm version.
Snapshot rejects its provenance, but `Project.save` still changes
`default_profiles`. Persisting the new result under the same format would
therefore allow semantic writes by an incompatible reader.

Proposed: require Manifest 2.2 / SQLite 5 for full-raster publications.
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
