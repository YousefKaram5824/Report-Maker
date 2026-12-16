# Phase 2 semantic resolution checkpoint

## Scope

Phase 2 consumes the additive metadata produced by `rag.semantic` during offline retrieval and deterministic `ReportPlan` construction. It does not change catalog identity, API response keys, SQL execution policy, or the existing fallback behavior.

## Changes

- Retrieval indexes semantic roles, entities, labels, aliases, and module hints alongside the original table, column, and comment text.
- Matching semantic aliases add a capped ranking signal and an explainable `semantic role match` reason.
- Records marked `isMeasure` or `isDate` receive small intent-specific boosts for measure/date requests.
- Intent selection favors semantically matching doctor, department, and patient roles.
- Plan labels consume `labelEn` and `labelAr` when available, preserving glossary and comment fallback behavior.
- Numeric semantic measures can participate in amount selection without inventing fields.
- `rag.profile` resolves stable table profiles and emits join hints only for matching allowlisted identifier roles.
- Catalog foreign-key metadata remains highest priority; semantic profile keys are used only when explicit metadata is absent.
- HSCD-only joins remain weak and explicitly reported rather than being promoted to strong semantic joins.
- `POST /api/rag-plan` now adds `profiles`, `semanticJoinHints`, `joinNotes`, and filtered `joinEvidence` fields without removing existing response keys.
- Table profiles expose `moduleConfidence`, `entityConfidence`, `profileConfidence`, and human-readable `confidenceReasons`.
- Semantic enrichment now uses explicit module and entity vocabularies rather than only broad substring hints.
- Both `/api/rag-plan` and `/api/rag-generate` expose additive profile and join-evidence fields; profile conflicts are warnings and do not automatically alter selections.
- The embedded RAG review card now presents profile conflicts as escaped, non-blocking advisory warnings and shows filtered join evidence when supplied by the API.
- The focused handler coverage now includes authenticated `/api/catalog` success and missing-token rejection, in addition to authenticated RAG plan and generation routes.
- Authenticated handler coverage now also verifies catalog-grounded `/api/sql-draft` POST responses and `/api/runtime` security metadata on GET.
- The protected `/api/rag-memory` GET route is covered as well, including its value-free empty mapping response when no memory file exists.
- The protected `/api/rag-memory/delete` POST route is covered for authenticated deletion and for the expected read-only `403` rejection; persisted mappings remain value-free.

## Compatibility

All changes are additive. `retrieve_catalog()` retains its existing item shape and threshold behavior. `build_report_plan()` retains the existing `ReportPlan` keys. Raw table and column identifiers remain authoritative.

## Validation

Run:

```text
python3 -m py_compile hmis_jrxml_studio/rag/retrieve.py hmis_jrxml_studio/rag/plan.py
```

Representative smoke checks should confirm that a request for doctor income ranks a semantic doctor-name field and a semantic amount field, that a date request ranks a date field, and that Arabic labels remain empty when no Arabic source or semantic fallback exists.

The focused semantic and profile regression files now cover these cases, additive metadata preservation, profile joins, API response fields, authenticated handler behavior, advisory conflicts, catalog authentication, SQL drafting, runtime metadata, value-free RAG memory, deletion policy, and UI diagnostics strings. Compilation and all nineteen tests pass with:

```text
python3 -m py_compile hmis_jrxml_studio/rag/semantic.py hmis_jrxml_studio/rag/retrieve.py hmis_jrxml_studio/rag/plan.py tests/test_rag_semantic_phase2.py
python3 -m unittest -v tests/test_rag_semantic_phase2.py
python3 -m unittest -v tests/test_rag_profile_phase2.py tests/test_rag_semantic_phase2.py
```

## Boundary after this increment

The conflict-aware presentation boundary is complete. Phase 3 now begins with the offline evaluation surface documented in `docs/phase3-rag-evaluation.md`; future increments can extend the same catalog-grounded, offline-first approach to review-corpus presentation.
