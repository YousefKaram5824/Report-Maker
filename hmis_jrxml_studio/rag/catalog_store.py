"""Persistent, metadata-only Oracle schema catalog cache (CSV) for offline RAG use.

Stores table and column dictionary metadata (never credentials or data rows)
in a standard UTF-8 CSV file under the configured work directory so it can be
opened directly in Excel/TOAD tools and only fetched from Oracle once.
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
LEGACY_CATALOG_CACHE_FILENAME = "oracle_catalog.json.gz"
SCHEMA_VERSION = 2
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
    "SOURCE",
)
_LOCK = threading.RLock()


def catalog_cache_path(work_dir) -> Path:
    return Path(work_dir).resolve() / CATALOG_CACHE_FILENAME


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
        if entry is None:
            entry = {
                "owner": str(row.get("OWNER") or "").strip(),
                "objectType": str(row.get("OBJECT_TYPE") or "TABLE").strip() or "TABLE",
                "comment": str(row.get("TABLE_COMMENTS") or "").strip(),
                "columns": [],
            }
            tables[table_name] = entry
        elif not entry.get("comment") and row.get("TABLE_COMMENTS"):
            entry["comment"] = str(row.get("TABLE_COMMENTS") or "").strip()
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
                "SOURCE": default_source,
            })
    return rows


def save_oracle_catalog(work_dir, rows, jdbc_url: str = "", source: str = "oracle-user-catalog") -> dict:
    """Atomically persist Oracle table/column metadata as a standard UTF-8 CSV file."""
    payload = rows_to_catalog_payload(rows, jdbc_url=jdbc_url, source=source)
    flat_rows = catalog_payload_to_rows(payload)
    path = catalog_cache_path(work_dir)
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
