# HMIS JRXML Studio Changelog

## Feature round 5 — Phase 0: repository hygiene and inspected-code assumptions

- Added ignore rules for Python caches, generated class files, autosave/audit state, project temp files, and scratch paths; `studio_data/samples/` remains eligible for tracking. Added LF normalization rules for Python and JRXML files.
- Added `docs/README.md` identifying the root README and changelog as canonical. The named duplicate documents and usage PDF were absent at inventory time; earlier patch and file-list artifacts were already under `delivery/` and remain there. No files were deleted.
- Assumptions from inspecting the restored implementation: `build_jrxml` reads configuration dictionaries and emits XML from the existing defaults; new keys must default to behavior-neutral values. `parse_existing_jrxml` and `parse_oracle_sql` return dictionaries consumed by the builder and UI. `audit_jrxml` returns checks and compatibility metadata, while `apply_fixes` operates on XML strings and returns a new result object. The HTTP handler performs Host/Origin checks and JSON size/content-type validation before route dispatch. The embedded UI is a single inline HTML/CSS/JavaScript document using same-origin `fetch`, inline event handlers/styles, and data-URL PDF embeds; security headers must allow those existing mechanisms.
- Phase 0 is complete for the files present in the restored tree. This work remains scoped to `hmis_jrxml_studio_5.py`, not the unavailable `hmis_jrxml_studio_5_1.py`.

## Feature round 5 — Phase 1: security hardening

- Added `security.py` helpers for urlsafe token generation, constant-time comparisons, bearer/cookie authentication, TLS certificate creation, response headers, per-IP token-bucket limits, and a rotating JSONL request audit log. Added `--token`, `--read-only`, `--https`, `--no-audit-log`, and `--rate-limit`. Non-loopback startup prints the access token and login URL. Runtime responses include `readOnly`, `authRequired`, and `https`.
- Applied the shared Host/Origin validation, JSON POST content-type check, request-size cap, generic route errors with server-side logging, and shared security headers to the new endpoints. The CSP permits inline scripts/styles and data/blob PDF display because the embedded UI uses inline handlers and PDF embeds.
- Assumptions: the restored `StudioRequestHandler.end_headers()` hook covers standard success and error responses; `log_request()` provides final status/duration capture; the project and glossary modules own their writes below `--work-dir`. Audit log writes are retained in read-only mode as operational security records.
- TLS, cookie handling, LAN binding, browser CSP behavior, and the interaction between read-only mode and every legacy UI control remain unverified. `--https auto` requires OpenSSL; its certificate is self-signed.

## Feature round 5 — Phase 2: project workflow, queue, glossary, and parameter dictionary

- Added atomic project save/load/delete and 30-second UI autosave with newer-than-project recovery, in-memory undo/redo stacks, and capped generated-version records. Added a one-worker serialized report queue and batch queue HTML summary. Added glossary persistence/import/export/translation helpers and parameter-dictionary normalization/usage APIs.
- Assumptions: project names are sanitized into safe filenames; queue inputs provide either config or source JRXML; catalog comments may contain Arabic equivalents in `ARABIC_COMMENT` or `COLUMN_COMMENTS_AR`; dictionary objects use the existing parameter-application shape.
- UI supports project save/load, per-report undo/redo, queue progress/delivery ZIP, glossary JSON editing/import, dictionary JSON editing, and basic version compare/restore prompts. History entries and undo snapshots are memory-only. The glossary/dictionary are JSON text editors, not tables. Dictionary CSV/XLSX import relies on the pre-existing parameter-sheet control; dictionary export is not implemented. Version restore updates generated JRXML but does not restore its original config/audit. Queue CLI output summarizes `batch_migrate` results rather than driving the web queue state machine.

## Feature round 5 — Phase 3: authoring options

