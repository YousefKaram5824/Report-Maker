"""Deterministic offline intent extraction and bilingual report-plan shaping."""

import re

from .text import expand_tokens, normalize_text

_AGGREGATIONS = {
    "sum": (
        "sum",
        {
            "total",
            "sum",
            "revenue",
            "income",
            "amount",
            "إجمالي",
            "اجمالي",
            "دخل",
            "إيراد",
            "ايراد",
        },
    ),
    "count": ("count", {"count", "number", "عدد"}),
    "avg": ("avg", {"average", "avg", "mean", "متوسط", "معدل"}),
}
_INTENT_LABELS = {
    "doctor": {"en": "Doctor", "ar": "الطبيب"},
    "department": {"en": "Department", "ar": "القسم"},
    "patient": {"en": "Patient", "ar": "المريض"},
    "date": {"en": "Date", "ar": "التاريخ"},
    "hospital": {"en": "Hospital", "ar": "المستشفى"},
    "amount": {"en": "Revenue", "ar": "الإيرادات"},
    "visit": {"en": "Visits", "ar": "الزيارات"},
}


def _contains_any(tokens, words):
    return bool(set(tokens) & set(normalize_text(" ".join(words))))


def _best_for_intent(matches, tokens, intent):
    candidates = []
    terms = set(normalize_text(intent))
    for item in matches:
        col_tokens = set(normalize_text(item.get("column", "")))
        comment_tokens = set(
            normalize_text(
                item.get("column_comment_en", "")
                + " "
                + item.get("column_comment_ar", "")
            )
        )
        column = str(item.get("column", "")).upper()
        value = item.get("score", 0.0) + (
            0.22 if terms & (col_tokens | comment_tokens) else 0
        )
        if intent in ("doctor", "department", "patient"):
            if any(x in col_tokens for x in ("name", "nm", "label")) or column.endswith(
                "_L"
            ):
                value += 0.3
            if re.search(r"(?:CD|CODE|_ID|_NO)$", column):
                value -= 0.15
        value += 0.05 if column.endswith("_L") else 0
        candidates.append((value, item))
    return max(candidates, key=lambda pair: pair[0])[1] if candidates else None


def _arabic_label(item, glossary_terms, all_records=None):
    value = str(
        item.get("column_comment_ar", "") or item.get("table_comment_ar", "")
    ).strip()
    if value:
        return value
    column = str(item.get("column", ""))
    if column.upper().endswith("_L"):
        base = column[:-2].upper()
        paired = next(
            (
                x
                for x in all_records or []
                if x.get("table") == item.get("table")
                and str(x.get("column", "")).upper() == base + "_A"
            ),
            None,
        )
        if paired:
            paired_value = str(paired.get("column_comment_ar", "")).strip()
            if paired_value:
                return paired_value
    en = str(item.get("column_comment_en", "")).strip()
    for term in glossary_terms or []:
        if not isinstance(term, dict):
            continue
        if (
            en
            and str(term.get("en", "")).strip().casefold() == en.casefold()
            and term.get("ar")
        ):
            return str(term["ar"]).strip()
        if str(term.get("en", "")).strip().casefold() == item.get(
            "column", ""
        ).casefold() and term.get("ar"):
            return str(term["ar"]).strip()
    return ""


def _english_label(item):
    comment = str(item.get("column_comment_en", "")).strip()
    if comment:
        return comment
    value = str(item.get("column", "")).upper()
    if value.endswith(("_L", "_A")):
        value = value[:-2]
    aliases = {
        "DR": "Doctor",
        "DRCD": "Doctor Code",
        "DRNM": "Doctor Name",
        "DPCD": "Department Code",
        "DPNM": "Department Name",
        "PAT": "Patient",
        "PATID": "Patient ID",
        "PATNAME": "Patient Name",
        "VISITDT": "Visit Date",
        "NETAMT": "Net Amount",
        "GROSSAMT": "Gross Amount",
        "AMT": "Amount",
        "CD": "Code",
        "DT": "Date",
        "NM": "Name",
    }
    compact = re.sub(r"[^A-Z0-9]", "", value)
    if compact in aliases:
        return aliases[compact]
    pieces = re.findall(r"[A-Z]+|[0-9]+", value)
    return " ".join(aliases.get(x, x.title()) for x in pieces) or value


