# Phase 12: quality-artifact comparison

## Objective

Phase 12 compares two Phase 10/11 aggregate quality artifacts offline. It summarizes metric deltas, identifies provenance or threshold-policy differences, and provides a deterministic regression status for CI review without loading request text or per-case results.

## Implemented scope

- Add a pure comparison helper for two aggregate quality artifacts.
- Compare precision, recall, table accuracy, passed, failed, and errors when present.
- Report corpus digest compatibility, contract compatibility, and threshold-policy compatibility.
- Add deterministic JSON output and a CI-friendly regression exit status.
- Keep comparison basename-only and aggregate-only.
- Add tests for improvement, regression, policy drift, provenance mismatch, malformed artifacts, and privacy.

The implementation adds `compare_quality_artifacts()` and `--rag-quality-compare LEFT RIGHT`. Compatible, non-regressed artifacts return status `0`; regression or incompatibility returns status `5`.

## Explicit non-goals

Phase 12 will not execute SQL, call external models, modify history, reconstruct case-level failures, verify cryptographic signatures, or claim artifact authenticity beyond comparing recorded local metadata.

## Proposed CLI boundary

A compatible shape is:

```text
python3 hmis_jrxml_studio_5.py \
  --rag-quality-compare baseline-quality.json improved-quality.json
```

The output should contain only aggregate deltas and compatibility checks. A distinct non-zero status should identify a regression or incompatible policy, while malformed input should retain the existing argparse/error behavior.

## Compatibility and privacy

- Existing Phase 9 quality status `3` and Phase 11 verification status `4` remain unchanged.
- Comparison does not require corpus files and does not write project state.
- Absolute paths, request strings, schema rows, and per-case results are excluded.
- Existing artifact fields remain readable without migration.

## Validation

The focused suite covers deterministic metric deltas, regression detection, policy compatibility, aggregate-only output, and the prior Phase 2–11 tests.
