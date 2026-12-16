# Phase 7: configurable evaluation insights

## Objective

Phase 7 makes the bounded Phase 6 evaluation analytics more useful for repeated offline RAG quality review. It adds configurable metric selection and a small client-side trend visualization while preserving the existing aggregate-only history model.

## Planned scope

- Add a validated metric-selection contract for trend analytics, limited to retained aggregate metrics such as `precision`, `recall`, `tableAccuracy`, `passed`, `failed`, and `errors`.
- Keep the existing `/api/rag-eval/analytics` response backward-compatible; selected metrics should be additive or represented through an optional query parameter rather than replacing the current `trend` fields.
- Add a bounded UI chart or sparkline rendered from returned trend points, with text labels and a tabular fallback for accessibility and environments without canvas support.
- Preserve language-aware comparison and expose language breakdown only from already-retained aggregate data.
- Add focused tests for invalid metric selection, default metric behavior, bounded output, authenticated access, escaped run names, and the UI fallback.

## Explicit non-goals

Phase 7 will not persist request text, schema values, per-case evaluator rows, chart images, browser state, or arbitrary user-supplied metric expressions. It will not execute SQL or call an external model. It will not expand the 20-run or 512 KiB history bounds.

## API contract

The existing route remains the compatibility entry point:

```text
GET /api/rag-eval/analytics
GET /api/rag-eval/analytics?metric=precision
```

The optional `metric` value must be one of the allowlisted aggregate metrics. Invalid values return a bounded client error. The response continues to include `runs`, `latest`, `best`, and the full existing `trend` objects, and now adds `selectedMetric` and `series` for the requested visualization.

## Security and privacy invariants

- Authentication remains required.
- Analytics are derived only from `rag_eval_history.json`.
- No request, schema, result-row, or report-value data is added to persistence or returned by analytics.
- Run names and UI labels must remain escaped before insertion into embedded HTML.
- Read-only mode continues to permit analytics reads while blocking history mutation.

## Implementation

1. Added an allowlisted metric selector in `rag/eval_history.py`.
2. Extended the authenticated analytics route with `?metric=` while retaining the default response.
3. Added a no-dependency SVG trend line and escaped tabular fallback to the embedded UI.
4. Added selector and UI regression coverage.

## Validation

The Phase 7 focused suite covers allowlisted metric selection, additive series output, invalid metrics, bounded history, authenticated history behavior, and UI controls. Python compilation and the complete focused Phase 2–6 compatibility suite are run after implementation.