- Added six archetype definitions, declarative page presets, a catalog/header-based auto-width endpoint, opt-in totals and number-format keys, an Excel-friendly derivative, and catalog-based SQL drafting with lint findings. Archetypes use the existing RAG field ranking over declared fields, with pattern matching as fallback. SQL drafting honors explicit reference-key metadata when present and otherwise uses heuristic joins. Added group `showCode`, drag/drop column reorder, and JSON controls for KPI layout and charts.
- Defaults are intended to preserve the existing generator path: page presets, Excel output, and explicit column options are opt-in. Output parity was not checked because the only permitted check is final Python compilation; reconstructed bootstrap goldens are not used for this feature round.
- `numberFormat` patterns cover basic integer/decimal/date output. Arabic-Indic digit formatting is not implemented. `kpiLayout` is accepted but not rendered differently. Chart fields are audited, but chart components or rectangle-based charts are not emitted. The fragment loader validates JSON overrides and exposes a read route, but overrides are not applied to the named builders. SQL table/column matching remains heuristic; explicit key hints are only as reliable as the supplied catalog metadata, and generated SQL is only a draft.

## Feature round 5 — Phase 4: preview, fixes, runtime flags, and CLI summary

- Added a PDF preview A4/A3 selector that rewrites page dimensions in the preview copy only, retained the rerun/open-in-new-tab controls, added before/after structural diffs for fixes and a single in-memory revert action, and added the runtime flags to the UI. Batch CLI prints report/status/error/warning/fix columns and emits `queue_report.html` when `--queue` is set.
- Assumptions: the existing preview subprocess still enforces its 2 MB and 120-second limits; the diff response from `apply_fixes` is the correct comparison format; `batch_migrate` already writes `migration_report.json` in the output directory.
- Preview page-size switching, PDF opening, single-fix revert, browser flows, and batch output were not exercised. The revert action retains one fix snapshot in the browser, not the project version-history stack.

## Feature round 5 — verification and delivery status

- No tests, golden fixtures, or lint gates were created, modified, or run for Feature Round 5. The only check permitted for the final handoff is `python -m py_compile` over edited Python files.
- Known unverified areas include Java/Jasper compilation and preview, Oracle/JDBC connectivity, TLS certificate/browser behavior, token login, HTTP security headers/CSP in a browser, queue concurrency, and all manual UI flows.
- Not started or incomplete: chart rendering, actual `kpiLayout` output changes, applying fragment overrides in `build_jrxml`, Arabic-Indic digit rendering, glossary/dictionary table UI, dictionary export, complete config/audit restoration from a project version, queue CLI using the live state machine, and browser/runtime manual verification.

## Bootstrap baseline — restored `hmis_jrxml_studio_5.py` tree

- Added reconstructed bootstrap golden fixtures (`DEFAULT_CONFIG` output and a minimal parsed report) because the original `golden/` directory was unavailable. These fixtures are **NOT the user's original goldens** and cannot establish parity with the missing `hmis_jrxml_studio_5_1.py` tree.
- Bootstrap golden status is reported separately from the user's original goldens; the original goldens were not run because they were not present.

## Fix round 4 — Section 1: QueryHelper bind transport

- Replaced the JSON eighth stdin line with ordered, comma-separated UTF-8 standard-Base64 `type:value` pairs; retained all eight protocol positions and the empty-line representation. Added a 64 KB guard and value-free Java conversion diagnostics with parameter position/class reporting, including `java.sql.Date` conversion.
- Added the requested inert PreviewHelper compatibility note and regression coverage for eight-line ordering, quotes-brace/backslash/newline/comma/colon/Arabic round-trip, empty binds, oversized binds, and password exclusion from argv, env, logs, temporary files, and response.
- Section 1 gates: focused Round 4 + Round 3 tests passed (22); `py_compile` passed; `pyflakes` passed; bootstrap goldens: pass. Full discovery ran 59 tests but remains blocked by the pre-existing `tests/test_studio.py` import of absent `hmis_jrxml_studio_4.py`. User's original goldens: NOT RUN. Java helper execution/compilation was not tested, per the Round 4 test-environment constraint.

## Fix round 4 — Section 2: runtime detection and target warnings

