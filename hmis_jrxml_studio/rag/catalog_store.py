"""Persistent, metadata-only Oracle schema catalog cache (CSV) for offline RAG use.

Stores table and column dictionary metadata (never credentials or data rows)
in a standard UTF-8 CSV file under the configured work directory so it can be
opened and annotated directly in Excel/TOAD tools and only fetched from Oracle once.

Editable user annotation columns preserved across refreshes:
- TABLE_DOMAIN: main domain (e.g. reporting, doctors, departments, patients, billing, pharmacy)
- TABLE_PURPOSE: short explanation of what the table holds
- COLUMN_PURPOSE: short explanation of what the column holds / how to use it
- RAG_PRIORITY: core | normal | low | ignore
- RAG_ENABLED: Y | N
"""
import csv
import datetime
import gzip
import json
import os
from pathlib import Path
import threading

from .identifiers import normalize_catalog_identifier

CATALOG_CACHE_FILENAME = "oracle_catalog.csv"
RELATIONSHIPS_CACHE_FILENAME = "oracle_relationships.csv"
LEGACY_CATALOG_CACHE_FILENAME = "oracle_catalog.json.gz"
SEED_KNOWLEDGE_PATH = Path(__file__).with_name("hmis_seed_knowledge.json")
SCHEMA_VERSION = 3
MAX_CACHE_BYTES = 64 * 1024 * 1024
CSV_COLUMNS = (
    "TABLE_NAME",
    "COLUMN_NAME",
    "DATA_TYPE",
    "JAVA_CLASS",
    "DATA_LENGTH",
    "DATA_PRECISION",
    "DATA_SCALE",
    "NULLABLE",
    "OWNER",
    "OBJECT_TYPE",
    "TABLE_COMMENTS",
    "COLUMN_COMMENTS",
    "TABLE_DOMAIN",
    "TABLE_PURPOSE",
    "COLUMN_PURPOSE",
    "RAG_PRIORITY",
    "RAG_ENABLED",
    "SOURCE",
)
ANNOTATION_COLUMNS = (
    "TABLE_DOMAIN",
    "TABLE_PURPOSE",
    "COLUMN_PURPOSE",
    "RAG_PRIORITY",
    "RAG_ENABLED",
)
REL_COLUMNS = (
    "CONSTRAINT_NAME",
    "TABLE_NAME",
    "COLUMN_NAME",
    "REFERENCED_TABLE",
    "REFERENCED_COLUMN",
    "POSITION",
    "SOURCE",
)
_LOCK = threading.RLock()


def catalog_cache_path(work_dir) -> Path:
    return Path(work_dir).resolve() / CATALOG_CACHE_FILENAME


def relationships_cache_path(work_dir) -> Path:
    return Path(work_dir).resolve() / RELATIONSHIPS_CACHE_FILENAME


def _legacy_cache_path(work_dir) -> Path:
    return Path(work_dir).resolve() / LEGACY_CATALOG_CACHE_FILENAME


def _utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def _file_mtime_iso(path: Path) -> str:
    try:
        ts = path.stat().st_mtime
        return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    except OSError:
        return ""


def _default_priority(table_name: str) -> str:
    upper = str(table_name or "").upper()
    if upper.startswith(("TEMP_", "TMP_", "TEST_", "BAK_", "__EF")) or upper.endswith(("_TMP", "_TEMP", "_BAK", "_OLD", "_LOG")):
        return "low"
    return "normal"


def _normalize_priority(value: str, table_name: str) -> str:
    v = str(value or "").strip().lower()
    if v in ("core", "high", "normal", "low", "ignore"):
        return "core" if v == "high" else v
    return _default_priority(table_name)


def _normalize_enabled(value: str) -> str:
    v = str(value or "").strip().upper()
    if v in ("N", "NO", "FALSE", "0"):
        return "N"
    return "Y"


