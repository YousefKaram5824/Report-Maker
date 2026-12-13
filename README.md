# HMIS JRXML Studio — Phase 2.2 Preview and Database Introspection

Version 5 preserves the version 4 application behavior and adds data-driven Spec v9 auditing, safe one-click repairs, SQL quality linting, and golden-file regression checks. The Python application remains standard-library-only; Java and JasperReports remain optional.

## Phase 1 CLI flags

`--spec-rules PATH` loads a data-only rule file. Invalid or unsupported rule entries are ignored, and the built-in v9 rule set remains available as a fallback.

`--audit-only FILE` audits an existing JRXML file and prints the JSON audit result without generating a replacement report.

`--golden-update DIR` regenerates the expected output for each `*.input.jrxml` file in the directory. `--check DIR` regenerates those reports and compares them with the matching `*.expected.jrxml` files, printing unified diffs and returning a non-zero status on failure. UUID attributes are canonicalized for this comparison because normal generation intentionally creates fresh UUIDs.

## Phase 1 endpoint

`POST /api/fix` accepts `{ "xml": "...", "fixIds": [...] }`. Omitting `fixIds` applies all supported repairs. The response contains the repaired `xml`, `applied`, `skipped`, a re-audit result, and `structuralDiff`. Supported fix IDs are `add_nodata`, `force_dejavu`, `strip_arabic_italic`, `declare_references`, `order_by_groups`, and `lowercase_lang_hscd`.

## Verification

Run the complete suite with:

```bash
python3 -m py_compile hmis_jrxml_studio_5.py hmis_jrxml_studio/*.py
python3 -m unittest discover tests
python3 hmis_jrxml_studio_5.py --check golden
```

## Automatic Java and iReport runtime discovery

When starting CLI generation, batch processing, or the web UI, the application searches for a usable JDK and an iReport/JasperReports installation. It checks `JAVA_HOME`, `PATH`, Windows JDK registry entries, and common installation folders; it prefers JDK 8 when multiple JDKs are found. It checks `--jasper-home`, `JASPER_HOME`, `IREPORT_HOME`, Windows iReport registry entries, and common iReport folders, including nested `ireport/modules/ext` JARs. Detected JDK paths are added to `JAVA_HOME` and placed first on `PATH`; detected Jasper libraries are exposed through `JASPER_HOME`.

Preview and Jasper compilation require both `java` and `javac` from a full JDK, plus JasperReports and its dependency JARs. A JRE alone is insufficient. If automatic detection selects the wrong installation, pass `--jasper-home PATH` or set `JASPER_HOME` before launching the application. The runtime remains optional for JRXML editing, auditing, and generation.

## Source layout

Run `hmis_jrxml_studio_5.py` as before; it remains the CLI entry point and exposes the existing import-level API. Its focused implementation package, `hmis_jrxml_studio/`, separates shared constants, default configurations, built-in rules, runtime detection, Jasper compatibility profiles, Java helper sources, and the embedded web UI template. Keep the package directory beside the entry-point script when copying or deploying the Studio.

## Phase 2.2 preview and optional Oracle/JDBC introspection

The optional Java runtime adds `POST /api/preview`, which accepts `xml`, `sampleData`, `params`, and `lang` (`L`, `A`, or `both`). Set `params.html` to request optional base64 HTML alongside the PDF. The response returns base64 PDF output per language, page counts, elapsed time, and helper warnings. Sample data is capped at 2 MB and the Java subprocess is capped at 120 seconds. The web UI provides row-count control and side-by-side English/Arabic embedded PDF viewers; it displays a warning when Arabic glyph extraction may produce squares.

`POST /api/sample-data/generate` synthesizes repeatable rows from declared JRXML fields and Java classes, including numeric, date/time, boolean, English/Arabic name-pair, and generic placeholder values. Files are stored below `studio_data/samples/` by default, or below the directory supplied by `--work-dir`.

`POST /api/db/introspect` and `POST /api/db/sample-rows` accept JDBC connection information and a query. Java and JDBC credentials are sent to the helper over stdin only; they are not command-line arguments, written to disk, logged, returned, or stored in project files. JDBC JARs must be detected in the configured allowlisted Jasper/JDBC roots. When Java, JasperReports, or an allowlisted JDBC driver is unavailable, the endpoints return a clean `runtime unavailable` response and the database panel remains hidden.

The embedded sources are also available as [`java/PreviewHelper.java`](java/PreviewHelper.java) and [`java/QueryHelper.java`](java/QueryHelper.java). Use `--work-dir PATH` to control the sample-data sandbox.

## Phase 2.1 JasperReports version targeting

The `targetJasperVersion` configuration key defaults to `auto`, which preserves the existing generated output. Explicit choices are `6.x`, `6.20.6`, `7.x`, and `7.0.x`. The equivalent CLI option is `--target-jasper-version`. The web UI exposes the same selector under Report Metadata & Branding.

The target matrix is intentionally conservative. JasperReports 7.0.0 officially changed JRXML/JRTX parsing from the Commons Digester format to Jackson XML; 6.x-or-earlier source templates cannot be loaded by the 7.x library alone and must be converted with Jaspersoft Studio 7 or later. For that reason, selecting a 7.x target emits a warning and preserves the source instead of silently rewriting or dropping content. Exact minor-version element and attribute differences are marked `unverified` unless the matching JasperReports JAR is available.

Use `target_compat` in the audit result to inspect the selected target, detected compatibility issues, their verification status, and any warnings. The current sandbox has Java 21 but no JasperReports JAR, so no target was compile-validated against a local library.

## Verification

```bash
python3 -m py_compile hmis_jrxml_studio_5.py hmis_jrxml_studio/*.py
python3 -m unittest discover tests -v
python3 -m unittest discover . -p 'test_*.py'
python3 hmis_jrxml_studio_5.py --check golden
```
