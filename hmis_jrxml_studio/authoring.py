"""Opt-in page layout and catalog-grounded authoring helpers."""
import copy
import json
import math
from pathlib import Path
import re

from .rag.identifiers import normalize_catalog_identifier, sql_identifier

_SEED_REL_CACHE = None


def _load_seed_relationships():
    global _SEED_REL_CACHE
    if _SEED_REL_CACHE is not None:
        return _SEED_REL_CACHE
    seed_path = Path(__file__).resolve().parent / "rag" / "hmis_seed_knowledge.json"
    rels = []
    try:
        payload = json.loads(seed_path.read_text(encoding="utf-8"))
        for item in (payload.get("relationships") or []):
            if not isinstance(item, dict):
                continue
            t = _safe_ident(item.get("TABLE_NAME"))
            c = _safe_ident(item.get("COLUMN_NAME"))
            rt = _safe_ident(item.get("REFERENCED_TABLE"))
            rc = _safe_ident(item.get("REFERENCED_COLUMN"))
            if t and c and rt and rc:
                rels.append((t, c, rt, rc, "seed production join"))
    except (OSError, ValueError, TypeError):
        rels = []
    _SEED_REL_CACHE = tuple(rels)
    return _SEED_REL_CACHE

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


def _safe_ident(value):
    return normalize_catalog_identifier(value)


def _safe_alias(value):
    text = str(value or "").strip()
    if re.fullmatch(r"[A-Z][A-Z0-9_$#]*", text.upper()):
        return text.upper()
    cleaned = re.sub(r"[^A-Z0-9_$#]+", "_", text.upper()).strip("_")
    if not cleaned:
        return "COLUMN"
    return "C_" + cleaned if not cleaned[0].isalpha() else cleaned


def _join_keys(left_table, right_table, columns_by_table, key_hints, semantic_hints=None):
    """Choose catalog-declared foreign keys first, then conservative shared keys."""
    left, right = _safe_ident(left_table), _safe_ident(right_table)
    hints = []
    for hint in key_hints:
        table, column, ref_table, ref_column = hint[:4]
        if table == left and ref_table == right:
            hints.append((column, ref_column, hint[4] if len(hint) > 4 else "catalog foreign key"))
        elif table == right and ref_table == left:
            hints.append((ref_column, column, hint[4] if len(hint) > 4 else "catalog foreign key"))
    if hints:
        return sorted(set(hints))
    semantic_matches = []
    for table, column, ref_table, ref_column, reason in semantic_hints or ():
        if table == left and ref_table == right:
            semantic_matches.append((column, ref_column, reason))
        elif table == right and ref_table == left:
            semantic_matches.append((ref_column, column, reason))
    if semantic_matches:
        return sorted(set(semantic_matches))
    shared = set(columns_by_table.get(left, ())) & set(columns_by_table.get(right, ()))
    priority = ("PAT_ID", "VISIT_NO", "DRCD", "DPCD", "ICN", "CLCD")
    preferred = [key for key in priority if key in shared]
    preferred += sorted(key for key in shared if key not in preferred and key != "HSCD" and key.endswith(("_ID", "_NO", "CD", "CODE")))
    if preferred:
        return [(key, key, "shared identifier") for key in preferred]
    other = sorted(key for key in shared if key != "HSCD")
    if other:
        return [(key, key, "shared column") for key in other[:2]]
    if "HSCD" in shared:
        return [("HSCD", "HSCD", "weak tenant-only key")]
    return []


