# HMIS JRXML Studio architecture

## System purpose

HMIS JRXML Studio is a single-process Python web application and command-line tool for authoring, restyling, auditing, repairing, previewing, and batch-migrating bilingual JasperReports JRXML files. It targets the DMS Light Mode Spec v9 and supports English-Arabic report presentation, catalog-grounded report planning, review-only SQL drafting, optional JasperReports execution, and local project persistence.

The application is offline-first. Core catalog indexing, report planning, JRXML generation, parsing, auditing, repair, and UI serving use the Python standard library. JasperReports, JDBC, and model-assisted planning are optional integrations.

## Deployment shape

The normal deployment is one Python process bound to `127.0.0.1:8765`. The process serves the embedded browser UI and handles JSON API requests. The CLI uses the same entry-point module and package functions without starting the server.

```text
Browser or CLI
      |
      v
hmis_jrxml_studio_5.py
  |       |          |
  |       |          +--> security, runtime, Java/Jasper, database gates
  |       +-------------> HTTP routes and embedded UI
  +---------------------> report authoring, RAG, projects, queue, glossary
                              |
                              +--> local files under studio_data or --work-dir
                              +--> optional Java/Jasper/JDBC/model processes
```

The application is not a distributed service. It has no required database server, message broker, frontend build step, or Python dependency outside the standard library for its core path.

## Top-level file inventory

| Path | Responsibility |
|---|---|
| `hmis_jrxml_studio_5.py` | Executable CLI, HTTP server, compatibility façade, report parser/generator, SQL parser/linter, preview and database adapters, route dispatch, and startup configuration. |
| `README.md` | Primary setup, CLI, API, generator-option, RAG, security, and verification guide. |
| `CHANGELOG.md` | Phase history and known delivery limitations. |
| `CONTINUATION_VALIDATION.md` | Validation record for learned-RAG controls, evaluator, corpus, chart limitations, and runtime availability. |
| `doctor_income_by_department.jrxml` | Example generated JRXML report fixture. |
| `.gitattributes` | Git attribute configuration. |
| `.gitignore` | Git ignore rules for generated and local files. |
| `studio_data/rag_memory.json` | Empty versioned local mapping-memory store used by learned RAG. |

Generated caches such as `__pycache__` and `.pytest_cache` are runtime artifacts and are not part of the source architecture.

## Entry point and compatibility façade

### `hmis_jrxml_studio_5.py`

This is the stable public entry point. It serves both as an executable script and as an import-compatible module for existing callers.

Its responsibilities are:

- define or re-export default and empty report configurations;
- load built-in catalog and schema-export data;
- parse CSV/XLSX parameter and schema inputs;
- normalize parameters and infer Java classes;
- parse, lint, synchronize, and validate Oracle-style SQL;
- parse existing JRXML into report configuration;
- generate JRXML from configuration;
- generate deterministic sample data;
- preview or compile reports through optional Java/Jasper helpers;
- run controlled JDBC operations through the embedded helper protocol;
- run RAG planning and generation through the package pipeline;
- run batch migration and queue workflows;
- audit and repair JRXML;
- expose the HTTP server and route handler;
- parse CLI arguments, configure runtime paths, and start the process.

The file remains large because it preserves historical imports and public function names. New reusable logic belongs in package modules where possible. Existing callers should continue importing functions from this façade.

## Package architecture

### Package root

#### `hmis_jrxml_studio/__init__.py`

Package marker. It does not contain business logic.

### Report configuration and presentation

#### `config_defaults.py`

Stores default report configurations, the empty report shape, default fields, columns, parameters, groups, filters, styles, page dimensions, and other generator inputs. Defaults are the compatibility baseline for new and sample reports.

#### `constants.py`

Contains shared token sets, limits, and small constants used by report processing and RAG logic. It prevents duplicated vocabulary and policy values across modules.

#### `authoring.py`

Contains pure or mostly pure report-authoring transformations:

- page-preset application;
- column-width estimation and exact content-width allocation;
- request translation helpers used by SQL drafting;
- safe identifier handling;
- conservative catalog join selection;
- plan-to-SQL drafting;
- KPI layout transformation;
- Excel-friendly JRXML transformation;
- Arabic-Indic digit transformation.

