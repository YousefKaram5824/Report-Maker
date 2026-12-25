# HMIS JRXML Studio

Version 5 is a standard-library Python web app and CLI for generating, restyling, auditing, and repairing JRXML to the DMS Light Mode Spec v9. Java/JasperReports and JDBC integrations remain optional subprocess tools.

## CLI

Run `python3 hmis_jrxml_studio_5.py --help` for the full CLI. Current options include `--queue`, `--queue-delivery-timeout SECONDS` (0 waits indefinitely), `--history-limit N`, `--page-preset PRESET`, `--excel-friendly`, `--archetype ID`, and `--rag-eval FILE`, `--host`, `--port`, `--no-browser`, `--lint-sql`, `--params-dir`, `--params-sheet`, `--compile-jasper`, `--spec-rules`, `--target-jasper-version`, `--title-en`, and `--title-ar`, alongside `--token`, `--read-only`, `--https`, `--no-audit-log`, `--rate-limit`, `--java-home`, `--jasper-home`, `--check`, `--golden-update`, and `--audit-only`.

`--queue` is for `--batch-dir INPUT --out-dir OUTPUT`. It emits `queue_report.html` and `migration_report.json`. `--queue-delivery-timeout` controls a waiting queue delivery; auto-delivery is used by batch mode. The web queue defaults to manual delivery and can be changed in the UI. A positive timeout marks a waiting item failed.

`--page-preset` opts into A4/A3 dimensions and margins. `rescaleColumnsOnPreset` defaults to true and rescales columns only when a page preset is set. `--excel-friendly` writes an additional `_x.jrxml` derivative. `--archetype ID` maps declared fields to a built-in archetype without inventing fields.

Authentication uses bearer or session-cookie tokens. `--read-only` blocks write endpoints. TLS can use a supplied certificate or `--https auto`; the latter requires OpenSSL and creates a self-signed certificate. Use `--allow-db-over-lan` only on a trusted network. `/api/runtime` reports database eligibility, queue counts, and whether this user's autosave can be recovered.

## HTTP API and local data

Projects, autosaves, and fragment overrides are stored below `--work-dir`. Project names retain Unicode letters and digits, spaces, periods, underscores, and hyphens. Unsafe characters are replaced, and sanitized names receive a stable six-hex SHA-256 suffix to avoid collisions. Project paths remain confined to the projects directory. Autosaves are token-scoped when authentication is configured.

Queue routes include `GET /api/queue/status` (slim by default; `?full=1` retains legacy details), `GET /api/queue/item?id=...` (full item on demand), and `POST /api/queue/skip` (mark a waiting item skipped/failed). The queue caps retained items and uses run IDs to discard stale worker results. Delivery ZIP entries use UTF-8 names. The worker stores compiled Jasper bytes only until delivery.

`GET /api/rag-memory` lists learned, value-free term-to-column mappings, and authenticated `POST /api/rag-memory/delete` removes selected mapping indexes. The web UI renders these mappings with selection checkboxes and delete controls. `POST /api/logout` clears the session cookie. Glossary routes include `GET /api/glossary/export` for UTF-8 CSV with BOM and the existing import/save routes. Parameter dictionary export is `GET /api/params-dict/export`; it includes `name`, `labelEn`, `labelAr`, `class`, `default`, `description`, and `usedBy`. These export routes are read-only.

The glossary is represented as `{"terms":[{"en":"Clinic","ar":"عيادة","source":"user"}]}`. Glossary translation matches English/Arabic tokens and phrases. Catalog-source glossary terms can be edited, which changes their source to `user`. The parameter dictionary is keyed by parameter name and stores labels, Java class, default, and description.

`POST /api/sql-draft` returns a proposed SQL statement, table list, aliases, confidence, join notes, and lint findings. It translates request terms through the glossary before ranking tables. It selects qualified columns, avoids silent cross joins, uses shared specific join keys ahead of HSCD, and reports weak joins. Review the draft and aliases before using it; the draft is not automatically inserted into the active report.

## Generator options

New behavior is opt-in, and the defaults retain the existing builder path:

