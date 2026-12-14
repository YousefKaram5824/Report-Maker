

## Report-Maker RAG upgrade — Phase 4.1: mapping memory foundation

- Added `hmis_jrxml_studio/rag/memory.py` and initialized `studio_data/rag_memory.json` with an empty versioned mapping list. After an edited plan successfully creates JRXML, the protected RAG generation route stores normalized request terms and selected catalog `TABLE.COLUMN` identifiers. It stores no complete request or report data values. Writes use an atomic replacement; the file is restricted to owner read/write permissions where supported.
- The memory records only whitelisted report-intent vocabulary or tokens also present in the selected catalog field metadata. Numeric-only tokens, common stop words, and terms outside this vocabulary are excluded. The plan must resolve to catalog-backed selections.
- Retrieval accepts learned mappings as a capped ranking boost. With an absent or empty memory file, existing BM25 behavior is unchanged. The UI reports how many mappings were learned after a successful report creation.
- The file is stored in the default `studio_data/` directory or under the configured `--work-dir`. No new endpoint was added; learning uses the existing security-gated `/api/rag-generate` route, which is blocked in read-only mode.
- This is a partial Phase 4 delivery. UI review/deletion of mappings, `--rag-eval FILE`, evaluation metrics, and the 15-request English/Arabic corpus remain unimplemented. No tests or browser checks were run; only `python -m py_compile` over edited Python files is permitted.