def oracle_data_type_to_java(data_type: str, precision="", scale="") -> str:
    """Map an Oracle dictionary DATA_TYPE to a conservative Jasper/Java class."""
    dtype = str(data_type or "").strip().upper()
    if not dtype:
        return "java.lang.String"
    if "TIMESTAMP" in dtype or dtype == "DATE":
        return "java.sql.Timestamp"
    if dtype in ("NUMBER", "NUMERIC", "DECIMAL", "FLOAT", "BINARY_FLOAT", "BINARY_DOUBLE"):
        try:
            scale_val = int(str(scale).strip()) if str(scale).strip() != "" else None
        except (TypeError, ValueError):
            scale_val = None
        if scale_val is not None and scale_val > 0:
            return "java.math.BigDecimal"
        if dtype in ("FLOAT", "BINARY_FLOAT", "BINARY_DOUBLE"):
            return "java.math.BigDecimal"
        try:
            prec_val = int(str(precision).strip()) if str(precision).strip() != "" else None
        except (TypeError, ValueError):
            prec_val = None
        if prec_val is not None and prec_val <= 18 and scale_val == 0:
            return "java.lang.Long"
        return "java.math.BigDecimal"
    if dtype in ("INTEGER", "INT", "SMALLINT"):
        return "java.lang.Long"
    if dtype in ("BLOB", "RAW", "LONG RAW"):
        return "java.lang.Object"
    return "java.lang.String"


def _load_existing_annotations(path: Path) -> tuple:
    """Return (table_annotations, column_annotations) from an existing catalog CSV."""
    table_notes = {}
    col_notes = {}
    if not path.is_file():
        return table_notes, col_notes
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            for row in reader:
                t = normalize_catalog_identifier(row.get("TABLE_NAME"))
                c = normalize_catalog_identifier(row.get("COLUMN_NAME"))
                if not t or not c:
                    continue
                td = str(row.get("TABLE_DOMAIN") or "").strip()
                tp = str(row.get("TABLE_PURPOSE") or "").strip()
                pr = str(row.get("RAG_PRIORITY") or "").strip()
                en = str(row.get("RAG_ENABLED") or "").strip()
                cp = str(row.get("COLUMN_PURPOSE") or "").strip()
                if td or tp or pr or en:
                    existing = table_notes.setdefault(t, {})
                    if td and not existing.get("TABLE_DOMAIN"):
                        existing["TABLE_DOMAIN"] = td
                    if tp and not existing.get("TABLE_PURPOSE"):
                        existing["TABLE_PURPOSE"] = tp
                    if pr and not existing.get("RAG_PRIORITY"):
                        existing["RAG_PRIORITY"] = pr
                    if en and not existing.get("RAG_ENABLED"):
                        existing["RAG_ENABLED"] = en
                if cp or pr or en:
                    col_notes[(t, c)] = {
                        "COLUMN_PURPOSE": cp,
                        "RAG_PRIORITY": pr,
                        "RAG_ENABLED": en,
                    }
    except (OSError, ValueError, csv.Error):
        return {}, {}
    return table_notes, col_notes


def rows_to_catalog_payload(rows, jdbc_url: str = "", source: str = "oracle-user-catalog") -> dict:
    """Convert normalized USER_TAB_COLUMNS rows into the Studio catalog schema."""
    tables = {}
    column_count = 0
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        table_name = normalize_catalog_identifier(row.get("TABLE_NAME"))
        column_name = normalize_catalog_identifier(row.get("COLUMN_NAME"))
        if not table_name or not column_name:
            continue
        entry = tables.get(table_name)
        table_domain = str(row.get("TABLE_DOMAIN") or "").strip()
        table_purpose = str(row.get("TABLE_PURPOSE") or "").strip()
        raw_priority = str(row.get("RAG_PRIORITY") or "").strip()
        raw_enabled = str(row.get("RAG_ENABLED") or "").strip()
        if entry is None:
            entry = {
                "owner": str(row.get("OWNER") or "").strip(),
                "objectType": str(row.get("OBJECT_TYPE") or "TABLE").strip() or "TABLE",
                "comment": str(row.get("TABLE_COMMENTS") or "").strip(),
                "domain": table_domain,
                "purpose": table_purpose,
                "priority": _normalize_priority(raw_priority, table_name),
                "enabled": _normalize_enabled(raw_enabled) if raw_enabled else "Y",
                "columns": [],
            }
            tables[table_name] = entry
        else:
            if not entry.get("comment") and row.get("TABLE_COMMENTS"):
                entry["comment"] = str(row.get("TABLE_COMMENTS") or "").strip()
            if not entry.get("domain") and table_domain:
                entry["domain"] = table_domain
            if not entry.get("purpose") and table_purpose:
                entry["purpose"] = table_purpose
        data_type = str(row.get("DATA_TYPE") or "").strip()
        precision = "" if row.get("DATA_PRECISION") is None else str(row.get("DATA_PRECISION"))
        scale = "" if row.get("DATA_SCALE") is None else str(row.get("DATA_SCALE"))
        java_class = str(row.get("JAVA_CLASS") or "").strip() or oracle_data_type_to_java(data_type, precision, scale)
        entry["columns"].append({
            "name": column_name,
            "dataType": data_type,
            "javaClass": java_class,
            "length": "" if row.get("DATA_LENGTH") is None else str(row.get("DATA_LENGTH")),
            "precision": precision,
            "scale": scale,
            "nullable": "" if row.get("NULLABLE") is None else str(row.get("NULLABLE")),
            "comment": str(row.get("COLUMN_COMMENTS") or "").strip(),
            "purpose": str(row.get("COLUMN_PURPOSE") or "").strip(),
            "priority": _normalize_priority(raw_priority, table_name) if raw_priority else entry["priority"],
            "enabled": _normalize_enabled(raw_enabled) if raw_enabled else entry["enabled"],
        })
        column_count += 1
    safe_jdbc = str(jdbc_url or "").strip()
    if "@" in safe_jdbc and not safe_jdbc.lower().startswith("jdbc:oracle:thin:@"):
        safe_jdbc = safe_jdbc.split("@", 1)[-1]
    return {
        "schemaVersion": SCHEMA_VERSION,
        "source": str(source or "oracle-user-catalog"),
        "savedAt": _utc_now(),
        "jdbcUrl": safe_jdbc,
        "tableCount": len(tables),
        "columnCount": column_count,
        "tables": tables,
    }


