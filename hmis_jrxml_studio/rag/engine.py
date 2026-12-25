"""Shared offline planning pipeline used by plan-only and generation routes."""
import copy
import re
from collections.abc import Mapping
from typing import Any

from .edit import apply_followup_edit, merge_edited_plan
from .index import build_catalog_index
from .plan import build_report_plan
from .retrieve import retrieve_catalog
from .text import load_synonyms
from ..authoring import draft_sql_for_plan
from .llm import request_report_plan, semantic_scores, validate_plan_identifiers
from .memory import mapping_boosts
from .patterns import match_report_exemplars, match_report_pattern, pattern_column_boosts, split_standard_filters


def _mapping_get(value: object, key: str, default: Any = "") -> Any:
    """Read a mapping value while accepting malformed/optional catalog entries."""
    return value.get(key, default) if isinstance(value, Mapping) else default


def _apply_blueprint_recall(plan, retrieved, pattern, request, records=None):
    """Carry high-confidence blueprint dimensions into the explainable plan.

    Lookup tables can be absent from lexical top-k results at planning time,
    even after ranking boosts, because the planner intentionally keeps only
    the best grouping/measure candidates.  This small, deterministic bridge
    promotes one business-relevant field per contextually promoted table.
    """
    if not isinstance(pattern, dict):
        return
    current_tables = {str(x).upper() for x in plan.get("tables", [])}
    current_columns = {(str(x.get("table", "")).upper(), str(x.get("column", "")).upper()) for x in plan.get("columns", []) if isinstance(x, dict)}
    table_boosts, metrics = pattern_column_boosts(pattern, request)
    preferred = {
        "DOCTORS": ("DR_FIRST_NAME", "DR_LAST_NAME"),
        "DEPARTMENTS_N": ("DEPT_ID", "DEPT_DESC_EN", "DEPT_DESC_AR"),
        "PATIENTS": ("MR", "NAME", "DOB"),
        "PATIENT": ("MR", "NAME", "BIRTHDATE"),
        "DRUGDATA": ("DRCD", "TRADENAME", "PRICE", "GENERICNAME"),
        "FINALBILL_DETAILS": ("DTLVALUE", "DTLTAXVALUE"),
        "BILL_DATA": ("BILL_DATE", "COST"),
        "REPORTPARAMETERS": ("PARAM_KEY", "PARAM_NAME_EN", "PARAM_NAME_AR"),
        "AHTRNHST": ("THTTAM", "THPTAM", "THHSLT"),
        "AMPATACT": ("PAFNBF", "PAACTN"),
        "TYDEPART": ("DPDPNL", "DPDPNA", "SHORT_LATIN_NAME", "SHORT_ARABIC_NAME"),
        "AMDOCMST": ("DMDRNL", "DMDRNA"),
        "AMCHARGE": ("CHITNL", "CHITNA", "CHCHIT"),
        "AMPATBIO": ("PBPTNL", "PBPTNA"),
        "AMCASDTA": ("CSADDT", "CSDHDT"),
        "AJDADMIT": ("DANSCD", "DARMCD", "DABDCD"),
        "AMNRSSTN": ("NSNSNL", "NSNSNA"),
        "PMDRGMST": ("DUADRT", "DUDRCD", "DUGNNM"),
        "PYADMROT": ("ARARCD", "ARMAPDNAM"),
        "BMAPNBOK": ("ABNMBR", "ABDATE"),
        "BYAPNSTS": ("ASASCD", "ASASNL"),
        "TYCLINIC": ("CLCLNL", "CLCLNA"),
        "AMFINCAT": ("FCFCCD", "FCFCNL", "FCFCNA"),
        "AMRABMST": ("RBRMCD", "RBBDCD", "RBNRCD"),
        "BMPHYSICALRES": ("PRRSCD", "PRRSNL", "PRRSNA"),
        "BMRSCMST": ("RMRSCD", "RMRSNL", "RMRSNA"),
        "PHTRNHST": ("PTDRCD", "PTQTY", "PTDATE"),
        "AHPAYDTL": ("PDAMNT", "PDDATE", "PDBILN"),
        "TYNATION": ("NTNTCD", "NTNTNL", "NTNTNA"),
        "TYDSCHRG": ("DSDSCD", "DSDSNL", "DSDSNA"),
        "TYDGNCOD": ("DGDGCD", "DGDGNL", "DGDGNA"),
        "RTOPRTRN": ("OTOPDT", "OTPRCD", "OTMEDN"),
        "RYOPRPRC": ("OPPRCD", "OPPRNL", "OPPRNA"),
    }
    catalog_pool = [x for x in retrieved if x.get("table") in table_boosts] + [x for x in retrieved if x.get("table") not in table_boosts]
    full_by_table = {}
    if records:
        for rec in records:
            tbl_name = str(rec.get("table", "")).upper()
            if tbl_name in table_boosts:
                full_by_table.setdefault(tbl_name, []).append(rec)
    for table in table_boosts:
        candidates = [x for x in catalog_pool if str(x.get("table", "")).upper() == table]
        full_candidates = full_by_table.get(table) or candidates
        if not candidates:
            candidates = full_candidates
        if not candidates:
            continue
        ordered = list(preferred.get(table, ()))
        chosen = next((next((x for x in candidates if str(x.get("column", "")).upper() == col), None) for col in ordered if next((x for x in candidates if str(x.get("column", "")).upper() == col), None)), None)
        if chosen is None and full_candidates is not candidates:
            chosen = next((next((x for x in full_candidates if str(x.get("column", "")).upper() == col), None) for col in ordered if next((x for x in full_candidates if str(x.get("column", "")).upper() == col), None)), None)
        chosen = chosen or next((x for x in candidates if str(x.get("column", "")).upper() in metrics), None) or candidates[0]
        key = (table, str(chosen.get("column", "")).upper())
        if key in current_columns:
            continue
        plan.setdefault("columns", []).append({"table": chosen.get("table"), "column": chosen.get("column"), "field": chosen.get("column"), "type": chosen.get("type", chosen.get("java_class", "")), "header_en": chosen.get("labelEn", chosen.get("column", "")), "header_ar": chosen.get("labelAr", ""), "reason": "blueprint table recall", "score": chosen.get("score", 0)})
        current_columns.add(key)
        current_tables.add(table)
    plan["tables"] = sorted(current_tables)


