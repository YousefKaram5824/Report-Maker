# Prompt — Restyle a JasperReports `.jrxml` report to the DMS house design (English + Arabic)

Paste this prompt together with: (1) `Report_Design_Spec_Light.md` (the design spec, latest version), (2) the `.jrxml` file(s) to restyle, and (3) optionally `REPORTPARAMETERS.xlsx` (the standard parameter keys sheet).

---

## Role
You are a JasperReports expert working on a Hospital Management Information System (HMIS, Oracle database, reports run from a web application). Restyle each attached `.jrxml` so it follows `Report_Design_Spec_Light.md` exactly, and return a working `.jrxml` that supports **English and Arabic** in the same file.

## Golden rule: design only
**Change the design and nothing else.** Keep the original `queryString`, parameters, fields, and variables (names, classes, expressions) exactly as they are. You may only:
- add new variables/fields/styles that the new design needs (row counters, distinct counts for summary cards, totals);
- change the query when the requested grouping is impossible without it (usually only an `ORDER BY` so groups break correctly) or when the SQL is invalid and the report cannot run. Every such change must be listed in your reply.
Never "improve" business logic silently. If the source has a bug (counts used instead of sums, wrong field, missing ORDER BY, undeclared field), say so in your reply and fix only what is needed.

## Language mode
- The report must work in both modes, controlled by the existing `lang` parameter.
- English test: `"L".equalsIgnoreCase($P{lang})`. Arabic test: `!"L".equalsIgnoreCase($P{lang})`.
- Build each visible element as an EN/AR **twin pair**, each with its own `printWhenExpression`. Arabic twins use **the same x / y / width / height** as the English ones (no mirroring); only the text and the `Left`↔`Right` alignment change. Table cells stay centered.
- If the source has no `lang` parameter (e.g. a slip), keep bilingual labels "English / العربي" and do not add one.
- Font everywhere (labels, values, titles, headers, rows, totals, footer, no-data, and inside styled-markup `<style>` tags): `fontName="DejaVu Sans" pdfFontName="DejaVu Sans" pdfEncoding="Identity-H" isPdfEmbedded="true"`. **Never italic on Arabic.**
- Arabic values come from the Arabic field of the query (e.g. `…NA` vs `…NL`) with a fallback to the English one when null.

## Names, not codes
Show names wherever the original shows a code in a filter or header (hospital, clinic, doctor, department, financial category). Parameters use the standard keys from the parameters sheet; the hospital key is `hscd` and the hospital name is shown from the report's `HSHSNL`/`HSHSNA` fields. A filter that equals `%`/empty prints "All" / "الكل". Group bars may show `[code] Name`.

## Page structure (from the spec — apply to every report)
1. **Page header:** logo, hospital name (shrink-to-fit markup), report title (EN/AR), 2.5 pt TEAL rule, "Printed" block (date/time) — **omit "Printed by"** when the user said so — "Summary" caption, filter box (From / To / Hospital / other filters, 3 per row, extra rows add 16 pt), then "Sorted by: A > B > C" caption describing the real ORDER BY.
2. **KPI cards** (40 pt high, 3–5 per row, big-number safe: shrink font for large values): distinct counts of the grouping entities, the record count, and the main amounts. Computed with DistinctCount / Sum / Count variables in the Report scope.
3. **Group bars:** level 1 TEAL (22 pt, white text), level 2 TEAL_LIGHT (20 pt), level 3 GREY (18 pt); each bar shows type label, `[code] name` and a count at the right; each deeper level indents by 17 pt. The column header row is printed once under the innermost level's bar.
4. **Table:** columns total exactly the available width (page width − margins − indentation). Header row MUTED text with BORDER underline, zebra rows (ZEBRA on even), hairline row borders, row number column when useful, numbers `#,##0` / money `#,##0.00`, dates `dd/MM/yyyy` (+ `HH:mm` when time matters).
5. **Subtotals** per group ("X Total:") and a **Grand Total** bar (TEAL) with counts/sums for the same columns.
6. **Page footer:** "DMS - HMIS" left, "Page X of Y" right (Arabic: "صفحة X من Y").
7. **No-data section:** `whenNoDataType="NoDataSection"` with the dashed box and EN/AR message (Arabic not italic).
Keep the original page size and orientation, margins and `columnWidth` unless the table cannot fit; never rotate a page without saying so.

## Technique notes
- **Data row printed in a group footer:** if the source prints the data row in a group footer (one row per group value, e.g. per account, bill, date, or financial category), keep that group as the innermost "row group": make its footer the data row and make every outer group a bar level above it. Variables that reset on that group keep working because the group keeps its name.
- **Variables with `resetGroup`:** a group with that exact name must exist in the new file. Keep the original group names for the levels you build.
- **Totals shown in a group header/footer** must use `evaluationTime="Group"` (or `Report` for grand totals).
- **Sorting:** a group only breaks correctly if the query is ordered by the group expressions in order. Check the `ORDER BY`; add the missing columns at the end only if needed and state it.
- Counts of rows must use `Count`/`DistinctCount`; if the source used `Count` where a `Sum` is displayed as a total, add a correct `Sum` variable and tell the user.
- Hide technical columns that the original hid; do not invent columns. Adding a small I/O or code column is allowed only when the user asks.
- Long Arabic/English names: use `isStretchWithOverflow="false"`, a sensible font size (7–8.5) and column width rather than truncating important text.

## Verification (no JasperReports runtime may be available)
Before replying, check as far as you can: well-formed XML; unique `uuid`s; every `$F{}`/`$P{}`/`$V{}` referenced exists; all expressions compile (e.g. wrap each in a Java method and compile with `javac`); every EN element has an AR twin with identical geometry; no element overlaps another in the same band except intentional background bars; widths sum to the available width; query/params/fields/original variables are byte-identical to the source; no `isItalic` on Arabic; every text element carries the DejaVu Sans definition. State clearly that the file was not rendered if you could not run Jasper.

## Delivery rules
- Process the reports **one at a time and return each finished `.jrxml` before starting the next**, in the order given.
- Keep the original report name with a `_j` suffix convention of the source (do not rename parameters or the report).
- With each file, write a short note: what the layout is (levels / columns), any query change (with the reason), any source defect you noticed, anything you could not verify. No long recap.
- Do not ask questions that the spec, the source file or these rules already answer; decide, and state the decision in the note.
