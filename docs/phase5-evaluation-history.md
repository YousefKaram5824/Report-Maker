# Phase 5 evaluation history checkpoint

## Scope

Phase 5 adds bounded, aggregate-only persistence for evaluation runs. It supports saving named evaluation summaries and comparing two runs without retaining request text, per-case results, report data, or schema values.

## Changes

- Added `rag/eval_history.py` with versioned atomic persistence.
- History is limited to 20 runs and 512 KiB.
- Each stored run contains only an ID, short name, timestamp, mode, and aggregate summary metrics.
- Added authenticated routes:
  - `GET /api/rag-eval/history`
  - `POST /api/rag-eval/history`
  - `POST /api/rag-eval/history/delete`
  - `POST /api/rag-eval/compare`
- Read-only mode blocks history writes and deletion while allowing listing and comparison.
- The UI can save the last evaluation run, list stored runs, delete a run, and compare exactly two selected runs.

## Security and compatibility

History is stored under the configured work directory as `rag_eval_history.json`, with owner-only permissions where supported and atomic replacement. The persistence layer intentionally drops the evaluator's per-case `results` array and retains only bounded aggregate fields. Existing evaluation API fields and offline behavior remain unchanged.

## Validation

Focused tests cover aggregate-only persistence, 20-run retention, comparison deltas, authenticated history save/list behavior, and the existing semantic/profile/evaluation suites.

```text
python3 -m py_compile hmis_jrxml_studio/rag/eval_history.py hmis_jrxml_studio/web_ui.py hmis_jrxml_studio_5.py tests/test_rag_phase4.py
python3 -m unittest -q tests/test_rag_profile_phase2.py tests/test_rag_semantic_phase2.py tests/test_rag_phase3.py tests/test_rag_phase4.py
```

## Next boundary

Phase 6 now extends this bounded history with trend analytics and language-aware comparison, documented in `docs/phase6-advanced-evaluation-analytics.md`.
