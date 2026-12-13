# HMIS JRXML Studio

Version 5 is a standard-library Python web app and CLI for generating, restyling, auditing, and repairing JRXML to the DMS Light Mode Spec v9. The optional Java/JasperReports runtime enables report compilation and preview; JDBC tools also require an allowlisted driver JAR.

## CLI

Run `python3 hmis_jrxml_studio_5.py --help` for the complete command-line interface. Round 5 adds `--token`, `--read-only`, `--https CERT KEY` or `--https auto`, `--no-audit-log`, `--rate-limit N`, `--queue`, `--history-limit N`, `--page-preset PRESET`, `--excel-friendly`, and `--archetype ID` to the existing CLI.

`--java-home PATH` selects a valid JDK before an existing valid `JAVA_HOME` or automatic detection. `--jasper-home PATH` selects a JasperReports/Jaspersoft installation. `--allow-db-over-lan` enables database endpoints on non-loopback binds; credentials and query data then travel over cleartext HTTP, so use this only on a trusted network. By default database endpoints are permitted only when Studio is bound to a loopback address. `/api/runtime` reports `dbAllowed`; the UI displays Oracle/JDBC tools only when `dbAllowed` is true and a JDBC driver is detected.

`--spec-rules PATH` loads data-only audit rules. `--audit-only FILE` audits JRXML without generating output. `--golden-update DIR` regenerates `*.expected.jrxml` files for `*.input.jrxml` fixtures; `--check DIR` compares generated reports with expected fixtures and returns a nonzero status on failure. UUID attributes are canonicalized for comparison. The current `golden/` fixtures are reconstructed bootstrap fixtures from this restored `hmis_jrxml_studio_5.py` tree, **not the user's original goldens** or evidence of parity with the missing `hmis_jrxml_studio_5_1.py`.

## Feature round 5

#### `--token TOKEN`

Requires bearer or session-cookie authentication. Non-loopback binds create a token if one is not supplied and print a login URL. The first visit to `/?token=...` sets an HttpOnly, SameSite=Strict cookie and redirects to `/`.

#### `--read-only`

Blocks project saves/deletes, autosave, queue changes, glossary/dictionary edits, Java preview/compile, database access, and sample-data writes. It leaves project loading and downloads available.

#### `--https CERT KEY` or `--https auto`

Loads a supplied certificate and key, or creates a self-signed certificate below `--work-dir/tls/` when OpenSSL is installed. A browser warning is expected for the self-signed option. Database endpoints on a non-loopback bind require HTTPS or explicit `--allow-db-over-lan`.

#### `--no-audit-log`

Disables the rotating JSONL request log at `--work-dir/audit.log`. The log records request metadata only, not bodies, SQL, tokens, cookies, JDBC URLs, or credentials.

#### `--rate-limit N`

Sets the heavy-request token-bucket rate and burst capacity in requests per minute. The default is 20.

#### `--queue`

With `--batch-dir INPUT --out-dir OUTPUT`, emits `queue_report.html` beside `migration_report.json`. The report includes status, audit counts, fixes, and structural diff. Batch mode summarizes sequential migration results; it does not drive the live web queue worker.

#### `--history-limit N`

Sets the per-report browser undo snapshot limit. Generated-JRXML version history remains capped at 50 and is memory-only.

#### `--page-preset PRESET` and `--excel-friendly`

Presets include `A4-portrait-normal`; both options are opt-in. `--excel-friendly` writes an extra `<name>_x.jrxml` derivative. Batch mode accepts these options too.

#### `--archetype ID`

Maps declared fields from an input JRXML to a built-in archetype using the existing RAG field ranking, with declared-field pattern matching as a fallback. It reports unmatched slots and does not invent fields.

### Endpoint groups and local data

`/api/project/*` saves and loads schema-version-1 `*.hmisproj` JSON files under `--work-dir/projects/`. The JSON shape has `schemaVersion`, `name`, `reports`, `glossary`, `parameterDictionary`, `settings`, and `updatedAt`. Each report stores its name, config, source/generated JRXML, last audit, status, and timestamp. Credential-like keys are removed before project/autosave writes. The UI autosaves to `--work-dir/autosave/workspace.json` every 30 seconds. Undo/redo snapshots and generated-version history are memory-only and are lost when the server exits.

`/api/queue/*` serializes report generation and waits for a user to mark a report delivered before advancing. The UI ZIP action includes only delivered JRXML reports. `/api/glossary` stores `{"terms":[{"en":"Clinic","ar":"عيادة","source":"user"}]}` in `--work-dir/glossary.json`; glossary export is UTF-8 with BOM. `/api/params-dict` accepts an object keyed by parameter name, with `labelEn`, `labelAr`, `class`, `default`, and `description` values. `/api/params-dict/used-by` reports project use. The UI currently edits the glossary and parameter dictionary as JSON text rather than table rows.

