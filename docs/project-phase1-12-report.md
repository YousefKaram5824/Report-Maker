# HMIS JRXML Report-Maker project report: Phases 1–12

## Current position

The project now has a working offline-first RAG evaluation and quality-validation chain from catalog enrichment through CI artifact comparison. The chain covers semantic planning, bilingual evaluation, bounded history, trend analytics, quality gates, deterministic provenance, artifact verification, and aggregate comparison.

The latest focused validation run passed **39 tests**. The project compiles with Python’s standard compiler checks. The latest clean archive contains **93 files** and excludes generated Python caches and bytecode.

The project is ready for the next development stage: broader integration validation and production hardening around JasperReports, database adapters, browser behavior, and optional model services.

## Project foundation

HMIS JRXML Studio is a single-process Python standard-library application. It serves an embedded browser UI and exposes JSON routes through `hmis_jrxml_studio_5.py`. The same façade supports command-line operations.

The application remains offline-first. Core catalog indexing, report planning, JRXML generation, parsing, auditing, repair, evaluation, and quality analysis do not require external services. JasperReports, JDBC, and model-assisted planning remain optional.

The compatibility façade has been preserved throughout the work. Existing report configuration keys, route paths, and evaluator fields were extended rather than replaced.

## Phase delivery record

### Phase 1 — semantic catalog enrichment

Phase 1 added deterministic semantic metadata to normalized catalog records.

Delivered capabilities include:

- Module and entity hints for HMIS concepts.
- Semantic field roles such as patient, doctor, department, date, identifier, measure, tenant key, and transaction key.
- English and Arabic labels derived from column names and comments.
- English, Arabic, and paired-language detection.
- `_L`/`_A` and `NL`/`NA` paired-column recognition.
- Alias and synonym metadata.
- Date, measure, identifier, and tenant-key flags.
- Preservation of the original catalog row and identifiers.

The semantic layer is additive. It does not replace raw table or column names.

### Phase 2 — semantic retrieval, planning, profiles, and route coverage

Phase 2 connected the semantic catalog to retrieval and deterministic report planning.

Delivered capabilities include:

- Semantic ranking signals for roles, aliases, labels, measures, and dates.
- Better selection of doctor, department, patient, date, and other HMIS roles.
- Bilingual label propagation into plans.
- Conservative table-profile inference for module and entity identity.
- Explicit module, entity, and overall profile confidence with reasons.
- Conservative same-role identifier join hints.
- Priority for explicit foreign-key evidence over inferred joins.
- Advisory profile conflict diagnostics.
- Filtered join evidence in plan and generation responses.
- Authenticated route coverage for catalog, RAG planning, RAG generation, SQL drafting, runtime status, and RAG memory operations.
- Read-only enforcement for memory deletion and other write routes.
- Conflict-aware UI diagnostics that do not block report generation.

The SQL planner remains review-only. It does not execute generated SQL.

### Phase 3 — offline evaluation surface

Phase 3 added bounded evaluation of catalog-grounded offline plans.

Delivered capabilities include:

- Authenticated `POST /api/rag-eval`.
- A maximum of 100 submitted cases per request.
- Offline evaluation without SQL execution or external model calls.
- Precision, recall, table accuracy, table precision, and table recall metrics.
- Optional model-mode comparison when model settings are explicitly enabled.
- Authenticated `GET /api/rag-eval/corpus` for the committed bilingual corpus.
- Embedded evaluation UI with case input, metric display, failure review, and JSON summary export.

### Phase 4 — bilingual evaluation analytics

Phase 4 expanded evaluator results without breaking existing fields.

Delivered capabilities include:

- Per-case language classification for English, Arabic, and mixed requests.
- Per-case pass/fail fields.
- Summary counts for passed, failed, and error cases.
- English, Arabic, and mixed language breakdowns.
- Bilingual pass-count display in the evaluation UI.
- Preserved per-case failure review in transient evaluation responses.

The later persistence layers intentionally do not retain those per-case rows.

### Phase 5 — bounded evaluation history

Phase 5 added aggregate-only saved evaluation history.

Delivered capabilities include:

- Versioned `rag/eval_history.py` persistence.
- Atomic file replacement.
- Maximum 20 retained runs.
- Maximum 512 KiB history file size.
- Saved run name, ID, timestamp, mode, and aggregate summary only.
- No request text, report data, schema values, or per-case result rows in history.
- Authenticated history listing, saving, deletion, and two-run comparison routes.
- Read-only protection for history writes and deletion.
- UI controls for saving, refreshing, comparing, and deleting runs.

### Phase 6 — advanced evaluation analytics

Phase 6 extended saved history with trend and language-aware comparison analytics.

Delivered capabilities include:

- Authenticated `GET /api/rag-eval/analytics`.
- Retained-run count.
- Latest-run summary.
- Best-run summary.
- Bounded trend data.
- Language-aware comparison deltas for English, Arabic, and mixed buckets.
- UI display for trend information and language comparison.

All analytics are derived from already-retained aggregate history.

### Phase 7 — configurable evaluation insights

Phase 7 made trend analytics selectable and visual.

Delivered capabilities include:

- Allowlisted trend metrics: precision, recall, table accuracy, passed, failed, errors, and cases.
- Optional analytics query parameter such as `?metric=precision`.
- Additive `selectedMetric` and `series` response fields.
- Backward-compatible `runs`, `latest`, `best`, and `trend` fields.
- Dependency-free SVG trend visualization.
- Escaped tabular fallback for accessibility and environments without chart rendering support.
- Regression tests for metric selection, invalid metrics, series output, and UI controls.

### Phase 8 — evaluation quality gates

Phase 8 added deterministic quality-gate interpretation.

Delivered capabilities include:

- New `rag/eval_quality.py` module.
- Allowlisted aggregate thresholds for precision, recall, table accuracy, passed cases, and case counts.
- Optional comparison against a retained baseline run.
- Regression detection when current metrics fall below baseline values.
- Authenticated `POST /api/rag-eval/quality-gates`.
- UI controls for baseline selection and precision/recall thresholds.
- Pass/fail and regression display in the evaluation panel.
- Aggregate-only quality-gate JSON export.

The quality-gate path does not modify saved history.

### Phase 9 — CI quality validation

Phase 9 made quality gates usable from the command line.

Delivered capabilities include:

- Repeatable `--rag-quality-threshold METRIC=VALUE` CLI options.
- `--rag-quality-json-out FILE` aggregate-only artifact output.
- Deterministic threshold ordering.
- Aggregate-only JSON projection.
- Exit status `0` when quality gates pass.
- Exit status `3` when quality gates fail.
- Existing argparse error status for malformed invocation or invalid thresholds.
- CLI regression coverage for passing gates, failing gates, threshold bounds, artifact output, and privacy.

The original `--rag-eval FILE` output remains available when no quality thresholds are supplied.

### Phase 10 — reproducible evaluation provenance

Phase 10 added deterministic identity metadata to Phase 9 artifacts.

Quality artifacts now include:

- Provenance contract version.
- Evaluation corpus basename.
- SHA-256 digest of the original corpus bytes.
- Corpus case count.
- Sorted threshold policy.

Absolute paths and corpus contents are excluded. The digest changes when the input bytes change. Identical input bytes and thresholds produce identical provenance metadata.

### Phase 11 — quality-artifact verification

Phase 11 added offline validation of Phase 10 artifacts.

Delivered capabilities include:

- `--rag-quality-verify FILE` CLI mode.
- Contract-version validation.
- Corpus basename validation.
- Corpus SHA-256 recomputation.
- Case-count validation.
- Optional threshold-policy validation.
- Deterministic verification JSON output.
- Exit status `0` for a matching artifact.
- Exit status `4` for corpus, contract, case-count, or policy drift.
- Existing argparse error behavior for malformed or unreadable inputs.

Verification reads local files only. It does not write project state or recover case-level data.

### Phase 12 — quality-artifact comparison

Phase 12 added offline comparison of two aggregate quality artifacts.

Delivered capabilities include:

- `--rag-quality-compare LEFT RIGHT` CLI mode.
- Metric deltas for precision, recall, table accuracy, passed, failed, and errors.
- Corpus digest compatibility checks.
- Contract-version compatibility checks.
- Threshold-policy compatibility checks.
- Regression classification for lower quality metrics.
- Exit status `0` for compatible, non-regressed artifacts.
- Exit status `5` for regression or incompatibility.
- Aggregate-only comparison output.