- Combined `find_ireport_home` results with existing search roots, selected the highest JasperReports engine JAR, reported discarded JARs, and exposed `jasperVersion`, `jasperJar`, and parsed `javaMajor` (including legacy `1.8.0_xxx` versions). Runtime detection now returns a new shallow mapping for cached results.
- Added advisory target/runtime family warnings to compile, preview, `/api/runtime`, and audit target compatibility. Added `--java-home`; validated precedence is explicit CLI JDK, valid `JAVA_HOME`, then existing auto-detection. Runtime GET/POST handlers now copy runtime mappings and independently calculate `dbAllowed`/`jdbcJars`.
- Section 2 tests include temporary fake JDKs/Jasper JARs, version parsing, two-server runtime response isolation, and audit/compile/preview warning propagation. Focused Section 1/2 + Round 3 + legacy target/preview suites passed (50 tests); full discovery ran 66 tests with one pre-existing import error (`hmis_jrxml_studio_4.py` absent); `py_compile` and `pyflakes` passed; bootstrap goldens: pass. User's original goldens: NOT RUN. Windows registry discovery, live Jasper compilation, and actual JDBC/runtime compatibility were not exercised in this Linux sandbox.

## Fix round 4 — Section 3: clean-report fixer no-op

- `_fix_dejavu` now parses quoted XML attributes and compares their values to required font settings, preserving already-compliant tags exactly and rewriting only explicit font settings that differ. Tags with no explicit font declaration remain unchanged (inheritance); self-closing repair remains well-formed.
- Added Round 4 tests for default-report byte-identical no-op, Arial repair, well-formed self-closing tags, and idempotence of the other fix IDs. Updated the prior self-closing regression input to contain an explicit incorrect font value.
- Section 3 focused tests passed. Full discovery ran 69 tests with the same single pre-existing import error from absent `hmis_jrxml_studio_4.py`; `py_compile` and `pyflakes` passed; bootstrap goldens: pass. User's original goldens: NOT RUN.

## Fix round 4 — Section 4: small robustness items

- Added a lazily built catalog consensus index keyed by uppercase column names, preserving the old result when classes conflict or any matching table omits a class. Reset/replacement is detected with the catalog object, and `guess_java_type` no longer rescans all columns on every lookup.
- IPv4-mapped IPv6 addresses are normalized before `is_loopback_bind`; unknown and empty host values remain fail-closed. Runtime UI still requires both a detected driver and `dbAllowed`, with the existing muted blocked-state note. POST `/api/runtime` now returns the same database eligibility fields as GET.
- Tests cover matching/conflicting/missing/absent catalog values and 100 lookups over a synthetic 120,000-column catalog in under 0.5 seconds, mapped IPv6, UI gates, and POST response eligibility.
- Section 4 focused Round 3/4 tests passed (15). Full discovery ran 73 tests with only the inherited missing `hmis_jrxml_studio_4.py` import error; `py_compile` and `pyflakes` passed; bootstrap goldens: pass. User's original goldens: NOT RUN.

## Fix round 4 — Section 5: defaults and sample data

- The restored defaults already use `System User` in `printedByExpr` and `make_as`; no personal-name output change was necessary. Re-ran `--golden-update` for the reconstructed bootstrap fixtures and then checked them successfully. They remain NOT the user's original goldens.
- Moved the em-space note to `constants.py`, the conservative target-facts block to `jasper_compat.py`, and replaced the entry-point constants banner with a pointer. Documented why `ROW_NUM` remains a reserved built-in exemption: the generated default report audits successfully but declares no `$F{ROW_NUM}` field; inspection found no such field reference in the generator (it uses `V_GRP_ROW_NUM` or `REPORT_COUNT` expressions). This is current behavior, not a proven runtime defect.
- Section 5 tests passed (3); `py_compile`, `pyflakes`, and bootstrap golden check passed. Full discovery remains blocked only by the inherited import error for absent `hmis_jrxml_studio_4.py`. User's original goldens: NOT RUN.

## Round 3 — Sections 1–3 (restored `hmis_jrxml_studio_5.py` tree only)

- Verified the existing shared-token type inference, catalog consensus, SQL code-span placeholder handling/bind-count check, and localhost/LAN database endpoint protections against `tests/test_studio_fix_round3.py`.
- Completed the missing UI protection: Oracle/JDBC tools now require both an available driver and `dbAllowed`; a muted explanation appears when a driver exists but the current bind does not allow database tools.
- Added a Round 3 regression test for the UI gate. All 17 tests in `test_studio_fix_round3.py` pass; `py_compile` and `pyflakes` pass. Full test discovery reports 54 tests run with one unrelated import error because `hmis_jrxml_studio_4.py` is absent.
- Bootstrap goldens: pass. User's original goldens: NOT RUN (absent). This entry does not represent or modify the missing 5_1 tree.

