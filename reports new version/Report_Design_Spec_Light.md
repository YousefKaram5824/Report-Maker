# Standard Report Design Spec — Light Mode

Source: `Example_For_the_Reports.pdf`, page 2 (light theme). Measured from the PDF itself (A4 portrait, 595.3 × 841.9 pt, all sizes in pt).
Apply to every report you send; page size/orientation and column set come from the original report, the look comes from this spec.

## 1. Colour tokens (hex)

| Token | Hex | Used for |
|---|---|---|
| `TEAL` | `#0F6E7A` | Title, top rule, level‑1 bars, KPI numbers, counts on light bars, left accent stripe, Grand Total bar |
| `TEAL_LIGHT` | `#CFE8EB` | Level‑2 bar fill |
| `INK` | `#111827` | All body text, filter values, level‑2/3 bar text |
| `MUTED` | `#6B7280` | Subtitle, "Printed" block, filter labels, column headers, row numbers, KPI labels, footer, empty-state text |
| `GREY` | `#E5E7EB` | Filter box fill, level‑3 bar fill |
| `ZEBRA` | `#F1F5F9` | Alternate (even) table rows |
| `BORDER` | `#CBD5E1` | KPI card border, header underline, row hairlines, dashed empty box, footer rule |
| `WHITE` | `#FFFFFF` | Page, KPI card fill, text on teal bars |

Flat colours only: no gradients, no shadows, square corners (no rounding).

## 2. Typography

Font: Helvetica in the preview → **DejaVu Sans** in JasperReports (`pdfFontName="DejaVu Sans"`, `Identity-H`, embedded). DejaVu Sans is installed on the web application's server and has Arabic glyphs; `C:/Windows/Fonts/arial.ttf` does not exist there, which is what produced the squares.

**Arabic must never fall back to a default font (squares ▯▯▯).** Every text element that can show Arabic — labels, values, titles, headers, rows, totals, footer, no-data text — must carry the full Arabic-capable font definition: `fontName="DejaVu Sans"`, `pdfFontName="DejaVu Sans"`, `pdfEncoding="Identity-H"`, `isPdfEmbedded="true"`. This also applies *inside* styled-markup text (see section 8): a `<style …>` tag that changes weight or colour starts from a default font unless it repeats these attributes. Never leave an Arabic string in an element with no font, a bare `<font size=…/>`, or a font name other than DejaVu Sans. **Never use italic on Arabic text**: the italic face (DejaVu Sans Oblique) has no Arabic glyphs, so italic Arabic prints as small squares (this is what broke the Arabic no-data message). Italic is only for Latin text (`DMS - HMIS`, the English no-data message).

| Element | Size | Weight | Colour |
|---|---|---|---|
| Report title | 21 | Bold | TEAL |
| Hospital name (under the logo) | 9 | Bold, centered (horizontal + vertical) | INK |
| "Printed at:" / "Printed by:" | 8 | Regular | MUTED (left-aligned, under the title) |
| Filter label / value | 8.5 | Bold / Regular | MUTED / INK |
| KPI number | 17 | Bold | TEAL |
| KPI label | 8 | Regular | MUTED |
| Level‑1 bar text / count | 10.5 / 8.5 | Bold | WHITE |
| Level‑2 bar text / count | 9.5 / 8.5 | Bold | INK / TEAL |
| Level‑3 bar text / count | 9 / 8.5 | Bold | INK / TEAL |
| Column header | 8 | Bold | MUTED |
| Row text | 8.5 | Regular | INK (row number `#` in MUTED) |
| Empty-state message | 9 | Italic | MUTED |
| Grand Total | 11.5 | Bold | WHITE |
| Page footer | 8 | Regular (left text italic) | MUTED |

## 3. Page skeleton (top to bottom)

