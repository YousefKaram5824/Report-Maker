"""Bounded Oracle metadata pagination for the local RAG catalog.

Only dictionary metadata is returned; table contents are never read here.
"""
import json
import re

from .identifiers import normalize_catalog_identifier


ORACLE_CATALOG_PAGE_SIZE = 200
MAX_ORACLE_CATALOG_ROWS = 60000
MAX_ORACLE_CATALOG_BYTES = 32 * 1024 * 1024


def _normalize_schema_list(schemas):
    if not schemas:
        return []
    out = []
    for item in schemas:
        ident = normalize_catalog_identifier(item)
        if not ident:
            raise ValueError("Invalid Oracle schema identifier: %r" % (item,))
        if ident not in out:
            out.append(ident)
    return out


def oracle_catalog_page_query(start_row, page_size, schemas=None):
    """Build one Oracle 8i+-compatible ROW_NUMBER page using typed binds.

    When ``schemas`` is omitted, queries ``USER_TAB_COLUMNS`` for the current
    connected user. When an allowlisted list of schema names is supplied (e.g.
    ``["HMIS", "FMIS"]``), queries ``ALL_TAB_COLUMNS`` filtered by ``OWNER``
    so cross-schema tables (such as ``INV_*``, ``DMS_*``, ``ACR_*``) are
    captured with their ``OWNER`` preserved.
    """
    start = max(0, int(start_row))
    size = max(1, min(int(page_size), ORACLE_CATALOG_PAGE_SIZE))
    end = start + size
    norm_schemas = _normalize_schema_list(schemas)
    if norm_schemas:
        owner_binds = {}
        placeholders = []
        for idx, owner in enumerate(norm_schemas):
            bname = "catalog_owner_%d" % idx
            placeholders.append("$P{%s}" % bname)
            owner_binds[bname] = {"class": "java.lang.String", "value": owner}
        in_clause = ", ".join(placeholders)
        sql = """SELECT OWNER, TABLE_NAME, COLUMN_NAME, DATA_TYPE, COLUMN_ID, NULLABLE,
       DATA_LENGTH, DATA_PRECISION, DATA_SCALE, TABLE_COMMENTS, COLUMN_COMMENTS
FROM (
  SELECT c.OWNER AS OWNER, c.TABLE_NAME AS TABLE_NAME, c.COLUMN_NAME AS COLUMN_NAME,
         c.DATA_TYPE AS DATA_TYPE, c.COLUMN_ID AS COLUMN_ID,
         c.NULLABLE AS NULLABLE, c.DATA_LENGTH AS DATA_LENGTH,
         c.DATA_PRECISION AS DATA_PRECISION, c.DATA_SCALE AS DATA_SCALE,
         tc.COMMENTS AS TABLE_COMMENTS, cc.COMMENTS AS COLUMN_COMMENTS,
         ROW_NUMBER() OVER (ORDER BY c.OWNER, c.TABLE_NAME, c.COLUMN_ID) AS RN
  FROM ALL_TAB_COLUMNS c
  LEFT JOIN ALL_TAB_COMMENTS tc
    ON tc.OWNER = c.OWNER AND tc.TABLE_NAME = c.TABLE_NAME
  LEFT JOIN ALL_COL_COMMENTS cc
    ON cc.OWNER = c.OWNER AND cc.TABLE_NAME = c.TABLE_NAME AND cc.COLUMN_NAME = c.COLUMN_NAME
  WHERE c.OWNER IN (%s)
)
WHERE RN > $P{catalog_start} AND RN <= $P{catalog_end}
ORDER BY RN""" % in_clause
        binds = {
            "catalog_start": {"class": "java.lang.Long", "value": str(start)},
            "catalog_end": {"class": "java.lang.Long", "value": str(end)},
        }
        binds.update(owner_binds)
        return sql, binds, size
    sql = """SELECT TABLE_NAME, COLUMN_NAME, DATA_TYPE, COLUMN_ID, NULLABLE,
       DATA_LENGTH, DATA_PRECISION, DATA_SCALE, TABLE_COMMENTS, COLUMN_COMMENTS
FROM (
  SELECT c.TABLE_NAME AS TABLE_NAME, c.COLUMN_NAME AS COLUMN_NAME,
         c.DATA_TYPE AS DATA_TYPE, c.COLUMN_ID AS COLUMN_ID,
         c.NULLABLE AS NULLABLE, c.DATA_LENGTH AS DATA_LENGTH,
         c.DATA_PRECISION AS DATA_PRECISION, c.DATA_SCALE AS DATA_SCALE,
         tc.COMMENTS AS TABLE_COMMENTS, cc.COMMENTS AS COLUMN_COMMENTS,
         ROW_NUMBER() OVER (ORDER BY c.TABLE_NAME, c.COLUMN_ID) AS RN
  FROM USER_TAB_COLUMNS c
  LEFT JOIN USER_TAB_COMMENTS tc ON tc.TABLE_NAME = c.TABLE_NAME
  LEFT JOIN USER_COL_COMMENTS cc
    ON cc.TABLE_NAME = c.TABLE_NAME AND cc.COLUMN_NAME = c.COLUMN_NAME
)
WHERE RN > $P{catalog_start} AND RN <= $P{catalog_end}
ORDER BY RN"""
    binds = {
        "catalog_start": {"class": "java.lang.Long", "value": str(start)},
        "catalog_end": {"class": "java.lang.Long", "value": str(end)},
    }
    return sql, binds, size


