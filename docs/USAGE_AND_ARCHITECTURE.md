# HMIS JRXML Studio: usage and architecture

`hmis_jrxml_studio_5.py` is the executable and Python import façade for the restored Version 5 Studio. It generates and restyles JasperReports JRXML, parses SQL and existing reports, audits and repairs XML, and can run a local web interface. The `hmis_jrxml_studio/` package holds shared implementation modules. This guide describes that restored tree; it does not describe the unavailable `hmis_jrxml_studio_5_1.py` source.

## Run the application

Use Python 3.8 or newer. Core generation, parsing, auditing, and web serving use the Python standard library. Java, `javac`, JasperReports, and an allowlisted JDBC driver are optional and needed only for their related operations.

Start the local web application with:

```bash
python3 hmis_jrxml_studio_5.py
```

The default bind is `127.0.0.1:8765`. To choose a port and avoid opening a browser automatically:

```bash
python3 hmis_jrxml_studio_5.py --host 127.0.0.1 --port 8765 --no-browser
```

To expose the web UI on a trusted LAN, use `--host 0.0.0.0`. Database endpoints remain blocked on non-loopback binds unless `--allow-db-over-lan` is also supplied. That flag allows JDBC credentials and query data to travel over cleartext HTTP. Do not use it on an untrusted network.

## Command-line examples

Restyle an existing JRXML file and save the result:

```bash
python3 hmis_jrxml_studio_5.py input.jrxml \
  --output output.jrxml \
  --title-en "Department Revenue" \
  --title-ar "إيرادات الأقسام"
```

Audit a file without producing a replacement:

```bash
python3 hmis_jrxml_studio_5.py --audit-only output.jrxml
```

Run SQL linting against an input report:

```bash
python3 hmis_jrxml_studio_5.py input.jrxml --lint-sql
```

Migrate a directory of reports:

```bash
python3 hmis_jrxml_studio_5.py \
  --batch-dir ./incoming \
  --out-dir ./converted \
  --params-sheet ./REPORTPARAMETERS.xlsx \
  --lint-sql
```

Select a JDK and JasperReports installation explicitly, and request Jasper compilation when available:

```bash
python3 hmis_jrxml_studio_5.py input.jrxml \
  --java-home /path/to/jdk \
  --jasper-home /path/to/ireport-or-jasper \
  --compile-jasper
```

The JDK selection order is a valid `--java-home`, a valid existing `JAVA_HOME`, then automatic discovery. A full JDK must provide both `java` and `javac`. `--target-jasper-version` accepts `auto`, `6.x`, `6.20.6`, `7.x`, and `7.0.x`.

Check or regenerate expected JRXML fixtures:

```bash
python3 hmis_jrxml_studio_5.py --check golden
python3 hmis_jrxml_studio_5.py --golden-update golden
```

Golden update rewrites expected outputs. The checked-in `golden/` directory in this restored workspace contains reconstructed bootstrap fixtures, not the user's original fixtures.

## Import and call the core functions

The entry point retains imports for its public and compatibility functions. These examples run from the project directory, where the companion package is importable.

### Generate JRXML from a configuration

```python
from copy import deepcopy
import hmis_jrxml_studio_5 as studio

config = deepcopy(studio.DEFAULT_CONFIG)
config["titleEn"] = "Department Revenue"
config["titleAr"] = "إيرادات الأقسام"
xml_text = studio.build_jrxml(config)

with open("department_revenue.jrxml", "w", encoding="utf-8") as output:
    output.write(xml_text)
```

`DEFAULT_CONFIG` is a full sample report configuration. For a blank report workspace, start from `EMPTY_CONFIG` and fill in its metadata, query, parameters, fields, groups, filters, and columns.

### Parse, audit, and repair a report

```python
from pathlib import Path
import hmis_jrxml_studio_5 as studio

source = Path("input.jrxml").read_text(encoding="utf-8")
parsed = studio.parse_existing_jrxml(source)

report_config = {**studio.EMPTY_CONFIG, **parsed}
report_config.pop("isEmpty", None)
restyled = studio.build_jrxml(report_config)
audit = studio.audit_jrxml(restyled)

print("Audit passed:", audit["passed"])
repair_result = studio.apply_fixes(source)
print("Applied fixes:", repair_result["applied"])
print("Skipped fixes:", repair_result["skipped"])
```

`parse_existing_jrxml` extracts report metadata and JRXML structures into a Python configuration. `audit_jrxml` returns a `passed` field and detailed checks. `apply_fixes` returns repaired `xml`, lists of `applied` and `skipped` fix IDs, skip reasons, and verification details. By default it verifies candidate changes and rolls back changes that fail its checks.

