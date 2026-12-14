"""Persistent, value-free request-term to catalog-column learning memory."""

import json
import os
import re
import threading
from pathlib import Path

from .text import normalize_text

_SCHEMA_VERSION = 1
_MAX_MAPPINGS = 5000
_MAX_TERMS = 20
_STOP_WORDS = {
    "all",
    "and",
    "by",
    "for",
    "from",
    "group",
    "in",
    "of",
    "on",
    "or",
    "report",
    "show",
    "the",
    "to",
    "with",
    "كل",
    "جميع",
    "حسب",
    "في",
    "من",
    "على",
    "الى",
    "إلى",
    "تقرير",
    "عرض",
}
_DOMAIN_TERMS = set(
    normalize_text(
        "doctor physician provider department dept patient date time hospital amount income revenue earning salary total net gross count visit appointment clinic service طبيب اطباء الأطباء الطبيب الأطباء قسم الأقسام مريض المرضى تاريخ وقت مستشفى مبلغ دخل إيراد إيرادات إجمالي عدد زيارة زيارات عيادة خدمة"
    )
)
_LOCK = threading.RLock()


def memory_path(work_dir):
    return Path(work_dir).resolve() / "rag_memory.json"


def _safe_terms(request):
    terms = []
    for token in normalize_text(str(request or "")):
        token = str(token).strip().lower()
        if (
            len(token) < 2
            or len(token) > 48
            or token in _STOP_WORDS
            or re.fullmatch(r"[0-9]+", token)
        ):
            continue
        if token not in terms:
            terms.append(token)
        if len(terms) >= _MAX_TERMS:
            break
    return terms


def load_memory(work_dir):
    path = memory_path(work_dir)
    try:
        if path.stat().st_size > 2 * 1024 * 1024:
            return []
        with path.open("r", encoding="utf-8") as stream:
            payload = json.load(stream)
    except (OSError, ValueError, TypeError):
        return []
    if not isinstance(payload, dict) or payload.get("schemaVersion") != _SCHEMA_VERSION:
        return []
    result = []
    seen = set()
    for item in payload.get("mappings", [])[:_MAX_MAPPINGS]:
        if not isinstance(item, dict):
            continue
        table = str(item.get("table", "")).strip().upper()
        column = str(item.get("column", "")).strip().upper()
        terms = [str(x).lower() for x in item.get("terms", []) if isinstance(x, str)]
        terms = [
            x
            for x in terms[:_MAX_TERMS]
            if re.fullmatch(r"[a-z0-9_\u0600-\u06FF]{2,48}", x)
        ]
        if (
            not re.fullmatch(r"[A-Z][A-Z0-9_$#]*", table)
            or not re.fullmatch(r"[A-Z][A-Z0-9_$#]*", column)
            or not terms
        ):
            continue
        key = (tuple(sorted(set(terms))), table, column)
        if key in seen:
            continue
        seen.add(key)
        try:
            count = max(1, min(1000, int(item.get("count", 1))))
        except (ValueError, TypeError):
            count = 1
        result.append(
            {"terms": list(key[0]), "table": table, "column": column, "count": count}
        )
    return result


def save_memory(work_dir, mappings):
    path = memory_path(work_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schemaVersion": _SCHEMA_VERSION,
        "mappings": list(mappings)[-_MAX_MAPPINGS:],
    }
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        json.dump(payload, stream, ensure_ascii=False, separators=(",", ":"))
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(str(temporary), str(path))
    return path


def learn_mappings(request, plan, records, work_dir):
    """Persist only normalized request tokens and validated plan catalog identifiers."""
    request_terms = _safe_terms(request)
    if not request_terms or not isinstance(plan, dict):
        return 0
    allowed = {
        (str(item.get("table", "")).upper(), str(item.get("column", "")).upper())
        for item in records or []
    }
    selected = set()
    for category in ("columns", "groups", "measures", "filters"):
        values = plan.get(category, [])
        if not isinstance(values, list):
            continue
        for item in values:
            if not isinstance(item, dict):
                continue
            pair = (
                str(item.get("table", "")).upper(),
                str(item.get("column", "")).upper(),
            )
            if pair in allowed:
                selected.add(pair)
    if not selected:
        return 0
    records_by_key = {
        (str(item.get("table", "")).upper(), str(item.get("column", "")).upper()): item
        for item in records or []
    }
    with _LOCK:
        mappings = load_memory(work_dir)
        by_key = {
            (tuple(sorted(x["terms"])), x["table"], x["column"]): x for x in mappings
        }
        for table, column in selected:
            record = records_by_key.get((table, column), {})
            metadata_terms = set(
                normalize_text(
                    " ".join(
                        str(record.get(k, ""))
                        for k in (
                            "table",
                            "column",
                            "table_comment_en",
                            "column_comment_en",
                            "table_comment_ar",
                            "column_comment_ar",
                        )
                    )
                )
            )
            terms = [
                term
                for term in request_terms
                if term in _DOMAIN_TERMS or term in metadata_terms
            ]
            terms = terms[:_MAX_TERMS]
            if not terms:
                continue
            key = (tuple(sorted(terms)), table, column)
            if key in by_key:
                by_key[key]["count"] = min(1000, by_key[key]["count"] + 1)
            else:
                by_key[key] = {
                    "terms": sorted(terms),
                    "table": table,
                    "column": column,
                    "count": 1,
                }
        save_memory(work_dir, list(by_key.values()))
    return len(selected)


def mapping_boosts(request, mappings):
    """Return low-weight boosts for learned fields whose terms overlap this request."""
    request_terms = set(_safe_terms(request))
    boosts = {}
    for item in mappings or []:
        if not isinstance(item, dict):
            continue
        overlap = request_terms.intersection(item.get("terms", []))
        if not overlap:
            continue
        key = (item.get("table"), item.get("column"))
        count = max(1, min(1000, int(item.get("count", 1))))
        boost = min(0.20, 0.04 * len(overlap) + 0.02 * min(3, count - 1))
        boosts[key] = max(boosts.get(key, 0.0), boost)
    return boosts


def delete_mappings(work_dir, indexes=None, keys=None):
    """Delete selected mappings by list index or stable mapping key."""
    indexes = {int(x) for x in (indexes or []) if str(x).lstrip("-").isdigit()}
    wanted = set()
    for item in keys or []:
        if not isinstance(item, dict):
            continue
        terms = tuple(
            sorted(str(x).lower() for x in item.get("terms", []) if isinstance(x, str))
        )
        table = str(item.get("table", "")).upper().strip()
        column = str(item.get("column", "")).upper().strip()
        if terms and table and column:
            wanted.add((terms, table, column))
    with _LOCK:
        current = load_memory(work_dir)
        kept, removed = [], 0
        for index, item in enumerate(current):
            key = (
                tuple(sorted(item.get("terms", []))),
                item.get("table", ""),
                item.get("column", ""),
            )
            if index in indexes or key in wanted:
                removed += 1
            else:
                kept.append(item)
        if removed:
            save_memory(work_dir, kept)
        return {"removed": removed, "mappings": kept}
