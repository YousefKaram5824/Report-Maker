# HMIS JRXML Studio

Version 5 is a standard-library Python web app and CLI for generating, restyling, auditing, and repairing JRXML to the DMS Light Mode Spec v9. The optional Java/JasperReports runtime enables report compilation and preview; JDBC tools also require an allowlisted driver JAR.

## CLI

Run `python3 hmis_jrxml_studio_5.py --help` for the complete command-line interface. The entry point accepts `input_jrxml`, `-h`/`--help`, `-o`/`--output`, `--title-en`, `--title-ar`, `--port`, `--host`, `--allow-db-over-lan`, `--no-browser`, `--params-sheet`, `--params-dir`, `--work-dir`, `--batch-dir`, `--out-dir`, `--lint-sql`, `--jasper-home`, `--java-home`, `--compile-jasper`, `--spec-rules`, `--check`, `--golden-update`, `--audit-only`, and `--target-jasper-version`.

`--java-home PATH` selects a valid JDK before an existing valid `JAVA_HOME` or automatic detection. `--jasper-home PATH` selects a JasperReports/Jaspersoft installation. `--allow-db-over-lan` enables database endpoints on non-loopback binds; credentials and query data then travel over cleartext HTTP, so use this only on a trusted network. By default database endpoints are permitted only when Studio is bound to a loopback address. `/api/runtime` reports `dbAllowed`; the UI displays Oracle/JDBC tools only when `dbAllowed` is true and a JDBC driver is detected.

`--spec-rules PATH` loads data-only audit rules. `--audit-only FILE` audits JRXML without generating output. `--golden-update DIR` regenerates `*.expected.jrxml` files for `*.input.jrxml` fixtures; `--check DIR` compares generated reports with expected fixtures and returns a nonzero status on failure. UUID attributes are canonicalized for comparison. The current `golden/` fixtures are reconstructed bootstrap fixtures from this restored `hmis_jrxml_studio_5.py` tree, **not the user's original goldens** or evidence of parity with the missing `hmis_jrxml_studio_5_1.py`.

## Verification

```bash
python3 -m py_compile hmis_jrxml_studio_5.py hmis_jrxml_studio/*.py
python3 -m pyflakes hmis_jrxml_studio_5.py hmis_jrxml_studio/*.py
python3 -m unittest discover tests -v
python3 hmis_jrxml_studio_5.py --check golden
```

Full test discovery in this restored workspace encounters one inherited import error: `tests/test_studio.py` imports the absent `hmis_jrxml_studio_4.py`. The available focused regression suites can be run with `python3 -m unittest tests.test_studio_fix_round3 tests.test_studio_fix_round4 -v`.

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