def _split_top_level_select(select_body):
    items, buf, depth = [], [], 0
    for ch in select_body:
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        if ch == "," and depth == 0:
            part = "".join(buf).strip()
            if part:
                items.append(part)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _check_safe_select_alias_rename(clean_sql, parsed, draft, aliases):
    """Allow renaming SELECT output aliases when expressions and order match the plan."""
    expected_fields = list(draft.get("fields", []))
    actual_fields = [str(_mapping_get(x, "name")).upper() for x in parsed.get("fields", [])]
    if not expected_fields or len(actual_fields) != len(expected_fields):
        return None
    if len(set(actual_fields)) != len(actual_fields):
        return None
    m = re.search(r"^\s*SELECT\s+(?:DISTINCT\s+)?(.*?)\s+FROM\b", clean_sql, re.I | re.S)
    if not m:
        return None
    exprs = _split_top_level_select(m.group(1))
    if len(exprs) != len(expected_fields):
        return None
    table_to_aliases = {}
    for al, tbl in aliases.items():
        table_to_aliases.setdefault(tbl, set()).add(al)
    for expr_raw, exp, new_name in zip(exprs, expected_fields, actual_fields):
        if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,29}", new_name):
            return None
        expr = re.sub(r'\s+AS\s+(?:"[^"]+"|[A-Za-z_][\w$#]*)\s*$', "", expr_raw.strip(), flags=re.I).strip()
        if expr == expr_raw.strip():
            expr = re.sub(r'\s+(?:"[^"]+"|[A-Za-z_][\w$#]*)\s*$', "", expr_raw.strip()).strip()
        exp_table = str(_mapping_get(exp, "table")).upper()
        exp_col = str(_mapping_get(exp, "column")).upper()
        exp_agg = str(_mapping_get(exp, "aggregation")).upper()
        allowed_als = table_to_aliases.get(exp_table, set())
        if exp_agg == "COUNT" and exp_col == "*":
            if not re.fullmatch(r"COUNT\s*\(\s*\*\s*\)", expr, re.I):
                return None
        elif exp_agg:
            agg_m = re.fullmatch(r"(SUM|AVG|COUNT|MIN|MAX)\s*\(\s*(?:([A-Za-z_][\w$#]*)\s*\.\s*)?([A-Za-z_][\w$#]*)\s*\)", expr, re.I)
            if not agg_m or agg_m.group(1).upper() != exp_agg or agg_m.group(3).upper() != exp_col:
                return None
            if agg_m.group(2) and agg_m.group(2).upper() not in allowed_als:
                return None
        else:
            col_m = re.fullmatch(r"(?:([A-Za-z_][\w$#]*)\s*\.\s*)?([A-Za-z_][\w$#]*)", expr, re.I)
            if not col_m or col_m.group(2).upper() != exp_col:
                return None
            if col_m.group(1) and col_m.group(1).upper() not in allowed_als:
                return None
    return actual_fields


