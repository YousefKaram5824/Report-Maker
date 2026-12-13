"""Opt-in page layout and catalog-grounded authoring helpers."""
import copy
import math
import re

PAGE_PRESETS = {}
for size, dims in (("A4", (595, 842)), ("A3", (842, 1191))):
    for orientation in ("portrait", "landscape"):
        width, height = dims if orientation == "portrait" else (dims[1], dims[0])
        for margin_name, margin in (("narrow", 18), ("normal", 36), ("wide", 54)):
            PAGE_PRESETS["%s-%s-%s" % (size, orientation, margin_name)] = {"pageWidth": width, "pageHeight": height, "orientation": "Portrait" if orientation == "portrait" else "Landscape", "leftMargin": margin, "rightMargin": margin, "topMargin": margin, "bottomMargin": margin}


def _allocate(weights, total_width, minima):
    if not weights:
        return []
    width = max(0, int(total_width))
    mins = list(minima)
    if sum(mins) > width:
        mins = [max(0, width // len(weights))] * len(weights)
        for i in range(width - sum(mins)):
            mins[i] += 1
    remaining = width - sum(mins)
    weight_total = sum(max(0.001, float(w)) for w in weights)
    quotas = [remaining * max(0.001, float(w)) / weight_total for w in weights]
    shares = [int(math.floor(q)) for q in quotas]
    leftovers = remaining - sum(shares)
    for i in sorted(range(len(weights)), key=lambda j: (-(quotas[j] - shares[j]), j))[:leftovers]:
        shares[i] += 1
    return [mins[i] + shares[i] for i in range(len(weights))]


def apply_page_preset(config):
    result = copy.deepcopy(config)
    preset = PAGE_PRESETS.get(str(config.get("pagePreset", "")))
    if preset:
        result.update(preset)
        if config.get("rescaleColumnsOnPreset", True) and isinstance(result.get("columns"), list) and result["columns"]:
            available = int(result["pageWidth"]) - int(result.get("leftMargin", 0)) - int(result.get("rightMargin", 0))
            old = [max(1, int(c.get("width", 1) or 1)) for c in result["columns"]]
            mins = [18 if c.get("isRowNum") else 24 for c in result["columns"]]
            result["columns"] = [dict(c, width=w) for c, w in zip(result["columns"], _allocate(old, available, mins))]
    return result


def _column_weights(columns, catalog_rows):
    lengths = {}
    for row in catalog_rows or []:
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
    return weights


def auto_column_widths(columns, content_width, catalog_rows=None):
    weights = _column_weights(columns, catalog_rows)
    if not weights:
        return []
    width = max(0, int(content_width))
    minimum = max(18, width // len(weights)) if len(weights) * 40 > width else 40
    return _allocate(weights, width, [minimum] * len(weights))


def auto_column_widths_report(columns, content_width, catalog_rows=None):
    reduced = bool(columns and len(columns) * 40 > int(content_width))
    widths = auto_column_widths(columns, content_width, catalog_rows)
    warnings = ["Minimum column width was reduced to fit the available page width; consider landscape, A3, or fewer columns."] if reduced else []
    return {"widths": widths, "minimumReduced": reduced, "warnings": warnings}


def excel_friendly_jrxml(xml):
    result = re.sub(r"(<jasperReport\b)", r"\1 isIgnorePagination=\"true\"", xml, count=1)
    result = re.sub(r"\s*<(?:pageHeader|pageFooter)>.*?</(?:pageHeader|pageFooter)>\s*", "\n", result, flags=re.S)
    props = ('  <property name="net.sf.jasperreports.export.xls.one.page.per.sheet" value="false"/>\n'
             '  <property name="net.sf.jasperreports.export.xls.remove.empty.space.between.rows" value="true"/>\n'
             '  <property name="net.sf.jasperreports.export.xls.remove.empty.space.between.columns" value="true"/>\n'
             '  <property name="net.sf.jasperreports.export.xls.detect.cell.type" value="true"/>\n')
    return result.replace("  <style name=", props + "  <style name=", 1)


def _norm_words(value):
    return re.findall(r"[a-z0-9]+", str(value or "").lower())


def _translate_request(request, terms):
    text = str(request or "")
    for term in sorted((terms or []), key=lambda x: len(str(x.get("ar", ""))), reverse=True):
        ar, en = str(term.get("ar", "")).strip(), str(term.get("en", "")).strip()
        if ar and en:
            text = text.replace(ar, " " + en + " ")
    return text.lower()


def draft_sql(request, catalog_rows, groups=None, lint=None, terms=None):
    """Draft joined SQL using only catalog identifiers; never auto-applies it."""
    translated = _translate_request(request, terms)
    catalog = {}
    hints = []
    for row in catalog_rows or []:
        table = str(row.get("TABLE_NAME", "")).strip().upper()
        col = str(row.get("COLUMN_NAME", "")).strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9_$#]*", table) or not re.fullmatch(r"[A-Z][A-Z0-9_$#]*", col):
            continue
        catalog.setdefault(table, set()).add(col)
        ref_table = str(row.get("REFERENCED_TABLE") or row.get("FK_TABLE") or "").strip().upper()
        ref_col = str(row.get("REFERENCED_COLUMN") or row.get("FK_COLUMN") or "").strip().upper()
        if ref_table and ref_col:
            hints.append((table, col, ref_table, ref_col))
    empty = {"sql": "", "tables": [], "aliases": {}, "confidence": "No matching fields were found; use an English table or column word, or add a matching glossary term.", "joinNotes": [], "findings": []}
    if not catalog:
        empty["confidence"] = "No catalog fields are loaded; no SQL draft was produced."
        return empty
    words = set(_norm_words(translated))
    scores = []
    for table, cols in catalog.items():
        score = len(set(_norm_words(table)) & words)
        score += sum(1 for col in cols if set(_norm_words(col)) & words)
        scores.append((score, table))
    scores.sort(key=lambda x: (-x[0], x[1]))
    selected = [table for score, table in scores if score > 0][:5]
    if not selected:
        return empty
    driving = selected[0]
    included = [driving]
    alias = {driving: "T1"}
    joins, join_notes = [], []
    remaining = selected[1:]
    priority = ("PAT_ID", "VISIT_NO", "DRCD", "DPCD", "ICN", "CLCD")
    while remaining:
        progress = False
        for table in list(remaining):
            chosen = None
            for parent in included:
                matching_hints = [(a, b) for a, ca, btab, b in hints if a == table and btab == parent]
                matching_hints += [(a, b) for a, ca, btab, b in hints if a == parent and btab == table for a, b in [(btab, b)]]
                if matching_hints:
                    chosen = (parent, sorted(set(matching_hints)))
                    break
                shared = catalog[parent] & catalog[table]
                specific = [key for key in priority if key in shared]
                specific += sorted(key for key in shared if key not in specific and key != "HSCD" and (key.endswith(("_ID", "_NO", "CD", "CODE"))))
                if specific:
                    chosen = (parent, [(key, key) for key in specific])
                    break
                other = [key for key in shared if key != "HSCD"]
                if other:
                    chosen = (parent, [(key, key) for key in sorted(other)])
                    break
                if "HSCD" in shared:
                    chosen = (parent, [("HSCD", "HSCD")])
                    join_notes.append("weak join uses HSCD as the only shared key for %s" % table)
                    break
            if not chosen:
                continue
            parent, keys = chosen
            alias[table] = "T%d" % (len(alias) + 1)
            predicates = ["%s.%s = %s.%s" % (alias[parent], left, alias[table], right) for left, right in keys]
            if "HSCD" in catalog[parent] and "HSCD" in catalog[table] and all(a != "HSCD" for a, _b in keys):
                predicates.append("%s.HSCD = %s.HSCD" % (alias[parent], alias[table]))
            joins.append("JOIN %s %s ON %s" % (table, alias[table], " AND ".join(predicates)))
            join_notes.append("join %s to %s on %s" % (table, parent, ", ".join(a for a, _b in keys)))
            included.append(table)
            remaining.remove(table)
            progress = True
        if not progress:
            break
    for table in remaining:
        join_notes.append("no join path found for %s" % table)
    aliases = {alias[t]: t for t in included}
    selected_cols = []
    used_names = set()
    for table in included:
        cols = sorted(catalog[table])
        matched = [c for c in cols if set(_norm_words(c)) & words]
        keep = matched or [c for c in cols if c in {"HSCD", "DPCD", "DRCD", "ICN", "PAT_ID", "VISIT_NO"}]
        if not keep and table == driving:
            keep = cols[:8]
        for col in keep:
            label = col
            if label in used_names:
                label = alias[table] + "_" + col
            used_names.add(label)
            selected_cols.append("%s.%s%s" % (alias[table], col, " AS " + label if label != col else ""))
    if not selected_cols:
        return empty
    clauses = ["%s.HSCD = $P{hscd}" % alias[t] for t in included if "HSCD" in catalog[t]]
    sql = "SELECT " + ", ".join(selected_cols) + "\nFROM %s %s" % (driving, alias[driving])
    if joins:
        sql += "\n" + "\n".join(joins)
    if clauses:
        sql += "\nWHERE " + " AND ".join(clauses)
    order = []
    for group in groups or []:
        col = str(group.get("codeField", "")).upper()
        owner = next((t for t in included if col in catalog[t]), None)
        if owner:
            order.append(alias[owner] + "." + col)
    if order:
        sql += "\nORDER BY " + ", ".join(dict.fromkeys(order))
    findings = lint(sql) if lint else []
    confidence = "Catalog-grounded draft; review the selected tables, joins, and predicates before use."
    if any(note.startswith("weak join") for note in join_notes):
        confidence += " One or more joins use HSCD alone and may multiply rows."
    if remaining:
        confidence += " Unjoinable tables were omitted."
    if not clauses:
        confidence += " No selected table exposes HSCD, so no tenant filter was added."
    return {"sql": sql, "tables": included, "aliases": aliases, "confidence": confidence, "joinNotes": join_notes, "findings": findings}


def apply_kpi_layout(xml_text, config):
    layout = str(config.get("kpiLayout", "cards") or "cards")
    if layout not in ("strip", "compact"):
        return xml_text
    import xml.etree.ElementTree as ET
    ET.register_namespace("", "http://jasperreports.sourceforge.net/jasperreports")
    root = ET.fromstring(xml_text)
    title = root.find("title")
    band = title.find("band") if title is not None else None
    if band is None:
        return xml_text
    columns = config.get("columns", [])
    card_count = len(config.get("groups", [])) + 1 + sum(1 for c in columns if c.get("isNumeric") or c.get("format") in ("money", "number"))
    if card_count <= 0:
        return xml_text
    card_rects = []
    for rect in band.findall("rectangle"):
        rep = next((x for x in list(rect) if x.tag.endswith("reportElement")), None)
        if rep is not None and int(rep.attrib.get("y", 0)) > 100:
            card_rects.append(rep)
    if not card_rects:
        return xml_text
    first_y = min(int(r.attrib.get("y", 0)) for r in card_rects)
    max_width = int(root.attrib.get("columnWidth", 523))
    card_rects.sort(key=lambda r: (int(r.attrib.get("y", 0)), int(r.attrib.get("x", 0))))
    if layout == "strip":
        each = max(1, max_width // card_count)
        for index, rep in enumerate(card_rects):
            rep.set("x", str(index * each)); rep.set("y", str(first_y)); rep.set("width", str(max_width - index * each if index == card_count - 1 else each)); rep.set("height", "20")
        for node in list(band):
            rep = next((x for x in list(node) if x.tag.endswith("reportElement")), None)
            if rep is None or int(rep.attrib.get("y", 0)) < first_y:
                continue
            y = int(rep.attrib.get("y", 0))
            index = min(card_count - 1, max(0, (y - first_y) // 48))
            rep.set("x", str(index * each + 4)); rep.set("y", str(first_y + (0 if y - first_y < 20 else 10))); rep.set("width", str(max(1, each - 8))); rep.set("height", "10")
        band.set("height", str(first_y + 22))
    else:
        for rep in card_rects:
            rep.set("height", "28")
        for node in list(band):
            rep = next((x for x in list(node) if x.tag.endswith("reportElement")), None)
            if rep is None or int(rep.attrib.get("y", 0)) < first_y:
                continue
            y = int(rep.attrib.get("y", 0))
            row = max(0, (y - first_y) // 48)
            offset = 2 if (y - first_y) % 48 < 20 else 16
            rep.set("y", str(first_y + row * 34 + offset)); rep.set("height", "10")
            for font in node.findall(".//font"):
                if float(font.attrib.get("size", "8")) > 9:
                    font.set("size", "9")
        band.set("height", str(first_y + max(1, len(card_rects)) * 34 + 8))
    return ET.tostring(root, encoding="unicode")
