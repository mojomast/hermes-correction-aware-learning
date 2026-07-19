# Privacy model

The package practices data minimization rather than redaction after collection.

## Accepted data

- opaque trace, session, event, relation, episode, and tool-call identifiers;
- fixed enum/allowlist values;
- finite timestamps, confidence, and recurrence counts;
- optional `sha256:<64 lowercase hex>` evidence digests.

Identifiers should be random or pseudonymous and must not embed names, prompts, paths, emails, or message text.

## Explicitly excluded

Raw user text, prompts, model responses, shell output, pytest output, environment values, arbitrary tool payloads, and raw episode objects are not schema fields. `capture-pytest` inspects a narrow command/result shape but persists only its deterministic structural classification. `EpisodeFact` must be caller-supplied, frozen, and allowlisted; contrastive evaluation never fetches source episodes.

## Output boundary

The public recurrence projection and CLI emit aggregate counts and fixed safety flags. They omit lessons, taxonomy labels, all store identifiers, digests, command strings, and payloads. The deterministic demo places canaries in ignored inputs and verifies none appear in its result.

## Threat model and limitations

This design reduces accidental disclosure through the package API and reports. It does not protect a database from an attacker or administrator with filesystem access, prevent a caller from encoding sensitive data in an otherwise valid opaque identifier, encrypt data at rest, or sanitize external logging around the process. Deployers should apply filesystem permissions, retention limits, encrypted volumes where needed, and avoid logging stdin.

Report counts may themselves be sensitive in very small populations. Restrict report access or aggregate across a suitable window when that matters.