Comparison does not require the original corpus files. It compares recorded metadata and retained aggregate summaries only.

## Supporting work outside the numbered evaluation phases

The project also contains supporting RAG memory and authoring features developed alongside the numbered evaluation phases.

The value-free RAG mapping memory stores normalized request terms and selected catalog identifiers after qualifying report creation. It supports retrieval boosts, listing, deletion, atomic writes, and read-only enforcement. It does not store full requests or report data values.

The wider application continues to provide JRXML parsing, generation, auditing, repair, SQL linting, project history, queue processing, glossary management, parameter dictionaries, fragments, preview paths, batch migration, and runtime detection.

## Current API and CLI surface

The RAG-related authenticated routes now include:

- `POST /api/rag-plan`
- `POST /api/rag-generate`
- `POST /api/rag-eval`
- `GET /api/rag-eval/corpus`
- `GET /api/rag-eval/history`
- `POST /api/rag-eval/history`
- `POST /api/rag-eval/history/delete`
- `POST /api/rag-eval/compare`
- `GET /api/rag-eval/analytics`
- `POST /api/rag-eval/quality-gates`
- `GET /api/rag-memory`
- `POST /api/rag-memory/delete`

The Phase 9–12 CLI quality workflow is:

1. Run `--rag-eval FILE` for offline evaluation.
2. Add one or more `--rag-quality-threshold METRIC=VALUE` options for quality gates.
3. Use `--rag-quality-json-out FILE` to save an aggregate artifact.
4. Use `--rag-quality-verify ARTIFACT --rag-eval CORPUS` to verify the artifact against the corpus.
5. Use `--rag-quality-compare LEFT RIGHT` to compare two artifacts.

## Security and privacy decisions

The project preserves these rules across all phases:

- Generated SQL is never executed implicitly.
- New plans select only catalog-backed identifiers.
- Tables exposing `HSCD` require the tenant predicate.
- Authentication is applied before protected route dispatch.
- Read-only mode blocks writes, Java execution, database access, and history mutation.
- RAG history stores aggregate summaries only.
- Quality artifacts exclude request text and per-case result rows.
- Provenance uses a basename and digest, not an absolute path or corpus copy.
- Model calls are opt-in and do not receive credentials, JDBC URLs, query results, or sample rows.
- Project, sample, queue, and fragment paths remain inside configured directories.
- UI insertion uses escaping for run names, request review text, diagnostics, and artifact-derived labels.

## Validation record

The latest focused suite passed **39 tests** across:

- Semantic catalog and retrieval behavior.
- Profile-aware planning and conservative joins.
- Authenticated route coverage.
- Memory controls and read-only enforcement.
- Offline evaluation metrics.
- Aggregate history persistence and bounds.
- Trend analytics and language-aware comparison.
- Configurable metric selection and trend UI.
- Quality gates and baseline regression detection.
- CLI threshold parsing and quality artifacts.
- Deterministic provenance.
- Offline artifact verification.
- Aggregate artifact comparison.

Python compilation passed for the edited application, RAG modules, UI module, and focused tests.

The latest archive verification found **93 files** and **471,080 bytes**. Generated caches and bytecode were excluded.

The test suite intentionally prints a traceback for the existing oversized evaluation request rejection test. That request is rejected as designed, and the test suite still passes.

## Remaining work

### Priority 1 — validate optional JasperReports runtime behavior (partially validated)

Runtime probes were completed with JasperReports 6.20.6, 7.0.0, and 7.1.1 in an isolated temporary Maven harness. The 6.20.6 Credit List JRXML compiled and rendered English/Arabic PDF, no-data output, a 150-row six-page PDF, and a ZIP-valid XLSX export. Arabic glyph rendering was visually checked using a temporary DejaVu Sans font-extension JAR. These results are test-fixture-specific; the project does not bundle JasperReports or fonts.