- `kpiLayout`: `cards` (default), `strip`, or `compact`. The latter two are transformed after normal XML generation.
- `charts`: rows with `type`, `categoryField`, `valueField`, `title`, and optional `maxItems` (default 8). Bar-chart rows are accepted by the configuration but not rendered. Pie charts are not emitted. Audits report `CHART_BAR_UNIMPLEMENTED` or `CHART_PIE_UNSUPPORTED` for configured rows.
- `arabicIndicDigits`: global default `false`; a column may independently set `arabicIndicDigits`. Opted-in Arabic-branch numeric and date fields use Java formatting and translate digits and separators. The global option also covers KPI and group-count variables. Manually review expressions with custom value types.
- `useFragments`: default `false`. When enabled, fragments under `studio_data/fragments/` take precedence over packaged examples under `hmis_jrxml_studio/fragments/`.
- `rescaleColumnsOnPreset`: default `true`, effective only when `pagePreset` is selected. Auto-width allocation uses exact-sum integer widths and reports when its minimum width had to be reduced.

Fragment JSON schema:

```json
{"schemaVersion":1,"enabled":true,"elements":{"<elementKey>":{"x":0,"y":0,"width":100,"height":20,"textEn":"Label","textAr":"عنوان","fontSize":9}}}
```

`GET /api/fragments` and the backward-compatible `/api/fragment-overrides` expose raw JSON, loaded overrides, rejection details, and the user folder path. Known keys are `header.logo`, `header.hospitalEn`, `header.hospitalAr`, `header.titleEn`, `header.titleAr`, `header.printedAtEn`, `header.printedAtAr`, `header.printedByEn`, `header.printedByAr`, `header.summaryEn`, `header.summaryAr`, `header.filterBox`; `footer.rule`, `footer.brand`, `footer.pageEn`, `footer.pageEnTotal`, `footer.pageAr`, `footer.pageArTotal`; `continuation.titleEn`, `continuation.titleAr`, `continuation.hospitalEn`, `continuation.hospitalAr`, `continuation.rule`; and `noData.box`, `noData.messageEn`, `noData.messageAr`. The XML transformer currently applies only selected title, noData-message, and footer-brand keys; other accepted keys are not applied. The UI shows raw files and status. Content bounds, minimum font size, Arabic italic markup, and one logo/title overlap case are checked. Font-family and required noData preservation checks are incomplete. Rejected overrides are not yet consistently surfaced in every generated audit path.

Generated versions store JRXML, config, and audit data in the project file, with up to 20 versions per report and a 2 MB JRXML cap per version. Up to 20 undo snapshots per report are persisted. Older history entries restore JRXML only and are identified as legacy.

## Runtime and preview

`POST /api/preview` accepts JRXML, sample data, parameters, and language. Preview page size is remembered in each report configuration. The preview panel displays helper and target compatibility warnings. Java subprocesses and sample data retain their existing limits. Java/Jasper compilation, PDF rendering, TLS, browser behavior, and database connectivity have not been verified for this Round 6 change.

## Verification

Manually verify these workflows in a browser or on a configured Java/Jasper installation:

1. Save two projects with distinct Arabic names and confirm they remain separate.
2. Draft SQL for joined tables; inspect qualification, aliases, specific join keys, and join notes.
3. Exercise manual and auto queue delivery, timeout behavior, skip, retries, and stale-run handling.
4. Auto-fit a wide report and confirm the returned column widths sum to the content width.
5. Apply a page preset and confirm column widths rescale.
6. Try accepted and rejected fragment overrides; review the rejection status and audit warning.
7. Preview `strip` and `compact` KPI layouts in PDF.
8. Preview a bar chart in PDF; confirm the pie-chart unsupported notice.
9. Confirm Arabic-Indic digits appear only in Arabic output.
10. Edit glossary and dictionary tables, filter/sort rows, save/discard, and export CSV.
11. Restore a saved version and confirm its JRXML, config, and audit are restored.
12. Log out and confirm the session cookie is cleared.
13. Recover the autosave for the current user and confirm a different token does not recover it.

The validation record above is the authoritative scope for this continuation. Browser interaction and external Java/JasperReports compilation still require a configured runtime or browser session.

## Source layout

`hmis_jrxml_studio_5.py` is the executable and import-compatible façade. Its companion `hmis_jrxml_studio/` package contains defaults, authoring, queue, project, security, glossary, parameter-dictionary, and fragment logic, plus the inline UI template. Keep the package beside the entry point.


