# Contributing

Thank you for improving this package.

1. Open an issue for significant behavior or schema changes.
2. Create a focused branch and use synthetic test data only.
3. Write a failing test first, implement the smallest change, then refactor.
4. Preserve stdlib-only runtime operation, append-only history, fixed allowlists, count-only output, and shadow invariants.
5. Run:

```bash
python -m pytest
python -m correction_aware_learning demo
python -m compileall -q src tests
python -m build
```

Never add real prompts, user text, tool output, episode payloads, databases, fixtures containing private data, Hermes imports, generic append/list CLI commands, or activation behavior. New CLI output must be JSON and use documented error classes. Update README, architecture/privacy docs, and CHANGELOG for user-visible changes.

Pull requests should explain the threat-model impact, include tests for both accepted and rejected shapes, and remain narrowly scoped. By contributing, you agree that your work is licensed under MIT.