def _find_fk_path(sources, target, key_hints, max_hops=3):
    """Find the shortest multi-hop foreign-key path from any source table to target.

    Returns a list of ``(from_table, to_table, keys)`` hops, or ``[]`` if no FK
    path exists within ``max_hops``. Uses only explicit catalog/learned FK edges.
    """
    from collections import deque
    target_id = _safe_ident(target)
    source_set = {_safe_ident(s) for s in sources if _safe_ident(s)}
    if not target_id or not source_set or target_id in source_set or not key_hints:
        return []
    adj = {}
    for hint in key_hints:
        t1, c1, t2, c2 = hint[:4]
        if not (t1 and c1 and t2 and c2) or t1 == t2:
            continue
        reason = hint[4] if len(hint) > 4 else "catalog foreign key"
        adj.setdefault(t1, {}).setdefault(t2, set()).add((c1, c2, reason))
        adj.setdefault(t2, {}).setdefault(t1, set()).add((c2, c1, reason))
    queue = deque((src, []) for src in sorted(source_set))
    visited = set(source_set)
    while queue:
        node, path = queue.popleft()
        if len(path) >= max_hops:
            continue
        for nxt, keys in sorted(adj.get(node, {}).items()):
            hop = (node, nxt, sorted(keys))
            new_path = path + [hop]
            if nxt == target_id:
                return new_path
            if nxt not in visited:
                visited.add(nxt)
                queue.append((nxt, new_path))
    return []