def catalog_payload_to_rows(payload: dict) -> list:
    """Flatten a saved catalog payload back into normalized metadata rows."""
    rows = []
    if not isinstance(payload, dict):
        return rows
    default_source = str(payload.get("source") or "oracle-user-catalog")
    for table_name, table in (payload.get("tables") or {}).items():
        if not isinstance(table, dict):
            continue
        owner = str(table.get("owner") or "")
        object_type = str(table.get("objectType") or "TABLE")
        table_comment = str(table.get("comment") or "")
        table_domain = str(table.get("domain") or "")
        table_purpose = str(table.get("purpose") or "")
        table_priority = _normalize_priority(table.get("priority", ""), table_name)
        table_enabled = _normalize_enabled(table.get("enabled", "Y"))
        for col in table.get("columns") or []:
            if not isinstance(col, dict):
                continue
            rows.append({
                "TABLE_NAME": table_name,
                "COLUMN_NAME": col.get("name", ""),
                "DATA_TYPE": col.get("dataType", ""),
                "JAVA_CLASS": col.get("javaClass", ""),
                "DATA_LENGTH": col.get("length", ""),
                "DATA_PRECISION": col.get("precision", ""),
                "DATA_SCALE": col.get("scale", ""),
                "NULLABLE": col.get("nullable", ""),
                "OWNER": owner,
                "OBJECT_TYPE": object_type,
                "TABLE_COMMENTS": table_comment,
                "COLUMN_COMMENTS": col.get("comment", ""),
                "TABLE_DOMAIN": table_domain,
                "TABLE_PURPOSE": table_purpose,
                "COLUMN_PURPOSE": str(col.get("purpose") or ""),
                "RAG_PRIORITY": _normalize_priority(col.get("priority", "") or table_priority, table_name),
                "RAG_ENABLED": _normalize_enabled(col.get("enabled", "") or table_enabled),
                "SOURCE": default_source,
            })
    return rows


def load_seed_knowledge() -> dict:
    """Load the portable curated HMIS table/column/join seed JSON."""
    if not SEED_KNOWLEDGE_PATH.is_file():
        return {"tables": {}, "columns": {}, "relationships": []}
    try:
        data = json.loads(SEED_KNOWLEDGE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError, TypeError):
        pass
    return {"tables": {}, "columns": {}, "relationships": []}


