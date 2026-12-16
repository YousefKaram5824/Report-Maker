# Phase 9: CI quality validation

## Objective

Phase 9 makes the Phase 8 evaluation quality gates usable in repeatable command-line and CI workflows. It exposes deterministic machine-readable quality results and explicit exit statuses without requiring the local web UI or an external model service.

## Implemented scope

- Add a CLI quality-validation mode that accepts an evaluation corpus and bounded threshold configuration.
- Reuse the existing offline evaluator and Phase 8 quality-gate helper rather than duplicating metric logic.
- Emit stable JSON suitable for CI artifacts, including selected metrics, observed aggregate values, thresholds, gate status, and bounded reasons.
- Return a non-zero exit status when required quality gates fail, while reserving a distinct error status for malformed input or unavailable files.
- Support deterministic ordering and normalized numeric formatting so repeated runs over the same corpus produce comparable summaries.
- Add focused CLI tests for pass, gate failure, malformed thresholds, missing files, JSON output, and privacy.

The implementation adds repeatable `--rag-quality-threshold METRIC=VALUE` options to `--rag-eval`, aggregate-only `--rag-quality-json-out FILE` output, deterministic threshold ordering, and quality-gate exit status `3`.

## Explicit non-goals

Phase 9 will not add a remote CI service, background monitoring, automatic commits, external model calls, SQL execution, request-text persistence, schema-value persistence, per-case result persistence, or changes to Phase 8 history bounds.

## Proposed CLI boundary

The implementation may add a dedicated option such as:

```text
python3 hmis_jrxml_studio_5.py --rag-eval FILE \
  --rag-quality-threshold precision=0.80 \
  --rag-quality-threshold recall=0.80 \
  --rag-quality-json-out quality-summary.json
```

The exact option names should follow the existing argparse conventions. Default output should remain human-readable unless JSON output is requested. The JSON artifact must contain aggregate metrics only; it must not include request text, catalog rows, or per-case result rows.

## Security and reproducibility invariants

- The CLI remains offline-first and does not implicitly call a model or execute SQL.
- Threshold metric names are allowlisted and values are bounded.
- Output ordering is deterministic.
- JSON output uses stable key and metric ordering where practical.
- Exit status distinguishes a failed quality gate from invalid invocation or evaluator errors.
- Existing CLI modes and API response contracts remain compatible.

## Validation

The focused suite covers CLI threshold parsing, aggregate-only projection, passing and failing gate exit statuses, JSON artifact generation, threshold bounds, privacy, and the prior Phase 2–8 compatibility surface.