## Fix round 2 — Section 1 fix engine

- Fixed `force_dejavu` rewriting for both `<font>` and `<style>` tags, preserving valid self-closing forms and using double-quoted attributes in repaired tags.
- Made `declare_references` scan expression content and query parameters instead of the entire document, reuse shared built-in reference exclusions, insert parameters/fields in JRXML order, and skip fields absent from a parseable SELECT list with `skippedReasons`.
- Added per-fix XML/audit verification with rollback support through `apply_fixes(..., verify=True)` and exposed verification reasons through `/api/fix`.
- Corrected `add_nodata` to replace an existing non-`NoDataSection` mode and added Section 1 regression coverage. Section 1 gate: 30 tests passed; Java helpers remain runtime-dependent and untested here.

## Fix round 2 — Section 2 SQL parser

- Made top-level keyword matching tolerate arbitrary whitespace between keyword words.
- Made ORDER BY parsing and synchronization use comment-stripped text with preserved offsets, including trailing line/block comments and semicolons.
- Added positional ORDER BY mapping to parsed select-list fields and separated parameter type inference from numeric field-name inference (`candidate_id` remains a String parameter; `from_date` remains a Date).
- Added Section 2 regression coverage. Section 2 gate: 32 tests passed.

## Fix round 2 — Section 3 audit, rules, and goldens

- Implemented data-driven `regex_absent`, `regex_present`, and `attr_equals` evaluators with invalid-parameter failures reported as checks rather than exceptions.
- Applied a consistent severity policy: only failed `error` checks flip `passed`; failed `warning` and `info` checks remain visible and contribute to audit totals.
- Added top-level `errors` and `warnings` counts while preserving the existing `passed` and `checks` fields.
- Made missing or empty golden directories fail non-zero and made `--golden-update` create missing directories.
- Added the `Arial` regex rule and a second committed golden case. Section 3 gate: 34 tests passed; both golden cases passed.

## Fix round 2 — Section 4 preview and database helpers

- Updated embedded and standalone PreviewHelper sources with JSON date/number parsing, CSV headers/delimiters, Jasper context font properties, declared-parameter coercion, optional HTML export, and neutral `missingGlyphs: null` metadata.
- Added Python-side JDBC validation for SELECT/WITH-only Oracle URLs, rejected `$P!{...}` substitution, canonical ordered binds, base64 UTF-8 SQL protocol lines, and 400-style validation responses.
- Updated QueryHelper source with typed bind conversion, read-only connections, query timeouts, and rollback calls while preserving stdin-only credentials.
- Added mocked subprocess tests for protocol ordering, bind behavior, validation, credential non-leakage, and helper source contracts. Section 4 gate: 37 tests passed.
- Java helper compilation, JasperReports datasource behavior, and Oracle connectivity were not run in this environment, as required by the plan.

## Fix round 2 — Section 5 compatibility and small items

- Updated module usage text to describe the current Version 5 Phase 2.2+ application and generic `<this-file>` invocation.
- Added resolved-path containment tests for Jasper home allowlists.
- Changed HTTP runtime configuration to read/write only `server.jasper_home_override`; the module global remains a default for non-server callers.
- Section 5 gate: 39 tests passed.

## Fix round 2 — Section 6 unused-local cleanup

- Removed four unused local assignments from SQL linting, SQL parsing, request validation, and request error handling; behavior is unchanged.
- Removed one unused test import. Section 6 gate: `py_compile`, all 39 unit tests, `pyflakes`, and both golden cases passed.

## Fix round 2 — Section 7 JDK and iReport auto-detection

- Added standard-library discovery for a usable JDK and iReport/JasperReports JARs, including Windows registry entries and common installation locations.
- Made `--jasper-home` optional and run environment configuration before CLI compilation/batch work or web-server startup. The full JDK requirement (`java` and `javac`) and runtime detection limits are documented in the README.
- Added tests for JDK validation, nested iReport JAR discovery, environment configuration, and startup ordering. Actual Windows/iReport runtime detection remains unverified without a Windows machine and installation.
- Section 7 gate: `py_compile`, all 43 unit tests, `pyflakes`, and both golden cases passed.

## Fix round 2 — Section 8 source modularization