## Offline RAG Phase 1

`POST /api/rag-generate` uses an offline, table-aware catalog index to rank schema columns, extract a bilingual `ReportPlan`, and draft review-only SQL. The existing response keys (`config`, `retrieved`, `jrxml`, `audit`, and `generationNote`) remain; the response now also includes `plan`. Retrieved items include the owning table, normalized score, match reasons, and a `suggestionOnly` flag. Items below the minimum relevance threshold are suggestions only and are not silently used to build a report.

The index reads schema-export rows, the built-in catalog, and current-report fields, and caches the result by content hash. English/Arabic normalization and editable offline abbreviations are in `hmis_jrxml_studio/rag/synonyms.json`; persisted glossary pairs are merged into the ranking synonyms for RAG generation. Arabic labels use catalog comments or glossary entries. Missing Arabic labels remain blank in the report config and are marked `needs_translation` in the plan.

Generated SQL uses catalog identifiers, selected join keys, lowercase Jasper parameters, and `$P{hscd}` filters for included tables that expose `HSCD`. It is never executed automatically. Review the SQL, join notes, lint findings, unresolved terms, and warnings before using it. The plan-first review UI, `POST /api/rag-plan`, follow-up edits, and CLI description flags are documented below.

## Offline RAG Phase 2

The Create a report panel builds a plan before generating a report. The RTL-aware request box has up to four examples derived from the loaded schema catalog. Show plan returns a review card with removable catalog-bound fields, groups, measures, and filters; catalog search can add choices. Ambiguous gross/net amounts and unresolved catalog terms show clickable choices when the catalog has candidates. The SQL draft is collapsed by default, editable for catalog-backed plans, linted, and checked against the plan's output field names and order. Create report stays disabled until the reviewed plan has output fields and valid SQL. SQL is never executed by planning, linting, or report creation.

`POST /api/rag-plan` returns the plan, retrieved metadata, draft output fields, lint findings, and status without building or saving JRXML. `POST /api/rag-generate` accepts the edited plan and SQL. Both routes use the shared Host/Origin, token, JSON content-type, request-size, rate-limit, and read-only checks.

Follow-up edits accept bounded deterministic English/Arabic commands such as `group by department`, `remove patient name`, and `أضف التاريخ`. Undo restores the previous plan. Each changed field must match the loaded catalog. Without catalog lineage, the bundled doctor-income template remains fixed; load a schema export to edit its SQL or field choices. Current report fields can inform retrieval, but a new query still needs catalog table lineage.

CLI examples:

```bash
# Print the offline plan as JSON, using the bundled catalog
python3 hmis_jrxml_studio_5.py --describe "total net income by department" --plan-only

# Use a TOAD schema export and write reviewed-draft JRXML
python3 hmis_jrxml_studio_5.py --describe "doctors' income by department" --schema schema.csv --out doctor_income.jrxml
```

`--schema` accepts the existing standard-library CSV/XLSX schema export format. `--plan-only` prints the plan JSON and does not create JRXML. For generation, `--out` is required. The existing `--output` option remains unchanged for input-JRXML CLI mode.

### Phase 2 manual click checks

1. Load a CSV/XLSX schema export and confirm the four examples reflect its catalog fields. Try an Arabic request and confirm the request box follows RTL direction.
2. Show a plan. Remove a chip, add a field in each category, and confirm every chip shows its table, column, and selection reason.
3. Use a schema containing both gross and net amount fields. Confirm the clarification choices update the measure and SQL.
4. Edit SQL to add a second statement, change a SELECT alias, and remove a required `$P{hscd}` predicate. Confirm lint/server validation blocks report creation. Restore valid SQL and create JRXML.
5. Apply `group by department`, `remove patient name`, and `أضف التاريخ` separately. Confirm the change note and Undo restore the prior plan.
6. With no schema export, confirm the no-schema choices appear. Load a schema export from the button. With an active report, select Use current report fields and confirm the lineage limitation is explained.
7. Run the CLI plan-only and generation examples above. Confirm plan-only prints JSON and generation writes only JRXML; verify no SQL is executed.