It receives configuration and catalog data and returns transformed copies or review metadata. It does not execute SQL.

#### `archetypes.py`

Loads built-in report archetype definitions and maps an archetype onto already declared fields. Archetypes may organize known fields, but they must not invent uncatalogued fields.

#### `archetypes/*.json`

Declarative archetype definitions:

- `appointment_day_list.json`;
- `clinic_statistics_summary.json`;
- `future_appointments.json`;
- `referral_status.json`;
- `summary_by_clinic.json`;
- `totals_detail.json`.

Each file describes a reusable report shape for the archetype loader.

#### `fragments.py`

Loads and validates optional JSON presentation overrides for the shared DMS shell. It handles header, footer, continuation, and no-data fragment data; checks bounds and text constraints; and applies supported overrides to an XML copy.

#### `fragments/*.json`

Packaged example fragment overrides for `header.json`, `footer.json`, `continuation.json`, and `noData.json`. `fragments/.keep` preserves the optional fragment directory in source control. User overrides are loaded from the configured `studio_data/fragments/` directory when enabled.

#### `jasper_compat.py`

Normalizes requested JasperReports target versions, returns target profiles, and supplies compatibility adjustments or warnings. It keeps target-version behavior separate from general JRXML generation.

#### `spec_rules.py`

Defines structural and DMS-specific audit rules, rule metadata, severity, compatibility checks, and rule evaluation helpers used by `audit_jrxml()`.

### Local services and persistence

#### `projects.py`

Implements `ProjectStore` and related path and serialization helpers. It sanitizes project names, keeps project paths inside the configured projects directory, stores report configuration/JRXML/audit versions, maintains bounded history and undo snapshots, and supports autosave recovery.

#### `queue.py`

Implements `ReportQueue` for serialized report work. It tracks waiting, running, delivered, failed, skipped, and cancelled states; caps retained work; handles retries and delivery; and uses run IDs to ignore stale worker results.

#### `glossary.py`

Implements `GlossaryStore`, bilingual term resolution, configuration translation, untranslated-label reporting, CSV import, and UTF-8 CSV export. Glossary terms can originate from the catalog or user edits.

#### `params_dict.py`

Normalizes the parameter dictionary and reports which report fields or expressions use each parameter. It supports parameter labels, Arabic labels, Java classes, defaults, descriptions, and export-oriented structures.

#### `encoding.py`

Provides CSV byte decoding with encoding detection and fallback handling for imported schema, glossary, and parameter files.

### Security and external runtime adapters

#### `security.py`

Contains authentication and request-policy primitives: access-token creation and matching, bearer and session-token checks, security response headers, loopback/non-loopback classification, self-signed certificate creation, token-bucket rate limiting, and local audit logging.

The HTTP handler applies these policies before route dispatch. Read-only mode, host/origin checks, request-size limits, authentication, and rate limits are enforced at the application boundary.

#### `runtime_detection.py`

Discovers valid JDK directories, Java compiler/runtime versions, JasperReports JARs, classpaths, and iReport/Jasper home directories. It reports availability and warnings without silently installing or changing runtimes.

#### `java_helpers.py`

Contains the Java helper source and controlled subprocess integration used for Jasper compilation, PDF preview, and database query support. Credentials and bind values are passed through the established stdin protocol rather than process arguments.

#### `db_diagnostics.py`

Implements step-by-step Oracle JDBC connection diagnostics (`--db-check`) with redacted status reporting and actionable failure hints without exposing credentials.

#### `web_ui.py`

Stores the embedded HTML, CSS, and JavaScript application as `WEB_UI_HTML`. The browser UI calls the local JSON API and provides report editing, RAG plan review, SQL review, glossary management, fragment status, project/version controls, queue controls, preview, and runtime status. The RAG review card renders escaped, non-blocking profile-conflict warnings and filtered semantic join evidence alongside plan confidence. Phase 3 adds an offline evaluation panel that submits bounded JSON cases and displays aggregate metrics plus escaped per-case failures.

### Natural-language report planning (`rag/`)

The RAG package is an offline-first catalog-to-plan pipeline. It returns candidates and plans for review. It does not execute generated SQL.

