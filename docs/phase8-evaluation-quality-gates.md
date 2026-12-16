# Phase 8: evaluation quality gates

## Objective

Phase 8 builds on Phase 7 metric selection and trend visualization by adding explicit, bounded quality-gate interpretation for saved offline RAG evaluation runs. Users can define a small set of metric thresholds for the current session, identify regressions against a selected baseline, and export an aggregate-only quality summary.

## Implemented scope

- Add allowlisted threshold definitions for `precision`, `recall`, `tableAccuracy`, and optionally `passed`.
- Add a deterministic quality-gate evaluator that returns pass/fail status, observed value, threshold, and a short reason for each selected metric.
- Add baseline comparison against one retained run using existing aggregate summaries and Phase 6 language deltas.
- Add UI controls for selecting a baseline, entering bounded numeric thresholds, and displaying pass/fail gate results beside the trend chart.
- Add aggregate-only JSON export for the quality-gate result; do not export request text or per-case rows.
- Add focused tests for threshold bounds, invalid metrics, missing baselines, regression detection, authentication, read-only behavior, escaping, and export privacy.

The implementation adds `rag/eval_quality.py`, authenticated `POST /api/rag-eval/quality-gates`, baseline and threshold controls in the embedded UI, and aggregate-only JSON export.

## Explicit non-goals

Phase 8 will not add arbitrary expressions, custom executable rules, SQL execution, model calls, background monitoring, email notifications, request-text persistence, schema-value persistence, per-case result persistence, or changes to the 20-run and 512 KiB history bounds.

## Proposed API boundary

The implementation should prefer additive authenticated routes and preserve all existing responses:

```text
POST /api/rag-eval/quality-gates
```

The request should contain only a saved run ID or current aggregate summary plus a bounded threshold map. A baseline run ID may be supplied for regression context. The response should contain only aggregate observed values, thresholds, gate statuses, bounded reasons, and selected run metadata.

An optional client-side export can serialize that response after the user requests it. No new persistent file is required for the initial Phase 8 delivery.

## Security and privacy invariants

- Authentication remains required for server-side quality-gate evaluation.
- Read-only mode permits analysis but does not create or mutate saved history.
- Threshold keys are allowlisted and numeric values are bounded.
- Saved-run lookup returns only already-retained aggregate summaries.
- No request text, catalog rows, schema values, report content, or evaluator result rows cross the quality-gate boundary.
- Run names and reasons remain escaped before insertion into embedded HTML.

## Validation

The focused suite covers bounded thresholds, allowlisted metrics, baseline regression detection, aggregate-only output, authenticated route integration, and UI controls. Python compilation and the complete focused Phase 2–8 compatibility suite are run after implementation.