def save_oracle_catalog(work_dir, rows, jdbc_url: str = "", source: str = "oracle-user-catalog", preserve_annotations: bool = True) -> dict:
    """Atomically persist Oracle table/column metadata as a standard UTF-8 CSV file.

    When ``preserve_annotations`` is True and an existing ``oracle_catalog.csv``
    is present, user-entered values in ``TABLE_DOMAIN``, ``TABLE_PURPOSE``,
    ``COLUMN_PURPOSE``, ``RAG_PRIORITY``, and ``RAG_ENABLED`` are kept. Any still-
    blank entries are populated from the bundled ``hmis_seed_knowledge.json``.
    """
    path = catalog_cache_path(work_dir)
    merged_rows = [dict(r) for r in (rows or []) if isinstance(r, dict)]
    table_notes, col_notes = _load_existing_annotations(path) if (preserve_annotations and path.is_file()) else ({}, {})
    seed = load_seed_knowledge() if preserve_annotations else {"tables": {}, "columns": {}}
    seed_tables = seed.get("tables") or {}
    seed_cols = seed.get("columns") or {}
    for row in merged_rows:
        t = normalize_catalog_identifier(row.get("TABLE_NAME"))
        c = normalize_catalog_identifier(row.get("COLUMN_NAME"))
        if not t or not c:
            continue
        tn = table_notes.get(t, {})
        cn = col_notes.get((t, c), {})
        st = seed_tables.get(t, {})
        sc = seed_cols.get(f"{t}.{c}", "")
        if not str(row.get("TABLE_DOMAIN") or "").strip():
            row["TABLE_DOMAIN"] = tn.get("TABLE_DOMAIN") or st.get("domain") or ""
        if not str(row.get("TABLE_PURPOSE") or "").strip():
            row["TABLE_PURPOSE"] = tn.get("TABLE_PURPOSE") or st.get("purpose") or ""
        if not str(row.get("COLUMN_PURPOSE") or "").strip():
            row["COLUMN_PURPOSE"] = cn.get("COLUMN_PURPOSE") or sc or ""
        if not str(row.get("RAG_PRIORITY") or "").strip():
            row["RAG_PRIORITY"] = cn.get("RAG_PRIORITY") or tn.get("RAG_PRIORITY") or st.get("priority") or ""
        if not str(row.get("RAG_ENABLED") or "").strip():
            row["RAG_ENABLED"] = cn.get("RAG_ENABLED") or tn.get("RAG_ENABLED") or st.get("enabled") or ""
    payload = rows_to_catalog_payload(merged_rows, jdbc_url=jdbc_url, source=source)
    flat_rows = catalog_payload_to_rows(payload)
    temp = path.with_name(path.name + ".tmp")
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with temp.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(flat_rows)
            stream.flush()
            os.fsync(stream.fileno())
        if temp.stat().st_size > MAX_CACHE_BYTES:
            try:
                temp.unlink()
            except OSError:
                pass
            raise ValueError("Oracle catalog CSV exceeds the 64 MB safety limit.")
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(str(temp), str(path))
    return {
        "cached": True,
        "format": "csv",
        "path": str(path),
        "savedAt": payload["savedAt"],
        "tableCount": payload["tableCount"],
        "columnCount": payload["columnCount"],
        "bytes": path.stat().st_size if path.exists() else 0,
        "source": payload["source"],
        "jdbcUrl": payload["jdbcUrl"],
    }


def _load_csv_catalog(path: Path):
    if not path.is_file() or path.stat().st_size > MAX_CACHE_BYTES:
        return None
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                return None
            rows = list(reader)
    except (OSError, ValueError, csv.Error):
        return None
    if not rows:
        return None
    source = str(rows[0].get("SOURCE") or "oracle-user-catalog")
    payload = rows_to_catalog_payload(rows, source=source)
    payload["savedAt"] = _file_mtime_iso(path)
    payload["format"] = "csv"
    return payload


def _load_legacy_gz_catalog(path: Path):
    if not path.is_file() or path.stat().st_size > MAX_CACHE_BYTES:
        return None
    try:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            payload = json.load(stream)
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("tables"), dict):
        return None
    tables = payload["tables"]
    payload.setdefault("tableCount", len(tables))
    if "columnCount" not in payload:
        payload["columnCount"] = sum(
            len(t.get("columns", [])) for t in tables.values() if isinstance(t, dict)
        )
    payload.setdefault("format", "json.gz")
    return payload


def load_oracle_catalog(work_dir):
    """Load the persisted Oracle catalog CSV (falling back to legacy json.gz if needed)."""
    csv_path = catalog_cache_path(work_dir)
    if csv_path.is_file():
        return _load_csv_catalog(csv_path)
    legacy_path = _legacy_cache_path(work_dir)
    if legacy_path.is_file():
        return _load_legacy_gz_catalog(legacy_path)
    return None