#### `rag/__init__.py`

Exports the main RAG functions: catalog indexing, report-plan construction, retrieval, text normalization, synonym loading, and semantic-record enrichment.

#### `rag/text.py`

Normalizes English and Arabic text, removes Arabic marks, splits compact identifiers, loads synonym groups, and expands request tokens with bilingual aliases.

#### `rag/synonyms.json`

Editable synonym and abbreviation groups used by offline bilingual retrieval and planning.

#### `rag/index.py`

Normalizes raw schema rows into stable catalog records. It preserves raw source data, comments, key references, type information, nullable state, annotations (`TABLE_DOMAIN`, `TABLE_PURPOSE`, `COLUMN_PURPOSE`, `RAG_PRIORITY`, `RAG_ENABLED`), and source location. It merges current-report fields, attaches a fast incremental SHA-256 content digest (`_IndexedCatalog`), and caches the result by content hash.

The index calls `semantic.enrich_catalog_records()` after deduplication. Existing table/column identity and raw records remain unchanged.

#### `rag/identifiers.py`

Centralizes strict SQL/Oracle catalog identifier validation (`normalize_catalog_identifier`) shared by the catalog index, CSV cache store, and Oracle metadata paginator.

#### `rag/catalog_store.py` & `rag/hmis_seed_knowledge.json`

Persists metadata-only Oracle dictionary snapshots locally as human-editable UTF-8 CSV files (`studio_data/oracle_catalog.csv` and `studio_data/oracle_relationships.csv`, both gitignored). On first startup when the CSV cache is absent, it fetches metadata once and merges portable domain annotations from `hmis_seed_knowledge.json` (59 tables, 187 column notes, 76 relationships). Non-destructive refreshes (`--refresh-db-catalog`) preserve user-curated `TABLE_DOMAIN`, `TABLE_PURPOSE`, `COLUMN_PURPOSE`, `RAG_PRIORITY`, and `RAG_ENABLED` edits.

#### `rag/oracle_catalog.py`

Reads Oracle `USER_TAB_COLUMNS`, `USER_TAB_COMMENTS`, and `USER_COL_COMMENTS` metadata in bounded 200-row pages (hard ceiling 60,000 columns / 32 MiB) using typed binds, filtering recycle-bin `BIN$` objects and rejecting partial imports.

#### `rag/patterns.py` & `rag/report_patterns.json`

Loads and matches 12 proven bilingual HMIS report blueprints (`fin_revenue_by_department`, `fin_doctor_income`, `fin_patients_without_final_bill`, `inp_bed_occupancy`, `pcy_dispensed_and_expiry`, `outpat_appointments`, and 6 lookup blueprints). Supplies contextual table/metric ranking boosts, blueprint dimension recall, and alias-rewritten parameter-free SQL guards.

#### `rag/semantic.py`

Phase 1 semantic-catalog layer. It adds deterministic metadata to normalized records: module and entity hints, semantic roles, English and Arabic labels, English/Arabic language-branch detection, `_L`/`_A` and `NL`/`NA` pair detection, role aliases, and tenant-key, identifier, measure, and date flags.

It recognizes compact HMIS identifiers using column names and bilingual comments, and uses explicit module/entity vocabularies for outpatient, inpatient, pharmacy, accounting, hospital, patient, doctor, clinic, department, and transaction concepts. It only retains a paired-column reference when the paired field exists in the same table. The layer is additive and does not replace raw identifiers.

#### `rag/retrieve.py`

Ranks catalog records using offline lexical/BM25-style signals and character-trigram similarity over a cached per-catalog inverted token index (`_RETRIEVAL_CACHE`). It combines exact matches, table/column matches, comments, semantic roles/aliases/labels, glossary matches, blueprint boosts, and learned mapping boosts. Measure and date metadata add small intent-specific signals. Low-scoring records are returned as suggestions rather than silently selected fields.

#### `rag/plan.py`

Builds the deterministic bilingual `ReportPlan`. It chooses tables, columns, groups, measures, filters, joins, sort order, limits, titles, warnings, unresolved terms, confidence, and suggestions. It detects common HMIS intents such as doctor, department, patient, date, hospital, visit, amount, and count. Phase 2 prefers semantically matching roles and consumes `labelEn`/`labelAr` while retaining comment and glossary fallbacks.

