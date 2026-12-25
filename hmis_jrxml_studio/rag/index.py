"""Catalog normalization and content-hash cache for offline RAG."""
import hashlib
import json
import re

from .semantic import enrich_catalog_records
from .identifiers import normalize_catalog_identifier


_CACHE = {}


class _IndexedCatalog(list):
    """List of normalized catalog records carrying its content digest."""

    __slots__ = ("_catalog_digest",)

    def __init__(self, items, digest=""):
        super().__init__(items)
        self._catalog_digest = digest


def _catalog_digest(rows, config):
    """Compute a fast, deterministic content hash for schema rows + config."""
    h = hashlib.sha256()
    cfg_json = json.dumps(config or {}, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":"))
    h.update(cfg_json.encode("utf-8"))
    h.update(b"\x00")
    h.update(str(len(rows)).encode("ascii"))
    for row in rows:
        h.update(b"\x1e")
        if isinstance(row, dict):
            for key in (
                "TABLE_NAME", "TABLE", "table", "table_name",
                "COLUMN_NAME", "COLUMN", "column", "column_name", "name",
                "DATA_TYPE", "TYPE", "data_type", "JAVA_CLASS", "class",
                "TABLE_COMMENTS", "COLUMN_COMMENTS", "COMMENTS",
                "TABLE_COMMENTS_AR", "COLUMN_COMMENTS_AR",
                "TABLE_DOMAIN", "TABLE_PURPOSE", "COLUMN_PURPOSE",
                "RAG_PRIORITY", "RAG_ENABLED",
                "REFERENCED_TABLE", "REFERENCED_COLUMN", "KEY_REFERENCES",
                "NULLABLE", "SOURCE",
            ):
                val = row.get(key)
                if val not in (None, "", []):
                    h.update(key.encode("ascii"))
                    h.update(b"=")
                    h.update(str(val).encode("utf-8"))
                    h.update(b"\x1f")
        else:
            h.update(str(row).encode("utf-8"))
    return h.hexdigest()


def _first(row, names):
    for name in names:
        value = row.get(name)
        if value not in (None, ""):
            return value
    return ""


def normalize_catalog_row(row):
    row = dict(row or {})
    table = normalize_catalog_identifier(_first(row, ("TABLE_NAME", "TABLE", "table", "table_name")))
    column = normalize_catalog_identifier(_first(row, ("COLUMN_NAME", "COLUMN", "column", "column_name", "name")))
    if not table or not column:
        return None
    refs = []
    ref_table = str(_first(row, ("REFERENCED_TABLE", "FK_TABLE", "REFERENCED_TABLE_NAME", "R_TABLE_NAME"))).strip().upper()
    ref_col = str(_first(row, ("REFERENCED_COLUMN", "FK_COLUMN", "REFERENCED_COLUMN_NAME", "R_COLUMN_NAME"))).strip().upper()
    if ref_table and ref_col:
        refs.append({"table": ref_table, "column": ref_col})
    for key in ("KEY_REFERENCES", "KEYS", "REFERENCES"):
        raw = row.get(key)
        if isinstance(raw, list):
            for ref in raw:
                if isinstance(ref, dict):
                    rt = str(ref.get("table", ref.get("TABLE_NAME", ""))).strip().upper()
                    rc = str(ref.get("column", ref.get("COLUMN_NAME", ""))).strip().upper()
                    if rt and rc:
                        refs.append({"table": rt, "column": rc})
    return {
        "table": table,
        "column": column,
        "type": str(_first(row, ("DATA_TYPE", "TYPE", "data_type", "JAVA_CLASS", "class"))).strip(),
        "java_class": str(_first(row, ("JAVA_CLASS", "JAVA_TYPE", "class"))).strip(),
        "table_comment_en": str(_first(row, ("TABLE_COMMENTS", "TABLE_COMMENT", "COMMENTS_TABLE", "table_comment", "COMMENT"))).strip(),
        "column_comment_en": str(_first(row, ("COLUMN_COMMENTS", "COLUMN_COMMENT", "COMMENTS", "COMMENT_COLUMN", "column_comment"))).strip(),
        "table_comment_ar": str(_first(row, ("TABLE_COMMENTS_AR", "TABLE_COMMENT_AR", "ARABIC_TABLE_COMMENT"))).strip(),
        "column_comment_ar": str(_first(row, ("COLUMN_COMMENTS_AR", "COLUMN_COMMENT_AR", "ARABIC_COMMENT", "COMMENT_AR"))).strip(),
        "table_domain": str(_first(row, ("TABLE_DOMAIN", "table_domain"))).strip(),
        "table_purpose": str(_first(row, ("TABLE_PURPOSE", "table_purpose"))).strip(),
        "column_purpose": str(_first(row, ("COLUMN_PURPOSE", "column_purpose"))).strip(),
        "rag_priority": str(_first(row, ("RAG_PRIORITY", "rag_priority"))).strip().lower(),
        "rag_enabled": str(_first(row, ("RAG_ENABLED", "rag_enabled"))).strip().upper(),
        "key_references": refs,
        "nullable": str(_first(row, ("NULLABLE", "nullable"))).strip(),
        "source": str(row.get("SOURCE", "catalog")),
        "raw": row,
    }


def _current_report_records(config):
    records = []
    config = config or {}
    field_classes = {str(x.get("name", "")).upper(): x.get("class", "") for x in config.get("fields", []) if isinstance(x, dict)}
    columns = config.get("columns", [])
    if columns:
        for item in columns:
            if not isinstance(item, dict):
                continue
            name = str(item.get("field", item.get("name", ""))).strip().upper()
            if not re.fullmatch(r"[A-Z][A-Z0-9_$#]*", name):
                continue
            records.append({"table": str(item.get("table", "CURRENT_REPORT")).upper(), "column": name, "type": str(field_classes.get(name, item.get("class", ""))), "java_class": str(field_classes.get(name, item.get("class", ""))), "table_comment_en": "Current report", "column_comment_en": " ".join(str(item.get(k, "")) for k in ("headerEn", "labelEn", "description") if item.get(k)), "table_comment_ar": "", "column_comment_ar": str(item.get("headerAr", item.get("labelAr", ""))), "key_references": [], "nullable": "", "source": "current-report", "raw": item})
    for item in config.get("fields", []) or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip().upper()
        if not name or any(x["column"] == name for x in records):
            continue
        records.append({"table": str(item.get("table", "CURRENT_REPORT")).upper(), "column": name, "type": str(item.get("class", "")), "java_class": str(item.get("class", "")), "table_comment_en": "Current report", "column_comment_en": str(item.get("description", "")), "table_comment_ar": "", "column_comment_ar": "", "key_references": [], "nullable": "", "source": "current-report", "raw": item})
    return records


def build_catalog_index(schema_rows=None, config=None):
    """Return one stable record per TABLE.COLUMN, cached by catalog content hash."""
    rows = list(schema_rows or [])
    digest = _catalog_digest(rows, config)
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
        if key not in unique or (unique[key]["source"] == "current-report" and item["source"] != "current-report"):
            unique[key] = item
    result = enrich_catalog_records(unique.values())
    result.sort(key=lambda x: (x["table"], x["column"], x["source"]))
    indexed = _IndexedCatalog(result, digest=digest)
    _CACHE[digest] = indexed
    if len(_CACHE) > 16:
        _CACHE.pop(next(iter(_CACHE)))
    return indexed


build_catalog_index.cache = _CACHE
