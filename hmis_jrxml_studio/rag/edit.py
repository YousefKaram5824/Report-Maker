"""Catalog-bound plan edits and small deterministic follow-up operations."""

import re

from .plan import _arabic_label, _english_label
from .text import expand_tokens, normalize_text

_INTENT_TERMS = {
    "doctor": {"doctor", "physician", "provider", "drcd", "drnm", "طبيب"},
    "department": {"department", "dept", "dpcd", "dpnm", "قسم"},
    "patient": {"patient", "pat", "mrn", "مريض"},
    "date": {"date", "time", "day", "month", "year", "تاريخ"},
    "hospital": {"hospital", "facility", "hscd", "مستشفى"},
    "amount": {
        "amount",
        "amt",
        "revenue",
        "income",
        "net",
        "gross",
        "مبلغ",
        "ايراد",
        "دخل",
    },
}


def _field_tokens(item, records):
    table, column = (
        str(item.get("table", "")).upper(),
        str(item.get("column", "")).upper(),
    )
    record = next(
        (x for x in records if x.get("table") == table and x.get("column") == column),
        {},
    )
    text = " ".join(
        str(record.get(key, ""))
        for key in (
            "table",
            "column",
            "table_comment_en",
            "column_comment_en",
            "table_comment_ar",
            "column_comment_ar",
        )
    )
    return set(normalize_text(text))


def _record_by_key(records):
    return {
        (x.get("table", "").upper(), x.get("column", "").upper()): x for x in records
    }


def _valid_record(records, item, allow_star=False):
    if not isinstance(item, dict):
        return None
    table = str(item.get("table", "")).strip().upper()
    column = str(item.get("column", "")).strip().upper()
    if allow_star and column == "*":
        return next((x for x in records if x.get("table", "").upper() == table), None)
    return _record_by_key(records).get((table, column))