The plan remains catalog-grounded. Missing Arabic labels are marked for translation rather than filled from English automatically.

#### `rag/profile.py`

Resolves stable table profiles from semantic module, entity, role, and field metadata. It emits module, entity, and overall confidence values with reasons. It emits conservative join hints only for matching allowlisted identifier roles such as department, doctor, patient, account, hospital, and transaction keys. Tenant-only HSCD joins are excluded from semantic hints and remain explicitly weak in the SQL planner.

#### `rag/edit.py`

Applies bounded follow-up edits such as grouping, removing a field, or adding a date. It validates edited fields against the indexed catalog and merges edits without allowing arbitrary identifiers.

#### `rag/engine.py`

Coordinates the RAG workflow: validate the request, merge schema rows and current configuration, build the normalized catalog index, load glossary terms and synonyms, retrieve candidates, apply optional learned boosts, build the offline plan, optionally apply embeddings or model planning, apply user plan edits, draft review-only SQL, validate edited SQL against the plan/catalog/parameters/tenant rules, and return state for plan review or report generation.

#### `rag/llm.py`

Implements optional OpenAI-compatible chat and embedding calls. Model features are disabled unless configured. It validates model plans against retrieved identifiers, allowed joins, declared parameters, single-SELECT rules, and required `HSCD = $P{hscd}` filters. It never sends credentials, JDBC URLs, query results, or sample rows.

#### `rag/memory.py`

Stores value-free request-term-to-catalog mappings after qualifying report creation. It normalizes and allowlists terms, saves atomically, applies capped retrieval boosts, and supports deletion by stable index or mapping key.

#### `rag/eval.py`

Loads the editable evaluation corpus and scores plans using precision, recall, table accuracy, table precision, and table recall. It supports offline and optional model-mode comparisons.

#### `rag/eval_history.py`

Persists bounded aggregate-only evaluation runs atomically, limits history to 20 runs and 512 KiB, drops per-case results, and computes deltas between two saved summaries.

#### `rag/eval_quality.py`

Evaluates allowlisted aggregate thresholds for a saved run or current summary, optionally compares against a retained baseline, and returns bounded gate and regression metadata without exposing per-case data.

The module also parses deterministic CLI `metric=value` thresholds and projects evaluator output to aggregate-only fields for CI artifacts.

Phase 10 adds deterministic basename-only corpus provenance and SHA-256 artifact metadata through the same module.

Phase 12 adds aggregate artifact comparison, compatibility checks, and regression classification through the same module.

#### `examples/rag_eval_15.json`

Editable bilingual evaluation cases containing 15 English and Arabic requests with expected table and column identifiers.

## HTTP architecture

`StudioRequestHandler` in `hmis_jrxml_studio_5.py` is the HTTP adapter. It validates the request before dispatch, applies authentication and write policy, and calls package or façade functions.

The current route families are:

| Family | Routes |
|---|---|
| Report generation and repair | `/api/generate`, `/api/fix`, `/api/fix-order-by`, `/api/diff`, `/api/bundle-zip` |
| Parsing and SQL | `/api/parse-jrxml`, `/api/parse-sql`, `/api/lint-sql`, `/api/sql-draft`, `/api/validate-jasper` |
| Schema and catalog | `/api/catalog`, `/api/catalog/tables`, `/api/catalog/table-columns`, `/api/parse-schema`, `/api/parse-params-sheet`, `/api/apply-params-sheet`, `/api/archetypes`, `/api/archetype/apply`, `/api/auto-width` |
| RAG | `/api/rag-plan`, `/api/rag-generate`, `/api/rag-eval`, `/api/rag-eval/corpus`, `/api/rag-eval/history`, `/api/rag-eval/history/delete`, `/api/rag-eval/compare`, `/api/rag-eval/analytics`, `/api/rag-eval/quality-gates`, `/api/rag-memory`, `/api/rag-memory/delete` |
| Preview and runtime | `/api/preview`, `/api/sample-data/generate`, `/api/compile-jasper`, `/api/runtime` |
| Database | `/api/db/status`, `/api/db/introspect`, `/api/db/sample-rows` |
| Projects | `/api/project/list`, `/api/project/save`, `/api/project/load`, `/api/project/delete`, `/api/project/autosave`, `/api/project/autosave/recover`, `/api/project/history`, `/api/project/restore-version`, `/api/project/compare-version`, `/api/project/undo`, `/api/project/redo`, `/api/project/push-undo` |
| Queue | `/api/queue/add`, `/api/queue/status`, `/api/queue/item`, `/api/queue/mark-delivered`, `/api/queue/retry`, `/api/queue/cancel`, `/api/queue/skip` |
| Glossary and parameters | `/api/glossary`, `/api/glossary/import`, `/api/glossary/export`, `/api/glossary/seed-from-catalog`, `/api/params-dict`, `/api/params-dict/export`, `/api/params-dict/used-by` |
| Fragments and session | `/api/fragments`, `/api/fragment-overrides`, `/api/logout` |

