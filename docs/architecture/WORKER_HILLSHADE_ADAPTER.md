# Hillshade Worker adapter

Run `python -m lineament_core.worker --probe` to obtain the protocol 1.0 version
offer. Run `python -m lineament_core.worker PROJECT_DIRECTORY` for one job. The
controller passes the trusted project directory in argv, sends the existing Job
JSONL record on stdin, and drains stdout events and stderr diagnostics separately.
Further stdin records may request cancellation for the same job ID.
An invalid control record stops active computation before publication with exit
code 2 and no successful result event. Once publication has begun, storage may
finish durably. A client treats the incomplete event stream as a transport
failure and checks project recovery before retrying.
After `commit_started`, late malformed controls cannot reverse the durable
publication. The Worker logs the rejected control and reports the completed
result with exit 0 when storage succeeds.

The Worker currently accepts the registered `hillshade` algorithm at executable
version 2.0.1 with one input slot `source`, resource profile `standard`, and
Illumination parameters `azimuth`, `altitude`, `z_factor`, and
`vertical_metres_per_unit`. Optional `band` and `tile` retain defaults 1 and 512.
The project ID and source asset ID must resolve in the opened project. The
existing storage adapter owns private snapshots, publication and recovery.

The Worker emits `commit_started` at the verified pre-publication boundary.
Cancellation received before that boundary is acknowledged and checked through
the existing cooperative cancellation callback. Once the boundary event is
emitted, publication proceeds to completion or a failed terminal event. Result
artifacts carry the published result UUID. Project persistence and the public
Wire schema are unchanged.

This adapter covers one Worker process and one job. The Desktop controller must
start and supervise that process, drain both streams, replay the existing
`JobLifecycle`, check the exit code, and reopen project storage after an unknown
publication outcome. Those client responsibilities remain to be implemented.