def build_report_plan(
    request, matches, glossary_terms=None, all_records=None, synonyms=None
):
    """Build an explainable ReportPlan from ranked TABLE.COLUMN matches."""
    request = str(request or "").strip()
    tokens = sorted(
        expand_tokens(
            normalize_text(request),
            synonyms or {"token_to_canonical": {}, "canonical_to_tokens": {}},
        )
    )
    usable = [
        x for x in matches if not x.get("suggestionOnly") and x.get("score", 0) > 0
    ]
    plan = {
        "title_en": "Report",
        "title_ar": "تقرير",
        "tables": [],
        "columns": [],
        "measures": [],
        "groups": [],
        "filters": [],
        "joins": [],
        "sort": [],
        "limit": None,
        "sql": "",
        "unresolved_terms": [],
        "warnings": [],
        "confidence": "low",
        "suggestions": [],
    }
    if not usable:
        plan["unresolved_terms"] = [request] if request else []
        plan["suggestions"] = [
            {
                "table": x.get("table"),
                "column": x.get("column"),
                "score": x.get("score", 0),
                "reason": x.get("reasons", []),
            }
            for x in matches[:5]
        ]
        plan["warnings"].append(
            "No catalog match passed the minimum relevance score; suggestions are not selected report columns."
        )
        return plan
    tables = sorted(set(x.get("table", "") for x in usable if x.get("table")))
    plan["tables"] = tables
    amount_intent = _contains_any(
        tokens,
        {
            "amount",
            "total",
            "sum",
            "revenue",
            "income",
            "earning",
            "إجمالي",
            "إيراد",
            "إيرادات",
            "دخل",
        },
    )
    count_intent = _contains_any(tokens, {"count", "number", "عدد"})
    average_intent = _contains_any(tokens, {"average", "avg", "mean", "متوسط"})
    aggregation = (
        "count"
        if count_intent
        else ("avg" if average_intent else ("sum" if amount_intent else ""))
    )
    explicit_filter = _contains_any(
        tokens, {"filter", "filtered", "where", "for", "only", "بشرط", "فلتر"}
    )
    filter_clause = re.search(
        r"\b(?:filter(?:ed)?\s+by|where|only|for)\b|بشرط|فلتر|تصفية|فقط", request, re.I
    )
    before_filter = request[: filter_clause.start()] if filter_clause else request
    group_marker = (
        _contains_any(tokens, {"per", "group", "grouping", "لكل", "حسب"})
        or bool(re.search(r"\bby\b", before_filter, re.I))
        or (_contains_any(tokens, {"by"}) and not explicit_filter)
    )
    filter_scope = (
        normalize_text(request[filter_clause.end() :]) if filter_clause else []
    )
    filter_intents = {
        intent
        for intent, clues in (
            ("date", {"date", "period", "range", "تاريخ"}),
            ("department", {"department", "dept", "قسم"}),
            ("doctor", {"doctor", "physician", "طبيب"}),
            ("hospital", {"hospital", "مستشفى"}),
            ("patient", {"patient", "مريض"}),
        )
        if _contains_any(filter_scope, clues)
    }
    group_intents = []
    for intent in ("doctor", "department", "patient", "date", "hospital", "visit"):
        label = _INTENT_LABELS[intent]
        if _contains_any(
            tokens,
            {intent, label["en"], label["ar"], "dr" if intent == "doctor" else intent},
        ):
            implicit_doctor_group = (
                intent == "doctor"
                and amount_intent
                and _contains_any(tokens, {"all", "every", "كل", "جميع"})
            )
            if (
                (group_marker or implicit_doctor_group)
                and intent not in ("amount",)
                and intent not in filter_intents
            ):
                group_intents.append(intent)
    measure = None
    amount_candidates = []
    if aggregation == "count":
        count_table = next(
            (
                x.get("table")
                for x in usable
                if _contains_any(
                    normalize_text(x.get("table", "") + " " + x.get("column", "")),
                    {"visit", "encounter", "appointment"},
                )
            ),
            tables[0],
        )
        measure = {
            "table": count_table,
            "column": "*",
            "score": max(
                (x.get("score", 0) for x in usable if x.get("table") == count_table),
                default=0,
            ),
        }
        plan["measures"].append(
            {
                "aggregation": "count",
                "table": count_table,
                "column": "*",
                "field": "RECORD_COUNT",
                "alias": "RECORD_COUNT",
                "reason": "record count requested",
                "score": measure["score"],
            }
        )
    elif aggregation:
        wanted = {
            "amount",
            "amt",
            "revenue",
            "income",
            "net",
            "gross",
            "charge",
            "fee",
            "cost",
            "price",
        }
        for item in usable:
            col_tokens = set(normalize_text(item.get("column", "")))
            comment_tokens = set(
                normalize_text(
                    item.get("column_comment_en", "")
                    + " "
                    + item.get("column_comment_ar", "")
                )
            )
            if wanted & (col_tokens | comment_tokens):
                if re.search(
                    r"(?:^|_)(?:id|cd|code|no|num)(?:_|$)", item.get("column", ""), re.I
                ):
                    continue
                data_type = str(
                    item.get("type", "") or item.get("java_class", "")
                ).casefold()
                numeric_type = any(
                    x in data_type
                    for x in (
                        "number",
                        "numeric",
                        "decimal",
                        "integer",
                        "long",
                        "double",
                        "float",
                        "bigdecimal",
                    )
                )
                if data_type and not numeric_type:
                    continue
                amount_candidates.append(item)
        if amount_candidates:
            amount_candidates.sort(
                key=lambda x: (
                    -x.get("score", 0),
                    (
                        0
                        if "NET" in str(x.get("column", "")).upper()
                        else 1 if "GROSS" in str(x.get("column", "")).upper() else 2
                    ),
                    x.get("table", ""),
                    x.get("column", ""),
                )
            )
            measure = amount_candidates[0]
            if (
                len(amount_candidates) > 1
                and any(
                    "GROSS" in str(x.get("column", "")).upper()
                    for x in amount_candidates
                )
                and any(
                    "NET" in str(x.get("column", "")).upper() for x in amount_candidates
                )
            ):
                plan["warnings"].append(
                    "Both gross and net amount fields matched; NET is the default until the user chooses otherwise."
                )
            expr_col = measure.get("column", "")
            alias = "TOTAL_" + re.sub(r"[^A-Z0-9_$#]", "_", expr_col.upper())
            plan["measures"].append(
                {
                    "aggregation": aggregation,
                    "table": measure["table"],
                    "column": expr_col,
                    "field": alias,
                    "alias": alias,
                    "reason": "matched an amount/revenue field; numeric identifiers are excluded",
                    "score": measure.get("score", 0),
                }
            )
        else:
            plan["unresolved_terms"].append("measure")
            plan["warnings"].append(
                "An aggregation was requested, but no relevant non-identifier numeric measure was found."
            )
    groups = []
    for intent in group_intents:
        chosen = _best_for_intent(usable, tokens, intent)
        if not chosen:
            plan["unresolved_terms"].append(intent)
            continue
        if chosen.get("column", "").upper().endswith(("_L", "_A")):
            base = chosen["column"][:-2]
            variants = [
                x
                for x in all_records or []
                if x.get("table") == chosen.get("table")
                and x.get("column", "").upper() in (base + "_L", base + "_A")
            ]
            preferred = next(
                (x for x in variants if x.get("column", "").upper().endswith("_L")),
                None,
            )
            if preferred:
                chosen = preferred
        ar_label = _arabic_label(chosen, glossary_terms, all_records)
        group = {
            "table": chosen["table"],
            "column": chosen["column"],
            "field": chosen["column"],
            "label_en": _english_label(chosen),
            "label_ar": ar_label,
            "reason": "matched requested grouping: %s" % intent,
            "score": chosen.get("score", 0),
        }
        if not ar_label:
            group["needs_translation"] = True
        groups.append(group)
    plan["groups"] = groups
    if measure and groups:
        group_keys = {g.get("column", "") for g in groups}
        ranked_amounts = []
        for candidate in amount_candidates:
            candidate_keys = {
                x.get("column", "")
                for x in all_records or []
                if x.get("table") == candidate.get("table")
            }
            connectivity = sum(1 for key in group_keys if key in candidate_keys)
            ranked_amounts.append((connectivity, candidate.get("score", 0), candidate))
        if ranked_amounts:
            ranked_amounts.sort(
                key=lambda x: (
                    -x[0],
                    -x[1],
                    x[2].get("table", ""),
                    x[2].get("column", ""),
                )
            )
            measure = ranked_amounts[0][2]
            alias = "TOTAL_" + re.sub(
                r"[^A-Z0-9_$#]", "_", measure.get("column", "").upper()
            )
            plan["measures"][0].update(
                {
                    "table": measure["table"],
                    "column": measure["column"],
                    "field": alias,
                    "alias": alias,
                    "score": measure.get("score", 0),
                }
            )
    if not amount_intent and not groups:
        # Keep only a small, strongly ranked set. Never introduce fields solely as a fallback.
        candidates = usable[:5]
    else:
        candidates = []
    selected = []
    seen = set()
    for item in groups + ([measure] if measure else []) + candidates:
        if not item:
            continue
        key = (item.get("table"), item.get("column"))
        if key in seen or item.get("column") == "*":
            continue
        seen.add(key)
        ar_label = _arabic_label(item, glossary_terms, all_records)
        column = {
            "table": item["table"],
            "column": item["column"],
            "field": item["column"],
            "type": item.get("type", item.get("java_class", "")),
            "header_en": _english_label(item),
            "header_ar": ar_label,
            "reason": "; ".join(item.get("reasons", []))
            or "selected from matching catalog metadata",
            "score": item.get("score", 0),
        }
        if not ar_label:
            column["needs_translation"] = True
        plan["columns"].append(column)
        selected.append(item)
    # Parameterized filters are explicit and do not invent literal values.
    filter_specs = [
        (
            "date",
            {"date", "period", "range", "تاريخ"},
            "BETWEEN",
            "from_date",
            "to_date",
        ),
        ("department", {"department", "dept", "قسم"}, "=", "dpcd", ""),
        ("doctor", {"doctor", "physician", "طبيب"}, "=", "drcd", ""),
        ("hospital", {"hospital", "مستشفى"}, "=", "hscd", ""),
    ]
    has_range = bool(
        re.search(r"\b(from|between|range|date range)\b|من|بين", request, re.I)
    )
    for intent, clues, operator, p1, p2 in filter_specs:
        mentioned = _contains_any(tokens, clues)
        if (
            mentioned
            and (intent != "date" or has_range)
            and intent not in group_intents
        ):
            suffixes = {
                "department": ("DPCD", "DEPT_ID"),
                "doctor": ("DRCD", "DOCTOR_ID"),
                "hospital": ("HSCD", "HOSPITAL_ID"),
                "date": ("DATE", "_DT", "_DATE"),
            }.get(intent, ())
            key_match = next(
                (
                    x
                    for x in usable
                    if any(
                        str(x.get("column", "")).upper().endswith(suffix)
                        for suffix in suffixes
                    )
                ),
                None,
            )
            chosen = key_match or _best_for_intent(usable, tokens, intent)
            if chosen:
                filter_item = {
                    "table": chosen["table"],
                    "column": chosen["column"],
                    "operator": operator,
                    "parameter": p1,
                    "label_en": _INTENT_LABELS[intent]["en"],
                    "label_ar": _INTENT_LABELS[intent]["ar"],
                    "reason": "parameterized filter requested; bind a value before execution",
                }
                if p2:
                    filter_item["parameter_to"] = p2
                plan["filters"].append(filter_item)
            else:
                plan["unresolved_terms"].append(intent)
    direction = (
        "DESC"
        if _contains_any(
            tokens,
            {
                "descending",
                "desc",
                "highest",
                "largest",
                "most",
                "latest",
                "newest",
                "top",
                "الأعلى",
                "الأحدث",
            },
        )
        else (
            "ASC"
            if _contains_any(
                tokens,
                {"ascending", "asc", "lowest", "smallest", "oldest", "الأقل", "الأقدم"},
            )
            else ""
        )
    )
    if direction:
        if plan["measures"] and aggregation in ("sum", "avg", "count"):
            sort_field = plan["measures"][0].get("alias")
        elif groups:
            sort_field = groups[0].get("field")
        else:
            sort_field = None
        if sort_field:
            plan["sort"].append(
                {
                    "field": sort_field,
                    "direction": direction,
                    "reason": "requested sort order",
                }
            )
    limit_match = re.search(
        r"\b(?:top|first|last|limit)\s+(\d{1,4})\b|(?:أول|اخر|آخر)\s+(\d{1,4})",
        request,
        re.I,
    )
    if limit_match:
        raw_limit = next((x for x in limit_match.groups() if x), "")
        if raw_limit:
            plan["limit"] = max(1, min(1000, int(raw_limit)))
            plan["warnings"].append(
                "The generated FETCH FIRST limit requires an Oracle version that supports that syntax."
            )
    if any(x.get("needs_translation") for x in plan["columns"]):
        plan["warnings"].append(
            "Some Arabic labels need translation; no English label was copied into the Arabic label."
        )
    if len(tables) > 1:
        plan["warnings"].append(
            "SQL joins will be limited to catalog-declared keys or conservative shared identifiers."
        )
    recognized = bool(aggregation or groups or candidates)
    plan["confidence"] = (
        "high"
        if recognized and all(x.get("score", 0) >= 0.35 for x in selected)
        else ("medium" if recognized else "low")
    )
    plan["title_en"] = (
        "Total Revenue"
        if amount_intent
        else (
            "Report by "
            + ", ".join(_INTENT_LABELS[x]["en"].lower() for x in group_intents)
            if group_intents
            else "Report"
        )
    )
    if group_intents:
        plan["title_en"] += (
            " by " + ", ".join(_INTENT_LABELS[x]["en"].lower() for x in group_intents)
            if amount_intent
            else ""
        )
    ar_parts = []
    if amount_intent:
        ar_parts.append("إجمالي الإيرادات")
    if group_intents:
        ar_parts.append(
            "حسب " + " و".join(_INTENT_LABELS[x]["ar"] for x in group_intents)
        )
    plan["title_ar"] = " ".join(ar_parts) if ar_parts else "تقرير"
    return plan
