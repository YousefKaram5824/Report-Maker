# Phase 7 preparation: configurable evaluation insights

## Objective

Phase 7 will make the bounded Phase 6 evaluation analytics more useful for repeated offline RAG quality review. It will add configurable metric selection and a small client-side trend visualization while preserving the existing aggregate-only history model.

## Planned scope

- Add a validated metric-selection contract for trend analytics, limited to retained aggregate metrics such as `precision`, `recall`, `tableAccuracy`, `passed`, `failed`, and `errors`.
- Keep the existing `/api/rag-eval/analytics` response backward-compatible; selected metrics should be additive or represented through an optional query parameter rather than replacing the current `trend` fields.
- Add a bounded UI chart or sparkline rendered from returned trend points, with text labels and a tabular fallback for accessibility and environments without canvas support.
- Preserve language-aware comparison and expose language breakdown only from already-retained aggregate data.
- Add focused tests for invalid metric selection, default metric behavior, bounded output, authenticated access, escaped run names, and the UI fallback.

## Explicit non-goals

Phase 7 will not persist request text, schema values, per-case evaluator rows, chart images, browser state, or arbitrary user-supplied metric expressions. It will not execute SQL or call an external model. It will not expand the 20-run or 512 KiB history bounds.

## Proposed API contract

The existing route remains the compatibility entry point:

```text
GET /api/rag-eval/analytics
GET /api/rag-eval/analytics?metric=precision
```

The optional `metric` value must be one of the allowlisted aggregate metrics. Invalid values should return a bounded client error or fall back to the default metric according to the established route convention. The response must continue to include `runs`, `latest`, `best`, and the full existing `trend` objects. An additive `selectedMetric` and/or `series` field may identify the requested visualization series.

## Security and privacy invariants

- Authentication remains required.
- Analytics are derived only from `rag_eval_history.json`.
- No request, schema, result-row, or report-value data is added to persistence or returned by analytics.
- Run names and UI labels must remain escaped before insertion into embedded HTML.
- Read-only mode continues to permit analytics reads while blocking history mutation.

## Implementation order

1. Extract a small metric allowlist and selector helper in `rag/eval_history.py`.
2. Extend the analytics route additively and retain the current default response.
3. Add a no-dependency UI chart with accessible table fallback.
4. Add route, selector, bound, escaping, and UI regression tests.
5. Update architecture, changelog, and this checkpoint after implementation.

## Current baseline

Phase 6 is complete: the focused compatibility suite passes 31 tests, Python compilation passes, and the clean project archive contains 86 files. Phase 7 implementation should begin from that validated baseline.