- Kept `hmis_jrxml_studio_5.py` as the executable and compatibility façade while extracting constants, defaults, built-in rules, JDK/iReport discovery, Jasper target profiles, Java helper sources, and the web UI template into the `hmis_jrxml_studio/` package.
- Documented the new source layout and deployment requirement to keep the package next to the entry-point script. Existing CLI commands, import-level API, and tests remain compatible.
- Section 8 gate: Python compilation, Python 3.8 grammar checks for all 9 application files, all 43 unit tests, `pyflakes`, and both golden cases passed.

## Fix round 2 — Section 9 Windows Jasper classpath length

- Added compact Java directory-wildcard classpaths for oversized Windows iReport installations, while preserving explicit paths in directories containing filtered JasperReports versions.
- Applied the compact classpath to report compilation, preview helper compilation/execution, and database helper execution. Process-launch `OSError`s now return a clean runtime error instead of an uncaught server exception.
- Added regression coverage for large classpath compaction and ensuring excluded Jasper JARs are not reintroduced.
- Section 9 gate: Python compilation, Python 3.8 grammar checks, all 44 unit tests, `pyflakes`, and both golden cases passed. Live Windows/iReport preview should be retried on the target machine.

## Version 5 — Phase 1 quality gates

- Added `spec_rules.json`, loaded at startup with a fixed built-in v9 fallback. Rule files are data-only and accept only built-in check types; they cannot execute arbitrary code.
- Extended `audit_jrxml` with optional `ruleId`, `severity`, and `fixAvailable` metadata while preserving the existing `passed` and `checks[{name, passed, detail}]` shape.
- Added idempotent `apply_fixes(xml_text, fix_ids=None)` support for noData insertion, DejaVu font normalization, Arabic italic removal, missing field/parameter declarations, group-derived ORDER BY synchronization, and lowercase `lang`/`hscd` restoration.
- Added `POST /api/fix` with re-audit and `structuralDiff`; added Fix and Fix all controls to the audit UI.
- Added Phase 1 SQL lint codes: `MISSING_HSCD_FILTER`, `SELECT_STAR`, `FUNCTION_ON_INDEXED_COLUMN`, `IMPLICIT_DATE_CONVERSION`, `UNUSED_DECLARED_PARAM`, `UNDECLARED_PARAM`, and `GROUP_ORDER_MISMATCH`. Existing findings remain available.
- Added `--spec-rules`, `--check`, `--golden-update`, and `--audit-only` CLI options.
- Added a committed `golden/` starter pair and golden regression checker.
- Added `tests/test_studio_v5_phase1.py` covering linting, fixes, audit metadata, golden checks, and CLI gates.

## Version 5 — Phase 2.1 JasperReports version targeting

- Added `JASPER_TARGETS` with `auto`, `6.x`, `6.20.6`, `7.x`, and `7.0.x` profiles.
- Added `targetJasperVersion` to the configuration, CLI support through `--target-jasper-version`, and a web UI selector.
- Kept `auto` byte-compatible with the prior output. Explicit targets add an auditable XML comment and never silently remove report content.
- Added `target_compat` audit output. The verified 7.0.0 release-note break is reported for legacy JRXML: JasperReports 7.x cannot load 6.x-or-earlier JRXML with the library alone and requires conversion through Jaspersoft Studio 7+.
- Added Phase 2.1 tests for table consistency, aliases, auto-output preservation, 6.x behavior, and 7.x warnings.

