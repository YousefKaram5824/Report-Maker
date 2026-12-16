# Code quality and test coverage audit

## Audit scope

This audit covers the current `Report-Maker` project directory and the latest clean archive at `Report-Maker-latest.zip`. It evaluates Python compilation, focused RAG and Phase 1–12 tests, broader legacy tests, test coverage visibility, route and security coverage, persistence hygiene, documentation consistency, and archive contents.

The audit was performed against the current project state after Phase 12.

## Executive result

The current RAG and evaluation feature line is internally consistent. The focused Phase 2–12 suite passed **39 of 39 tests**. Python compilation passed for **42 Python files**.

The broader discovered suite is not green. It ran **116 tests** and produced **103 passes, 13 failures, and 3 errors**. One error is caused by a missing historical `hmis_jrxml_studio_4.py` implementation. Two errors and several failures come from older runtime, database-policy, audit-default, and documentation expectations that no longer match the current Version 5 and Phase 1–12 behavior.

The archive is hygienic. It contains **94 entries**, has no duplicate entries, and contains no `__pycache__`, `.pyc`, or `.pytest_cache` files. The working tree did generate local caches during testing; those are runtime artifacts and were not included in the archive.

A numeric line-coverage percentage could not be produced because the `coverage` package is not installed in the audit environment. The test suite provides behavioral coverage, but branch and line coverage remain unmeasured.

## Validation commands and results

### Focused feature suite

```text
python3 -m unittest -q \
  tests/test_rag_profile_phase2.py \
  tests/test_rag_semantic_phase2.py \
  tests/test_rag_phase3.py \
  tests/test_rag_phase4.py
```

Result: **39 tests passed**. The suite prints an expected traceback for the oversized `/api/rag-eval` rejection test. The request is rejected with the intended client error, and the test passes.

### Broader discovered suite

```text
python3 -m unittest discover -s tests -p 'test*.py' -q
```

Result: **116 tests discovered; 103 passed, 13 failed, 3 errors**.

The failures are listed below. They are not hidden by the focused suite.

### Compilation

```text
python3 -m py_compile <all 42 Python files>
```

Result: compilation passed for all 42 files.

### Archive hygiene

The latest archive contains 94 entries. Duplicate-entry and forbidden-artifact checks passed. No generated Python bytecode or test cache is packaged.

## Observed findings

### High priority: the complete regression suite is not release-green

The broader suite has 13 failures and 3 errors. This prevents a claim that the complete historical compatibility surface is fully validated.

The affected areas are:

- Missing Version 4 façade required by `tests/test_studio.py`.
- Runtime response fixtures that omit `report_queue`.
- Legacy database-policy response wording.
- Cleartext HTTP warning expectation.
- Empty RAG context error status.
- Default audit behavior for row numbering.
- CLI documentation coverage for four new quality options.
- Several Version 5 audit and sample-data expectations.

Recommended action: classify each failure as either a stale test expectation or a real compatibility defect. Update tests only when the current behavior is intentional and documented. Fix implementation behavior when the failure represents a supported public contract.

### High priority: external runtime and browser behavior remain unverified

The tests do not validate a real JasperReports compilation or PDF rendering environment. They also do not provide a browser-level pass for the embedded UI.

Remaining validation includes:

- JDK and JasperReports compilation.
- PDF rendering and bilingual Arabic output.
- Preview behavior and page breaks.
- JDBC integration and bind handling.
- Browser interaction for evaluation, history, trend analytics, quality gates, verification, and comparison.
- Keyboard accessibility and responsive layout.

These are environment-dependent gaps rather than syntax failures.

### Medium priority: runtime endpoint assumes fully initialized server components

`GET /api/runtime` calls `self.server.report_queue.counts()` and `self.server.project_store.recover_autosave()` without fallback checks. The broader suite exposed this through lightweight fake servers that omit those components.

Observed errors:

- `AttributeError: '_FakeServer' object has no attribute 'report_queue'`
- `AttributeError: 'Server' object has no attribute 'report_queue'`

If production startup always initializes both components, this is a test-fixture compatibility issue. The route would still be more robust if it returned empty queue/autosave data when an optional component is absent.

Recommended action: either harden the route with safe defaults or make the handler contract explicit and update test harnesses accordingly.

### Medium priority: error handling produces noisy logs for expected invalid requests

The oversized evaluation test prints an `Invalid request` traceback because the generic `ValueError` handler logs the exception. The HTTP response is correct, and the focused test passes.

Recommended action: log expected bounded-input rejections at info or warning level without a traceback. Reserve exception traces for unexpected server faults.

### Medium priority: README CLI documentation is behind the implemented CLI

The legacy documentation test reports that `README.md` does not mention these implemented flags:

- `--rag-quality-threshold`
- `--rag-quality-json-out`
- `--rag-quality-verify`
- `--rag-quality-compare`

The phase checkpoint documents describe these features, but the primary README does not. This is documentation drift and is directly actionable.

Recommended action: add a concise Phase 9–12 CLI section to the root README, including exit statuses `3`, `4`, and `5`.

### Medium priority: historical Version 4 test dependency is absent

`tests/test_studio.py` imports `hmis_jrxml_studio_4.py`, which is not present in the current project. The import error is deterministic and unrelated to the Phase 1–12 implementation.

Recommended action: either restore the historical compatibility façade if Version 4 support remains a requirement, or mark the test as an archived fixture and exclude it from the supported current-suite command.

### Medium priority: older audit and default expectations need contract review

The broader suite reports failures for:

- `test_row_num_currently_audits_without_a_declared_field`
- `test_audit_has_rule_metadata_and_external_override`
- `test_section1_each_fix_on_default_is_well_formed_and_audited`
- `test_section3_generic_rules_and_severity_policy`
- `test_sample_data_report_name_is_sandboxed`
- `test_empty_context_is_a_clean_client_error_not_a_server_traceback`

These failures touch public behavior rather than only test plumbing. Each should be reviewed against the current Spec v9 audit rules, current error contract, and current sample-data security policy.

The empty-context test is especially important because it observes HTTP status `500` where the test expects `400`. If empty RAG context is a user-input error, the handler should consistently return a client error and avoid a server traceback.

### Low priority: static quality tooling is incomplete

Compilation is clean, but no numeric branch or line coverage report is currently available. The standard-library codebase also has no enforced linter, formatter, type checker, dependency scanner, or complexity threshold in the repository.

The source contains several intentional bare `pass` statements in exception handling and optional integrations. These are not automatically defects, but they should be reviewed because silent exception handling can hide runtime problems.

Recommended action:

1. Add `coverage` to the development test environment or CI.
2. Establish minimum coverage targets for RAG, security, route dispatch, and persistence modules.
3. Add a standard linter and run it in CI.
4. Review silent exception handlers and add context where failures affect user-visible behavior.

## Test coverage assessment

### Strongly covered areas

The focused suite provides good behavioral coverage for the Phase 2–12 RAG path:

- Semantic ranking and bilingual labels.
- Profile grouping and conservative joins.
- Profile conflicts and join evidence.
- Authenticated catalog, planning, generation, SQL-draft, runtime, and memory routes.
- Read-only memory and history enforcement.
- Evaluation metrics and language breakdowns.
- Aggregate-only history persistence and retention bounds.
- Trend analytics and metric selection.
- Quality gates and baseline regression detection.
- CLI thresholds and exit status `3`.
- Deterministic provenance.
- Artifact verification and drift status `4`.
- Artifact comparison and regression status `5`.

The test suite contains 10 test modules and 165 `assertEqual` calls. It contains explicit assertions for authentication, read-only mode, route status, history, quality, verification, and comparison behavior.

### Partially covered areas

The following areas have unit or handler-level checks but lack full integration validation:

- Embedded UI behavior is checked mainly through HTML/JavaScript string assertions.
- Runtime and database routes are tested with fake servers rather than a complete initialized server in every case.
- CLI quality workflows use subprocess tests, but there is no CI job configuration in the repository.
- Persistence tests use temporary directories but do not exercise crash recovery during atomic replacement.
- Model-assisted planning is not tested against a live OpenAI-compatible endpoint.

### Weakly covered or unmeasured areas

- No numeric line or branch coverage report is available because the `coverage` package is absent.
- No browser automation suite is present.
- No JasperReports compile/render integration suite is present.
- No live JDBC integration suite is present.
- No mutation testing or property-based testing is present.
- No stress test covers concurrent history writes, queue load, or large catalog inputs.
- No fuzz testing covers malformed JRXML, SQL, JSON, CSV, XLSX, or fragment payloads.

## Security and privacy audit

The reviewed design has strong explicit boundaries for the new evaluation workflow.

Generated SQL remains review-only. Authentication is applied before protected route dispatch. Read-only mode blocks the documented write and runtime operations. Evaluation history persists aggregate summaries and excludes per-case rows. Quality artifacts include a corpus digest and basename, not corpus contents or absolute paths. Verification and comparison are local read-only operations.

The main remaining security validation work is environment-backed testing of JDBC credentials, TLS, LAN binding, Java helper protocols, audit-log redaction, and browser session behavior. These areas should be tested before production deployment.

## Code-quality observations

The compatibility façade remains large, with most application logic still concentrated in `hmis_jrxml_studio_5.py`. The package extraction pattern is working for RAG, security, persistence, and authoring modules, but future changes should continue moving reusable logic into package modules.

The embedded UI is also large because HTML, CSS, and JavaScript are stored in one Python string. This preserves the standard-library deployment shape, but it makes browser-level testing and front-end static analysis harder.

The Phase 9–12 evaluation helpers are comparatively well bounded. They use allowlists, aggregate projections, deterministic ordering, and explicit status codes. The helper API is suitable for further unit testing without starting the server.

## Recommended remediation order

1. Decide the supported test baseline and resolve or quarantine the missing Version 4 test dependency.
2. Review the 12 remaining behavior failures and fix the supported public contracts, starting with empty-context status and runtime route initialization.
3. Update `README.md` with all Phase 9–12 CLI flags and exit statuses.
4. Install coverage tooling in CI and publish module-level line and branch coverage.
5. Add browser smoke tests for the evaluation and quality-artifact UI.
6. Validate JasperReports compilation and PDF rendering with a supported runtime.
7. Validate JDBC policy and helper behavior with a safe integration fixture.
8. Add fuzz and stress tests for input parsers, persistence bounds, concurrent writes, and large catalogs.
9. Reduce silent exception handling where it can hide user-visible failures.

## Audit conclusion

The Phase 1–12 RAG evaluation and quality-validation implementation is coherent and passes its dedicated 39-test suite. The current archive is syntactically clean and packaged without generated artifacts.

The project should not yet be described as fully regression-green because the broad suite has 13 failures and 3 errors, coverage percentages are unavailable, and external JasperReports, JDBC, and browser validation remain outstanding. The highest-value next step is to resolve the legacy-suite contract split, then add automated coverage measurement and environment-backed integration tests.
