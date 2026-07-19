# Correction-Aware Learning

A small, standard-library-only Python package for recording structured correction evidence in an append-only SQLite database and evaluating recurrence **in shadow mode**.

> **Safety boundary:** this package is shadow-only. `activation eligible != permission`. Eligibility is a count-based observation; it never activates a lesson, edits a prompt, changes policy, or grants permission to act.

## Why

Agent evaluations often lose the distinction between a failed attempt, a user correction, a verified replacement, and repeated evidence. This package preserves those distinctions with immutable records, structural provenance, retractions, strict correction pairs, and count-only public reports.

## Install

```bash
python -m pip install correction-aware-learning
correction-aware-learning --version
```

Python 3.11+ is required. Runtime dependencies: none.

## CLI quick start

Every successful command writes one JSON object to stdout. Errors also use JSON and stable exit classes: `2` invalid input, `3` rejected capture, and `4` operation/integrity failure.

```bash
correction-aware-learning init --db evidence.db
correction-aware-learning register-trace --db evidence.db \
  --trace-id trace-001 --session-id session-001 --created-at 1
printf '%s' '{"trace_id":"trace-001","tool_call_id":"call-001","tool_name":"terminal","tool_arguments":{"command":"pytest -q","background":false},"tool_result":{"exit_code":0}}' \
  | correction-aware-learning capture-pytest --db evidence.db
correction-aware-learning recurrence --db evidence.db
correction-aware-learning verify --db evidence.db
correction-aware-learning demo
```

The CLI intentionally has no generic event append, raw event listing, prompt mutation, lesson activation, or arbitrary relation command. `capture-pytest` recognizes only reviewed direct foreground pytest commands and exit codes 0/1; it discards output and arguments after structural classification. Recognition of a `pytest` executable basename is structural classification, **not** binary attestation: an embedding host must establish executable identity if that matters to its trust model.

## Library API

```python
from correction_aware_learning import EpisodeFact, build_contrastive_set

facts = [
    EpisodeFact("ep-1", "terminal", "verification", "wrong_scope", "negative", 2),
    EpisodeFact("ep-2", "pytest", "verification", "wrong_scope", "corrected", 3),
]
pools = build_contrastive_set(facts)
```

`EpisodeFact` is frozen and minimal. Values must come from fixed tool/category/taxonomy/outcome allowlists. The contrastive layer does not import Hermes, open databases, accept raw episode payloads, or infer content. It deterministically deduplicates by opaque episode ID, partitions positive/negative/corrected pools, supplies fixed hints, and assigns recurrence to exhaustive half-open bands.

The lower-level append API is available for trusted embedding applications. Inputs are constrained enums, opaque IDs, numeric confidence, and optional SHA-256 digests—never raw user or tool content. Source labels (`user`, `verifier`, `operator`, and the other enum values) are caller assertions unless the embedding host authenticates the actor and capture channel. See [`docs/architecture.md`](docs/architecture.md).

## Recurrence policy

A taxonomy is observed at one effective trusted root, a candidate at two, and activation-eligible at three roots across at least two sessions with one strict corrected pair. Roots are deduplicated by trace. A strict pair requires high-confidence user negative evidence, a high-confidence user correction in another trace, matching taxonomy, and a later effective verifier pass. Retractions can downgrade evidence; retracting a retraction can recover it.

All reports preserve these invariants:

- `shadow_only: true`
- `activation_allowed: false`
- `prompt_modified: false`
- `active_lesson_count: 0`

Public **recurrence reports** are count-only and omit identifiers, taxonomy labels, evidence digests, raw text, prompts, commands, and tool results. Other CLI responses contain fixed status or error labels rather than recurrence counts.

## Demo and verification

`correction-aware-learning demo` creates a temporary database and deterministically checks pytest pass/fail capture, idempotency, strict correction pairing, recurrence eligibility, retraction downgrade/recovery, privacy canaries, and count-only projection. Library read APIs treat a missing path as an empty store without creating it; `verify` instead rejects a missing path because it verifies an existing owned database.

For development:

```bash
python -m pytest
python -m correction_aware_learning demo
python -m compileall -q src tests
python -m build
```

## Non-goals

This is **not** an online learner, autonomous self-modification system, training pipeline, prompt manager, policy engine, telemetry collector, raw transcript store, generic event log, prompt-ingestion system, or activation service. It does not decide what an agent should do, ingest prompts, or read Hermes state or payloads.

## Documentation

- [Architecture and trust boundaries](docs/architecture.md)
- [Privacy model](docs/privacy.md)
- [Security policy](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)

MIT licensed. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