def _is_recycle_bin_table(name):
    return str(name or "").upper().startswith("BIN$")


def _normalize_metadata_row(row):
    if not isinstance(row, dict):
        return None
    if _is_recycle_bin_table(row.get("TABLE_NAME")):
        return None
    table = normalize_catalog_identifier(row.get("TABLE_NAME"))
    column = normalize_catalog_identifier(row.get("COLUMN_NAME"))
    if not table or not column:
        return None
    allowed = (
        "DATA_TYPE", "COLUMN_ID", "NULLABLE", "DATA_LENGTH", "DATA_PRECISION",
        "DATA_SCALE", "TABLE_COMMENTS", "COLUMN_COMMENTS",
    )
    normalized = {"TABLE_NAME": table, "COLUMN_NAME": column, "SOURCE": "oracle-user-catalog"}
    owner = normalize_catalog_identifier(row.get("OWNER")) if row.get("OWNER") else ""
    if owner:
        normalized["OWNER"] = owner
    for key in allowed:
        value = row.get(key)
        normalized[key] = "" if value is None else str(value)
    return normalized


def _invalid_identifier_examples(rows, limit=5):
    examples = []
    for row in rows:
        if not isinstance(row, dict) or _normalize_metadata_row(row) is not None:
            continue
        table = str(row.get("TABLE_NAME") or "")[:80]
        column = str(row.get("COLUMN_NAME") or "")[:80]
        examples.append("table=%r column=%r" % (table, column))
        if len(examples) >= limit:
            break
    return "; ".join(examples) or "identifier fields were missing or malformed"


def fetch_oracle_catalog(read_page, page_size=ORACLE_CATALOG_PAGE_SIZE,
                         max_rows=MAX_ORACLE_CATALOG_ROWS,
                         max_bytes=MAX_ORACLE_CATALOG_BYTES,
                         schemas=None):
    """Read pages via ``read_page(offset, size, sql, binds)`` atomically.

    ``read_page`` is expected to use the existing read-only Oracle query path.
    A single overflow probe distinguishes an exactly-full schema from a schema
    that exceeds the hard safety ceiling. No partial catalog is returned.
    """
    page_size = max(1, min(int(page_size), ORACLE_CATALOG_PAGE_SIZE))
    max_rows = max(1, int(max_rows))
    rows = []
    pages = 0
    offset = 0
    while True:
        probing_overflow = offset == max_rows
        requested = 1 if probing_overflow else min(page_size, max_rows - offset)
        sql, binds, _ = oracle_catalog_page_query(offset, requested, schemas=schemas)
        result = read_page(offset, requested, sql, binds)
        pages += 1
        if not isinstance(result, dict) or not result.get("ok"):
            error = result.get("error", "Oracle schema page failed.") if isinstance(result, dict) else "Oracle schema page returned an invalid response."
            return {"ok": False, "error": str(error), "status": result.get("status", 503) if isinstance(result, dict) else 503}
        page_rows = result.get("rows")
        if not isinstance(page_rows, list) or len(page_rows) > requested:
            return {"ok": False, "error": "Oracle schema page returned an invalid row count.", "status": 502}
        if probing_overflow and page_rows:
            return {
                "ok": False,
                "error": "Oracle schema exceeds the %s-column safety limit; no partial catalog was imported." % format(MAX_ORACLE_CATALOG_ROWS, ","),
                "status": 413,
            }
        filtered_rows = [row for row in page_rows if not (isinstance(row, dict) and _is_recycle_bin_table(row.get("TABLE_NAME")))]
        normalized = [item for item in (_normalize_metadata_row(row) for row in filtered_rows) if item]
        if len(normalized) != len(filtered_rows):
            examples = _invalid_identifier_examples(filtered_rows)
            return {
                "ok": False,
                "error": "Oracle metadata included a table or column name outside the RAG SQL identifier rules; no partial catalog was imported. Examples: " + examples,
                "status": 422,
            }
        rows.extend(normalized)
        if len(rows) > max_rows:
            return {"ok": False, "error": "Oracle schema exceeded its safety limit; no partial catalog was imported.", "status": 413}
        if len(page_rows) < requested:
            break
        offset += len(page_rows)
        if offset >= max_rows:
            continue
    encoded = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > max_bytes:
        return {
            "ok": False,
            "error": "Oracle schema metadata exceeds the safe catalog payload size; no partial catalog was imported.",
            "status": 413,
        }
    return {
        "ok": True,
        "rows": rows,
        "rowCount": len(rows),
        "pageCount": pages,
        "pageSize": page_size,
        "complete": True,
    }
