# Phase 4 evaluation analytics checkpoint

## Scope

Phase 4 begins by extending the offline evaluator with additive quality analytics for bilingual RAG evaluation. Existing precision, recall, table accuracy, and per-case result keys remain unchanged.

## Changes

- Each evaluated result now includes `language` (`en`, `ar`, or `mixed`) and a boolean `passed` flag.
- Each mode summary now includes `passed`, `failed`, and `errors` counts.
- Each mode summary includes `languageBreakdown` with case counts, pass/fail counts, and average precision/recall by language.
- The embedded evaluation panel displays pass/fail/error counts and language pass counts while retaining the existing aggregate metrics and failure list.
- The API remains offline-only and does not persist evaluation history or invoke a model.

## Compatibility

All new fields are additive. Existing `precision`, `recall`, `tableAccuracy`, `tablePrecision`, `tableRecall`, `predictedTables`, `predictedColumns`, `request`, and `error` fields remain available. The existing 100-case bound and authenticated route contract are unchanged.

## Validation

The focused Phase 3/4 suite covers evaluator metrics, empty cases, separate offline/model summaries, pass/fail analytics, English/Arabic breakdowns, authenticated evaluation and corpus routes, UI wiring, and summary export controls.

```text
python3 -m py_compile hmis_jrxml_studio/rag/eval.py hmis_jrxml_studio/web_ui.py hmis_jrxml_studio_5.py tests/test_rag_phase3.py
python3 -m unittest -q tests/test_rag_profile_phase2.py tests/test_rag_semantic_phase2.py tests/test_rag_phase3.py
```

## Next boundary

The persisted, value-free evaluation run history and two-run comparison boundary is now implemented in Phase 5 and documented in `docs/phase5-evaluation-history.md`.
