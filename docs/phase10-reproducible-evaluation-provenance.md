# Phase 10: reproducible evaluation provenance

## Objective

Phase 10 extends the Phase 9 CI quality-validation workflow with deterministic provenance metadata. Quality artifacts will identify the exact evaluation input and threshold policy used without retaining request text or per-case results.

## Scope

- Add a SHA-256 digest of the evaluation corpus file to quality JSON artifacts.
- Include only the corpus basename, case count, sorted threshold policy, and a versioned quality-contract identifier.
- Keep provenance generation deterministic for identical input bytes and thresholds.
- Add artifact integrity tests that verify the digest changes when the corpus changes.
- Preserve Phase 9 exit statuses and aggregate-only output.

## Explicit non-goals

Phase 10 will not store request text, return per-case results, execute SQL, call models, add remote telemetry, add timestamps that break reproducibility, or change evaluation history retention.

## Artifact contract

Quality JSON artifacts will add a `provenance` object:

```json
{
  "contractVersion": 1,
  "corpusFile": "rag_eval.json",
  "corpusSha256": "...",
  "caseCount": 15,
  "thresholds": {"precision": 0.8, "recall": 0.8}
}
```

The file name is reduced to its basename and the digest is computed from the original bytes. No corpus contents are copied into the artifact.

## Security and compatibility

- Existing CLI options, quality-gate exit status `3`, API contracts, and aggregate-only privacy remain unchanged.
- Provenance is emitted only for the Phase 9 quality artifact path.
- Threshold names remain allowlisted and sorted deterministically.
- No absolute paths, request strings, schema rows, or per-case results are included.

## Validation target

The focused suite will cover stable provenance for repeated runs, digest changes after input changes, basename-only paths, aggregate-only output, and all prior Phase 2–9 tests.
