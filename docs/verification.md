# Verification procedure

After the install steps in README.md, run from the repository root in a fresh checkout.

```sh
.venv/bin/ruff check tickbook tests scripts
.venv/bin/ruff format --check tickbook tests scripts
.venv/bin/pytest --cov=tickbook --cov-branch --cov-report=term-missing
.venv/bin/python -m pip check
.venv/bin/python -m pip_audit -r requirements-dev.txt --require-hashes --disable-pip
TMPDIR="$PWD/.scratch/build-temp" .venv/bin/python -m build --no-isolation
.venv/bin/python scripts/verify_wheel.py
```

Unit tests check invalid commands, ordering, capacity, retries and a 400-order seeded conservation workload with a generous ten-second regression ceiling. In-process HTTP tests exercise length guards, malformed input, command conflicts and cursor behavior. The integration test starts Uvicorn on an OS-assigned port, identifies the owned process, subscribes before the first mutation, compares actual SSE data with the trade response, reconnects, and replaces the process. Its six concurrent submissions use a barrier. Timing includes client overhead. The wheel check repeats the live exercise with a clean interpreter outside the checkout. Each server is terminated and waited on through its own process handle.

## Recorded authoring verification — 2026-12-28 (America/New_York)

The full quality runner passed Ruff lint and format, pytest, dependency consistency, hash-locked dependency audit, source/wheel builds, and a clean installed-wheel real runtime demonstration.

- Tests: 33 collected, 0 failures, 0 errors, 0 skipped.
- Statements: 252/281 (89.68%).
- Branches: 53/62 (85.48%).
- Combined coverage: 88.92%.
- Dependency audit: 53 distributions, 0 known findings at audit time.
- Direct actual runtime: PASS; 11 named scenario checks, reported separately from pytest cases.
- Clean installed wheel: real network/process demonstration passed from outside the source tree; temporary environment removed.
- Scoped cleanup: every recorded direct and installed-runtime cleanup condition passed.

Measurements: [quality.json](quality.json), [direct runtime](runtime.json), [installed runtime](installed-runtime.json), and [captured demonstration](demo.txt). The two runtime executions are repeated verification, not distinct feature or test-case counts. Their timings are measurements of a tiny synthetic demonstration, not throughput or scalability benchmarks.

This authoring evidence is distinct from Linux GitHub Actions. The batch release checkpoint records the matching published SHA and successful CI run. Source fingerprints cover program, tests, runtime scripts and dependency/CI configuration; report sealing happens afterward. The authoring archive hash describes the archive built during that gate, before these measured reports were sealed. CI builds the published documentation too. Dependency audit coverage does not constitute a complete native-library or infrastructure security assessment. Personal documentation review, code walkthrough and independent practice remain pending.