1. **Title block** — a left-aligned stack: title (21 bold teal), then **"Printed at: dd/MM/yyyy HH:mm"** and **"Printed by: user"** directly under the title (8 muted, 12 pt line pitch, left-aligned). The logo (90 × 80) sits in the top corner opposite the title side, and the **hospital name goes directly under the logo** in a **90 × 16 field** (the same width and x position as the logo, 2 pt below it), 9 bold INK, with the name **centered both horizontally and vertically** in the field. If the longest expected name does not fit on one line in 90 pt, reduce the font size (minimum 7 pt) rather than widening the field. The hospital name is not repeated in the title stack. In Arabic the layout is **not mirrored** (see section 7): the logo and hospital name stay where they are and only the text alignment of the stack flips to right.
2. **Top rule** — full width, **2.5 pt TEAL**, placed just below the hospital name under the logo (**100 pt below the top of the title block** when a logo is present; ~42 pt below the title top when there is no logo).
3. **Summary block** — everything between the top rule and the body is the report's dashboard, and it sits under a **"Summary" heading** (Arabic `الملخص`): 10.5 bold TEAL, 16 high, left-aligned (right-aligned in Arabic), starting ~8 pt below the top rule, with ~4 pt before the filter box. The block has two parts: (a) the filter box = the **parameters**, (b) the KPI cards = the **totals**.
   **Completeness rule:** the Summary must show *every parameter the report accepts* (dates, hospital and all other filters, as names not codes) and *a total for everything displayed in the report* — a **count card for each grouping level shown** (doctors, departments, resources …), then **one total card for each numeric / money column of the table**, ending with the grand total. Cards follow the table's column order. If they don't fit on one row, wrap to further rows of equal-width cards with the same 8–9 pt gaps (vertical and horizontal).
4. **Filter box** — full width, 40 high, fill GREY, no border, 10 pt left padding. Row 1 = `Label: value` pairs (label bold MUTED, value regular INK, ~20 pt between pairs), row 2 = `Sorted by: A > B > C`. Rows 16 pt apart. Empty/`%` filters print **All**. **Filter values show names, not codes** (e.g. the hospital's name instead of its code, in the report's language, falling back to the code only when no name is available). If the user typed a wildcard pattern (contains `%` or `_`), show it as typed.
   **Pair spacing rule (no gap inside a pair, equal gaps between pairs):**
   - **No gap between a field's name and its data:** the value starts right after the label with a single normal space (`Hospital: Main Hospital`). Never give the label a fixed-width cell that is wider than its text — that is what creates the empty gap.
   - **Equal gaps between parameters:** every pair in a row is separated by the same fixed gap of **≈ 20 pt** (two em-spaces U+2003 + one en-space U+2002 at 8.5 pt). The gap is the same whether the pair before it is short or long, so the spacing looks even across the whole row and across rows.
   - Pairs flow left to right in English and right to left in Arabic, starting at the 10 pt padding edge. A pair is never split; if the next pair does not fit in the remaining width, it moves to the next row (see section 11 for the extra row height).
   - The `Sorted by:` row follows the same rule (`Sorted by: Doctor > Financial Category`, one space after the label).
5. **KPI cards** — one or more rows (see the Summary rule above), equal width, **8 pt gap**, 40 high, WHITE fill, 0.8 pt BORDER outline, 10 pt left padding; number (17 bold TEAL) over label (8 muted), left-aligned. Gap above/below ≈ 16–18 pt.
6. **Body** — group bars + tables (section 4).
7. **Grand Total bar** — full width, 26 high, TEAL, white bold 11.5; label left (12 pt padding), total right (10 pt padding). 10 pt gap above.
8. **Page footer** — 0.6 pt BORDER rule full width; below it 8 pt MUTED text on one line with **only two items**: left *italic* system name (`DMS - HMIS`) and right `Page X of Y`. The report title is **not** repeated in the footer.

## 4. Group hierarchy (each level indents further)

| Level | Indent | Height | Fill | Text | Count (right, 10 pt padding) |
|---|---|---|---|---|---|
| 1 | 0 | 22 | TEAL | white bold 10.5, 10 pt padding | white bold 8.5 `N bookings` |
| 2 | 17 | 20 | TEAL_LIGHT | INK bold 9.5 | TEAL bold 8.5 |
| 3 | 31 | 18 | GREY | INK bold 9 | TEAL bold 8.5 |

- Labels use `Type: [code] Name` (e.g. `Resource: [06] Physical Resource 06`).
- Level‑2 groups get a **3 pt TEAL vertical stripe** on their left edge (at indent 14), running from the level‑2 bar to the end of that group's content.
- Gaps: 6 pt between a bar and the next nested bar; 14 pt between one level‑1 block and the next.
- Counts are always shown, including `0`.
- A group with no rows shows a **dashed empty box** (indent 17, 24 high, WHITE fill, dashed 0.8 BORDER outline) with italic 9 muted text, 10 pt padding.

## 5. Tables

- **Cell alignment (all table cells):** every cell is **centered both horizontally and vertically** (`textAlignment="Center"`, `verticalAlignment="Middle"`) — column headers, data rows and the values of the subtotal row — in English and Arabic. Because headers are centered too, each header sits exactly over its data.
- **Header row** (17 high): no fill, bold 8 MUTED, **0.8 pt BORDER line under it**, 6 pt cell padding, centered.
- **Data rows** (17 high): 8.5 INK, thin 0.5 pt BORDER line under each row; first row white, **every second row ZEBRA**.
- First column is a muted `#` running number that restarts per table.
- Text, numeric and money cells are all centered (see *Cell alignment*); numeric and money values keep the `#,##0.00` format.
- Time ranges `HH:mm - HH:mm`, dates `dd/MM/yyyy`.
- Table right edge = content right edge; columns sum to the full width of its indent level.