The existing response shapes and route paths are compatibility contracts. New profile features should extend existing responses where possible rather than replacing them.

`POST /api/rag-plan` and `/api/rag-generate` include additive `profiles`, `profileConflicts`, `semanticJoinHints`, `joinNotes`, and filtered `joinEvidence` fields. Existing plan, generation, audit, and configuration fields remain unchanged. Profile conflicts are advisory warnings. The handler tests also cover authenticated `/api/catalog` success and missing-bearer rejection. Phase 4 evaluation summaries add pass/fail/error counts and an English/Arabic/mixed language breakdown without changing existing evaluator fields.

## Core report-generation flow

```mermaid
sequenceDiagram
  actor User
  participant UI as Browser or CLI
  participant HTTP as Entry point adapter
  participant RAG as RAG engine
  participant Catalog as Catalog index
  participant Plan as ReportPlan and validators
  participant SQL as Review-only SQL drafter
  participant Builder as JRXML authoring
  participant Audit as Audit and repair
  participant Store as Project or queue store

  User->>UI: Describe or edit report
  UI->>HTTP: Validated request
  HTTP->>RAG: Build plan and retrieve catalog fields
  RAG->>Catalog: Normalize and rank metadata
  Catalog-->>RAG: Candidates and semantic records
  RAG->>Plan: Build bilingual ReportPlan
  Plan->>SQL: Draft catalog-grounded SQL
  SQL-->>UI: SQL and warnings for review
  User->>UI: Confirm or edit plan and SQL
  UI->>HTTP: Generate request
  HTTP->>Builder: Build JRXML from reviewed configuration
  Builder->>Audit: Audit generated XML
  Audit-->>HTTP: JRXML, audit, warnings
  HTTP->>Store: Persist only when requested and allowed
  HTTP-->>UI: Download, preview, queue, or save result
```

SQL remains review-only. Planning, linting, and report creation do not execute it. Database operations are separate explicit routes behind runtime, driver, bind-address, authentication, and read-only gates.

## Data contracts

### Normalized catalog record

The base record contains `table`, `column`, `type`, `java_class`, English and Arabic comments, `key_references`, `nullable`, `source`, and `raw`. Phase 1 adds `module`, `entity`, `role`, `language`, `pairedColumn`, `labelEn`, `labelAr`, `isTenantKey`, `isIdentifier`, `isMeasure`, `isDate`, and `aliases`.

### ReportPlan

The plan remains a dictionary-shaped compatibility object with `title_en`, `title_ar`, `tables`, `columns`, `measures`, `groups`, `filters`, `joins`, `sort`, `limit`, review-only `sql`, `unresolved_terms`, `warnings`, `confidence`, and `suggestions`.

Each selected field retains catalog table and column identifiers. Labels are display metadata.

### JRXML configuration

The configuration contains report titles, query text, parameters, fields, columns, groups, filters, styles, page settings, KPI/layout options, chart declarations, fragment settings, and optional runtime/export options. `build_jrxml()` transforms this configuration into DMS-oriented bilingual JRXML.

### Local persistence