def _draft_plan_sql(plan, catalog_rows, lint=None, semantic_records=None):
    import re
    columns_by_table = {}
    rows_by_key = {}
    hints = []
    for row in catalog_rows or []:
        table = _safe_ident(row.get("TABLE_NAME") or row.get("TABLE") or "")
        column = _safe_ident(row.get("COLUMN_NAME") or row.get("COLUMN") or "")
        if not table or not column:
            continue
        columns_by_table.setdefault(table, set()).add(column)
        rows_by_key[(table, column)] = row
        ref_table = _safe_ident(row.get("REFERENCED_TABLE") or row.get("FK_TABLE") or row.get("REFERENCED_TABLE_NAME") or "")
        ref_column = _safe_ident(row.get("REFERENCED_COLUMN") or row.get("FK_COLUMN") or row.get("REFERENCED_COLUMN_NAME") or "")
        if ref_table and ref_column:
            hints.append((table, column, ref_table, ref_column))
        for key in ("KEY_REFERENCES", "KEYS", "REFERENCES"):
            refs = row.get(key)
            if isinstance(refs, list):
                for ref in refs:
                    if not isinstance(ref, dict):
                        continue
                    target_table = _safe_ident(ref.get("table") or ref.get("TABLE_NAME") or ref.get("referenced_table"))
                    target_column = _safe_ident(ref.get("column") or ref.get("COLUMN_NAME") or ref.get("referenced_column"))
                    if target_table and target_column:
                        hints.append((table, column, target_table, target_column))
    existing_hint_edges = {
        (h[0], h[1], h[2], h[3]) for h in hints if len(h) >= 4
    } | {
        (h[2], h[3], h[0], h[1]) for h in hints if len(h) >= 4
    }
    for t, c, rt, rc, reason in _load_seed_relationships():
        if (
            t in columns_by_table
            and rt in columns_by_table
            and c in columns_by_table[t]
            and rc in columns_by_table[rt]
            and (t, c, rt, rc) not in existing_hint_edges
        ):
            hints.append((t, c, rt, rc, reason))
            existing_hint_edges.add((t, c, rt, rc))
    wanted = []
    for item in list(plan.get("columns", [])) + list(plan.get("groups", [])) + list(plan.get("measures", [])) + list(plan.get("filters", [])):
        table = _safe_ident(item.get("table"))
        raw_col = str(item.get("column", ""))
        col = "*" if raw_col == "*" else _safe_ident(raw_col)
        if table and (col == "*" or col and (table not in columns_by_table or col in columns_by_table[table])) and table not in wanted:
            wanted.append(table)
    semantic_hints = []
    if semantic_records and len(wanted) >= 2:
        try:
            from .rag.profile import semantic_join_hints
            semantic_hints = semantic_join_hints(semantic_records, target_tables=wanted)
        except Exception:
            semantic_hints = []
    measure_tables = [_safe_ident(x.get("table")) for x in plan.get("measures", []) if _safe_ident(x.get("table"))]
    root = next((x for x in measure_tables if x in wanted), wanted[0] if wanted else "")
    if not root or root not in columns_by_table:
        return {"sql": "", "tables": [], "aliases": {}, "fields": [], "confidence": "No selected catalog table is available for SQL drafting.", "joinNotes": [], "findings": []}
    included = [root]
    joins, notes = [], []
    aliases = {root: "T1"}
    remaining = [x for x in wanted if x != root]
    while remaining:
        progress = False
        for table in list(remaining):
            connection = None
            for parent in included:
                keys = _join_keys(parent, table, columns_by_table, hints, semantic_hints)
                if keys:
                    connection = (parent, keys)
                    break
            if not connection:
                continue
            parent, keys = connection
            alias = "T%d" % (len(aliases) + 1)
            aliases[table] = alias
            predicates = ["%s.%s = %s.%s" % (aliases[parent], sql_identifier(left), alias, sql_identifier(right)) for left, right, _reason in keys]
            if "HSCD" in columns_by_table.get(parent, set()) and "HSCD" in columns_by_table.get(table, set()) and not any("HSCD" in pair[:2] for pair in keys):
                predicates.append("%s.HSCD = %s.HSCD" % (aliases[parent], alias))
            joins.append("JOIN %s %s ON %s" % (sql_identifier(table), alias, " AND ".join(predicates)))
            notes.append("join %s to %s on %s" % (table, parent, ", ".join("%s=%s (%s)" % pair for pair in keys)))
            if any(reason == "weak tenant-only key" for _a, _b, reason in keys):
                notes.append("weak join uses HSCD only for %s" % table)
            included.append(table)
            remaining.remove(table)
            progress = True
        if not progress:
            # Try multi-hop (2-3 hop) FK bridge joins through intermediate tables.
            bridged = False
            for table in list(remaining):
                path = _find_fk_path(included, table, hints, max_hops=3)
                if not path:
                    continue
                for parent, hop_table, keys in path:
                    if hop_table in aliases:
                        continue
                    alias = "T%d" % (len(aliases) + 1)
                    aliases[hop_table] = alias
                    predicates = ["%s.%s = %s.%s" % (aliases[parent], sql_identifier(left), alias, sql_identifier(right)) for left, right, _reason in keys]
                    if "HSCD" in columns_by_table.get(parent, set()) and "HSCD" in columns_by_table.get(hop_table, set()) and not any("HSCD" in pair[:2] for pair in keys):
                        predicates.append("%s.HSCD = %s.HSCD" % (aliases[parent], alias))
                    joins.append("JOIN %s %s ON %s" % (sql_identifier(hop_table), alias, " AND ".join(predicates)))
                    hop_tag = "bridge join" if hop_table != table else "join"
                    notes.append("%s %s to %s on %s" % (hop_tag, hop_table, parent, ", ".join("%s=%s (%s)" % pair for pair in keys)))
                    included.append(hop_table)
                if table in aliases:
                    remaining.remove(table)
                    bridged = True
                    progress = True
            if not bridged:
                break
    for table in remaining:
        notes.append("no catalog join path found for %s" % table)
    fields, select_parts = [], []
    occupied = set()
    for group in plan.get("groups", []):
        table, col = _safe_ident(group.get("table")), _safe_ident(group.get("column"))
        if table in aliases and col in columns_by_table.get(table, set()):
            field = _safe_alias(group.get("field") or col)
            if not field:
                continue
            if field in occupied:
                field = aliases[table] + "_" + field
            occupied.add(field)
            select_parts.append("%s.%s AS %s" % (aliases[table], sql_identifier(col), field))
            fields.append({"table": table, "column": col, "field": field, "aggregation": ""})
    for measure in plan.get("measures", []):
        table = _safe_ident(measure.get("table"))
        raw_col = str(measure.get("column", ""))
        col = "*" if raw_col == "*" else _safe_ident(raw_col)
        agg = str(measure.get("aggregation", "sum")).lower()
        alias = _safe_ident(measure.get("alias") or measure.get("field"))
        if table not in aliases or not alias:
            continue
        if agg == "count" and col == "*":
            expr = "COUNT(*)"
        elif col in columns_by_table.get(table, set()) and agg in ("sum", "avg", "count"):
            if agg in ("sum", "avg") and not re.search(r"(?:AMT|AMOUNT|TOTAL|REVENUE|INCOME|COST|FEE|PRICE|CHARGE|VALUE|TAM$|PTAM$|HSAM$|HSLT$)", col):
                notes.append("aggregation requested on a column without an amount-like name: %s" % col)
            expr = "%s(%s.%s)" % (agg.upper(), aliases[table], sql_identifier(col))
        else:
            continue
        if alias in occupied:
            alias = "M_" + alias
        occupied.add(alias)
        select_parts.append("%s AS %s" % (expr, alias))
        fields.append({"table": table, "column": col, "field": alias, "aggregation": agg})
    # With no aggregate, allow only explicitly selected detail columns.
    if not plan.get("measures"):
        already = {(x["table"], x["column"]) for x in fields}
        for item in plan.get("columns", []):
            table, col = _safe_ident(item.get("table")), _safe_ident(item.get("column"))
            if table not in aliases or col not in columns_by_table.get(table, set()) or (table, col) in already:
                continue
            field = _safe_alias(item.get("field") or col)
            if not field:
                continue
            if field in occupied:
                field = aliases[table] + "_" + field
            occupied.add(field)
            select_parts.append("%s.%s AS %s" % (aliases[table], sql_identifier(col), field))
            fields.append({"table": table, "column": col, "field": field, "aggregation": ""})
    if not select_parts:
        return {"sql": "", "tables": included, "aliases": {v: k for k, v in aliases.items()}, "fields": [], "confidence": "No valid SELECT fields were available.", "joinNotes": notes, "findings": []}
    sql = "SELECT " + ", ".join(select_parts) + "\nFROM %s %s" % (sql_identifier(root), aliases[root])
    if joins:
        sql += "\n" + "\n".join(joins)
    predicates = []
    for table in included:
        if "HSCD" in columns_by_table.get(table, set()):
            predicate = "%s.HSCD = $P{hscd}" % aliases[table]
            if predicate not in predicates:
                predicates.append(predicate)
    for item in plan.get("filters", []):
        table, col = _safe_ident(item.get("table")), _safe_ident(item.get("column"))
        if table not in aliases or col not in columns_by_table.get(table, set()):
            continue
        p1 = str(item.get("parameter", "")).strip().lower()
        p2 = str(item.get("parameter_to", "")).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_]*", p1):
            continue
        if item.get("operator") == "BETWEEN" and re.fullmatch(r"[a-z][a-z0-9_]*", p2):
            predicates.append("%s.%s BETWEEN $P{%s} AND $P{%s}" % (aliases[table], sql_identifier(col), p1, p2))
        elif item.get("operator") == "LIKE_NVL":
            predicates.append("%s.%s LIKE NVL($P{%s}, '%%')" % (aliases[table], sql_identifier(col), p1))
        elif item.get("operator") == "=" and p1 != "hscd":
            predicates.append("%s.%s = $P{%s}" % (aliases[table], sql_identifier(col), p1))
    applied_guards = []
    if plan.get("standardFilters"):
        try:
            from .rag.patterns import rewrite_guard_for_aliases
            for guard in plan.get("standardFilters") or []:
                rewritten = rewrite_guard_for_aliases(guard, aliases, columns_by_table)
                if rewritten and rewritten not in predicates:
                    predicates.append(rewritten)
                    applied_guards.append(rewritten)
        except Exception:
            pass
    if predicates:
        sql += "\nWHERE " + " AND ".join(predicates)
    if plan.get("groups") and plan.get("measures"):
        group_exprs = []
        for field in fields:
            if not field.get("aggregation"):
                group_exprs.append("%s.%s" % (aliases[field["table"]], sql_identifier(field["column"])))
        if group_exprs:
            sql += "\nGROUP BY " + ", ".join(dict.fromkeys(group_exprs))
    explicit_order = []
    selected_fields = {x.get("field") for x in fields}
    for item in plan.get("sort", []):
        field = _safe_ident(item.get("field"))
        direction = str(item.get("direction", "ASC")).upper()
        if field in selected_fields and direction in ("ASC", "DESC"):
            explicit_order.append("%s %s" % (field, direction))
    group_order = ["%s.%s" % (aliases[x["table"]], sql_identifier(x.get("column"))) for x in plan.get("groups", []) if x.get("table") in aliases]
    order_by = explicit_order or group_order
    if order_by:
        sql += "\nORDER BY " + ", ".join(dict.fromkeys(order_by))
    try:
        limit = int(plan.get("limit")) if plan.get("limit") is not None else 0
    except (TypeError, ValueError):
        limit = 0
    if 1 <= limit <= 1000:
        sql += "\nFETCH FIRST %d ROWS ONLY" % limit
    findings = lint(sql) if lint else []
    confidence = "Catalog-grounded SELECT; review the plan, joins, and parameter bindings before use."
    if remaining:
        confidence += " Some requested tables were omitted because no join path was found."
    if any("weak join" in x for x in notes):
        confidence += " A weak tenant-only join may multiply rows."
    return {"sql": sql, "tables": included, "aliases": {v: k for k, v in aliases.items()}, "fields": fields, "confidence": confidence, "joinNotes": notes, "findings": findings, "appliedGuards": applied_guards}


