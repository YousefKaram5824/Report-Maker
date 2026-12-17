## JasperReports compile path — group counter collision fix

- Added a conservative compile/preview-only JRXML preparation step that removes generated explicit `<groupName>_COUNT` declarations matching JasperReports' built-in counters while retaining the counter references.
- Applied the same preparation to optional runtime compilation and PDF preview; `build_jrxml` output remains unchanged.
- Added standard-library regression coverage for nested group counters, idempotency, and output preservation. The adjusted grouped fixture compiled and rendered through the app on JasperReports 6.20.6; separate `DEFAULT_CONFIG` expression/path issues remain documented.

## JasperReports runtime validation — Priority 1 (partial)

- Recorded isolated runtime results for JasperReports 6.20.6 PDF preview/rendering, Arabic/font behavior, no-data output, pagination, and XLSX export, plus legacy JRXML rejection on 7.0.0 and 7.1.1.
- Documented the group counter collision (subsequently fixed in the compile/preview path) and the untested JasperReports Studio 7-converted JRXML path; Priority 1 remains open.
- Corrected audit reporting so target compatibility issues are counted as warnings while overall audit success continues to depend on errors; generated JRXML output remains unchanged.
- Added regression coverage for warning totals and overall-pass semantics; details and evidence are in `docs/jasperreports-runtime-validation.md`.

## Workspace clear — JasperReports PDF preview cleanup

- Extend the existing Clear Workspace action to remove both rendered English and Arabic JasperReports PDF previews, clear preview status and warnings, close the warning details, and restore preview controls to their defaults.
- Invalidate in-flight PDF preview requests on empty-workspace rendering so stale responses cannot repopulate cleared preview frames.
- Add standard-library regression tests for cleanup and stale-response guards.

## JRXML upload layout — bilingual physical-column pairing

- Merge English and Arabic detail expressions rendered at the same x-position and width into one physical column, preserve the explicit Arabic field counterpart, retain the row-number cell, and order parsed columns by source x-position.
- Classify negated English-language header branches as Arabic; preserve neutral row-number symbols such as `#` in both header variants and exclude symbol-only labels from untranslated-text audit warnings.
- Add standard-library regressions for paired patient/nationality fields, source order, row-number retention, and neutral-symbol auditing.



## JRXML upload parsing — bilingual title and label recovery

- Recover literal Java-string text-field expressions for report titles and column headers in addition to static-text elements; do not evaluate arbitrary JRXML expressions.
- Read title candidates from title and page-header bands and associate bilingual column headers with all matching rendered cells.
- Add a conservative Arabic label fallback for the well-known `USER_ID` parameter; unknown missing translations remain visible for manual/glossary correction.
- Add a standard-library regression test for bilingual titles, text-field column headers, and `USER_ID` labels.

## Report-Maker RAG upgrade — Phase 2: semantic retrieval and plan resolution

- Integrated Phase 1 semantic catalog metadata into offline retrieval as additive ranking signals for roles, aliases, measures, and dates.
- Made deterministic plan selection prefer semantic doctor, department, and patient roles and consume semantic English/Arabic labels before existing comment and glossary fallbacks.
- Preserved catalog identifiers, `ReportPlan` keys, SQL review-only behavior, and existing suggestion thresholds.
- Added five focused `unittest` regression checks for semantic ranking, measure/date signals, role selection, bilingual label propagation, missing-Arabic behavior, and additive metadata.
- Corrected semantic Arabic labels to remain empty when no Arabic source is present; glossary and paired-column resolution remain explicit fallbacks.
- Added `rag/profile.py` for stable table profiles and conservative same-role identifier join hints.
- Integrated semantic profile hints into catalog-grounded SQL drafting after explicit foreign-key hints and before shared-key fallback; HSCD-only joins remain weak.
- Added explicit module, entity, and overall profile confidence metadata with confidence reasons.
- Extended `/api/rag-plan` with additive profile, semantic join hint, join note, and join evidence fields.
- Formalized explicit module/entity vocabularies in semantic enrichment.
- Added authenticated handler-level `/api/rag-plan` assertions; all eleven focused Phase 2 tests pass.
- Added advisory `profileConflicts` diagnostics for tables with multiple inferred modules or entities.
- Extended profile/join evidence to `/api/rag-generate` and added authenticated generation assertions; all thirteen focused Phase 2 tests pass.
- Added a conflict-aware RAG review diagnostics panel that safely renders advisory profile conflicts and filtered join evidence without blocking report creation.
- Added authenticated `/api/catalog` success and missing-bearer rejection coverage; the semantic/profile focused suite now passes fifteen tests.
- Added authenticated `/api/sql-draft` POST and `/api/runtime` GET coverage, including catalog-grounded SQL and runtime security metadata; the focused suite now passes seventeen tests.
- Added authenticated `/api/rag-memory` GET coverage for the value-free empty mapping contract; the focused suite now passes eighteen tests.
- Added authenticated `/api/rag-memory/delete` success coverage and read-only `403` enforcement coverage; the focused suite now passes nineteen tests.

