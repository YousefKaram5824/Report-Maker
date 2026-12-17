# JasperReports Runtime Validation

**Status:** Partially validated; Priority 1 remains open.  
**Validation date:** 2026-12-16  
**Project runtime integration:** Optional; no JasperReports dependencies or font files were added to the Python project.

## Scope and setup

Runtime checks were performed in an isolated temporary Maven harness, not in the project dependency set. The harness used OpenJDK 21.0.13.1 and Maven 3.8.7. It downloaded JasperReports Library 6.20.6, 7.0.0, and 7.1.1 with their Maven dependencies. A separate temporary font-extension JAR packaged DejaVu Sans regular and bold from the sandbox system fonts. The application itself continues to use only Python standard-library code for its core runtime path.

The representative report was the regenerated Credit List JRXML at `/home/ubuntu/Report-Maker-bilingual-fix/Credit_List_Report_j.fixed.jrxml`. Fill data was synthetic and passed through `JREmptyDataSource`/application preview calls; no SQL or database access was performed. Runtime outputs and harness files remained under `/tmp/rmp-jasper-runtime` and `/tmp/rmp-credit-*` and are not project deliverables.

## Results

| Check | Result | Evidence / limits |
|---|---|---|
| Compile Credit List JRXML on JasperReports 6.20.6 | **Pass** | JRXML compiled in the isolated Maven runtime. |
| PDF render, English and Arabic | **Pass** | Both rendered one-page PDFs. The app's `preview_report` path also returned successfully for both languages, one page each, with no reported warnings. Glyph status was `null`/unknown, not a positive glyph-coverage assertion. |
| Arabic rendering and font embedding | **Pass for this test fixture** | Visual inspection showed shaped Arabic text, no square/missing-glyph boxes, and a rendered Arabic no-data message. `pdffonts` showed DejaVu Sans embedded/subset using Identity-H with a Unicode mapping. This depended on the temporary font-extension JAR; the project does not bundle that font extension or TTFs. Verify licensed production fonts and the target host's installed font-extension configuration separately. |
| No-data behavior | **Pass** | `JREmptyDataSource(0)` produced a one-page PDF with the Arabic no-data message. This verifies the tested template path, not all report configurations. |
| Pagination | **Pass for the test fixture** | Filling 150 sample rows produced a six-page PDF. More diverse page-size, long-text, group-split, and overflow cases remain untested. |
| XLSX export | **Pass for the test fixture** | Exported XLSX was recognized as a ZIP archive and passed archive integrity validation. Spreadsheet cell content/layout was not exhaustively reviewed. |
| Grouped report group-count collision | **Fixed in compile/preview path; runtime verified** | The application now removes only its generated explicit `Count`/`Group`/`Boolean.TRUE` variables named `<groupName>_COUNT` from the temporary JRXML passed to JasperReports. JasperReports supplies those group counters itself, so references remain valid. This handles nested groups and leaves `build_jrxml` output unchanged. On JasperReports 6.20.6, the application's `compile_jrxml_to_jasper` path successfully compiled and `preview_report` rendered a one-page grouped report with both `GRP_DEPT` and `GRP_DOCTOR` after test-fixture adjustments noted below. |
| Unmodified `DEFAULT_CONFIG` full compile | **Still blocked by separate generated-report issues** | After the duplicate counters are removed, direct Jasper compilation reports `Variable not found: V_KPI_SUM_ROW_NUM`. If that unrelated row-number grand-total issue is suppressed in the test fixture, the default Windows logo path (`C:\HMIS_ORA\IMAGE\QRLOGO.png`) is then rejected as a Java expression due to backslash escapes. The successful grouped verification therefore used `ROW_NUM` with `format="text"` and a valid POSIX-style `logoPath`, plus `showLogo=false`; it isolates and verifies the group-counter fix, but does not establish that unmodified `DEFAULT_CONFIG` now compiles end-to-end. |
| JasperReports 7.0.0 and 7.1.1 against legacy Credit List JRXML | **Fail as expected for legacy format** | Both versions returned `Unable to load report` for the legacy-format template. This is consistent with the official JasperReports 7.0.0 release note: version 7 replaced the Digester-based parsers with Jackson XML serialization; JRXML/JRTX made with version 6 or older cannot be loaded by library 7+ alone and require conversion with Jaspersoft Studio 7 or later. |
| Converted JasperReports 7 JRXML | **Not tested** | No Jaspersoft Studio 7 conversion was performed, and no converted v7 template was positively compiled or rendered. Therefore no claim is made that the application's supported target-version profiles produce valid v7 templates. |
| Exact minor-version compatibility | **Partially tested / unverified** | Direct library probes covered 6.20.6, 7.0.0, and 7.1.1 only, and legacy input was used for 7.x. Compatibility declarations for other minors remain unverified. |

## Audit reporting correction

The audit previously attached `severity: warning` and target issue details to `target_compat`, but marked the check as passed. Since warning totals count non-passing warning checks, Jasper 7 format incompatibility appeared as `passed=true`, `warnings=0`. The audit now marks the compatibility check as non-passing when target issues exist. Such an item contributes to the warning count, not the error count; overall audit success remains `errors == 0`. JRXML generation is unchanged. A standard-library regression test now asserts the warning count and overall-pass semantics.

The group-count collision fix is implemented by `_jrxml_for_runtime_compile`, called by both `compile_jrxml_to_jasper` and `preview_report`. It is conservative and idempotent: only matching generated group-count declarations are removed, with all counter references and unrelated variables retained. Standard-library tests cover both generated nested groups and preservation of builder output. The isolated runtime probe confirmed compilation and one-page preview on JasperReports 6.20.6 for the adjusted grouped fixture.

## Compatibility interpretation

A JasperReports 7+ library-only parser failure on a legacy template does not prove that converted v7 XML fails. It only confirms that this old input format is not accepted directly. The official [Jaspersoft JasperReports Library 7.0.0 release notes](https://community.jaspersoft.com/files/file/76-jasperreports-library/) explicitly state that conversion between old and new template formats is made using Jaspersoft Studio 7+. JasperReports 6.20.6 was selected as a concrete Maven artifact (see [Sonatype Central](https://central.sonatype.com/artifact/net.sf.jasperreports/jasperreports/6.20.6)). The [JasperReports release news](https://sourceforge.net/p/jasperreports/news/) lists version 7.1.1 as released on 2026-11-03.

## Remaining Priority 1 work

1. The group-count collision is resolved in app compile/preview paths without changing builder output. Still fix or explicitly design around the independent `V_KPI_SUM_ROW_NUM` missing-variable and Windows logo-path expression issues so the untouched `DEFAULT_CONFIG` can compile and render end-to-end; retain runtime regression coverage.
2. Obtain a converted JasperReports 7 template through Jaspersoft Studio 7+ and positively compile, fill, and render it on a 7.x runtime. Confirm which profile is claimed as supported; test exact supported versions rather than inferring all 7.x minors from one probe.
3. Re-run application `preview_report` using the fixed generated grouped report and the converted 7 template. Check PDF visual output, warnings, glyph status, page count, export files, and representative edge cases (long bilingual text, multiple groups, group/page boundaries, empty data, and multi-page content).
4. Validate with the intended production font-extension and licensed fonts on the target Windows/JDK/Jasper installation. Sandbox DejaVu results do not establish the user's font behavior.

No SQL was executed, no sample rows or connection credentials were sent to an external model, and no JasperReports or font runtime dependencies were added to the project.