The compatibility evidence used was the [JasperReports 7.0.0 official change log](https://sourceforge.net/p/jasperreports/news/2024/06/jasperreports-700-released/), the [Jaspersoft compatibility documentation](https://docs.actian.com/jaspersoft/jaspersoft-studio/user-guide/intro-version-compatibility/), and the [JasperReports XSD](https://jasperreports.sourceforge.net/xsd/jasperreport.xsd). Preview and Oracle database introspection were not started in this phase.

## Version 5 — Phase 2.2 preview and Oracle/JDBC introspection

- Added embedded `PreviewHelper.java` compilation in a temporary directory, with JSON/CSV sample filling, PDF export, language-specific runs, page counts, timings, and helper warnings.
- Added `POST /api/preview` with a 2 MB sample-data limit and a 120-second Java subprocess timeout. Added side-by-side English/Arabic PDF viewers, row-count controls, and an Arabic glyph/text-extraction warning in the web UI.
- Added deterministic, declared-class-aware `POST /api/sample-data/generate`; generated samples are stored only below `studio_data/samples/` or the `--work-dir` sandbox.
- Added embedded `QueryHelper.java`, `POST /api/db/introspect`, and `POST /api/db/sample-rows`. JDBC credentials and test-bind data are supplied through stdin only and are excluded from command lines, files, logs, responses, and project storage.
- Restricted JDBC driver discovery to driver-looking JARs in the already allowlisted Jasper/JDBC runtime roots. The database UI is hidden unless a driver is detected, and missing Java/Jasper/JDBC prerequisites return a clean `runtime unavailable` result.
- Added `tests/test_studio_v5_phase2_preview_db.py` covering runtime-unavailable behavior, declared Java classes, size/path limits, and credential non-leakage.

## Known limitations

- `build_jrxml` generates random UUIDs on each run. The golden checker canonicalizes only UUID attribute values before comparison; all other output remains compared and reported through a unified diff. This is necessary for deterministic regression checking without changing normal Spec v9 output.
- Java QueryHelper/PreviewHelper behavior (including Base64 bind decoding, date conversion, Jasper context behavior, helper compilation, and actual report filling) was not executed or compiled here. Python-side protocol construction and response handling are covered with mocked subprocess tests. Real JasperReports compilation/preview and Oracle connectivity were not verified because no JasperReports runtime or Oracle/JDBC driver was available.
- HSCD multi-tenancy lint uses the bundled catalog when a table has an explicit `HSCD` column; if a deployment catalog does not expose that column, the lint cannot infer the tenant requirement and will not invent one.
- The catalog-backed HSCD rule and SQL lint operate on the existing catalog structure; database-specific semantic validation remains outside the stdlib-only application.
- `ROW_NUM` remains in `BUILTIN_FIELD_NAMES`, so audits exempt it, but the current generated default report declares no `<field name="ROW_NUM">` and generator inspection found no `$F{ROW_NUM}` expression. Whether legacy sample templates require that exemption is unresolved; no output behavior was changed.

## Not started

- Phase 3: projects, queue, glossary, and parameter editor.
- Phase 4.
- Phase 5: token, HTTPS, read-only mode, and audit log.

## Phase status

Round 3 Sections 1–3 and Round 4 Sections 1–6 are complete for the restored `hmis_jrxml_studio_5.py` tree; focused gates pass. Full discovery retains one inherited import error because `hmis_jrxml_studio_4.py` is absent. The missing `hmis_jrxml_studio_5_1.py` and original golden fixtures were not available; bootstrap-golden passes do not establish parity with them.

## Fix round 4 — Section 6: documentation

- Consolidated README verification guidance; documented `--java-home`, `--allow-db-over-lan`, runtime `dbAllowed`, the Base64 `type:value` bind line, `targetWarnings`, and Jasper/JDK runtime version metadata. Removed references to standalone `java/` source files absent from this delivered tree.
- Renamed the inherited “Current plan” headings to “Fix round 2”, retained the Round 3 completion record, and added Round 4 Section 5/6 and Not started status notes. Added a regression test that every CLI option from `--help` appears in the README.
- Section 6 regression passed, and the README now mentions every CLI flag from `--help`. Across all available tests, 76 tests passed; full discovery reports one inherited import error because `tests/test_studio.py` imports absent `hmis_jrxml_studio_4.py`. `py_compile`, `pyflakes`, and bootstrap golden check passed. User's original goldens: NOT RUN.

## Follow-up — Pylance diagnostics on the restored entry point

- Added explicit optional type annotations/default handling for nullable config, SQL, bind, and name values; replaced nullable regex-list integer conversion with an explicit match fallback; and used a typed HTTP server subclass while retaining the `ThreadingHTTPServer` factory seam used by tests.
- Pyright on `hmis_jrxml_studio_5.py`: 0 errors, 0 warnings, 0 informations. All 76 focused tests pass; `py_compile`, `pyflakes`, and bootstrap golden checks pass. This addresses the diagnostics reproduced on this restored file, not a claim about the unavailable Windows `5_1` source.


## Feature round 6 — Phase 1: confirmed fixes

- Updated Unicode-safe project, queue, ZIP, and audit report names; SQL drafting with aliases, specific join-key prioritization, joined-table tenant filters, glossary translation, duplicate-column handling, and no-cross-join notes; queue run IDs, slim status, skip, timeout, delivery modes, and item caps; exact-sum auto widths; preset rescaling; stale rate-limit eviction; TLS key permissions; token-scoped autosave; logout; and inline version controls.
- Added the `/api/queue/item`, `/api/queue/skip`, and `/api/logout` routes and the `--queue-delivery-timeout` option. The live web queue uses the shared module-level report worker. The batch queue path uses a separate helper and was not confirmed to use the live `ReportQueue` state machine.
- Hygiene inventory found the four named duplicate documents absent. The named patch and modified-file lists were already in `delivery/`. No hygiene moves were needed. No Git commands were run.
- Assumptions: Unicode normalization is intentionally not performed; distinct unsafe inputs use deterministic SHA-256 suffixes. SQL join hints are trusted only as catalog metadata, and heuristic key matches may still need review. Manual delivery remains the web default; CLI/batch delivery is intended to be automatic.

## Feature round 6 — Phase 2: authoring and history

- Added opt-in `strip`/`compact` KPI XML transformation, per-column/global Arabic-digit UI controls, fragment schema examples and inspection UI, glossary and dictionary editable table interfaces, CSV exports, and persistent version/undo snapshots. Added `/api/glossary/export` and `/api/params-dict/export`.
- Bar and pie chart rendering are not implemented in the generated JRXML. Pie is explicitly unsupported. The current UI exposes chart rows, but the promised bar chart output and `CHART_PIE_UNSUPPORTED` audit warning are not complete. Arabic-Indic digit conversion is not wired consistently to numeric/date values, row numbers, KPI values, and group counts. Fragment rejection metadata is exposed by `/api/fragments`; rejected overrides are not consistently integrated as an audit warning. The fragment UI is read-only and displays files/status rather than editing JSON in-app.
- Assumptions: the fragment key names documented in README are the stable names used by the examples; package examples are defaults, and `studio_data/fragments/` takes precedence. Per-report version IDs use report names already used by the history API. Legacy versions lacking config/audit restore JRXML only.

## Feature round 6 — Phase 3 and documentation

- Added a per-report preview page-size config value, a collapsible preview warning area, and runtime queue/autosave metadata display. Reworked README's Verification section to list the requested manual checks. Added Round 6 assumptions, limitations, and not-started items here.
- The CLI batch path prints a summary line, but the requested summary line is not guaranteed on every CLI branch, including audit-only, golden update, and check paths. Batch `--queue` still needs review against the requirement to use the live `ReportQueue` state machine and produce all artifacts from its final state.
- Assumptions: preview page size is stored in the report config as `previewPageSize`; the current UI's warning data is shown as returned by preview/runtime endpoints. These behaviors require manual review in a browser and configured runtime.

## Feature round 6 — Known limitations / unverified

- No tests, golden checks, lint gates, or Git commands were run. The only permitted check is `python -m py_compile` over edited Python files.
- All Java/Jasper compilation and PDF output, TLS behavior, browser UI behavior, SQL execution semantics, queue concurrency, endpoint security behavior under configured tokens/read-only mode, and persistence across process restarts remain unverified.
- Pie charts are not emitted. Bar charts are not emitted. Arabic-Indic formatting is incomplete. Fragment rejection warnings are not yet guaranteed in the audit. Batch queue semantics and the all-command CLI summary requirement are incomplete.
- The four named documents for repository hygiene were absent; the patch and list artifacts were already in `delivery/`. `.pyc` files remain tracked, and Git was not used.

## Feature round 6 — Not started or incomplete

- Complete the bar chart implementation and Jasper XSD validation for any future pie-chart support; add the `CHART_PIE_UNSUPPORTED` audit warning.
- Finish Arabic-Indic replacement in numeric/date fields, row numbers, KPI values, and group counts, restricted to Arabic output.
- Ensure fragment rejection details are included in generated audits and complete override validation for all stable element keys.
- Rework batch `--queue` to drive `ReportQueue` itself, build migration/HTML outputs from its final state, and derive the printed table from that state.
- Emit the versioned CLI summary line on every applicable CLI path.
- Complete manual verification on the target Windows/Jasper environment. No claim of testing is made.
