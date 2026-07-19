# Architecture

## Components

1. **Model and store** — frozen value objects and an append-only, package-owned SQLite schema. Triggers reject update/delete/replace, unauthorized relation producers, missing endpoints, self-links, and relation cycles.
2. **Capture boundary** — recognizes only direct foreground `pytest` executions. Classification produces a minimal structural candidate; command text and tool output are not stored.
3. **Effective evidence** — evaluates append-only `retracts`/`replaces` edges without deleting history. Historical and effective views remain distinct.
4. **Correction pairing** — requires matching high-confidence user evidence plus a later effective verifier pass. Merely linking records is insufficient.
5. **Recurrence** — deduplicates trusted roots by trace and applies fixed thresholds. Reports are shadow-only.
6. **Contrastive projection** — partitions only caller-created frozen `EpisodeFact` objects. It has fixed allowlists, deterministic order/hints/bands, and no storage adapter.
7. **Public projection and CLI** — exposes aggregate counts and invariant flags, not raw records or activation controls.

## Data flow

```text
reviewed structural input -> immutable event -> effective evidence graph
                                             -> strict pairs -> recurrence
caller-minimized EpisodeFact -------------------------------> contrastive pools
recurrence -> invariant check -> count-only public JSON
```

## Trust boundaries

The embedding operator is trusted to register opaque trace/session IDs and, through the library only, append reviewed user/operator evidence. Event source labels (`user`, `verifier`, `operator`, and the other enum values) and the relation producer label are caller assertions unless the embedding host authenticates the actor and channel. The pytest producer is narrowly authorized by command shape; matching a `pytest` executable basename is not binary attestation. Relations require the fixed `structural_operator.v1` producer; retraction sources must be operator-labelled events. SQLite is local storage, not an authorization boundary against a host administrator.

Read-only library queries intentionally return an empty result for a missing database path and do not create a file. The CLI `verify` command has a different contract: it requires an existing package-owned database and rejects missing, incomplete, unrelated, or modified schemas.

`activation_eligible` is descriptive output. No component consumes it to alter runtime behavior. There is no activation implementation.

## Determinism and lifecycle

Opaque IDs, explicit timestamps, UUID5 structural IDs, stable sort order, half-open recurrence intervals, and idempotent structural capture make repeated evaluation reproducible. Retractions preserve audit history. Effective evidence is computed from the acyclic relation graph; a later effective retraction of a retractor restores the target.

## Compatibility

The runtime uses only Python 3.11+ standard-library modules. SQLite schema and report policy versions are explicit. The count-only guarantee applies to public recurrence projections; fixed command acknowledgements and errors are separate CLI schemas. Public JSON should be treated as versioned; consumers must fail closed on unknown schema versions. No component ingests prompts.