## 6. Spacing & grid

- Margin 36 pt on portrait A4 (content width 523.3). When the original report uses other margins/orientation, keep them and stretch the same proportions across the content width.
- Nothing is centred except KPI-free messages (no-data); everything else aligns to the left or right edge of the content area.

## 7. Arabic mode

**Do not mirror the layout; keep one geometry and switch only the text.** The web application displays Arabic reports correctly only when every element keeps the **same `x`, `y`, `width`, `height` as in English** (logo, hospital name, title stack, KPI card order, column order, stripe and indents, footer items all stay in their English positions). Mirrored coordinates (`x' = W − x − w`, reversed columns/cards, logo moved to the left) end up in the wrong place in the web view, so they are no longer used. Arabic mode therefore changes only:
- the **text**: each element has an English and an Arabic variant selected with `printWhenExpression`; the Arabic variant uses the Arabic wording and the Arabic font definition (section 2);
- the **text alignment** of non-table text: `Left` ↔ `Right` inside the *same* box (title, printed block, filter rows, group-bar text and its count, footer text, no-data message, Summary heading, Grand Total label). `Center` stays `Center`, so all table cells (headers, rows, subtotal values) and the hospital name are identical in both languages;
- nothing else: colours, sizes, spacing, the 3 pt level-2 stripe (at the left edge, x = 14) and the indents are the same.

**Language test:** English = `"L".equalsIgnoreCase($P{lang})`, Arabic = `!"L".equalsIgnoreCase($P{lang})` (any value other than `L` — `A`, `ar`, empty — is Arabic). Use exactly these two expressions in every `printWhenExpression`.

## 8. JasperReports implementation notes

- Put `style` on `<reportElement>`, never on `<textField>` (older schema).
- Use element coordinates from the left margin (no extra margin offset).
- `title`, `pageHeader`, `columnHeader`, `pageFooter`, `summary`, `noData` hold **one band only** — merge EN/AR variants into one band using per-element `printWhenExpression`. Group headers/footers and detail may hold several bands.
- Zebra: conditional style on a running row variable (`% 2 == 0` → ZEBRA).
- **Table cell alignment:** table cells (header, data, subtotal values) use `<textElement textAlignment="Center" verticalAlignment="Middle">`; do not mix in `Left`/`Right` per column or per language.
- **Hospital name under the logo:** one `<textField>` per language, `x` = the logo's `x`, `y` = 82, `width="90"`, `height="16"`, `textAlignment="Center"`, `verticalAlignment="Middle"`, 9 bold INK (both languages at the logo's x — the logo is not mirrored in Arabic).
- **Filter box pairs:** do not use a separate label `<textField>` and value `<textField>` with fixed x/width (it leaves a gap after short labels and uneven gaps between pairs). Use **one `<textField>` per filter-box row** with `markup="styled"` (set on `<textElement>`), full box width minus the 10 pt padding, and build the text as `<style fontName='DejaVu Sans' pdfFontName='DejaVu Sans' pdfEncoding='Identity-H' isPdfEmbedded='true' forecolor='#6B7280' isBold='true'>Label:</style> value` (attribute values in the markup use **single quotes**, so the Java string needs no `\"` escaping) (the font attributes on the `<style>` tag are required, otherwise Arabic labels render as squares) for each pair, joined by the fixed gap string (`"   "`). Escape `&`, `<` and `>` inside values (e.g. replace `&` with `&amp;`, `<` with `&lt;`) so names cannot break the markup. Value colour stays INK via the element's `forecolor`; EN rows are left-aligned, AR rows right-aligned (same box, same pair order).
- Parameter names are **always lowercase**: the language parameter is `lang` and the hospital-code parameter is `hscd` (`$P{lang}`, `$P{hscd}`). If the original report names them differently (e.g. `HSCD`), rename them in the parameter declaration, the query and every expression, and tell the user the caller must now pass the lowercase name.
- Keep the original query, other parameters and fields; only add what the new summary needs (e.g. totals), and say so.

## 9. Not shown in the preview, assumed

- Continuation pages carry a small header strip (title 11 bold TEAL, hospital name right, BORDER rule) and repeat the column header.
- Arabic labels reuse the original report's Arabic wording.

## 10. No-data state (mandatory)

Every report must handle an empty result set:

- Set `whenNoDataType="NoDataSection"` on `<jasperReport>` and include a `<noData>` section (one band; English and Arabic variants selected per element with `printWhenExpression` on the language).
- Texts, exactly:
  - English: `No data found matching your search criteria.`
  - Arabic: `عفواً، لا توجد بيانات مطابقة لشروط البحث.`
- Look: the dashed empty box from section 4 — full content width, 28 high, WHITE fill, dashed 0.8 pt BORDER outline, text 9 MUTED with 10 pt padding (English left-aligned and italic; Arabic right-aligned and **not italic** — italic Arabic shows as squares); band height 44 (8 pt top gap).
- Replace any `BlankPage` / `AllSectionsNoDetail` setting in the original report with `NoDataSection`.

## 11. Adaptations for dense or portrait reports

These keep the same look when the page or the table is narrower than the preview:

- **Title size:** 21 pt by default; if the title (minus the 100 pt reserved for the logo) does not fit on one line, scale it down to fit, minimum 16 pt (e.g. 17 pt for a long bilingual title on portrait A4).
- **KPI cards:** number size 17 pt by default; scale down (minimum 13 pt) so the largest money value fits inside the card's padding (e.g. 15 pt with four cards per row on portrait A4, 14 pt with six cards on landscape A4). Card count and width follow the page: equal widths, 8–9 pt gap.
- **Filter box:** 40 pt high for two rows; **add 16 pt per extra row** (three rows = 56 pt). Fill rows left to right with `Label: value` pairs, then the `Sorted by:` row last.
- **Column headers:** 17 pt high by default; when labels do not fit a column, make the header cells 26 pt high and let them wrap to two lines (keep bold 8 MUTED and the 0.8 pt BORDER line).
- **Group header repeats the table header:** the column-header row sits directly under each level‑1 bar (inside the group header, reprinted on each page) instead of once at the top, so every table in the spec's hierarchy has its own header row.
- **Subtotal row:** a group's totals go in a row of the same height as data rows (18 pt), GREY fill, bold 8.5 INK, label (`Subtotal:`) left in English/right in Arabic, numeric values centered in their columns; the level‑1 bar also shows the group total at its far edge in white bold 8.5. 14 pt gap below before the next group.
- **Row numbering:** the `#` column counts rows within the current group and restarts for each group.

## Revision log

- **v9** — Arabic mode rebuilt after analysing the working web-application report: (1) font is DejaVu Sans (`pdfFontName="DejaVu Sans"`, `Identity-H`, embedded) instead of the Windows Arial path, in elements and in `<style>` tags (single-quoted attributes); (2) no mirroring: Arabic elements keep the English `x`/`y`/`width`, only text and `Left`↔`Right` alignment change; (3) language test is `"L".equalsIgnoreCase($P{lang})` / `!"L".equalsIgnoreCase($P{lang})`; (4) Arabic text is never italic — the Arabic no-data message was shown as squares because DejaVu Sans Oblique has no Arabic glyphs.
- **v8** — (1) Arabic must always use the Arabic-capable `Identity-H` / embedded font definition (Arial in v8, replaced by DejaVu Sans in v9), including inside styled-markup `<style>` tags, so no Arabic text shows as squares. (2) Hospital name under the logo is a 90 × 16 field with centered (horizontal + vertical) text. (3) All table cells (headers, data, subtotal values) are centered horizontally and vertically; Arabic mode no longer flips cell alignment.
- **v7** — Filter box pair spacing: no gap between a field's name and its data (value follows the label after one space), and equal ≈ 20 pt gaps between parameters. Implementation note added in section 8 (one styled-markup text field per filter row instead of separate label/value fields).
- **v6** — Added the "Summary" heading above the dashboard data (filter box + KPI cards) and the completeness rule: the Summary shows every parameter and a total for everything the report displays (counts per group level + one card per numeric column, wrapping to extra rows when needed). Filter box and cards sit 18 pt lower to make room for the heading.
- **v5** — Added the mandatory no-data section (section 10) and the adaptations for dense or portrait reports (section 11).
- **v4** — Filter values display the entity name instead of its code (hospital filter shows the hospital name; Arabic mode uses the Arabic name).
- **v3** — Hospital name moved under the logo (9 bold INK); title stack is now title → Printed at → Printed by; top rule, filter box and KPI cards shift down 16 pt to make room for the name under the logo. On continuation pages (no logo) the hospital name stays at the right of the small header strip.
- **v2** — Parameters `hscd` and `lang` are lowercase; report title removed from the page footer (footer = system name left, page number right); "Printed at" / "Printed by" moved from the top-right to directly under the title block.
