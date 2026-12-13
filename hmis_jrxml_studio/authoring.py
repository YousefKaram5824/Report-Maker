"""Opt-in page layout and catalog-grounded authoring helpers."""
import copy
import re

PAGE_PRESETS = {}
for size, dims in (("A4", (595, 842)), ("A3", (842, 1191))):
    for orientation in ("portrait", "landscape"):
        width, height = dims if orientation == "portrait" else (dims[1], dims[0])
        for margin_name, margin in (("narrow", 18), ("normal", 36), ("wide", 54)):
            PAGE_PRESETS["%s-%s-%s" % (size, orientation, margin_name)] = {"pageWidth": width, "pageHeight": height, "orientation": "Portrait" if orientation == "portrait" else "Landscape", "leftMargin": margin, "rightMargin": margin, "topMargin": margin, "bottomMargin": margin}


def apply_page_preset(config):
    result = dict(config)
    preset = PAGE_PRESETS.get(str(config.get("pagePreset", "")))
    if preset:
        result.update(preset)
    return result


def auto_column_widths(columns, content_width, catalog_rows=None):
    rows = catalog_rows or []
    lengths = {}
    for row in rows:
        name = str(row.get("COLUMN_NAME", "")).upper()
        try:
            lengths[name] = max(lengths.get(name, 0), int(row.get("DATA_LENGTH") or 0))
        except (TypeError, ValueError):
            pass
    weights = []
    for col in columns:
        name = str(col.get("field", "")).upper()
        field_weight = min(60, max(1, lengths.get(name, len(name)) / 2.0))
        header_weight = max(len(str(col.get("headerEn", ""))), len(str(col.get("headerAr", "")))) * 3.4
        weights.append(max(40.0, field_weight, header_weight))
    if not weights:
        return []
    total = max(1.0, sum(weights))
    widths = [max(40, int(round(content_width * weight / total))) for weight in weights]
    # Keep the minimum width, then let the final column absorb all rounding and fit.
    if len(widths) == 1:
        widths[0] = max(40, int(content_width))
    else:
        widths[-1] = max(40, int(content_width) - sum(widths[:-1]))
    return widths


def excel_friendly_jrxml(xml):
    result = re.sub(r"(<jasperReport\b)", r"\1 isIgnorePagination=\"true\"", xml, count=1)
    result = re.sub(r"\s*<(?:pageHeader|pageFooter)>.*?</(?:pageHeader|pageFooter)>\s*", "\n", result, flags=re.S)
    props = ('  <property name="net.sf.jasperreports.export.xls.one.page.per.sheet" value="false"/>\n'
             '  <property name="net.sf.jasperreports.export.xls.remove.empty.space.between.rows" value="true"/>\n'
             '  <property name="net.sf.jasperreports.export.xls.remove.empty.space.between.columns" value="true"/>\n'
             '  <property name="net.sf.jasperreports.export.xls.detect.cell.type" value="true"/>\n')
    return result.replace("  <style name=", props + "  <style name=", 1)


def draft_sql(request, catalog_rows, groups=None, lint=None):
    """Draft SQL using only catalog table/column names; never auto-applies it."""
    text = str(request or "").lower()
    tables = {}
    key_hints = []
    for row in catalog_rows or []:
        table = str(row.get("TABLE_NAME", "")).strip().upper()
        col = str(row.get("COLUMN_NAME", "")).strip().upper()
        if table and col:
            tables.setdefault(table, set()).add(col)
            ref_table = str(row.get("REFERENCED_TABLE") or row.get("FK_TABLE") or "").strip().upper()
            ref_col = str(row.get("REFERENCED_COLUMN") or row.get("FK_COLUMN") or "").strip().upper()
            if ref_table and ref_col:
                key_hints.append((table, col, ref_table, ref_col))
    if not tables:
        return {"sql": "", "tables": [], "confidence": "No catalog fields are loaded; no SQL draft was produced.", "findings": []}
    request_words = set(re.findall(r"[a-z0-9]+", text))
    scores = []
    for table, cols in tables.items():
        words = set(re.findall(r"[a-z0-9]+", table.lower()))
        score = len(words & request_words) + sum(1 for col in cols if set(re.findall(r"[a-z0-9]+", col.lower())) & request_words)
        scores.append((score, table))
    scores.sort(reverse=True)
    selected = [table for score, table in scores if score > 0][:3] or [scores[0][1]]
    selected_cols = []
    for table in selected:
        for col in sorted(tables[table]):
            if any(word in col.lower() or word in table.lower() for word in request_words) or col in {"HSCD", "DPCD", "DRCD", "ICN", "PAT_ID"}:
                selected_cols.append((table, col))
    if not selected_cols:
        table = selected[0]
        selected_cols = [(table, col) for col in sorted(tables[table])[:8]]
    select = ["%s.%s" % (table, col) for table, col in selected_cols[:30]]
    clauses = ["%s.%s = $P{hscd}" % (table, "HSCD") for table in selected for _ in [0] if "HSCD" in tables[table]]
    join_notes = []
    joins = []
    for table in selected[1:]:
        hinted = next((x for x in key_hints if {x[0], x[2]} == {selected[0], table}), None)
        if hinted:
            source_table, source_col, ref_table, ref_col = hinted
            joins.append("JOIN %s ON %s.%s = %s.%s" % (table, source_table, source_col, ref_table, ref_col))
            join_notes.append("catalog key hint: %s.%s = %s.%s" % (source_table, source_col, ref_table, ref_col))
            continue
        shared = tables[selected[0]] & tables[table]
        key = next((x for x in ("HSCD", "DPCD", "DRCD", "ICN", "PAT_ID") if x in shared), None)
        if key:
            joins.append("JOIN %s ON %s.%s = %s.%s" % (table, selected[0], key, table, key))
            join_notes.append("heuristic join: %s.%s = %s.%s" % (selected[0], key, table, key))
    sql = "SELECT " + ", ".join(select) + "\nFROM " + selected[0]
    if joins:
        sql += "\n" + "\n".join(joins)
    if clauses:
        sql += "\nWHERE " + " AND ".join(clauses)
    order = [g.get("codeField") for g in (groups or []) if g.get("codeField") in {c for _t, c in selected_cols}]
    if order:
        sql += "\nORDER BY " + ", ".join(order)
    findings = lint(sql) if lint else []
    confidence = "Table and column selection is heuristic; review joins and predicates before use."
    if not clauses:
        confidence += " No selected table exposes HSCD, so the draft omits the tenant filter; review the lint findings."
    return {"sql": sql, "tables": selected, "confidence": confidence, "joinNotes": join_notes, "findings": findings}
