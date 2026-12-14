"""Catalog normalization and content-hash cache for offline RAG."""

import hashlib
import json
import re

_CACHE = {}


def _first(row, names):
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return value
    return ""


def normalize_catalog_row(row):
    row = dict(row or {})
    table = (
        str(_first(row, ("TABLE_NAME", "TABLE", "table", "table_name"))).strip().upper()
    )
    column = (
        str(_first(row, ("COLUMN_NAME", "COLUMN", "column", "column_name", "name")))
        .strip()
        .upper()
    )
    if not re.fullmatch(r"[A-Z][A-Z0-9_$#]*", table) or not re.fullmatch(
        r"[A-Z][A-Z0-9_$#]*", column
    ):
        return None
    refs = []
    ref_table = (
        str(
            _first(
                row,
                (
                    "REFERENCED_TABLE",
                    "FK_TABLE",
                    "REFERENCED_TABLE_NAME",
                    "R_TABLE_NAME",
                ),
            )
        )
        .strip()
        .upper()
    )
    ref_col = (
        str(
            _first(
                row,
                (
                    "REFERENCED_COLUMN",
                    "FK_COLUMN",
                    "REFERENCED_COLUMN_NAME",
                    "R_COLUMN_NAME",
                ),
            )
        )
        .strip()
        .upper()
    )
    if ref_table and ref_col:
        refs.append({"table": ref_table, "column": ref_col})
    for key in ("KEY_REFERENCES", "KEYS", "REFERENCES"):
        raw = row.get(key)
        if isinstance(raw, list):
            for ref in raw:
                if isinstance(ref, dict):
                    rt = (
                        str(ref.get("table", ref.get("TABLE_NAME", ""))).strip().upper()
                    )
                    rc = (
                        str(ref.get("column", ref.get("COLUMN_NAME", "")))
                        .strip()
                        .upper()
                    )
                    if rt and rc:
                        refs.append({"table": rt, "column": rc})
    return {
        "table": table,
        "column": column,
        "type": str(
            _first(row, ("DATA_TYPE", "TYPE", "data_type", "JAVA_CLASS", "class"))
        ).strip(),
        "java_class": str(_first(row, ("JAVA_CLASS", "JAVA_TYPE", "class"))).strip(),
        "table_comment_en": str(
            _first(
                row,
                (
                    "TABLE_COMMENTS",
                    "TABLE_COMMENT",
                    "COMMENTS_TABLE",
                    "table_comment",
                    "COMMENT",
                ),
            )
        ).strip(),
        "column_comment_en": str(
            _first(
                row,
                (
                    "COLUMN_COMMENTS",
                    "COLUMN_COMMENT",
                    "COMMENTS",
                    "COMMENT_COLUMN",
                    "column_comment",
                ),
            )
        ).strip(),
        "table_comment_ar": str(
            _first(
                row, ("TABLE_COMMENTS_AR", "TABLE_COMMENT_AR", "ARABIC_TABLE_COMMENT")
            )
        ).strip(),
        "column_comment_ar": str(
            _first(
                row,
                (
                    "COLUMN_COMMENTS_AR",
                    "COLUMN_COMMENT_AR",
                    "ARABIC_COMMENT",
                    "COMMENT_AR",
                ),
            )
        ).strip(),
        "key_references": refs,
        "nullable": str(_first(row, ("NULLABLE", "nullable"))).strip(),
        "source": str(row.get("SOURCE", "catalog")),
        "raw": row,
    }


def _current_report_records(config):
    records = []
    config = config or {}
    field_classes = {
        str(x.get("name", "")).upper(): x.get("class", "")
        for x in config.get("fields", [])
        if isinstance(x, dict)
    }
    columns = config.get("columns", [])
    if columns:
        for item in columns:
            if not isinstance(item, dict):
                continue
            name = str(item.get("field", item.get("name", ""))).strip().upper()
            if not re.fullmatch(r"[A-Z][A-Z0-9_$#]*", name):
                continue
            records.append(
                {
                    "table": str(item.get("table", "CURRENT_REPORT")).upper(),
                    "column": name,
                    "type": str(field_classes.get(name, item.get("class", ""))),
                    "java_class": str(field_classes.get(name, item.get("class", ""))),
                    "table_comment_en": "Current report",
                    "column_comment_en": " ".join(
                        str(item.get(k, ""))
                        for k in ("headerEn", "labelEn", "description")
                        if item.get(k)
                    ),
                    "table_comment_ar": "",
                    "column_comment_ar": str(
                        item.get("headerAr", item.get("labelAr", ""))
                    ),
                    "key_references": [],
                    "nullable": "",
                    "source": "current-report",
                    "raw": item,
                }
            )
    for item in config.get("fields", []) or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip().upper()
        if not name or any(x["column"] == name for x in records):
            continue
        records.append(
            {
                "table": str(item.get("table", "CURRENT_REPORT")).upper(),
                "column": name,
                "type": str(item.get("class", "")),
                "java_class": str(item.get("class", "")),
                "table_comment_en": "Current report",
                "column_comment_en": str(item.get("description", "")),
                "table_comment_ar": "",
                "column_comment_ar": "",
                "key_references": [],
                "nullable": "",
                "source": "current-report",
                "raw": item,
            }
        )
    return records


def build_catalog_index(schema_rows=None, config=None):
    """Return one stable record per TABLE.COLUMN, cached by catalog content hash."""
    rows = list(schema_rows or [])
    key_material = json.dumps(
        {"rows": rows, "config": config or {}},
        ensure_ascii=False,
        sort_keys=True,
        default=str,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(key_material.encode("utf-8")).hexdigest()
    cached = _CACHE.get(digest)
    if cached is not None:
        return cached
    records = []
    for row in rows:
        if isinstance(row, dict):
            item = normalize_catalog_row(row)
            if item:
                records.append(item)
    records.extend(_current_report_records(config))
    unique = {}
    for item in records:
        key = (item["table"], item["column"])
        if key not in unique or (
            unique[key]["source"] == "current-report"
            and item["source"] != "current-report"
        ):
            unique[key] = item
    result = list(unique.values())
    result.sort(key=lambda x: (x["table"], x["column"], x["source"]))
    _CACHE[digest] = result
    if len(_CACHE) > 16:
        _CACHE.pop(next(iter(_CACHE)))
    return result


build_catalog_index.cache = _CACHE