| Data | Location | Policy |
|---|---|---|
| RAG mapping memory | `studio_data/rag_memory.json` or configured work directory | Versioned, value-free, atomically saved. |
| RAG evaluation history | `studio_data/rag_eval_history.json` or configured work directory | Aggregate-only, versioned, atomically saved, max 20 runs / 512 KiB. |
| Projects and versions | Configured work directory | Sanitized names, bounded version and undo history. |
| Fragment overrides | `studio_data/fragments/` | Optional, schema-validated JSON. |
| Samples | `studio_data/samples/` | Deterministic generated data, sandboxed names. |
| Queue data and delivery files | Configured work directory | Bounded queue state and temporary compiled bytes. |
| Embedding cache | Configured work directory when enabled | Not written in read-only mode. |
| Audit log | Configured local log path when enabled | Must not contain secrets or full sensitive payloads. |

## External integration boundaries

### Java/JasperReports

Java and JasperReports are optional. `runtime_detection.py` discovers the environment. `java_helpers.py` performs controlled helper execution. `jasper_compat.py` reports target/runtime compatibility. Without a compatible JasperReports distribution, core authoring and auditing still operate, but compilation and PDF rendering are unavailable.

### JDBC

Database operations require an allowlisted JDBC driver and Oracle-style URL validation. Non-loopback access requires HTTPS or an explicit LAN override. Credentials remain in controlled helper input and are not written to project state or sent to model endpoints.

### OpenAI-compatible model endpoint

Model and embedding calls are opt-in. Offline planning remains the default. Only the request and permitted catalog metadata may cross the model boundary. Invalid, unsafe, unavailable, or unapproved model results fall back to the offline planner.

## Test and fixture architecture

### Tests

- `tests/test_studio.py`: legacy Version 4 compatibility tests. The restored workspace does not contain the historical `hmis_jrxml_studio_4.py` implementation.
- `tests/test_studio_fix_round3.py`: empty-context, database bind policy, LAN warning, and runtime checks.
- `tests/test_studio_fix_round4.py`: bind protocol, runtime response, repair robustness, default audits, and documentation checks.
- `tests/test_studio_v5_phase1.py`: Version 5 generation, audit metadata, fixes, CLI behavior, and defaults.
- `tests/test_studio_v5_phase2_preview_db.py`: preview, sample-data, and database-policy checks.
- `tests/test_studio_v5_phase2_target.py`: Jasper target-version compatibility checks.
- `tests/test_rag_semantic_phase2.py`: focused Phase 2 semantic ranking, role selection, bilingual labels, missing-Arabic behavior, and additive metadata checks.
- `tests/test_rag_profile_phase2.py`: profile grouping, semantic identifier hints, explicit-key priority, conservative SQL-join behavior, authenticated `/api/rag-plan`, `/api/rag-generate`, `/api/catalog`, `/api/sql-draft`, `/api/runtime`, and `/api/rag-memory` response evidence, missing-token rejection, value-free memory behavior, deletion and read-only policy, advisory conflict diagnostics, and RAG UI diagnostics strings.
- `tests/test_rag_phase3.py`: evaluator metric correctness, empty-case handling, and separate offline/model summary behavior.
- `tests/test_rag_phase4.py`: aggregate-only evaluation history, bounded retention, comparison deltas, and authenticated history routes.
- `tests/test_rag_oracle_catalog.py` & `tests/test_rag_oracle_catalog_cache.py`: bounded Oracle pagination, CSV catalog persistence, FK relationship caching, and annotation-preservation refresh checks.
- `tests/test_db_diagnostics.py`: Oracle JDBC step-by-step diagnostic and redaction checks.
- `tests/test_jrxml_textfield_label_recovery.py` & `tests/test_workspace_clear_pdf_preview.py`: bilingual JRXML label recovery and workspace preview cleanup guards.
- `tests/test_core_services_and_security.py`: unit coverage for `security.py`, `projects.py`, `queue.py`, `glossary.py`, `encoding.py`, and RAG large-catalog/embedding blueprint regressions.
- `tests/test_utility_drawer_playwright.py`: standalone Playwright browser verification script (defers missing-Playwright exit to `main()` so `unittest discover` succeeds cleanly).
- `scripts/ci_rag_quality.py`: standard-library CI runner executing `unittest discover` plus Phase 9–12 `--rag-eval`, `--rag-quality-threshold`, `--rag-quality-json-out`, `--rag-quality-verify`, and optional `--rag-quality-compare`.