### Parse and lint SQL

```python
import hmis_jrxml_studio_5 as studio

sql = """SELECT D.DPCD, SUM(V.NET_AMT) AS NET_AMT
FROM HMIS_DEPT D JOIN HMIS_VISITS V ON V.DPCD = D.DPCD
WHERE V.HSCD = $P{hscd}
GROUP BY D.DPCD
ORDER BY D.DPCD"""

parsed = studio.parse_oracle_sql(sql)
findings = studio.lint_oracle_sql(
    sql,
    groups=parsed.get("groups"),
    fields=parsed.get("fields"),
    parameters=parsed.get("parameters"),
)
print("Fields:", [field["name"] for field in parsed["fields"]])
for finding in findings:
    print(finding["code"], finding["message"])
```

`parse_oracle_sql` returns query text, extracted parameter and field definitions, order-by fields, derived filters and groups, and change notes. `lint_oracle_sql` returns findings rather than rewriting the SQL.

### Retrieve fields for a natural-language request

```python
import hmis_jrxml_studio_5 as studio

request = "Show doctor income grouped by department"
context = studio.retrieve_report_context(request, schema_rows=[])
print(context)

result = studio.rag_generate_report(request, schema_rows=[])
print(result.keys())
```

Providing schema rows or a populated configuration gives retrieval more context. If no schema is loaded, a request must match enough built-in domain terms to use the starter-report fallback; arbitrary requests can be rejected when no matching fields are available.

### Generate sample data

```python
import hmis_jrxml_studio_5 as studio

xml_text = studio.build_jrxml(studio.DEFAULT_CONFIG)
result = studio.generate_sample_data(
    xml_text,
    rows=20,
    report_name="department_revenue",
    work_dir="./studio_data",
)
print("Rows:", result["rowCount"])
print("Saved to:", result["path"])
```

Sample values are generated from declared JRXML fields and Java classes. The default output location is `studio_data/samples/` beside the script. `--work-dir` changes that sandbox location.

## Web API examples

Start the local service first, then call its JSON endpoints. The service is intended for local use unless the operator deliberately enables LAN access.

Generate a report configuration from a request:

```bash
curl -s http://127.0.0.1:8765/api/rag-generate \
  -H 'Content-Type: application/json' \
  -d '{"request":"Show doctor income by department","schemaRows":[]}'
```

Parse SQL into fields and parameters:

```bash
curl -s http://127.0.0.1:8765/api/parse-sql \
  -H 'Content-Type: application/json' \
  -d '{"sql":"SELECT D.DPCD FROM HMIS_DEPT D WHERE D.HSCD = $P{hscd}"}'
```

Generate JRXML with an audit result by sending a configuration object to `POST /api/generate`. Fix a source document with `POST /api/fix`, sending an `xml` string and optional `fixIds`; without `fixIds`, all supported fixes are requested. Other implemented routes include `/api/parse-jrxml`, `/api/lint-sql`, `/api/preview`, `/api/sample-data/generate`, `/api/runtime`, `/api/compile-jasper`, `/api/db/introspect`, and `/api/db/sample-rows`.

The database endpoints require an Oracle-style allowlisted JDBC URL, detected runtime, and driver JAR. Query binds are passed internally to QueryHelper on the eighth stdin line as ordered comma-separated standard-Base64 UTF-8 `type:value` pairs. No binds means an empty eighth line. The password is sent to the helper over stdin only.

## Function reference

