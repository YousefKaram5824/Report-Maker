# HMIS JRXML Studio

Version 5 is a standard-library Python web app and CLI for generating, restyling, auditing, and repairing JRXML to the DMS Light Mode Spec v9. Java/JasperReports and JDBC integrations remain optional subprocess tools.

## CLI

Run `python3 hmis_jrxml_studio_5.py --help` for the full CLI. Current options include `--queue`, `--queue-delivery-timeout SECONDS` (0 waits indefinitely), `--history-limit N`, `--page-preset PRESET`, `--excel-friendly`, and `--archetype ID`, alongside `--token`, `--read-only`, `--https`, `--no-audit-log`, `--rate-limit`, `--java-home`, `--jasper-home`, `--check`, `--golden-update`, and `--audit-only`.

`--queue` is for `--batch-dir INPUT --out-dir OUTPUT`. It emits `queue_report.html` and `migration_report.json`. `--queue-delivery-timeout` controls a waiting queue delivery; auto-delivery is used by batch mode. The web queue defaults to manual delivery and can be changed in the UI. A positive timeout marks a waiting item failed.

`--page-preset` opts into A4/A3 dimensions and margins. `rescaleColumnsOnPreset` defaults to true and rescales columns only when a page preset is set. `--excel-friendly` writes an additional `_x.jrxml` derivative. `--archetype ID` maps declared fields to a built-in archetype without inventing fields.

Authentication uses bearer or session-cookie tokens. `--read-only` blocks write endpoints. TLS can use a supplied certificate or `--https auto`; the latter requires OpenSSL and creates a self-signed certificate. Use `--allow-db-over-lan` only on a trusted network. `/api/runtime` reports database eligibility, queue counts, and whether this user's autosave can be recovered.

## HTTP API and local data

Projects, autosaves, and fragment overrides are stored below `--work-dir`. Project names retain Unicode letters and digits, spaces, periods, underscores, and hyphens. Unsafe characters are replaced, and sanitized names receive a stable six-hex SHA-256 suffix to avoid collisions. Project paths remain confined to the projects directory. Autosaves are token-scoped when authentication is configured.

Queue routes include `GET /api/queue/status` (slim by default; `?full=1` retains legacy details), `GET /api/queue/item?id=...` (full item on demand), and `POST /api/queue/skip` (mark a waiting item skipped/failed). The queue caps retained items and uses run IDs to discard stale worker results. Delivery ZIP entries use UTF-8 names. The worker stores compiled Jasper bytes only until delivery.

`POST /api/logout` clears the session cookie. Glossary routes include `GET /api/glossary/export` for UTF-8 CSV with BOM and the existing import/save routes. Parameter dictionary export is `GET /api/params-dict/export`; it includes `name`, `labelEn`, `labelAr`, `class`, `default`, `description`, and `usedBy`. These export routes are read-only.

The glossary is represented as `{"terms":[{"en":"Clinic","ar":"عيادة","source":"user"}]}`. Glossary translation matches English/Arabic tokens and phrases. Catalog-source glossary terms can be edited, which changes their source to `user`. The parameter dictionary is keyed by parameter name and stores labels, Java class, default, and description.

`POST /api/sql-draft` returns a proposed SQL statement, table list, aliases, confidence, join notes, and lint findings. It translates request terms through the glossary before ranking tables. It selects qualified columns, avoids silent cross joins, uses shared specific join keys ahead of HSCD, and reports weak joins. Review the draft and aliases before using it; the draft is not automatically inserted into the active report.

## Generator options

New behavior is opt-in, and the defaults retain the existing builder path:

- `kpiLayout`: `cards` (default), `strip`, or `compact`. The latter two are transformed after normal XML generation.
- `charts`: rows with `type`, `categoryField`, `valueField`, `title`, and optional `maxItems` (default 8). Bar-chart rows are accepted by the configuration. Pie charts are not emitted and are reported as unsupported. Chart rendering remains incomplete; do not assume charts appear in a PDF.
- `arabicIndicDigits`: global default `false`; a column may independently set `arabicIndicDigits`. Numeric/date Arabic output is intended to translate digits and separators. This transform is not yet fully integrated into every expression type, including KPI and group counts.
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

The only permitted code check for this delivery is `python -m py_compile` over edited Python files. No tests, golden checks, lint gates, or Git commands are to be run.

## Source layout

`hmis_jrxml_studio_5.py` is the executable and import-compatible façade. Its companion `hmis_jrxml_studio/` package contains defaults, authoring, queue, project, security, glossary, parameter-dictionary, and fragment logic, plus the inline UI template. Keep the package beside the entry point.