Priority 1 is **not complete**. The app's compile/preview path now removes JasperReports' duplicate generated group-count declarations from a temporary compile copy; generated `build_jrxml` output and the count expressions remain unchanged. A grouped fixture compiled and rendered through the app on 6.20.6. The untouched `DEFAULT_CONFIG` still encounters separate compile issues (`V_KPI_SUM_ROW_NUM` and the default Windows logo path expression). Legacy JRXML is rejected by JasperReports 7.0.0 and 7.1.1 as expected for the v7 format break; a Studio 7-converted template has not been positively compiled or rendered. Exact minor-version coverage and production-font behavior also remain unverified. The audit counts target incompatibilities as visible warnings without changing generated JRXML.

See [JasperReports runtime validation](jasperreports-runtime-validation.md) for environment, evidence, compatibility sources, and remaining work. The remaining validation includes fixing the separate `DEFAULT_CONFIG` issues, testing a Studio 7-converted template, and verifying production fonts before closing this priority.

### Priority 2 — validate JDBC and database policy paths

Database adapters remain separate from review-only SQL planning. They need environment-backed validation with a safe test database or approved JDBC fixture.

Remaining checks include:

- Schema introspection.
- Sample-row retrieval.
- Parameter binding through the helper protocol.
- Driver allowlisting.
- Tenant predicate enforcement.
- Loopback, HTTPS, and LAN override behavior.
- Credential handling and audit-log redaction.

### Priority 3 — perform browser-level UI validation

The embedded UI has string-level regression coverage, but a real browser pass is still needed for:

- Evaluation corpus loading.
- Evaluation execution and failure review.
- History save, compare, delete, and read-only behavior.
- Trend metric changes and SVG/table fallback.
- Quality-gate threshold entry and baseline selection.
- Artifact export.
- Arabic and mixed-language rendering.
- Responsive layout and keyboard accessibility.

### Priority 4 — run the broader legacy regression suite

The focused RAG suite is green. The complete historical suite has known baseline and archive limitations documented in the project. The next step is to run the broader suite in an environment with the expected test dependencies, classify failures, and separate genuine regressions from historical fixture failures.

### Priority 5 — add release automation around the new CLI contracts

The CLI quality chain is ready for integration into a CI pipeline. Remaining release work includes:

- Add a checked-in example quality policy file or shell wrapper.
- Add CI jobs for evaluation, verification, and comparison.
- Store aggregate artifacts as build outputs.
- Define how corpus updates intentionally change the expected digest.
- Document exit statuses in the main README.

### Priority 6 — improve evaluation coverage and corpus governance

The committed bilingual corpus remains a small deterministic fixture. Further work should add reviewed cases for:

- More HMIS modules.
- Ambiguous joins.
- Missing Arabic labels.
- Date ranges and measures.
- Tenant-sensitive tables.
- Profile conflicts.
- Expected unresolved terms.

Each new case should retain expected tables and columns without placing private production data in the repository.

### Priority 7 — decide whether to continue with Phase 13

Possible Phase 13 directions are:

- A checked-in quality-policy file with schema validation.
- CI artifact retention guidance.
- A browser UI for artifact verification and comparison.
- More detailed, still aggregate-only language and module scorecards.
- Release packaging and version reporting.

These are planning options. They are not implemented in the current archive.

## Files documenting the current state

- `docs/ARCHITECTURE.md` — file-by-file architecture and route inventory.
- `CHANGELOG.md` — phase history.
- `docs/phase1-semantic-catalog.md` — Phase 1 checkpoint.
- `docs/phase2-semantic-resolution.md` — Phase 2 checkpoint.
- `docs/phase3-rag-evaluation.md` — Phase 3 checkpoint.
- `docs/phase4-evaluation-analytics.md` — Phase 4 checkpoint.
- `docs/phase5-evaluation-history.md` — Phase 5 checkpoint.
- `docs/phase6-advanced-evaluation-analytics.md` — Phase 6 checkpoint.
- `docs/phase7-configurable-evaluation-insights.md` — Phase 7 checkpoint.
- `docs/phase8-evaluation-quality-gates.md` — Phase 8 checkpoint.
- `docs/phase9-ci-quality-validation.md` — Phase 9 checkpoint.
- `docs/phase10-reproducible-evaluation-provenance.md` — Phase 10 checkpoint.
- `docs/phase11-quality-artifact-verification.md` — Phase 11 checkpoint.
- `docs/phase12-quality-artifact-comparison.md` — Phase 12 checkpoint.