## Report-Maker RAG upgrade — Phase 3: offline evaluation surface

- Added authenticated `POST /api/rag-eval` for bounded, deterministic evaluation of catalog-grounded offline plans.
- Kept model-assisted evaluation out of the API route; no SQL execution, memory writes, or external model calls are introduced.
- Added a 100-case request bound and dedicated evaluator regression tests for precision, recall, table accuracy, empty cases, and separate offline/model summaries.
- Added an embedded offline evaluation panel with JSON case input, aggregate metrics, and escaped per-case failure review.
- Added authenticated `GET /api/rag-eval/corpus` for the committed 15-case bilingual corpus and client-side JSON export of the latest evaluation summary.

## Report-Maker RAG upgrade — Phase 4: evaluation analytics

- Added additive per-case `language` and `passed` fields to offline and optional model evaluation results.
- Added summary `passed`, `failed`, `errors`, and `languageBreakdown` metrics for English, Arabic, and mixed requests.
- Updated the embedded evaluation panel to display bilingual pass counts while preserving existing aggregate metrics and failure review.
- Added the Phase 4 checkpoint at `docs/phase4-evaluation-analytics.md`.

## Report-Maker RAG upgrade — Phase 5: bounded evaluation history

- Added aggregate-only `rag/eval_history.py` persistence with atomic replacement, 20-run retention, and a 512 KiB cap.
- Added authenticated history list/save/delete and two-run comparison routes.
- Added UI controls to save the last evaluation, refresh history, delete saved runs, and compare exactly two runs.
- Per-case requests and evaluator result rows are not persisted in history.
- Added the Phase 5 checkpoint at `docs/phase5-evaluation-history.md`.

## Report-Maker RAG upgrade — Phase 6: advanced evaluation analytics

- Added retained-run trend analytics with latest and best-run summaries.
- Added language-aware comparison deltas for English, Arabic, and mixed evaluation buckets.
- Added UI controls for trend analytics and language comparison display.
- Added the Phase 6 checkpoint at `docs/phase6-advanced-evaluation-analytics.md`.

## Report-Maker RAG upgrade — Phase 7: configurable evaluation insights

- Added allowlisted `metric` selection to authenticated evaluation analytics with additive `selectedMetric` and `series` fields.
- Added a no-dependency SVG trend visualization and escaped tabular fallback to the evaluation UI.
- Added regression coverage for metric selection, invalid metrics, additive series output, and UI controls.
- Preserved aggregate-only persistence, authenticated analytics access, language-aware comparison, and the 20-run / 512 KiB history limits.
- Added the Phase 7 checkpoint at `docs/phase7-configurable-evaluation-insights.md`.

## Report-Maker RAG upgrade — Phase 8: evaluation quality gates

- Added bounded aggregate quality gates in `rag/eval_quality.py` for precision, recall, table accuracy, and passed/case counts.
- Added authenticated `POST /api/rag-eval/quality-gates` with optional retained-run baseline regression detection.
- Added UI baseline selection, threshold controls, pass/fail rendering, and aggregate-only JSON export.
- Added regression coverage for thresholds, invalid metrics, privacy, baseline regression, and UI controls.
- Preserved authenticated access, read-only policy, language-aware analytics, and the 20-run / 512 KiB history limits.
- Added the Phase 8 checkpoint at `docs/phase8-evaluation-quality-gates.md`.

## Report-Maker RAG upgrade — Phase 9: CI quality validation