### Golden files

`golden/default_config.input.jrxml` and `golden/default_config.expected.jrxml` cover default generation. `golden/minimal_parsed.input.jrxml` and `golden/minimal_parsed.expected.jrxml` cover minimal parsing and regeneration. `--check golden` compares output, while `--golden-update golden` rewrites expected files.

## Documentation files

- `docs/README.md`: documentation index.
- `docs/USAGE_AND_ARCHITECTURE.md`: user/developer guide with CLI, Python, API, runtime, and restoration notes.
- `docs/architecture.mmd`: editable Mermaid component diagram.
- `docs/architecture.png`: rendered architecture diagram.
- `docs/phase1-semantic-catalog.md`: Phase 1 semantic-layer checkpoint.
- `docs/phase2-semantic-resolution.md`: Phase 2 semantic-aware retrieval and plan-resolution checkpoint.
- `docs/phase3-rag-evaluation.md`: Phase 3 offline RAG evaluation API checkpoint.
- `docs/phase4-evaluation-analytics.md`: Phase 4 bilingual evaluation analytics checkpoint.
- `docs/phase5-evaluation-history.md`: Phase 5 bounded evaluation history and comparison checkpoint.
- `docs/phase6-advanced-evaluation-analytics.md`: Phase 6 trend and language-aware evaluation analytics checkpoint.
- `docs/phase7-configurable-evaluation-insights.md`: Phase 7 allowlisted metric selection and bounded trend visualization checkpoint.
- `docs/phase8-evaluation-quality-gates.md`: Phase 8 preparation for bounded thresholds and baseline regression quality gates.
- `docs/phase9-ci-quality-validation.md`: Phase 9 reproducible CLI and CI quality validation checkpoint.
- `docs/phase10-reproducible-evaluation-provenance.md`: Phase 10 deterministic corpus provenance checkpoint.
- `docs/phase11-quality-artifact-verification.md`: Phase 11 offline quality-artifact and policy-drift verification checkpoint.
- `docs/phase12-quality-artifact-comparison.md`: Phase 12 aggregate quality-artifact comparison checkpoint.
- `docs/project-phase1-12-report.md`: consolidated Phase 1–12 delivery, validation, and remaining-work report.
- `docs/code-quality-test-coverage-audit.md`: current code-quality, regression-suite, coverage, security, and archive audit.
- `docs/ARCHITECTURE.md`: this current-state file-by-file inventory.

## Security invariants

- Generated SQL is never executed automatically.
- Only catalog-backed tables and columns may be selected for new report plans.
- Tables exposing `HSCD` require the `$P{hscd}` tenant predicate.
- Read-only mode blocks writes, Java execution, and database access.
- Host/origin, authentication, request-size, and rate-limit checks remain before route dispatch.
- Model calls do not receive credentials, JDBC URLs, query results, or sample rows.
- Project and sample paths remain inside configured directories.
- Unsupported chart rendering remains explicit. Bar and pie configurations produce audit findings rather than silently emitting unsupported JRXML.

## Current validation boundary

The standard-library suite (`python -m unittest discover -s tests -p "test*.py"`) discovers **185 tests across 17 modules** and passes with **0 failures, 0 errors, and 4 expected environment skips** (the absent historical v4 module in `test_studio.py` and 3 POSIX shell-stub JDK tests on Windows).

JasperReports compilation, PDF rendering, browser interaction, and JDBC connectivity require configured external runtimes and were not validated in the recovered sandbox.

## Evolution rules

1. Keep `hmis_jrxml_studio_5.py` as the compatibility façade.
2. Add semantic metadata rather than replacing raw catalog identifiers.
3. Keep `ReportPlan` keys and API response keys backward-compatible.
4. Keep profile and presentation logic separate.
5. Preserve offline operation when optional runtimes and model services are unavailable.
6. Keep SQL reviewable and never execute it implicitly.
7. Add tests or smoke checks for each new catalog role, pair convention, and security invariant.
8. Update this document when a new source file, persistence format, route family, or external integration is introduced.
