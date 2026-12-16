# Phase 3 RAG evaluation checkpoint

## Scope

Phase 3 begins with an authenticated, offline-only evaluation surface for the existing deterministic RAG planner. It exposes the evaluator already used by `--rag-eval` without enabling model calls, SQL execution, or arbitrary catalog identifiers.

## Changes

- Added `POST /api/rag-eval`.
- The route accepts a JSON `cases` list and optional `schemaRows` or `schemaQuery` input, then evaluates each request through the offline `rag_plan_report()` path.
- Evaluation responses preserve the evaluator's per-mode metrics: precision, recall, table accuracy, table precision, table recall, predicted tables, predicted columns, request, and error.
- Model-assisted evaluation is intentionally not exposed by this route; the API remains deterministic and offline-first.
- Input is bounded to 100 cases per request. Invalid case containers and oversized requests return a client error through the existing handler error contract.
- Existing CLI `--rag-eval` behavior and `evaluate_cases()` contracts remain unchanged.
- Added a compact embedded UI panel that accepts a JSON case list, invokes `/api/rag-eval`, shows aggregate offline metrics, and lists cases with errors or partial precision/recall.
- UI failure text is escaped and evaluation remains read-only; the panel does not create reports or modify mapping memory.
- Added authenticated `GET /api/rag-eval/corpus`, which returns the committed 15-case bilingual corpus from `examples/rag_eval_15.json` without allowing arbitrary filesystem paths.
- Added a client-side JSON export of the last evaluation response as `rag-evaluation-summary.json`; the export does not write to the server.

## Security and compatibility

The route is protected by the existing host/origin and bearer-token checks. It does not execute generated SQL, persist request data, write mapping memory, or transmit schema metadata to an external model. Existing route and plan response shapes remain unchanged; `/api/rag-eval` is additive.

## Validation

The focused suite covers evaluator metrics, empty-case handling, separate offline/model summaries, authenticated API evaluation, the 100-case input bound, authenticated corpus loading, and embedded UI wiring/export controls. The current focused run is:

```text
python3 -m py_compile hmis_jrxml_studio/rag/eval.py hmis_jrxml_studio_5.py tests/test_rag_phase3.py
python3 -m unittest -q tests/test_rag_profile_phase2.py tests/test_rag_semantic_phase2.py tests/test_rag_phase3.py
```

## Next boundary

The corpus loading and summary export boundary is complete. Phase 4 now begins with additive bilingual evaluation analytics documented in `docs/phase4-evaluation-analytics.md`, while keeping evaluation read-only and offline by default.