- Added repeatable `--rag-quality-threshold METRIC=VALUE` options to the existing `--rag-eval` CLI mode.
- Added aggregate-only `--rag-quality-json-out FILE` artifacts with deterministic JSON ordering.
- Added quality-gate exit status `3`, while malformed CLI input continues to use argparse's error status.
- Added CLI regression coverage for passing gates, failing gates, threshold bounds, and privacy.
- Preserved offline-first behavior, aggregate-only output, existing CLI/API compatibility, and all Phase 8 security and retention limits.
- Added the Phase 9 checkpoint at `docs/phase9-ci-quality-validation.md`.

## Report-Maker RAG upgrade — Phase 10: reproducible evaluation provenance

- Added deterministic corpus SHA-256, basename-only input identity, case count, contract version, and sorted threshold metadata to CLI quality artifacts.
- Added digest-sensitivity and privacy regression coverage while preserving Phase 9 exit statuses and aggregate-only output.
- Added the Phase 10 checkpoint at `docs/phase10-reproducible-evaluation-provenance.md`.

## Report-Maker RAG upgrade — Phase 11: quality-artifact verification

- Added `--rag-quality-verify FILE` for offline verification against a supplied `--rag-eval` corpus.
- Added contract, basename, corpus digest, case-count, and optional threshold-policy checks.
- Added quality-artifact drift exit status `4` while preserving existing Phase 9 statuses.
- Added successful-verification and corpus-drift regression coverage.
- Preserved aggregate-only artifacts, offline-first behavior, existing CLI compatibility, and no-write verification.
- Added the Phase 11 checkpoint at `docs/phase11-quality-artifact-verification.md`.

## Report-Maker RAG upgrade — Phase 12: quality-artifact comparison

- Added `--rag-quality-compare LEFT RIGHT` for deterministic aggregate artifact comparison.
- Added metric deltas, corpus/contract/threshold compatibility checks, and regression status `5`.
- Added privacy and comparison regression coverage while preserving all prior CLI statuses and artifact fields.
- Added the Phase 12 checkpoint at `docs/phase12-quality-artifact-comparison.md`.
- Added the Phase 3 checkpoint at `docs/phase3-rag-evaluation.md`.
- Added the Phase 2 checkpoint at `docs/phase2-semantic-resolution.md`.

## Report-Maker RAG upgrade — Phase 4.1: mapping memory foundation

- Added `hmis_jrxml_studio/rag/memory.py` and initialized `studio_data/rag_memory.json` with an empty versioned mapping list. After an edited plan successfully creates JRXML, the protected RAG generation route stores normalized request terms and selected catalog `TABLE.COLUMN` identifiers. It stores no complete request or report data values. Writes use an atomic replacement; the file is restricted to owner read/write permissions where supported.
- The memory records only whitelisted report-intent vocabulary or tokens also present in the selected catalog field metadata. Numeric-only tokens, common stop words, and terms outside this vocabulary are excluded. The plan must resolve to catalog-backed selections.
- Retrieval accepts learned mappings as a capped ranking boost. With an absent or empty memory file, existing BM25 behavior is unchanged. The UI reports how many mappings were learned after a successful report creation.
- The file is stored in the default `studio_data/` directory or under the configured `--work-dir`. No new endpoint was added; learning uses the existing security-gated `/api/rag-generate` route, which is blocked in read-only mode.
- This is a partial Phase 4 delivery. UI review/deletion of mappings, `--rag-eval FILE`, evaluation metrics, and the 15-request English/Arabic corpus remain unimplemented. No tests or browser checks were run; only `python -m py_compile` over edited Python files is permitted.

## Continuation delivery — 2026-12-14

- Added learned RAG mapping view and deletion controls in the web UI.
- Added authenticated `/api/rag-memory` and `/api/rag-memory/delete` endpoints.
- Added `--rag-eval FILE` with offline metrics and optional model-mode comparison.
- Added the editable bilingual example corpus at `examples/rag_eval_15.json`.
- Added value-free mapping deletion support with atomic persistence.
- Python compilation and CLI smoke checks pass.
- The full existing regression suite runs after installing pytest but currently reports 22 failures in the supplied Phase 1–2 baseline/archive; those failures are recorded rather than claimed as fixed.
- JasperReports external runtime compilation remains unavailable unless a compatible JDK and JasperReports installation are supplied.
