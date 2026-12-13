# HMIS JRXML Studio Changelog

## Current plan — Section 1 fix engine

- Fixed `force_dejavu` rewriting for both `<font>` and `<style>` tags, preserving valid self-closing forms and using double-quoted attributes in repaired tags.
- Made `declare_references` scan expression content and query parameters instead of the entire document, reuse shared built-in reference exclusions, insert parameters/fields in JRXML order, and skip fields absent from a parseable SELECT list with `skippedReasons`.
- Added per-fix XML/audit verification with rollback support through `apply_fixes(..., verify=True)` and exposed verification reasons through `/api/fix`.
- Corrected `add_nodata` to replace an existing non-`NoDataSection` mode and added Section 1 regression coverage. Section 1 gate: 30 tests passed; Java helpers remain runtime-dependent and untested here.

## Current plan — Section 2 SQL parser

- Made top-level keyword matching tolerate arbitrary whitespace between keyword words.
- Made ORDER BY parsing and synchronization use comment-stripped text with preserved offsets, including trailing line/block comments and semicolons.
- Added positional ORDER BY mapping to parsed select-list fields and separated parameter type inference from numeric field-name inference (`candidate_id` remains a String parameter; `from_date` remains a Date).
- Added Section 2 regression coverage. Section 2 gate: 32 tests passed.

## Current plan — Section 3 audit, rules, and goldens

- Implemented data-driven `regex_absent`, `regex_present`, and `attr_equals` evaluators with invalid-parameter failures reported as checks rather than exceptions.
- Applied a consistent severity policy: only failed `error` checks flip `passed`; failed `warning` and `info` checks remain visible and contribute to audit totals.
- Added top-level `errors` and `warnings` counts while preserving the existing `passed` and `checks` fields.
- Made missing or empty golden directories fail non-zero and made `--golden-update` create missing directories.
- Added the `Arial` regex rule and a second committed golden case. Section 3 gate: 34 tests passed; both golden cases passed.

## Current plan — Section 4 preview and database helpers

- Updated embedded and standalone PreviewHelper sources with JSON date/number parsing, CSV headers/delimiters, Jasper context font properties, declared-parameter coercion, optional HTML export, and neutral `missingGlyphs: null` metadata.
- Added Python-side JDBC validation for SELECT/WITH-only Oracle URLs, rejected `$P!{...}` substitution, canonical ordered binds, base64 UTF-8 SQL protocol lines, and 400-style validation responses.
- Updated QueryHelper source with typed bind conversion, read-only connections, query timeouts, and rollback calls while preserving stdin-only credentials.
- Added mocked subprocess tests for protocol ordering, bind behavior, validation, credential non-leakage, and helper source contracts. Section 4 gate: 37 tests passed.
- Java helper compilation, JasperReports datasource behavior, and Oracle connectivity were not run in this environment, as required by the plan.

## Current plan — Section 5 compatibility and small items

- Updated module usage text to describe the current Version 5 Phase 2.2+ application and generic `<this-file>` invocation.
- Added resolved-path containment tests for Jasper home allowlists.
- Changed HTTP runtime configuration to read/write only `server.jasper_home_override`; the module global remains a default for non-server callers.
- Section 5 gate: 39 tests passed.

## Current plan — Section 6 unused-local cleanup

- Removed four unused local assignments from SQL linting, SQL parsing, request validation, and request error handling; behavior is unchanged.
- Removed one unused test import. Section 6 gate: `py_compile`, all 39 unit tests, `pyflakes`, and both golden cases passed.

## Current plan — Section 7 JDK and iReport auto-detection

- Added standard-library discovery for a usable JDK and iReport/JasperReports JARs, including Windows registry entries and common installation locations.
- Made `--jasper-home` optional and run environment configuration before CLI compilation/batch work or web-server startup. The full JDK requirement (`java` and `javac`) and runtime detection limits are documented in the README.
- Added tests for JDK validation, nested iReport JAR discovery, environment configuration, and startup ordering. Actual Windows/iReport runtime detection remains unverified without a Windows machine and installation.
- Section 7 gate: `py_compile`, all 43 unit tests, `pyflakes`, and both golden cases passed.

## Current plan — Section 8 source modularization

- Kept `hmis_jrxml_studio_5.py` as the executable and compatibility façade while extracting constants, defaults, built-in rules, JDK/iReport discovery, Jasper target profiles, Java helper sources, and the web UI template into the `hmis_jrxml_studio/` package.
- Documented the new source layout and deployment requirement to keep the package next to the entry-point script. Existing CLI commands, import-level API, and tests remain compatible.
- Section 8 gate: Python compilation, Python 3.8 grammar checks for all 9 application files, all 43 unit tests, `pyflakes`, and both golden cases passed.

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

## Known limitations / unverified assumptions

- `build_jrxml` generates random UUIDs on each run. The golden checker canonicalizes only UUID attribute values before comparison; all other output remains compared and reported through a unified diff. This is necessary for deterministic regression checking without changing normal Spec v9 output.
- Preview and database operations remain optional and cannot be compile/runtime-verified in this sandbox without JasperReports and an Oracle/JDBC driver JAR. The endpoints fail closed with `runtime unavailable` when those prerequisites are absent.
- HSCD multi-tenancy lint uses the bundled catalog when a table has an explicit `HSCD` column; if a deployment catalog does not expose that column, the lint cannot infer the tenant requirement and will not invent one.
- The catalog-backed HSCD rule and SQL lint operate on the existing catalog structure; database-specific semantic validation remains outside the stdlib-only application.

## Phase status

Phase 1, Phase 2.1, and Phase 2.2 are complete and passing. Later phases were not started in this run.
