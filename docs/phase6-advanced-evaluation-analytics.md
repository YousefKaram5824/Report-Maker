# Phase 6 advanced evaluation analytics checkpoint

## Scope

Phase 6 extends the bounded Phase 5 evaluation history with aggregate trend analytics and language-aware comparison. It does not expand persistence to include request text or per-case results.

## Changes

- Added `GET /api/rag-eval/analytics` with retained-run count, latest run, best run, and a bounded trend series.
- Saved-run comparison now includes `languageDelta` for each observed language bucket.
- The UI displays saved-run trend information and best precision, and shows English/Arabic/mixed comparison deltas.
- All analytics are derived from aggregate history already retained by Phase 5.

## Compatibility and security

The existing history, evaluation, and comparison response fields remain available. New analytics fields are additive. Trend and comparison routes are authenticated. The history retention and 512 KiB size bounds remain in force, and no request text, schema values, or per-case result rows are added to persistence.

## Validation

The focused suite covers trend latest/best selection, bounded trend output, language-aware comparison deltas, authenticated history routes, UI analytics controls, and all prior semantic/profile/evaluation tests.

```text
python3 -m py_compile hmis_jrxml_studio/rag/eval_history.py hmis_jrxml_studio/web_ui.py hmis_jrxml_studio_5.py tests/test_rag_phase4.py
python3 -m unittest -q tests/test_rag_profile_phase2.py tests/test_rag_semantic_phase2.py tests/test_rag_phase3.py tests/test_rag_phase4.py
```

## Next boundary

Future Phase 6 work can add chart rendering for the bounded trend series or configurable metric selection, without changing the aggregate-only storage policy.
