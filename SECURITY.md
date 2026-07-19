# Security Policy

## Supported versions

The latest released minor version receives security fixes. This repository currently develops 0.1.x.

## Reporting a vulnerability

Please report vulnerabilities privately through the repository's GitHub Security Advisory workflow. Do not open a public issue with exploit details or include real user content, prompts, tool payloads, database files, or secrets. Include the affected version, minimal synthetic reproduction, expected safety invariant, and impact.

Maintainers will acknowledge a report as soon as practical, assess severity, coordinate a fix and disclosure, and credit reporters who request it.

## Security invariants

Reports must remain shadow-only and count-only; activation is never permitted. Stores are append-only through schema triggers. Structural capture must fail closed. Raw content must not enter storage or public output. Unknown enum, producer, command grammar, and relation shapes are rejected.

This package does not provide host isolation, database encryption, or protection from a privileged local attacker.