Phase 2 delivery is limited to planning and UI/CLI authoring. The bundled fallback SQL and current-report-only fields do not support editable, newly drafted SQL without catalog table lineage. SQL lint is advisory; server-side validation enforces a single catalog-bound SELECT, exact output fields, permitted tables, and required tenant predicates.

## Report-Maker RAG Phase 3: optional language model

Model features are disabled by default. The offline planner and retrieval remain available without a model service or network connection. Use these flags with the web app or `--describe`:

```bash
# Local OpenAI-compatible chat endpoint (for example, Ollama)
python3 hmis_jrxml_studio_5.py --describe "doctor income by department" --plan-only --llm-url http://127.0.0.1:11434/v1 --llm-model local-model

# Optional semantic ranking. The endpoint must expose an embeddings route.
python3 hmis_jrxml_studio_5.py --describe "doctor income by department" --plan-only --llm-url http://127.0.0.1:11434/v1 --llm-embed-model embedding-model

# Remote endpoints require an explicit opt-in
python3 hmis_jrxml_studio_5.py --describe "doctor income by department" --plan-only --llm-url https://llm.example/v1 --llm-model model-name --llm-allow-remote
```

The API key is read only from `REPORT_MAKER_LLM_KEY`. The application does not log or save the key or full prompt. A model receives the request and up to 40 retrieved table/column names, types, and comments. It receives no query results, sample rows, credentials, or JDBC URLs. The UI displays a notice whenever chat or embedding model transmission is enabled. RAG POST requests retain the shared security checks.

Model output must be JSON. Plans are checked against retrieved catalog identifiers. Model SQL is restricted to a single comment-free `SELECT`, retrieved catalog tables and columns, accepted join keys, declared parameters, and required `HSCD = $P{hscd}` filters. Invalid JSON, validation failures, timeouts, endpoint errors, and unusable responses fall back to the offline planner. SQL generation still uses the existing catalog-grounded authoring path. Generated SQL is review-only and never executed automatically.

`--llm-embed-model` enables semantic reranking only when explicitly supplied. It sends the request and retrieved metadata to the endpoint's embeddings route. Vectors are cached at `studio_data/rag_embeddings.json` or below the configured `--work-dir`, keyed by catalog metadata hash. Embedding scores are combined with BM25, which retains the larger weight. In `--read-only` web mode, vectors are not written to disk.

### Phase 3 manual checks

1. Start without LLM flags. Confirm offline planning works and no model notice appears.
2. Configure a local OpenAI-compatible endpoint. Confirm the UI notice appears and inspect endpoint logs for the request and retrieved metadata only.
3. Return invalid JSON, an unknown identifier, unsafe SQL, a missing tenant predicate, an unapproved join, and an undeclared parameter in separate runs. Confirm fallback to the offline plan.
4. Stop the endpoint or force a timeout. Confirm fallback without exposing exception details in the UI.
5. Try a remote URL without `--llm-allow-remote`. Confirm transmission is refused and offline planning remains available. Use remote opt-in only with a trusted endpoint.
6. Enable embeddings and confirm retrieved ordering can change and vectors are cached. Repeat with `--read-only` and confirm no cache file is written.
7. Confirm SQL is never executed by planning, linting, or report creation.

Phase 4 has started with request-term-to-column memory. After a user edits a plan and successfully creates JRXML, the app stores normalized report terms and selected catalog identifiers in `studio_data/rag_memory.json` (or the configured `--work-dir`). It does not store the full request or data values. Learned mappings add a capped retrieval boost. Mapping terms are limited to general report vocabulary and terms present in the selected catalog field's metadata. The file is created empty with schema version 1 and populated by qualifying report creation.

`--rag-eval FILE` loads an editable JSON list such as `examples/rag_eval_15.json` and reports mean precision, recall, table accuracy, and per-case results. The corpus contains 15 English and Arabic requests and expected table/column identifiers. Offline mode always runs; model mode is included when the configured optional model planner is available. The learned mappings are viewable and removable through the UI and API.

CI quality-gate and provenance flags (Phases 9–12):

