# Phase 11: quality-artifact verification

## Objective

Phase 11 uses the deterministic provenance introduced in Phase 10 to verify previously generated CI quality artifacts offline. Verification recomputes the corpus digest, validates the contract version, compares the stored threshold policy, and reports whether the artifact still matches the supplied evaluation input.

## Implemented scope

- Add a CLI verification mode for an aggregate quality JSON artifact and its expected corpus file.
- Recompute the corpus SHA-256 and compare it with the artifact's `provenance.corpusSha256`.
- Validate the provenance contract version, basename identity, case count, and sorted threshold policy.
- Report explicit statuses for valid artifacts, corpus drift, policy drift, malformed artifacts, and missing inputs.
- Keep verification offline and deterministic, with machine-readable JSON output and CI-friendly exit codes.
- Add tests for successful verification, changed corpus, changed thresholds, malformed artifact, absolute-path privacy, and prior CLI compatibility.

The implementation adds `verify_quality_artifact()` and the `--rag-quality-verify FILE` CLI mode. Matching artifacts return status `0`; detected drift returns status `4`; malformed input follows the existing argparse error path.

## Explicit non-goals

Phase 11 will not execute SQL, call an external model, modify saved evaluation history, contact a remote service, recover request text, or reconstruct per-case evaluation results. It will not introduce cryptographic signing or claim authenticity beyond verifying the recorded local digest.

## Proposed CLI boundary

The exact option names should follow existing argparse conventions. A compatible shape is:

```text
python3 hmis_jrxml_studio_5.py \
  --rag-quality-verify quality-summary.json \
  --rag-eval examples/rag_eval_15.json
```

The verifier should return a zero status only when the artifact and supplied corpus agree. A distinct non-zero status should identify corpus or policy drift, while malformed invocation or unreadable files should use the existing argparse/error path.

## Security and compatibility invariants

- Verification reads only the supplied artifact and corpus.
- Artifact output remains aggregate-only and must not print request text or per-case rows.
- Absolute paths are never copied into verification results.
- Existing `--rag-eval`, Phase 9 exit statuses, and Phase 10 artifact fields remain compatible.
- Verification must not write to evaluation history or other project state.

## Validation

The focused suite covers matching verification, corpus digest drift, threshold-policy validation, basename-only output, aggregate-only behavior, and the prior Phase 2–10 compatibility surface.