`/api/archetypes` lists six JSON archetype definitions under `hmis_jrxml_studio/archetypes/`. Each file contains `id`, `name`, `orientation`, and `slots`; a slot has a name, kind, labels, and declared-field patterns. `/api/archetype/apply` returns matched and unmatched slots. `/api/sql-draft` returns a catalog-grounded SQL proposal and lint findings for review; it honors `REFERENCED_TABLE`/`REFERENCED_COLUMN` or `FK_TABLE`/`FK_COLUMN` metadata when present, otherwise join selection is heuristic. It does not populate the active query. `/api/auto-width` calculates widths from header text and catalog `DATA_LENGTH`. `/api/fragment-overrides` reads optional JSON under `--work-dir/fragments/`.

### Verification

Run the Studio manually and check these workflows in a browser: token login and redirect; the read-only banner and disabled controls; HTTPS using a self-signed certificate; enqueue one report, mark it delivered, and download the delivery ZIP; save and load a project; exercise Undo and Redo; run the PDF preview in English and Arabic; change the A4/A3 preview size; apply a single fix and revert it. These browser and external-runtime checks have not been run in this sandbox.

The only permitted code check for this delivery is `python3 -m py_compile` on the edited Python files. No tests, golden checks, or lint checks are part of this delivery.

## Java and JasperReports runtime

At startup the application searches for a usable JDK and an iReport/JasperReports installation, including `JAVA_HOME`, `PATH`, Windows JDK registry entries, common install folders, explicit `--jasper-home`, `JASPER_HOME`, `IREPORT_HOME`, and Windows iReport registry entries. A full JDK with both `java` and `javac` is needed; a JRE alone is insufficient. Valid explicit `--java-home` takes precedence over an already valid `JAVA_HOME`, which takes precedence over automatic detection. Automatic JDK discovery retains its JDK 8 preference.

Runtime information includes `jasperVersion` (parsed version of the selected JasperReports engine JAR), `jasperJar` (selected JAR path), and `javaMajor` (parsed compiler major version), plus any detection warnings. Compatibility warnings are exposed as `targetWarnings` in runtime, compile, and preview results when applicable, and as part of audit target compatibility details. Warnings are advisory, not compile guarantees. The target selector accepts `auto`, `6.x`, `6.20.6`, `7.x`, and `7.0.x`; `auto` preserves the existing generated output. JasperReports 7 changed the JRXML/JRTX parsing format; legacy JRXML requires conversion in Jaspersoft Studio 7+ before library-only loading.

## Preview and optional Oracle/JDBC tools

`POST /api/preview` accepts `xml`, `sampleData`, `params`, and `lang` (`L`, `A`, or `both`). Set `params.html` to request optional base64 HTML alongside the PDF. The response provides base64 PDF output per language, page counts, elapsed time, and helper warnings. Sample data is capped at 2 MB and Java subprocesses at 120 seconds. `POST /api/sample-data/generate` creates repeatable sample rows from declared JRXML fields and Java classes; output is sandboxed under `studio_data/samples/` or the directory passed with `--work-dir`.

`POST /api/db/introspect` and `POST /api/db/sample-rows` accept JDBC connection information and a query. The eighth QueryHelper stdin line contains ordered bind pairs encoded as standard Base64 UTF-8 `type:value` components, joined by commas; the line is empty if there are no binds. The protocol retains the eight-line ordering. JDBC credentials and bind values are supplied through stdin only, not command-line arguments, environment variables, temporary files, logs, or responses. An encoded bind line over 64 KB is rejected. JDBC JARs must be detected in configured allowlisted Jasper/JDBC roots. Without Java, JasperReports, or an allowlisted driver, endpoints return a clean runtime-unavailable result.

The Java helper sources are embedded in `hmis_jrxml_studio/java_helpers.py`; this delivered tree does not contain a standalone `java/` directory.

## Source layout

Run `hmis_jrxml_studio_5.py` as the CLI entry point; it retains the import-level API. Its companion `hmis_jrxml_studio/` package contains shared constants, defaults, built-in rules, runtime discovery, Jasper compatibility profiles, Java helper source, and the web UI template. Keep this package beside the entry-point script when copying or deploying the Studio.

For runnable CLI, Python, and HTTP API examples, the core function reference, and a description of the architecture changes in this restored version, see [Usage and architecture](docs/USAGE_AND_ARCHITECTURE.md).

Several controls are scaffolds rather than completed output features: chart data is validated but charts are not rendered; `kpiLayout` is exposed but does not change generated layout; fragment overrides can be loaded but are not applied by `build_jrxml`; Arabic-Indic number glyph shaping is not implemented. Generated JRXML must be reviewed before use.