def _validate_edited_sql(sql, draft, plan, records, parse_sql, strip_sql, lint):
    text = str(sql or "").strip()
    if not text:
        return None, "Edited SQL is empty."
    clean = strip_sql(text)
    if not re.match(r"^\s*SELECT\b", clean, re.I) or re.search(r"\b(INSERT|UPDATE|DELETE|MERGE|ALTER|DROP|CREATE|TRUNCATE|BEGIN|EXEC|CALL|GRANT|COMMIT|ROLLBACK|DECLARE|INTO|LOCK)\b|\bFOR\s+UPDATE\b", clean, re.I):
        return None, "Edited SQL must be one SELECT statement."
    if re.search(r"--|/\*|\*/|\$P!\{", text):
        return None, "Edited SQL cannot contain comments or direct parameter substitution."
    no_tail = text[:-1].rstrip() if text.endswith(";") else text
    if ";" in no_tail:
        return None, "Edited SQL must contain only one statement."
    if not re.search(r"\bFROM\b", clean, re.I):
        return None, "Edited SQL needs a FROM clause."
    aliases = {}
    for table, alias in re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z0-9_$#\.]+)(?:\s+(?:AS\s+)?([A-Za-z_][\w$#]*))?", clean, re.I):
        name = table.split(".")[-1].upper()
        aliases[(alias or name).upper()] = name
        if name not in set(draft.get("tables", [])):
            return None, "Edited SQL refers to a table outside the approved plan."
    parsed = parse_sql(text)
    actual = [str(_mapping_get(x, "name")).upper() for x in parsed.get("fields", [])]
    expected = [str(_mapping_get(x, "field")).upper() for x in draft.get("fields", [])]
    renamed_fields = None
    if not actual or actual != expected:
        renamed_fields = _check_safe_select_alias_rename(clean, parsed, draft, aliases)
        if not renamed_fields:
            return None, "Edited SQL SELECT fields must match the report plan in name and order (SQL: %s; Plan: %s)." % (", ".join(actual) or "none", ", ".join(expected) or "none")
    allowed_parameters = {"lang", "hscd"}
    for item in plan.get("filters", []):
        for key in ("parameter", "parameter_to"):
            value = str(_mapping_get(item, key)).strip().lower()
            if value:
                allowed_parameters.add(value)
    referenced_parameters = {x.strip().lower() for x in re.findall(r"\$P\{([^}]+)\}", text)}
    if not referenced_parameters.issubset(allowed_parameters):
        return None, "Edited SQL refers to a parameter that is not declared by the report plan."
    planned = set(draft.get("tables", []))
    for table in planned:
        has_tenant = any(_mapping_get(x, "table") == table and _mapping_get(x, "column") == "HSCD" for x in records)
        if has_tenant:
            alias = next((a for a, t in aliases.items() if t == table), table)
            tenant = r"\b%s\s*\.\s*HSCD\s*=\s*\$P\{hscd\}" % re.escape(alias)
            if not re.search(tenant, text, re.I) and not re.search(r"\bHSCD\s*=\s*\$P\{hscd\}", text, re.I):
                return None, "Edited SQL must retain the $P{hscd} tenant filter for %s." % table
    effective_fields = draft.get("fields", [])
    if renamed_fields:
        effective_fields = [dict(f, field=new_name) for f, new_name in zip(draft.get("fields", []), renamed_fields)]
    findings = lint(text, plan.get("groups"), effective_fields, []) if lint else []
    if any(_mapping_get(x, "severity") == "error" for x in findings):
        return None, "Edited SQL has lint errors and was not applied."
    if renamed_fields:
        draft["fields"] = effective_fields
    return text, ""


