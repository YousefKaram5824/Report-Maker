# Phase 1 semantic catalog checkpoint

## Scope

This checkpoint adds a deterministic semantic metadata layer over normalized catalog records. The layer is additive. Existing table names, column names, comments, source locations, key references, and raw input dictionaries remain available.

## Metadata added

Each normalized record now receives:

- `module`, inferred from table and comment hints;
- `entity` and `role`, using HMIS naming conventions and bilingual comments;
- `language` for `_L`/`_A` and `NL`/`NA` pairs;
- `pairedColumn` when the paired field exists in the same table;
- `labelEn` and `labelAr` presentation labels;
- `isTenantKey`, `isIdentifier`, `isMeasure`, and `isDate` flags;
- deterministic role aliases.

The role vocabulary covers hospital, tenant, patient, account, doctor, clinic, resource, department, pharmacy, warehouse, drug, batch, expiry, financial, payer, amount, quantity, appointment, visit, admission, discharge, bed, nursing, transaction, transfer, date, code, description, status, count, and measure concepts.

## Compatibility behavior

`build_catalog_index()` still returns one record per `TABLE.COLUMN`, uses the existing content-hash cache, preserves current-report records, and keeps the existing retrieval and planning interfaces unchanged. The semantic metadata is available to later profile-resolution code without changing current `ReportPlan` output.

`HSCD` is recognized as a tenant key regardless of case. Compact bilingual HMIS pairs such as `DMDRNL`/`DMDRNA` and suffix pairs such as `_L`/`_A` are recognized when both columns exist. Missing Arabic labels remain empty rather than copying English text.

## Validation

The following checks passed:

```text
python3 -m py_compile hmis_jrxml_studio/rag/semantic.py hmis_jrxml_studio/rag/index.py hmis_jrxml_studio/rag/__init__.py
semantic smoke: PASS 5 records
```

The existing regression suite could not run in the recovered sandbox because `pytest` is not installed there. The referenced Phase 0 record remains the baseline for the prior environment: 65 tests passed and 11 baseline/archive tests failed.

## Files changed

- `hmis_jrxml_studio/rag/semantic.py`
- `hmis_jrxml_studio/rag/index.py`
- `hmis_jrxml_studio/rag/__init__.py`
- `docs/phase1-semantic-catalog.md`