def catalog_status(work_dir) -> dict:
    """Return lightweight metadata about the saved catalog."""
    csv_path = catalog_cache_path(work_dir)
    active_path = csv_path if csv_path.is_file() else _legacy_cache_path(work_dir)
    payload = load_oracle_catalog(work_dir)
    if not payload:
        return {
            "cached": False,
            "format": "csv",
            "path": str(csv_path),
            "savedAt": "",
            "tableCount": 0,
            "columnCount": 0,
            "bytes": 0,
            "source": "",
            "jdbcUrl": "",
        }
    return {
        "cached": True,
        "format": str(payload.get("format") or "csv"),
        "path": str(active_path),
        "savedAt": str(payload.get("savedAt") or ""),
        "tableCount": int(payload.get("tableCount") or 0),
        "columnCount": int(payload.get("columnCount") or 0),
        "bytes": active_path.stat().st_size if active_path.exists() else 0,
        "source": str(payload.get("source") or "oracle-user-catalog"),
        "jdbcUrl": str(payload.get("jdbcUrl") or ""),
    }


def save_oracle_relationships(work_dir, rows, source: str = "oracle-user-constraints") -> dict:
    """Atomically persist Oracle FK relationships as a standard UTF-8 CSV file."""
    path = relationships_cache_path(work_dir)
    temp = path.with_name(path.name + ".tmp")
    normalized = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        t = normalize_catalog_identifier(row.get("TABLE_NAME"))
        c = normalize_catalog_identifier(row.get("COLUMN_NAME"))
        rt = normalize_catalog_identifier(row.get("REFERENCED_TABLE"))
        rc = normalize_catalog_identifier(row.get("REFERENCED_COLUMN"))
        if not (t and c and rt and rc):
            continue
        normalized.append({
            "CONSTRAINT_NAME": str(row.get("CONSTRAINT_NAME") or "").strip(),
            "TABLE_NAME": t,
            "COLUMN_NAME": c,
            "REFERENCED_TABLE": rt,
            "REFERENCED_COLUMN": rc,
            "POSITION": str(row.get("POSITION") or "").strip(),
            "SOURCE": str(row.get("SOURCE") or source),
        })
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with temp.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=REL_COLUMNS, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(normalized)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(str(temp), str(path))
    return {"cached": True, "path": str(path), "relationshipCount": len(normalized)}


def load_oracle_relationships(work_dir) -> list:
    """Load persisted FK relationships from oracle_relationships.csv."""
    path = relationships_cache_path(work_dir)
    if not path.is_file():
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    except (OSError, ValueError, csv.Error):
        return []


def audit_oracle_relationships(work_dir) -> dict:
    """Report duplicates, orphan table/column references, and self-links in the FK cache."""
    rels = load_oracle_relationships(work_dir)
    catalog = load_oracle_catalog(work_dir) or {}
    cols_by_table = {
        str(t).upper(): {str(c.get("name") or "").upper() for c in (info.get("columns") or []) if isinstance(c, dict)}
        for t, info in (catalog.get("tables") or {}).items()
        if isinstance(info, dict)
    }
    seen = set()
    duplicates = []
    orphans = []
    self_links = []
    for row in rels:
        t = str(row.get("TABLE_NAME") or "").strip().upper()
        c = str(row.get("COLUMN_NAME") or "").strip().upper()
        rt = str(row.get("REFERENCED_TABLE") or "").strip().upper()
        rc = str(row.get("REFERENCED_COLUMN") or "").strip().upper()
        key = (t, c, rt, rc)
        if key in seen:
            duplicates.append(f"{t}.{c} -> {rt}.{rc}")
        else:
            seen.add(key)
        if t and rt and t == rt:
            self_links.append(f"{t}.{c} -> {rt}.{rc}")
        if cols_by_table:
            if t not in cols_by_table or c not in cols_by_table.get(t, set()):
                orphans.append(f"missing source {t}.{c}")
            if rt not in cols_by_table or rc not in cols_by_table.get(rt, set()):
                orphans.append(f"missing target {rt}.{rc}")
    return {
        "total": len(rels),
        "unique": len(seen),
        "duplicates": duplicates,
        "orphans": orphans,
        "selfLinks": self_links,
        "ok": not duplicates and not orphans,
    }