- `--rag-quality-threshold METRIC=VALUE` (repeatable): evaluate allowlisted aggregate metrics (`precision`, `recall`, `tableAccuracy`, `passed`, `cases`) against minimum thresholds in `--rag-eval` mode. Exits with status `3` when any threshold fails.
- `--rag-quality-json-out FILE`: write an aggregate-only, deterministic JSON quality artifact including corpus SHA-256, basename, case count, contract version, and sorted thresholds (no per-case request rows).
- `--rag-quality-verify FILE`: verify a local quality artifact offline against the supplied `--rag-eval` corpus and optional thresholds without modifying files. Exits with status `4` on provenance or policy drift.
- `--rag-quality-compare LEFT RIGHT`: compare two local aggregate quality artifacts for compatibility and metric deltas. Exits with status `5` on regression.

Chart controls remain intentionally disabled for rendering. Configured bar rows produce `CHART_BAR_UNIMPLEMENTED` audit findings, and pie rows produce `CHART_PIE_UNSUPPORTED`; no chart bands are emitted.

## Verification status

`python3 -m py_compile` passes for the edited Python files. The RAG evaluation command runs against the bundled corpus. The installed regression suite was also run with `python3 -m pytest tests --ignore=tests/test_studio.py`; it reported 65 passed and 22 failed. The failures are retained as known archive/baseline issues unless they are directly caused by this continuation. Java/JasperReports compilation was checked only for environment availability and requires an external compatible runtime.

## Oracle connection check

`--db-check` tests the Oracle JDBC connection step by step with `--jdbc-url`, `--db-user`, `--driver-jar`, and `--driver-class`; the password is prompted for or read from `HMIS_DB_PASSWORD`. See `docs/oracle-database-tools.md`.

On web-app startup, the Studio loads optional connection settings from gitignored `studio_data/db_config.local.json`, environment variables (`HMIS_JDBC_URL`, `HMIS_DB_USER`, `HMIS_DB_PASSWORD`, `HMIS_DB_DRIVER_JAR`, `HMIS_DB_DRIVER_CLASS`), and CLI flags. If a cached schema catalog (`studio_data/oracle_catalog.csv`) does not exist yet and the connection succeeds, all table and column metadata is fetched once and persisted locally as a UTF-8 CSV file for offline RAG use; subsequent runs load the cache directly without re-fetching schema metadata. Use `--no-auto-db` to skip startup connection checks or `--refresh-db-catalog` to re-sync schema changes. `GET /api/db/status` reports connection and cache status without exposing credentials. The TOAD Schema Explorer uses `GET /api/catalog/tables` (real-time prefix filter + pagination) and `GET /api/catalog/table-columns` (side-by-side column view).

## First-Time Server Setup

1. **Prerequisites:** Python 3.10+, JDK 7 (for iReport 5.6.0 / JasperReports 5.6.0 compilation and PDF preview), and Oracle JDBC driver JAR (`ojdbc7.jar`).
2. **Local database config:** Copy `studio_data/db_config.local.json.example` to `studio_data/db_config.local.json` (gitignored) and fill in `jdbcUrl`, `username`, `password`, and `driverJar`.
3. **Start the app:**
   ```powershell
   python .\hmis_jrxml_studio_5.py
   # If port 8765 is in a Windows excluded port range, use another port:
   python .\hmis_jrxml_studio_5.py --port 9000
   ```
4. **Automatic first-run cache:** On first start when `studio_data/oracle_catalog.csv` is absent, the Studio connects once over a single JDBC session, saves `oracle_catalog.csv` and `oracle_relationships.csv` locally (both gitignored), and auto-applies portable annotations from `hmis_jrxml_studio/rag/hmis_seed_knowledge.json`. Subsequent starts load directly from CSV without re-fetching schema metadata.
5. **Non-destructive refresh:** Running with `--refresh-db-catalog` re-syncs Oracle metadata while preserving curated `TABLE_DOMAIN`, `TABLE_PURPOSE`, `COLUMN_PURPOSE`, `RAG_PRIORITY`, and `RAG_ENABLED` edits.
6. **Cross-schema refresh:** Pass `--db-schemas HMIS,FMIS` alongside `--refresh-db-catalog` to query `ALL_TAB_COLUMNS` across allowlisted schemas (for example `INV_*`, `DMS_*`, and `ACR_*` tables) while preserving each table's `OWNER`.