def draft_sql_for_plan(plan, catalog_rows, lint=None, semantic_records=None):
    """Draft SQL from an explicit offline report plan."""
    return _draft_plan_sql(plan, catalog_rows, lint, semantic_records)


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


def apply_arabic_indic_digits(xml_text, config):
    """Format opted-in numeric/date expressions with Arabic-Indic characters in AR branches only."""
    import xml.etree.ElementTree as ET
    global_enabled = bool(config.get("arabicIndicDigits"))
    opted = {str(c.get("field", "")).upper() for c in config.get("columns", [])
             if c.get("arabicIndicDigits") and (c.get("isNumeric") or c.get("format") in ("money", "number", "date") or c.get("numberFormat") in ("integer", "decimal2", "arabic-indic"))}
    if not (global_enabled or opted):
        return xml_text
    ET.register_namespace("", "http://jasperreports.sourceforge.net/jasperreports")
    root = ET.fromstring(xml_text)
    fields = {str(f.get("name", "")).upper(): str(f.get("class", "")) for f in config.get("fields", [])}
    def convert(expr, pattern, date_value=False):
        expr = ("new java.text.SimpleDateFormat(\"dd/MM/yyyy\").format(" + expr + ")" if date_value
                else "new java.text.DecimalFormat(\"" + (pattern or "#,##0.##") + "\").format(" + expr + ")")
        result = "String.valueOf(" + expr + ")"
        for old, new in ((",", "\u066c"), (".", "\u066b")):
            result += '.replace("%s", "\\u%04x")' % (old, ord(new))
        for digit in "0123456789":
            result += '.replace("%s", "\\u%04x")' % (digit, 0x0660 + int(digit))
        return result
    for node in root.iter():
        if not node.tag.endswith("textField"):
            continue
        rep = next((el for el in list(node) if el.tag.endswith("reportElement")), None)
        pwe = next((el for el in list(rep) if el.tag.endswith("printWhenExpression")), None) if rep is not None else None
        if pwe is None or '"L".equalsIgnoreCase($P{lang})' not in (pwe.text or ""):
            continue
        expression = next((el for el in list(node) if el.tag.endswith("textFieldExpression")), None)
        if expression is None or not (expression.text or "").strip():
            continue
        source = expression.text.strip()
        ref = re.search(r"\$F\{([^}]+)\}", source)
        var = re.search(r"\$V\{([^}]+)\}", source)
        if ref:
            name = ref.group(1)
            if not global_enabled and name.upper() not in opted:
                continue
            date_value = "date" in fields.get(name.upper(), "").lower() or any(c.get("field", "").upper() == name.upper() and c.get("format") == "date" for c in config.get("columns", []))
        elif var and global_enabled and (var.group(1).startswith(("V_KPI_", "V_GRP_ROW_NUM")) or var.group(1).endswith("_COUNT")):
            date_value = False
        else:
            continue
        pattern = node.get("pattern", "")
        expression.text = "[CDATA[%s]]" % convert(source, pattern, date_value)
        # ElementTree escapes the sentinel brackets, so replace this text node with true CDATA below.
    output = ET.tostring(root, encoding="unicode")
    output = re.sub(r"&lt;\[CDATA\[(.*?)\]\]&gt;", lambda m: "<![CDATA[" + m.group(1) + "]]>", output, flags=re.S)
    return output
