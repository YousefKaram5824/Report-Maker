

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

## Report-Maker RAG upgrade — Phase 7: configurable evaluation insights (prepared)

- Defined the next implementation boundary for allowlisted metric selection and bounded trend visualization.
- Preserved aggregate-only persistence, authenticated analytics access, language-aware comparison, and the 20-run / 512 KiB history limits.
- Added the Phase 7 preparation checkpoint at `docs/phase7-configurable-evaluation-insights.md`.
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
