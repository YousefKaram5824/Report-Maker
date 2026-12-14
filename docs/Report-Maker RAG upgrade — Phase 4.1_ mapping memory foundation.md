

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