def merge_edited_plan(original, edited, records):
    """Copy only catalog-backed plan choices and safe parameter/aggregation values."""
    if not isinstance(edited, dict):
        return original
    plan = dict(original)
    for key in ("title_en", "title_ar"):
        if isinstance(edited.get(key), str) and edited[key].strip():
            plan[key] = edited[key].strip()[:120]
    unresolved = edited.get("unresolved_terms")
    if isinstance(unresolved, list):
        plan["unresolved_terms"] = [
            str(value)[:100] for value in unresolved[:20] if str(value).strip()
        ]
    warnings = list(plan.get("warnings", []))
    for category in ("columns", "groups", "measures", "filters"):
        values = edited.get(category, plan.get(category, []))
        if not isinstance(values, list):
            continue
        accepted = []
        for value in values[:100]:
            record = _valid_record(records, value, category == "measures")
            if not record:
                warnings.append(
                    "An edited %s choice was ignored because it is not in the loaded catalog."
                    % category[:-1]
                )
                continue
            table = record["table"]
            column = str(value.get("column", "")).strip().upper()
            if category == "measures":
                aggregation = str(value.get("aggregation", "sum")).lower()
                if aggregation not in ("sum", "avg", "count"):
                    warnings.append("An unsupported aggregation was ignored.")
                    continue
                if aggregation == "count" and column == "*":
                    alias = "RECORD_COUNT"
                else:
                    coltype = str(
                        record.get("type", "") or record.get("java_class", "")
                    ).casefold()
                    numeric = not coltype or any(
                        x in coltype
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
                    amount_like = bool(
                        re.search(
                            r"AMT|AMOUNT|TOTAL|REVENUE|INCOME|COST|FEE|PRICE|CHARGE|VALUE",
                            column,
                        )
                    )
                    if (
                        not numeric
                        or not amount_like
                        or re.search(r"(?:^|_)(?:ID|CD|CODE|NO|NUM)(?:_|$)", column)
                    ):
                        warnings.append(
                            "A non-numeric or identifier measure was ignored."
                        )
                        continue
                    alias = ("AVG_" if aggregation == "avg" else "TOTAL_") + re.sub(
                        r"[^A-Z0-9_$#]", "_", column
                    )
                accepted.append(
                    {
                        "table": table,
                        "column": column,
                        "field": alias,
                        "alias": alias,
                        "aggregation": aggregation,
                        "reason": "user-edited, catalog-validated measure",
                        "score": value.get("score", 0),
                    }
                )
            elif category == "filters":
                operator = str(value.get("operator", "=")).upper()
                parameter = str(value.get("parameter", "")).lower()
                parameter_to = str(value.get("parameter_to", "")).lower()
                allowed_params = {"hscd", "dpcd", "drcd", "from_date", "to_date"}
                if (
                    operator not in ("=", "BETWEEN")
                    or parameter not in allowed_params
                    or (operator == "BETWEEN" and parameter_to not in allowed_params)
                ):
                    warnings.append(
                        "An edited filter was ignored because its operator or parameters are not allowed."
                    )
                    continue
                accepted.append(
                    {
                        "table": table,
                        "column": column,
                        "operator": operator,
                        "parameter": parameter,
                        "parameter_to": parameter_to,
                        "label_en": str(value.get("label_en", "Filter"))[:80],
                        "label_ar": str(value.get("label_ar", ""))[:80],
                        "reason": "user-edited, catalog-validated parameterized filter",
                    }
                )
            elif category == "groups":
                if column.endswith("_A") and (
                    table,
                    column[:-2] + "_L",
                ) in _record_by_key(records):
                    column = column[:-2] + "_L"
                    record = _record_by_key(records)[(table, column)]
                group = {
                    "table": table,
                    "column": column,
                    "field": column,
                    "label_en": str(value.get("label_en") or _english_label(record))[
                        :100
                    ],
                    "label_ar": str(
                        value.get("label_ar") or _arabic_label(record, [], records)
                    )[:100],
                    "reason": str(value.get("reason") or "user-edited grouping")[:160],
                    "score": value.get("score", 0),
                }
                if not group["label_ar"]:
                    group["needs_translation"] = True
                accepted.append(group)
            else:
                accepted.append(
                    {
                        "table": table,
                        "column": column,
                        "field": column,
                        "type": record.get("type", ""),
                        "header_en": str(
                            value.get("header_en") or _english_label(record)
                        )[:100],
                        "header_ar": str(
                            value.get("header_ar") or _arabic_label(record, [], records)
                        )[:100],
                        "reason": str(
                            value.get("reason") or "user-edited catalog field"
                        )[:160],
                        "score": value.get("score", 0),
                    }
                )
        plan[category] = accepted
    plan["sql"] = ""
    plan["tables"] = sorted(
        set(
            x["table"]
            for category in ("columns", "groups", "measures", "filters")
            for x in plan.get(category, [])
            if x.get("table")
        )
    )
    plan["warnings"] = list(dict.fromkeys(warnings))
    return plan


def apply_followup_edit(plan, edit_request, records, synonyms=None):
    """Apply a bounded set of English/Arabic add, group, and remove commands."""
    request = str(edit_request or "").strip()
    result = dict(plan)
    result["warnings"] = list(plan.get("warnings", []))
    if not request:
        return result, []
    tokens = set(expand_tokens(normalize_text(request), synonyms or {}))
    remove = bool(
        tokens & {"remove", "delete", "drop", "without", "احذف", "ازالة", "ازل", "بدون"}
    )
    targets = {
        intent
        for intent, terms in _INTENT_TERMS.items()
        if tokens & set(expand_tokens(normalize_text(" ".join(terms)), synonyms or {}))
    }
    changes = []
    categories = ("columns", "groups", "measures", "filters")
    if remove:
        for category in categories:
            old = list(result.get(category, []))
            kept = [
                item
                for item in old
                if not (targets & set(_field_tokens(item, records)))
            ]
            if len(kept) != len(old):
                result[category] = kept
                changes.append(
                    "Removed %d %s choice(s)." % (len(old) - len(kept), category)
                )
    grouping = bool(tokens & {"group", "grouping", "per", "by", "حسب", "لكل"})
    add = (
        bool(tokens & {"add", "include", "show", "أضف", "اضف", "أظهر", "اظهر"})
        or grouping
    )
    if add and targets:
        intent = next(
            (
                x
                for x in (
                    "doctor",
                    "department",
                    "patient",
                    "date",
                    "hospital",
                    "amount",
                )
                if x in targets
            ),
            "",
        )
        candidates = []
        words = set(normalize_text(" ".join(_INTENT_TERMS.get(intent, ()))))
        for record in records:
            col = str(record.get("column", "")).upper()
            field_tokens = set(
                normalize_text(
                    " ".join(
                        str(record.get(k, ""))
                        for k in (
                            "table",
                            "column",
                            "column_comment_en",
                            "column_comment_ar",
                        )
                    )
                )
            )
            score = len(words & field_tokens)
            if intent in ("doctor", "department", "patient"):
                score += (
                    2
                    if col.endswith("_L")
                    or any(x in field_tokens for x in ("name", "nm", "label"))
                    else 0
                )
                score -= 1 if re.search(r"(?:CD|CODE|_ID|_NO)$", col) else 0
            if score > 0:
                candidates.append((score, record))
        if candidates:
            candidates.sort(
                key=lambda x: (-x[0], x[1].get("table", ""), x[1].get("column", ""))
            )
            record = candidates[0][1]
            table, column = record["table"], record["column"]
            if column.endswith("_A") and (table, column[:-2] + "_L") in _record_by_key(
                records
            ):
                column = column[:-2] + "_L"
                record = _record_by_key(records)[(table, column)]
            exists = any(
                x.get("table") == table and x.get("column") == column
                for category in categories
                for x in result.get(category, [])
            )
            if not exists:
                if grouping:
                    label_ar = _arabic_label(record, [], records)
                    group = {
                        "table": table,
                        "column": column,
                        "field": column,
                        "label_en": _english_label(record),
                        "label_ar": label_ar,
                        "reason": "added by follow-up edit: %s" % request[:100],
                        "score": 0,
                    }
                    if not label_ar:
                        group["needs_translation"] = True
                    result.setdefault("groups", []).append(group)
                    changes.append("Added %s.%s as a grouping." % (table, column))
                else:
                    label_ar = _arabic_label(record, [], records)
                    result.setdefault("columns", []).append(
                        {
                            "table": table,
                            "column": column,
                            "field": column,
                            "type": record.get("type", ""),
                            "header_en": _english_label(record),
                            "header_ar": label_ar,
                            "reason": "added by follow-up edit: %s" % request[:100],
                            "score": 0,
                        }
                    )
                    changes.append("Added %s.%s as a column." % (table, column))
    if not changes:
        result["warnings"].append(
            "No supported follow-up edit was recognized; the plan was left unchanged."
        )
    result["sql"] = ""
    return result, changes