| Function | Purpose |
|---|---|
| `build_jrxml(config)` | Generate Spec v9 JRXML from a report configuration. |
| `parse_existing_jrxml(xml_text)` | Extract configuration data from an existing JRXML file. |
| `parse_oracle_sql(sql_text)` | Parse SQL fields, parameters, order, groups, and filters. |
| `audit_jrxml(xml_text, spec_rules=None, target_jasper_version="auto", runtime=None)` | Run structural and configured Spec v9 checks. |
| `apply_fixes(xml_text, fix_ids=None, verify=True)` | Apply selected or default XML repairs with verification. |
| `lint_oracle_sql(sql, groups=None, fields=None, parameters=None)` | Return SQL quality findings without modifying the SQL. |
| `generate_sample_data(xml_text, rows=10, report_name="report", glossary=None, work_dir="")` | Create deterministic sample rows and save them beneath the work directory. |
| `preview_report(xml_text, sample_data, params=None, lang="both", jasper_home="", target_jasper_version="auto")` | Compile and render a PDF through the optional Java/Jasper runtime. |
| `query_database(mode, jdbc_url, user, password, query, ...)` | Run an allowed JDBC operation through the embedded QueryHelper. It returns a runtime-unavailable or validation response when requirements are not met. |
| `retrieve_report_context(request_text, config=None, schema_rows=None)` | Rank report fields and schema matches for a text request. |
| `rag_generate_report(request_text, config=None, schema_rows=None)` | Construct a report configuration from a request and retrieved context. |
| `apply_archetype(archetype_id, fields, current=None, directory=None, matcher=None)` | Apply a built-in archetype only to declared fields; the entry point supplies its RAG matcher. |
| `apply_page_preset(config)` | Return a copied configuration with a recognized opt-in page preset applied. |
| `auto_column_widths(columns, content_width, catalog_rows=None)` | Estimate column widths from headers and optional catalog lengths. |
| `excel_friendly_jrxml(xml)` | Produce an Excel-oriented derivative of JRXML without modifying the original source string. |
| `draft_sql(request, catalog_rows, groups=None, lint=None)` | Draft catalog-based SQL for review, using available key hints or heuristic joins. |
| `batch_migrate(input_dir, output_dir, params_sheet="", lint_sql=False, page_preset="", excel_friendly=False, archetype="")` | Restyle a directory of JRXML reports, optionally applying authoring options, and write a migration summary. |
| `check_goldens(directory)` | Compare generated output with expected golden files. |
| `detect_jasper_runtime(jasper_home="")` | Discover runtime paths, engine JAR, versions, and warnings. |
| `check_target_against_runtime(target, runtime)` | Return advisory warnings about target/runtime family compatibility. |
| `ProjectStore(work_dir)` / `ReportQueue()` | Persist sanitized project data under the work directory and serialize queued report work, respectively. |

The script also retains lower-level helpers such as `canonical_parameter_name`, `guess_java_type`, `guess_parameter_java_type`, `read_parameter_dictionary`, `parse_schema_export`, `apply_parameter_dictionary`, `sync_query_order_by`, `structural_diff`, and `is_loopback_bind`. Internal helpers whose names begin with `_` are implementation details and may change with later revisions.

## Architecture changes in this version

### The entry point delegates to a package

`hmis_jrxml_studio_5.py` remains the executable CLI and compatibility façade. Shared constants, default configurations, rules, runtime discovery, Jasper target profiles, embedded Java sources, and the web UI template are separated into `hmis_jrxml_studio/`. Keep that directory next to the script. This split makes responsibilities easier to locate while preserving the entry-point imports expected by callers.

### Runtime discovery now produces version-aware results

Jasper runtime discovery combines the configured and discovered installation roots, selects the highest recognized `jasperreports-X.Y.Z.jar`, and reports the selected JAR and version. It also parses the Java compiler major version. `--java-home` provides an explicit JDK override. Runtime and compile/preview/audit results can include `targetWarnings` rather than silently changing JRXML for an incompatible target.

### Database access is gated and bind data uses a dedicated protocol

Database routes require both an allowlisted driver and an eligible bind address. Loopback detection recognizes IPv4-mapped IPv6 addresses. The UI uses `dbAllowed` as well as driver availability before displaying database tools. Query bind values use ordered Base64 UTF-8 pairs on the existing eighth helper input line, with a 64 KB limit. Credentials remain on stdin and are not placed in process arguments or helper files.

### Catalog consensus lookups are indexed

Catalog column-type inference uses a cached index keyed by uppercase column name. It returns a catalog class only when all tables containing that column agree and none lacks a class. This avoids rescanning a large catalog on every type lookup while preserving the prior consensus rule.

### Repairs avoid rewriting compliant tags

The DejaVu repair compares actual font attribute values and leaves already-compliant tags unchanged, regardless of quote style. This makes `apply_fixes` a byte-identical no-op on a freshly generated default report when no repairs are needed. Candidate fixes remain checked before they are accepted.

### Type annotations clarify nullable values and server configuration

Nullable request/configuration inputs now receive explicit defaults at the point of use. A typed `StudioHTTPServer` describes the per-server configuration fields while the existing server factory seam remains available. The restored entry point passes Pyright with no diagnostics.

## Tree-specific notes

The current package was reconstructed around the available `hmis_jrxml_studio_5.py`, not the missing `hmis_jrxml_studio_5_1.py`. Shared token sets in `constants.py` were rebuilt rather than copied from the unavailable source. The bootstrap goldens were generated from this restored tree. Full test discovery has one inherited import error because `tests/test_studio.py` imports the absent `hmis_jrxml_studio_4.py`. Java helper execution, real Jasper compilation/preview, and Oracle connectivity have not been validated in this environment.