def prepare_rag_state(request, config=None, schema_rows=None, glossary_terms=None,
                      empty_config=None, edited_plan=None, edited_sql=None,
                      edit_request="", fallback_match=False, fallback_config=None,
                      lint=None, parse_sql=None, strip_sql=None, llm_settings=None, rag_memory=None,
                      join_catalog_rows=None):
    """Build a catalog-grounded plan without writing files or creating JRXML."""
    request = str(request or "").strip()
    if not request:
        raise ValueError("request is required")
    base = copy.deepcopy(empty_config or {})
    base.pop("isEmpty", None)
    if isinstance(config, dict) and not config.get("isEmpty"):
        base.update(copy.deepcopy(config))
    rows = list(schema_rows or [])
    records = build_catalog_index(rows, base)
    terms = glossary_terms or []
    synonyms = load_synonyms(glossary_terms=terms)
    boosts = mapping_boosts(request, rag_memory or [])
    available_tables = {str(r.get("table") or "").upper() for r in records if r.get("table")}
    matched_pattern = match_report_pattern(request, available_tables=available_tables)
    matched_exemplars = match_report_exemplars(request, available_tables=available_tables, limit=3)
    p_boosts = pattern_column_boosts(matched_pattern, request) if matched_pattern else None
    if p_boosts is None and matched_exemplars:
        top_ex = matched_exemplars[0]
        ex_tables = [
            str(t).upper()
            for t in (top_ex.get("tables") or [])
            if str(t).upper() not in {"TYHSPTAL", "DATE_FORMAT_MASK", "TYUSRPRF"} and str(t).upper() in available_tables
        ]
        if ex_tables:
            p_boosts = ({t: 0.24 for t in ex_tables[:5]}, set())
    retrieved = retrieve_catalog(request, records, synonyms, terms, memory_boosts=boosts, pattern_boosts=p_boosts)
    plan = build_report_plan(request, retrieved, terms, records, synonyms)
    def _attach_blueprint(target_plan):
        _apply_blueprint_recall(target_plan, retrieved, matched_pattern, request, records=records)
        if matched_exemplars:
            target_plan["matchedExemplars"] = [
                {
                    "id": ex.get("id", ""),
                    "domain": ex.get("domain", ""),
                    "titleEn": ex.get("titleEn", ""),
                    "titleAr": ex.get("titleAr", ""),
                    "tables": list(ex.get("tables") or []),
                    "matchedTokenCount": ex.get("matchedTokenCount", 0),
                }
                for ex in matched_exemplars
            ]
        if matched_pattern:
            auto_guards, param_guards = split_standard_filters(matched_pattern)
            target_plan["matchedPattern"] = {
                "id": matched_pattern.get("id", ""),
                "domain": matched_pattern.get("domain", ""),
                "titleEn": matched_pattern.get("titleEn", ""),
                "titleAr": matched_pattern.get("titleAr", ""),
                "baseTable": matched_pattern.get("baseTable", ""),
                "tables": list(matched_pattern.get("tables") or []),
                "keyMetrics": list(matched_pattern.get("keyMetrics") or []),
                "matchedKeywords": list(matched_pattern.get("matchedKeywords") or []),
                "suggestedFilters": param_guards,
            }
            target_plan["standardFilters"] = auto_guards
    _attach_blueprint(plan)
    model_note = ""
    settings = llm_settings or {}
    if settings.get("embed_model"):
        try:
            scores = semantic_scores(request, retrieved, settings.get("url"), settings["embed_model"], settings.get("cache_path", "studio_data/rag_embeddings.json"), settings.get("allow_remote", False), records)
            for item in retrieved:
                semantic = scores.get((item.get("table"), item.get("column")), 0.0)
                item["bm25_score"] = item.get("score", 0.0)
                item["semantic_score"] = round(semantic, 4)
                item["score"] = round(0.7 * float(item.get("score", 0.0)) + 0.3 * max(0.0, semantic), 4)
                item["selected"] = item["score"] >= 0.12
                item["suggestionOnly"] = not item["selected"]
            plan = build_report_plan(request, retrieved, terms, records, synonyms)
            _attach_blueprint(plan)
        except Exception:
            model_note = "Optional semantic ranking failed; continuing with offline BM25 ranking."
    if settings.get("model"):
        try:
            model_plan = request_report_plan(request, retrieved, settings.get("url"), settings["model"], settings.get("allow_remote", False))
            validate_plan_identifiers(model_plan, retrieved)
            plan = model_plan
            plan.setdefault("warnings", []).append("Model-assisted plan; review all selections and SQL before use.")
        except Exception:
            model_note = (model_note + " " if model_note else "") + "Optional language-model planning failed validation or was unavailable; the offline planner was used."
    changes = []
    sql_edit_error = ""
    if isinstance(edited_plan, dict) and edited_plan.get("fallback_template"):
        plan = copy.deepcopy(edited_plan)
        edited_plan = None
        if edited_sql is not None and str(edited_sql).strip() != str(plan.get("sql", "")).strip():
            sql_edit_error = "The bundled starter-template SQL is fixed. Load a schema export to create a catalog-backed editable SQL draft."
    elif isinstance(edited_plan, dict):
        if edit_request:
            edited_plan, changes = apply_followup_edit(edited_plan, edit_request, records, synonyms)
        plan = merge_edited_plan(plan, edited_plan, records)
    selected = [x for x in retrieved if x.get("selected") and not x.get("suggestionOnly")]
    chosen = any(plan.get(key) for key in ("columns", "groups", "measures"))
    fallback = bool((plan.get("fallback_template") or not selected and not edited_plan) and fallback_match and fallback_config and not sql_edit_error)
    if fallback:
        fallback_config = copy.deepcopy(fallback_config)
        plan["fallback_template"] = True
        plan["title_en"] = fallback_config.get("titleEn", "Doctor Income by Department")
        plan["title_ar"] = fallback_config.get("titleAr", "دخل الأطباء حسب القسم")
        plan["sql"] = fallback_config.get("queryString", "")
        plan["columns"] = [{"table": "BUNDLED_TEMPLATE", "column": x.get("field", ""), "field": x.get("field", ""), "header_en": x.get("headerEn", ""), "header_ar": x.get("headerAr", ""), "reason": "bundled starter-template field", "score": 1.0} for x in fallback_config.get("columns", [])]
        plan["warnings"].append("Using the bundled doctor-income-by-department template. Check its SQL against your database.")
        note = "Used the bundled HMIS doctor-revenue starter template. Verify its table/column names and income definitions against your database."
        if model_note:
            note += " " + model_note
        return {"base": base, "records": records, "retrieved": retrieved, "plan": plan, "sql_draft": {"sql": plan["sql"], "tables": [], "aliases": {}, "fields": [], "confidence": "Bundled starter template; verify against the target schema.", "joinNotes": [], "findings": []}, "fallback": True, "fallback_config": fallback_config, "has_schema": bool(rows), "lint_findings": [], "changes": changes, "generation_note": note}
    if not chosen:
        plan["sql"] = ""
        plan["suggestions"] = [{"table": x.get("table"), "column": x.get("column"), "score": x.get("score", 0), "reason": x.get("reasons", [])} for x in retrieved[:5]]
        plan["warnings"].append("No relevant fields passed the minimum relevance threshold; no report columns were selected.")
        note = "No relevant fields passed the minimum relevance threshold; no report columns were selected."
        if sql_edit_error:
            note = sql_edit_error
        if model_note:
            note += " " + model_note
        return {"base": base, "records": records, "retrieved": retrieved, "plan": plan, "sql_draft": {"sql": "", "tables": [], "aliases": {}, "fields": [], "confidence": note, "joinNotes": [], "findings": []}, "fallback": False, "fallback_config": None, "has_schema": bool(rows or base.get("fields")), "lint_findings": [], "changes": changes, "generation_note": note, "sql_edit_error": sql_edit_error}
    draft = draft_sql_for_plan(plan, join_catalog_rows if join_catalog_rows is not None else rows, lint, semantic_records=records)
    plan["sql"] = draft.get("sql", "")
    plan["tables"] = list(draft.get("tables", []))
    plan["joins"] = list(draft.get("joinNotes", []))
    if matched_pattern and draft.get("appliedGuards"):
        plan["warnings"].append("Applied standard HMIS filter guard(s): " + "; ".join(draft["appliedGuards"]))
    if matched_pattern and plan.get("matchedPattern", {}).get("suggestedFilters"):
        plan["warnings"].append("Recommended parameterized filter(s) from blueprint '%s': %s" % (matched_pattern.get("id", ""), "; ".join(plan["matchedPattern"]["suggestedFilters"])))
    plan["warnings"].extend(x for x in draft.get("joinNotes", []) if x not in plan["warnings"])
    plan["warnings"].extend(x.get("message", "") for x in draft.get("findings", []) if x.get("severity") == "warning")
    if not plan["sql"] or not draft.get("fields"):
        plan["suggestions"] = [{"table": x.get("table"), "column": x.get("column"), "score": x.get("score", 0), "reason": x.get("reasons", [])} for x in selected[:5]]
        plan["unresolved_terms"].append("catalog table lineage")
        plan["warnings"].append("The available fields do not provide enough catalog table lineage to draft new SQL. Load a schema export with TABLE_NAME and COLUMN_NAME metadata.")
    elif edited_sql is not None:
        accepted, reason = _validate_edited_sql(edited_sql, draft, plan, records, parse_sql, strip_sql, lint)
        if accepted:
            draft["sql"] = accepted
            plan["sql"] = accepted
        elif reason:
            sql_edit_error = reason
            plan["warnings"].append(reason)
    findings = lint(plan.get("sql", ""), plan.get("groups"), draft.get("fields"), []) if lint and plan.get("sql") else []
    generation_note = draft.get("confidence", "Review the SQL before use.")
    if model_note:
        generation_note += " " + model_note
    if plan.get("warnings"):
        generation_note += " " + " ".join(dict.fromkeys(plan["warnings"]))
    if sql_edit_error:
        generation_note = sql_edit_error + " The edited SQL was not applied."
    return {"base": base, "records": records, "retrieved": retrieved, "plan": plan, "sql_draft": draft, "fallback": False, "fallback_config": None, "has_schema": bool(rows or base.get("fields")), "lint_findings": findings, "changes": changes, "generation_note": generation_note, "sql_edit_error": sql_edit_error}
