#!/usr/bin/env python3
"""
HMIS JRXML Report Studio & Generator (Version 5, Phase 2.2+) (DMS Light Mode Spec v9)
-------------------------------------------------------------
A standalone Python web application & CLI tool for generating and restyling
JasperReports (.jrxml) files compliant with the DMS HMIS Light Mode v9 spec.

Features:
  - Zero external dependencies (Python 3.8+ standard library only)
  - Empty initial workspace that populates dynamically when you choose one or
    more .jrxml reports or extract fields from an Oracle SQL query
  - Parses existing .jrxml files (preserving queryString, parameters, fields,
    and variables byte-identically while normalizing lang/hscd to lowercase)
  - Parses Oracle SQL queries to auto-extract parameters, fields, and ORDER BY
  - Generates complete Spec v9 .jrxml files with:
      * Exact DMS hex palette (#0F6E7A, #CFE8EB, #111827, #6B7280, #E5E7EB, #F1F5F9, #CBD5E1, #FFFFFF)
      * Mandatory DejaVu Sans (Identity-H, embedded) on every element & <style> tag
      * Strict non-italic rule on all Arabic text (prevents square glyph fallback)
      * Non-mirrored EN/AR twin architecture ("L".equalsIgnoreCase($P{lang}))
      * Top logo (90x80) + centered Hospital Name directly underneath (90x16 at y=82)
      * Summary dashboard: Grey filter box (styled markup, 20pt gaps) + KPI cards
      * Up to 3 group hierarchy levels + 3pt TEAL vertical stripe on Level 2/3
      * Centered table cells, per-group # counter, zebra striping, subtotals, Grand Total
      * Continuation page header strip + clean 2-item page footer
      * Mandatory <noData> section (whenNoDataType="NoDataSection")
  - Built-in Spec v9 XML & Layout Audit Engine
  - Interactive localhost Web UI + CLI batch mode

Usage:
  Web UI Mode : python <this-file>
  CLI Mode    : python <this-file> input.jrxml -o output_j.jrxml --title-en "Report" --title-ar "تقرير"
"""

import argparse
import base64
import codecs
import copy
import csv
import difflib
import hashlib
import gzip
from html import unescape as html_unescape
import io
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import sys
import subprocess
import tempfile
import time
import threading
import uuid
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import xml.etree.ElementTree as ET
from typing import Optional, cast

try:
    import winreg
except ImportError:
    winreg = None


def read_xml_text(path) -> str:
    """Read XML bytes using BOM or XML-declared encoding (UTF-8 by default)."""
    return decode_xml_bytes(Path(path).read_bytes(), str(path))


def decode_xml_bytes(raw: bytes, filename: str = "uploaded XML") -> str:
    """Decode XML bytes strictly according to the BOM or XML declaration."""
    safe_name = re.sub(r"[\x00-\x1f\x7f]", "", Path(str(filename)).name)[:160] or "uploaded XML"
    if raw.startswith((codecs.BOM_UTF8, codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE, codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return raw.decode("utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-32" if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)) else "utf-16", errors="strict")
        except UnicodeDecodeError as exc:
            raise ValueError("Could not decode XML file %r from its BOM (byte %d)." % (safe_name, exc.start)) from exc
    declaration = re.match(br"\s*<\?xml\s+[^?]*?encoding\s*=\s*['\"]([^'\"]+)['\"]", raw[:512], re.I)
    encoding = declaration.group(1).decode("ascii") if declaration else "utf-8"
    try:
        return raw.decode(encoding, errors="strict")
    except (LookupError, UnicodeDecodeError) as exc:
        raise ValueError("Could not decode XML file %r using declared encoding %r (byte %s)." % (safe_name, encoding, getattr(exc, "start", "unknown"))) from exc


def write_xml_utf8(path, text: str) -> None:
    """Write UTF-8 XML with an XML declaration that agrees with its bytes."""
    value = re.sub(r"(<\?xml\s+[^?]*?encoding\s*=\s*['\"])[^'\"]+(['\"])", r"\1UTF-8\2", text, count=1, flags=re.I)
    Path(path).write_bytes(value.encode("utf-8"))

# Modular implementation components; public names stay available from this script.
from hmis_jrxml_studio.constants import (
    AMOUNT_SUFFIX_TOKENS, AMOUNT_TOKENS, AR_EXPR, CODE_SUFFIX_TOKENS,
    DATE_SUFFIX_TOKENS, DATE_TYPE_TOKENS, EN_EXPR, FONT_ATTRS,
    INTEGER_SUFFIX_TOKENS, INTEGER_TOKENS, MAX_REQUEST_BYTES, PAIR_GAP,
    PALETTE, STYLE_FONT_ATTRS,
)
from hmis_jrxml_studio.config_defaults import DEFAULT_CONFIG, EMPTY_CONFIG
from hmis_jrxml_studio.jasper_compat import (
    JASPER_TARGETS as JASPER_TARGETS, jasper_target_profile,
    normalize_target_jasper_version as normalize_target_jasper_version,
    target_jasper_adjustments,
)
from hmis_jrxml_studio.java_helpers import PREVIEW_HELPER_JAVA, QUERY_HELPER_JAVA
from hmis_jrxml_studio.db_diagnostics import tcp_preflight, classify_helper_error, run_connection_check, format_report as format_db_check_report, find_driver_jars
from hmis_jrxml_studio.encoding import decode_csv_bytes
from hmis_jrxml_studio.runtime_detection import (
    _build_jasper_classpath as _build_jasper_classpath,
    _collect_jasper_jars as _collect_jasper_jars,
    _jdk8_sort_key as _jdk8_sort_key,
    _verify_jdk_dir as _verify_jdk_dir,
    find_ireport_home, find_jdk8,
)
from hmis_jrxml_studio.spec_rules import (
    BUILTIN_FIELD_NAMES, BUILTIN_PARAMETER_NAMES, DEFAULT_SPEC_RULES,
)
from hmis_jrxml_studio.security import (
    AuditLog, TokenBucketLimiter, create_self_signed_certificate,
    is_non_loopback, new_access_token, request_has_token, security_headers,
    token_matches,
)
from hmis_jrxml_studio.projects import ProjectStore, safe_name
from hmis_jrxml_studio.queue import ReportQueue
from hmis_jrxml_studio.glossary import GlossaryStore, export_csv as export_glossary_csv, import_csv as import_glossary_csv, import_csv_with_encoding as import_glossary_csv_with_encoding, translate_config, untranslated_labels
from hmis_jrxml_studio.params_dict import normalize_dictionary, used_by as parameter_used_by
from hmis_jrxml_studio.archetypes import apply_archetype, list_archetypes
from hmis_jrxml_studio.authoring import PAGE_PRESETS, apply_arabic_indic_digits, apply_kpi_layout, apply_page_preset, auto_column_widths, auto_column_widths_report, draft_sql, draft_sql_for_plan, excel_friendly_jrxml
from hmis_jrxml_studio.fragments import apply_fragment_xml, fragment_continuation, fragment_footer, fragment_header, fragment_nodata, load_fragment_overrides
from hmis_jrxml_studio.rag.index import build_catalog_index
from hmis_jrxml_studio.rag.oracle_catalog import fetch_oracle_catalog, oracle_catalog_page_query
from hmis_jrxml_studio.rag.catalog_store import (
    catalog_cache_path,
    catalog_payload_to_rows,
    catalog_status,
    load_oracle_catalog,
    load_oracle_relationships,
    relationships_cache_path,
    save_oracle_catalog,
    save_oracle_relationships,
)
from hmis_jrxml_studio.rag.engine import prepare_rag_state
from hmis_jrxml_studio.rag.eval import evaluate_cases, load_cases
from hmis_jrxml_studio.rag.eval_history import analytics as eval_history_analytics, compare_runs, delete_runs, load_history, save_run
from hmis_jrxml_studio.rag.eval_quality import aggregate_summary, compare_quality_artifacts, evaluate_quality_gates, parse_threshold_specs, provenance, verify_quality_artifact
from hmis_jrxml_studio.rag.memory import delete_mappings, learn_mappings, load_memory
from hmis_jrxml_studio.rag.plan import build_report_plan
from hmis_jrxml_studio.rag.profile import resolve_table_profiles, semantic_join_hints
from hmis_jrxml_studio.rag.retrieve import retrieve_catalog
from hmis_jrxml_studio.rag.text import expand_tokens, load_synonyms, normalize_text
from hmis_jrxml_studio.web_ui import WEB_UI_HTML

# Deliberate re-exports retained for callers that access these names on this module.
_LEGACY_PACKAGE_EXPORTS = (
    JASPER_TARGETS,
    normalize_target_jasper_version,
    _build_jasper_classpath,
    _collect_jasper_jars,
    _jdk8_sort_key,
    _verify_jdk_dir,
)

# DMS Light Mode Spec v9 constants are defined in hmis_jrxml_studio/constants.py.


_INITIAL_HTML_CACHE = None
JASPER_HOME_OVERRIDE = ""
PARAMS_DIR_OVERRIDE = str(Path(__file__).with_name("params").resolve())
WORK_DIR_OVERRIDE = str(Path(__file__).with_name("studio_data").resolve())
LOGGER = logging.getLogger("hmis_jrxml_studio")
_DATABASE_CATALOG_CACHE = None
_DATABASE_COLUMN_TYPE_INDEX = None
_DATABASE_COLUMN_TYPE_INDEX_SOURCE = None
DATABASE_CATALOG_FILENAME = "hmis_database_catalog.json.gz"
_RUNTIME_CACHE = {}
_LLM_SETTINGS = {}


def auto_configure_jasper_environment(explicit_jasper_home=None, explicit_java_home=None):
    """Configure Jasper paths, preferring an explicit JDK then valid JAVA_HOME."""
    jdk_info = None
    jdk_source = ""
    for candidate, source in (
        (explicit_java_home, "--java-home"),
        (os.environ.get("JAVA_HOME"), "JAVA_HOME"),
    ):
        if not candidate:
            continue
        verified = _verify_jdk_dir(Path(candidate))
        if verified:
            jdk_info = {"jdk_home": str(Path(candidate).resolve()), "java": verified[0], "javac": verified[1]}
            jdk_source = source
            break
    if not jdk_info:
        jdk_info = find_jdk8()
        jdk_source = "auto-detection"
    if jdk_info:
        jdk_home = jdk_info["jdk_home"]
        jdk_bin = str(Path(jdk_home) / "bin")
        os.environ["JAVA_HOME"] = jdk_home
        normalized_jdk_bin = os.path.normcase(os.path.abspath(jdk_bin))
        path_entries = os.environ.get("PATH", "").split(os.pathsep)
        remaining = [
            entry for entry in path_entries
            if os.path.normcase(os.path.abspath(entry or os.curdir)) != normalized_jdk_bin
        ]
        os.environ["PATH"] = os.pathsep.join([jdk_bin] + remaining)
        print("[OK] JDK selected from %s: %s" % (jdk_source, jdk_home))
    else:
        print("[WARN] No JDK with javac found. Install a JDK to enable preview/compilation.")

    ireport_info = find_ireport_home(explicit_jasper_home)
    if ireport_info:
        os.environ["JASPER_HOME"] = ireport_info["jasper_home"]
        print("[OK] iReport/Jasper runtime detected: %s (%s JARs)" % (ireport_info["jasper_home"], len(ireport_info["jars"])))
    else:
        print("[WARN] iReport/JasperReports installation with jasperreports-*.jar not found.")
    return {"jdk": jdk_info, "ireport": ireport_info}

def invalidate_builtin_catalog_cache() -> None:
    """Clear cached catalog dict and column-type consensus index."""
    global _DATABASE_CATALOG_CACHE, _DATABASE_COLUMN_TYPE_INDEX, _DATABASE_COLUMN_TYPE_INDEX_SOURCE
    _DATABASE_CATALOG_CACHE = None
    _DATABASE_COLUMN_TYPE_INDEX = None
    _DATABASE_COLUMN_TYPE_INDEX_SOURCE = None


def load_builtin_catalog() -> dict:
    global _DATABASE_CATALOG_CACHE, _DATABASE_COLUMN_TYPE_INDEX, _DATABASE_COLUMN_TYPE_INDEX_SOURCE
    if _DATABASE_CATALOG_CACHE is not None:
        return _DATABASE_CATALOG_CACHE
    saved = load_oracle_catalog(WORK_DIR_OVERRIDE)
    if saved and saved.get("tables"):
        _DATABASE_CATALOG_CACHE = saved
        _DATABASE_COLUMN_TYPE_INDEX = None
        _DATABASE_COLUMN_TYPE_INDEX_SOURCE = None
        return _DATABASE_CATALOG_CACHE
    path = Path(__file__).with_name(DATABASE_CATALOG_FILENAME)
    if not path.exists():
        _DATABASE_CATALOG_CACHE = {"source": "", "tableCount": 0, "tables": {}}
        _DATABASE_COLUMN_TYPE_INDEX = None
        _DATABASE_COLUMN_TYPE_INDEX_SOURCE = None
        return _DATABASE_CATALOG_CACHE
    try:
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            _DATABASE_CATALOG_CACHE = json.load(stream)
    except (OSError, ValueError, json.JSONDecodeError):
        _DATABASE_CATALOG_CACHE = {"source": str(path), "tableCount": 0, "tables": {}}
    _DATABASE_COLUMN_TYPE_INDEX = None
    _DATABASE_COLUMN_TYPE_INDEX_SOURCE = None
    return _DATABASE_CATALOG_CACHE


def _database_column_type_index() -> dict:
    """Build a catalog consensus index once, retaining missing-class evidence."""
    global _DATABASE_COLUMN_TYPE_INDEX, _DATABASE_COLUMN_TYPE_INDEX_SOURCE
    catalog = load_builtin_catalog()
    if _DATABASE_COLUMN_TYPE_INDEX is not None and _DATABASE_COLUMN_TYPE_INDEX_SOURCE is catalog:
        return _DATABASE_COLUMN_TYPE_INDEX
    index = {}
    for table in catalog.get("tables", {}).values():
        for column in table.get("columns", []):
            name = str(column.get("name", "")).upper()
            if not name:
                continue
            entry = index.setdefault(name, {"classes": set(), "missingClass": False})
            java_class = column.get("javaClass")
            if not isinstance(java_class, str) or not java_class.strip():
                entry["missingClass"] = True
            else:
                entry["classes"].add(java_class.strip())
    _DATABASE_COLUMN_TYPE_INDEX = index
    _DATABASE_COLUMN_TYPE_INDEX_SOURCE = catalog
    return index


def _parse_table_filter(raw_query: str) -> tuple:
    """Parse table wildcard filter into (mode, normalized_term).

    Rules:
    - ``*NAME*`` -> ("contains", "NAME")
    - ``*NAME``  -> ("prefix", "NAME")
    - ``NAME*``  -> ("suffix", "NAME")
    - ``NAME``   -> ("prefix", "NAME")
    """
    q = str(raw_query or "").strip().upper()
    if not q:
        return "all", ""
    starts = q.startswith("*")
    ends = q.endswith("*")
    term = q.strip("*").strip()
    if not term:
        return "all", ""
    if starts and ends:
        return "contains", term
    if ends:
        return "suffix", term
    return "prefix", term


def _matches_wildcard_filter(value: str, mode: str, term: str) -> bool:
    text = str(value or "").upper()
    if mode == "contains":
        return term in text
    if mode == "suffix":
        return text.endswith(term)
    if mode == "prefix":
        return text.startswith(term)
    return True


def _matching_columns_for_table(meta: dict, mode: str, term: str) -> list:
    if mode == "all" or not term or not isinstance(meta, dict):
        return []
    hits = []
    for col in meta.get("columns", []) or []:
        if not isinstance(col, dict):
            continue
        cname = str(col.get("name") or col.get("COLUMN_NAME") or "").strip()
        if not cname:
            continue
        comment = str(col.get("comment") or col.get("COLUMN_COMMENTS") or "").upper()
        purpose = str(col.get("purpose") or col.get("COLUMN_PURPOSE") or "").upper()
        if _matches_wildcard_filter(cname, mode, term) or (term in comment) or (term in purpose):
            hits.append(cname)
    return hits


def catalog_tables_page(prefix: str = "", page: int = 1, page_size: int = 50, scope: str = "tables") -> dict:
    """Return a paginated, wildcard-filtered list of tables (and optionally column matches) from the active catalog."""
    catalog = load_builtin_catalog()
    tables_map = catalog.get("tables") or {}
    mode, term = _parse_table_filter(prefix)
    norm_scope = str(scope or "tables").strip().lower()
    if norm_scope not in ("tables", "columns", "all"):
        norm_scope = "tables"
    all_names = sorted(tables_map.keys(), key=lambda name: (name.upper(), name))
    total_columns = sum(
        len(t.get("columns", [])) for t in tables_map.values() if isinstance(t, dict)
    )
    matched_cols_by_table = {}
    total_matched_columns = 0
    if mode == "all":
        matched_names = all_names
    elif norm_scope == "tables":
        matched_names = [name for name in all_names if _matches_wildcard_filter(name, mode, term)]
    else:
        matched_names = []
        for name in all_names:
            table_hit = norm_scope == "all" and _matches_wildcard_filter(name, mode, term)
            col_hits = _matching_columns_for_table(tables_map.get(name) or {}, mode, term)
            if col_hits:
                matched_cols_by_table[name] = col_hits
                total_matched_columns += len(col_hits)
            if table_hit or col_hits:
                matched_names.append(name)
    try:
        size = max(10, min(int(page_size or 50), 200))
    except (TypeError, ValueError):
        size = 50
    total_pages = max(1, (len(matched_names) + size - 1) // size)
    try:
        current_page = max(1, min(int(page or 1), total_pages))
    except (TypeError, ValueError):
        current_page = 1
    start = (current_page - 1) * size
    page_names = matched_names[start:start + size]
    items = []
    for name in page_names:
        meta = tables_map.get(name) or {}
        col_hits = matched_cols_by_table.get(name, [])
        entry = {
            "tableName": name,
            "objectType": meta.get("objectType", "TABLE"),
            "owner": meta.get("owner", ""),
            "comment": meta.get("comment", ""),
            "columnCount": len(meta.get("columns", [])),
        }
        if norm_scope in ("columns", "all"):
            entry["matchedColumns"] = col_hits[:50]
            entry["matchedColumnCount"] = len(col_hits)
        items.append(entry)
    return {
        "available": bool(all_names),
        "totalTables": len(all_names),
        "totalColumns": total_columns,
        "matchedTables": len(matched_names),
        "totalMatchedColumns": total_matched_columns,
        "page": current_page,
        "pageSize": size,
        "totalPages": total_pages,
        "query": str(prefix or "").strip(),
        "scope": norm_scope,
        "matchMode": mode,
        "matchTerm": term,
        "source": str(catalog.get("source") or ""),
        "format": str(catalog.get("format") or ""),
        "tables": items,
    }


def catalog_table_relations(table_name: str) -> list:
    """Return all cached FK/learned relationships involving ``table_name``."""
    target = str(table_name or "").strip().upper()
    if not target:
        return []
    seen = set()
    items = []
    for rel in load_oracle_relationships(WORK_DIR_OVERRIDE):
        t = str(rel.get("TABLE_NAME") or "").strip().upper()
        c = str(rel.get("COLUMN_NAME") or "").strip().upper()
        rt = str(rel.get("REFERENCED_TABLE") or "").strip().upper()
        rc = str(rel.get("REFERENCED_COLUMN") or "").strip().upper()
        if not (t and c and rt and rc):
            continue
        if t == target:
            key = (rt, c, rc, "outgoing")
            if key not in seen:
                seen.add(key)
                items.append({
                    "relatedTable": rt,
                    "column": c,
                    "relatedColumn": rc,
                    "direction": "outgoing",
                    "source": str(rel.get("SOURCE") or ""),
                })
        elif rt == target:
            key = (t, rc, c, "incoming")
            if key not in seen:
                seen.add(key)
                items.append({
                    "relatedTable": t,
                    "column": rc,
                    "relatedColumn": c,
                    "direction": "incoming",
                    "source": str(rel.get("SOURCE") or ""),
                })
    items.sort(key=lambda x: (x["relatedTable"], x["column"], x["relatedColumn"]))
    return items


def catalog_table_columns(table_name: str) -> dict:
    """Return all columns for one exact table from the active catalog."""
    catalog = load_builtin_catalog()
    tables_map = catalog.get("tables") or {}
    raw_name = str(table_name or "").strip()
    meta = tables_map.get(raw_name)
    resolved_name = raw_name
    if meta is None and raw_name:
        upper = raw_name.upper()
        if upper in tables_map:
            meta = tables_map[upper]
            resolved_name = upper
        else:
            for candidate, candidate_meta in tables_map.items():
                if candidate.upper() == upper:
                    meta = candidate_meta
                    resolved_name = candidate
                    break
    if not isinstance(meta, dict):
        return {
            "found": False,
            "tableName": raw_name,
            "objectType": "",
            "owner": "",
            "comment": "",
            "columnCount": 0,
            "columns": [],
        }
    owner = str(meta.get("owner") or "")
    object_type = str(meta.get("objectType") or "TABLE")
    table_comment = str(meta.get("comment") or "")
    columns = []
    for col in meta.get("columns") or []:
        if not isinstance(col, dict):
            continue
        columns.append({
            "OWNER": owner,
            "OBJECT_TYPE": object_type,
            "TABLE_NAME": resolved_name,
            "TABLE_COMMENTS": table_comment,
            "COLUMN_NAME": col.get("name", ""),
            "COLUMN_COMMENTS": col.get("comment", ""),
            "DATA_TYPE": col.get("dataType", ""),
            "JAVA_CLASS": col.get("javaClass", ""),
            "DATA_LENGTH": col.get("length", ""),
            "DATA_PRECISION": col.get("precision", ""),
            "DATA_SCALE": col.get("scale", ""),
            "NULLABLE": col.get("nullable", ""),
        })
    return {
        "found": True,
        "tableName": resolved_name,
        "objectType": object_type,
        "owner": owner,
        "comment": table_comment,
        "domain": str(meta.get("domain") or ""),
        "purpose": str(meta.get("purpose") or ""),
        "priority": str(meta.get("priority") or ""),
        "columnCount": len(columns),
        "columns": columns,
        "relatedTables": catalog_table_relations(resolved_name),
    }


def _relationships_by_column(work_dir=None) -> dict:
    """Index cached FK rows by (TABLE_NAME, COLUMN_NAME)."""
    target = work_dir or WORK_DIR_OVERRIDE
    rel_map = {}
    for rel in load_oracle_relationships(target):
        t = str(rel.get("TABLE_NAME") or "").strip().upper()
        c = str(rel.get("COLUMN_NAME") or "").strip().upper()
        rt = str(rel.get("REFERENCED_TABLE") or "").strip().upper()
        rc = str(rel.get("REFERENCED_COLUMN") or "").strip().upper()
        if t and c and rt and rc:
            rel_map.setdefault((t, c), []).append({"table": rt, "column": rc})
    return rel_map


def builtin_catalog_rows(query: str = "", limit: int = 300) -> list:
    catalog = load_builtin_catalog()
    rel_map = _relationships_by_column()
    q = (query or "").strip().lower()
    rows = []
    for table_name, table in catalog.get("tables", {}).items():
        t_upper = str(table_name).upper()
        for col in table.get("columns", []):
            col_name = col.get("name", "")
            row = {
                "OWNER": table.get("owner", ""), "OBJECT_TYPE": table.get("objectType", "TABLE"),
                "TABLE_NAME": table_name, "TABLE_COMMENTS": table.get("comment", ""),
                "COLUMN_NAME": col_name, "COLUMN_COMMENTS": col.get("comment", ""),
                "DATA_TYPE": col.get("dataType", ""), "JAVA_CLASS": col.get("javaClass", ""),
                "DATA_LENGTH": col.get("length", ""), "DATA_PRECISION": col.get("precision", ""),
                "DATA_SCALE": col.get("scale", ""), "NULLABLE": col.get("nullable", ""),
                "TABLE_DOMAIN": table.get("domain", ""), "TABLE_PURPOSE": table.get("purpose", ""),
                "COLUMN_PURPOSE": col.get("purpose", ""),
                "RAG_PRIORITY": col.get("priority", table.get("priority", "normal")),
                "RAG_ENABLED": col.get("enabled", table.get("enabled", "Y")),
            }
            refs = rel_map.get((t_upper, str(col_name).upper()))
            if refs:
                row["KEY_REFERENCES"] = refs
            if not q or q in json.dumps(row, ensure_ascii=False).lower(): rows.append(row)
            if len(rows) >= max(1, min(int(limit or 300), 60000)): return rows
    return rows

def new_uuid() -> str:
    return str(uuid.uuid4())


def xml_escape(val: str) -> str:
    if val is None:
        return ""
    return (
        str(val)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def styled_escape_expr(expr: str) -> str:
    """Wraps a Jasper expression so &, <, > inside field/param values don't break markup='styled'."""
    return (
        f'({expr} == null ? "" : '
        f'String.valueOf({expr}).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))'
    )


def guess_parameter_java_type(name: str) -> str:
    normalized = str(name or "").upper()
    tokens = set(re.findall(r"[A-Z0-9]+", normalized))
    return "java.util.Date" if tokens & DATE_TYPE_TOKENS or normalized.endswith(("_DT", "_DATE")) else "java.lang.String"


def guess_java_type(oracle_col: str, catalog_lookup=None) -> str:
    """Infer a Jasper Java type from a catalog consensus or identifier tokens."""
    name = str(oracle_col or "").upper()
    if catalog_lookup:
        lookup = catalog_lookup(name) if callable(catalog_lookup) else catalog_lookup
        if isinstance(lookup, dict):
            value = lookup.get(name) or lookup.get(oracle_col)
            if not value:
                value = next((value for key, value in lookup.items() if str(key).upper() == name), None)
            if value: return value
        elif isinstance(lookup, str):
            return lookup

    entry = _database_column_type_index().get(name)
    if entry and not entry["missingClass"] and len(entry["classes"]) == 1:
        return next(iter(entry["classes"]))

    tokens = set(re.findall(r"[A-Z0-9]+", name))
    identifier_parts = [part for part in name.split("_") if part]
    last_token = identifier_parts[-1] if identifier_parts else ""
    if last_token in DATE_SUFFIX_TOKENS:
        return "java.sql.Timestamp"
    if last_token in CODE_SUFFIX_TOKENS:
        return "java.lang.String"
    if last_token in AMOUNT_SUFFIX_TOKENS:
        return "java.math.BigDecimal"
    if last_token in INTEGER_SUFFIX_TOKENS:
        return "java.lang.Long"
    if last_token in {"VISIT", "VISITS"} and identifier_parts and identifier_parts[0] in {"TOTAL", "NUM", "NO"}:
        return "java.lang.Long"
    if tokens & AMOUNT_TOKENS:
        return "java.math.BigDecimal"
    if tokens & INTEGER_TOKENS:
        return "java.lang.Long"
    if tokens & DATE_TYPE_TOKENS:
        return "java.sql.Timestamp"
    return "java.lang.String"


def humanize_label(name: str) -> str:
    cleaned = re.sub(r"^[A-Z]{2,4}_", "", name.strip())
    parts = [p for p in re.split(r"[_\s]+", cleaned) if p]
    return " ".join(p.capitalize() for p in parts) if parts else name


def _field_names(fields: list) -> set:
    return {f.get("name", "") for f in fields if f.get("name")}


def filters_from_parameters(parameters: list, fields: list) -> list:
    """Build filters only from declared parameters/fields; never leak sample defaults."""
    declared = _field_names(fields)
    result = []
    seen = set()
    for param in parameters:
        name = param.get("name", "")
        if (not name or name in {"lang", "make_as"} or name in seen
                or str(param.get("isForPrompting", "true")).lower() == "false"):
            continue
        seen.add(name)
        label = humanize_label(name)
        label_ar = label
        if name == "hscd":
            en = (
                "$F{HSHSNL} != null ? $F{HSHSNL} : $P{hscd}"
                if "HSHSNL" in declared
                else "$P{hscd}"
            )
            ar = (
                "$F{HSHSNA} != null ? $F{HSHSNA} : $P{hscd}"
                if "HSHSNA" in declared
                else "$P{hscd}"
            )
            label, label_ar = "Hospital", "المستشفى"
        elif "date" in name.lower() or "time" in name.lower():
            en = f'new java.text.SimpleDateFormat("dd/MM/yyyy").format($P{{{name}}})'
            ar = en
            label_ar = (
                "من تاريخ"
                if "from" in name.lower()
                else ("إلى تاريخ" if "to" in name.lower() else label)
            )
        else:
            en = f'"%".equals($P{{{name}}}) ? "All" : String.valueOf($P{{{name}}})'
            ar = f'"%".equals($P{{{name}}}) ? "الكل" : String.valueOf($P{{{name}}})'
        result.append(
            {
                "parameter": name,
                "labelEn": label,
                "labelAr": label_ar,
                "exprEn": en,
                "exprAr": ar,
            }
        )
    return result


def columns_from_fields(fields: list) -> list:
    """Create conservative table columns from declared query fields."""
    names = [f.get("name", "") for f in fields if f.get("name")]
    result = []
    for name in names:
        if name.endswith("_A") and name[:-2] + "_L" in names:
            continue
        ar = (
            name[:-2] + "_A"
            if name.endswith("_L") and name[:-2] + "_A" in names
            else name
        )
        fmt = (
            "date"
            if any(k in name.upper() for k in ("DATE", "_DT", "TIME"))
            else "text"
        )
        if fmt == "text" and any(
            k in name.upper()
            for k in (
                "AMT",
                "AMOUNT",
                "TOTAL",
                "PRICE",
                "COST",
                "NET",
                "TAX",
                "FEE",
                "SHARE",
            )
        ):
            fmt = "money"
        result.append(
            {
                "field": name,
                "fieldAr": ar,
                "headerEn": humanize_label(name),
                "headerAr": humanize_label(ar),
                "width": 80,
                "format": fmt,
                "isNumeric": fmt == "money",
            }
        )
    return result


def groups_from_order(order_by: list, fields: list) -> list:
    declared = _field_names(fields)
    groups = []
    for field in order_by[:3]:
        if field not in declared:
            continue
        ar = (
            field[:-2] + "_A"
            if field.endswith("_L") and field[:-2] + "_A" in declared
            else field
        )
        groups.append(
            {
                "name": f"GRP_{len(groups)+1}",
                "codeField": field,
                "nameFieldEn": field,
                "nameFieldAr": ar,
                "labelEn": humanize_label(field),
                "labelAr": humanize_label(ar),
                "countNounEn": "records",
                "countNounAr": "سجل",
                "showCode": True,
            }
        )
    return groups


PARAM_ALIASES = {
    "p_hscd": "hscd",
    "hscd": "hscd",
    "hospital_code": "hscd",
    "p_hospital_code": "hscd",
    "p_lang": "lang",
    "lang": "lang",
    "p_from_date": "from_date",
    "from_date": "from_date",
    "p_to_date": "to_date",
    "to_date": "to_date",
    "p_dpcd": "dpcd",
    "dpcd": "dpcd",
    "p_icn": "icn",
    "icn": "icn",
    "p_fin_cat": "fin_cat",
    "fin_cat": "fin_cat",
    "p_make_as": "make_as", "make_as": "make_as", "user_id": "make_as", "p_user_id": "make_as",
    "p_drcd": "drcd", "drcd": "drcd", "doctor_code": "drcd", "p_doctor_code": "drcd",
    "p_thdpcd": "thdpcd", "thdpcd": "thdpcd", "service_code": "thdpcd", "p_service_code": "thdpcd",
    "p_patient_type": "patient_type", "patient_type": "patient_type", "pat_type": "patient_type", "p_pat_type": "patient_type",
}


def canonical_parameter_name(name: str) -> str:
    clean = (name or "").strip().lower()
    return PARAM_ALIASES.get(clean, clean[2:] if clean.startswith("p_") else clean)


def read_parameter_dictionary(source) -> dict:
    """Read REPORTPARAMETERS.xlsx or CSV from a path or binary file-like object."""
    return read_parameter_dictionary_with_encoding(source)[0]


def read_parameter_dictionary_with_encoding(source) -> tuple:
    """Read a parameter sheet and return its dictionary plus the detected encoding."""
    if hasattr(source, "read"):
        raw = source.read()
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        source_name = str(getattr(source, "name", "") or "uploaded file")
    else:
        source_name = str(source)
        raw = Path(source).read_bytes()
    if source_name.lower().endswith(".csv") or not raw.startswith(b"PK"):
        text, encoding = decode_csv_bytes(raw, source_name)
        return _parameter_rows_to_dictionary(list(csv.DictReader(io.StringIO(text)))), encoding
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        names = set(archive.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            sr = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(x.itertext()) for x in sr.iter() if x.tag.endswith("}si")]
        sheet_name = None
        try:
            wb = ET.fromstring(archive.read("xl/workbook.xml"))
            rels = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            relmap = {r.attrib.get("Id"): r.attrib.get("Target", "") for r in rels}
            first = next(
                iter(
                    wb.iter(
                        "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheet"
                    )
                ),
                None,
            )
            if first is not None:
                target = relmap.get(
                    first.attrib.get(
                        "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
                    ),
                    "",
                )
                sheet_name = target.lstrip("/")
                if not sheet_name.startswith("xl/"):
                    sheet_name = "xl/" + sheet_name
        except (KeyError, ET.ParseError):
            pass
        if not sheet_name or sheet_name not in names:
            sheet_name = (
                "xl/worksheets/sheet1.xml"
                if "xl/worksheets/sheet1.xml" in names
                else next((n for n in names if n.startswith("xl/worksheets/")), None)
            )
        if not sheet_name or sheet_name not in names:
            raise ValueError("Workbook contains no worksheet")
        root = ET.fromstring(archive.read(sheet_name))
        parsed_rows = []
        for row in root.iter():
            if not row.tag.endswith("}row"):
                continue
            cells = {}
            for cell in row:
                if not cell.tag.endswith("}c"):
                    continue
                ref = cell.attrib.get("r", "")
                m = re.match(r"[A-Za-z]+", ref)
                col = 0
                if m:
                    for ch in m.group(0).upper():
                        col = col * 26 + ord(ch) - 64
                    col -= 1
                value = next((x for x in cell if x.tag.endswith("}v")), None)
                text = (
                    value.text if value is not None and value.text is not None else ""
                )
                if (
                    cell.attrib.get("t") == "s"
                    and text.isdigit()
                    and int(text) < len(shared)
                ):
                    text = shared[int(text)]
                cells[col] = text
            if cells:
                parsed_rows.append(cells)
        rows = []
        if parsed_rows:
            headers = parsed_rows[0]
            for vals in parsed_rows[1:]:
                rows.append(
                    {headers[i]: vals.get(i, "") for i in headers if headers[i]}
                )
    return _parameter_rows_to_dictionary(rows), "XLSX XML (Unicode)"


def _parameter_rows_to_dictionary(rows: list) -> dict:
    result = {}
    for row in rows:
        normalized = {
            str(k).strip().upper(): ("" if v is None else str(v).strip())
            for k, v in row.items()
            if k is not None
        }
        key = canonical_parameter_name(
            normalized.get("PARAM_KEY") or normalized.get("PARAM_NAME_EN") or ""
        )
        if key:
            result[key] = {
                "key": key,
                "labelEn": normalized.get("PARAM_NAME_EN") or key,
                "labelAr": normalized.get("PARAM_NAME_AR")
                or normalized.get("PARAM_NAME_EN")
                or key,
                "objectClass": normalized.get("OBJECT_CLASS", ""),
                "default": normalized.get("DEFAULTVALUE") or "%",
            }
    return result


def parse_schema_export(source) -> dict:
    """Parse TOAD ALL_TAB_COLUMNS CSV/XLSX exports using only the standard library."""
    if hasattr(source, "read"):
        raw = source.read()
        name = getattr(source, "name", "")
    else:
        name = str(source)
        raw = Path(source).read_bytes()
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if name.lower().endswith(".csv") or not raw.startswith(b"PK"):
        text, encoding = decode_csv_bytes(raw, str(name or "uploaded schema"))
        rows = list(csv.DictReader(io.StringIO(text)))
    else:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            shared = []
            if "xl/sharedStrings.xml" in z.namelist():
                sr = ET.fromstring(z.read("xl/sharedStrings.xml"))
                shared = [
                    "".join(x.itertext()) for x in sr.iter() if x.tag.endswith("}si")
                ]
            sheet = next(
                (
                    n
                    for n in z.namelist()
                    if n.startswith("xl/worksheets/") and n.endswith(".xml")
                ),
                None,
            )
            if not sheet:
                raise ValueError("XLSX contains no worksheet")
            root = ET.fromstring(z.read(sheet))
            parsed = []
            for row in root.iter():
                if not row.tag.endswith("}row"):
                    continue
                cells = {}
                for cell in row:
                    if not cell.tag.endswith("}c"):
                        continue
                    ref = cell.attrib.get("r", "")
                    m = re.match(r"[A-Za-z]+", ref)
                    col = 0
                    if m:
                        for ch in m.group(0).upper():
                            col = col * 26 + ord(ch) - 64
                        col -= 1
                    v = next((x for x in cell if x.tag.endswith("}v")), None)
                    text = v.text if v is not None and v.text else ""
                    if (
                        cell.attrib.get("t") == "s"
                        and text.isdigit()
                        and int(text) < len(shared)
                    ):
                        text = shared[int(text)]
                    cells[col] = text
                if cells:
                    parsed.append(cells)
            headers = parsed[0] if parsed else {}
            rows = [
                {headers[i]: vals.get(i, "") for i in headers if headers[i]}
                for vals in parsed[1:]
            ]
    normalized = []
    for row in rows:
        r = {
            str(k).strip().upper(): ("" if v is None else str(v).strip())
            for k, v in row.items()
        }
        if any(r.values()):
            normalized.append(r)
    return {
            "rows": normalized,
            "columns": sorted({k for row in normalized for k in row}),
            "count": len(normalized),
            "encoding": encoding if name.lower().endswith(".csv") or not raw.startswith(b"PK") else "XLSX XML (Unicode)",
        }


def apply_parameter_dictionary(config: dict, dictionary: dict) -> dict:
    config = dict(config)
    aliases = {
        p.get("name"): canonical_parameter_name(p.get("name"))
        for p in config.get("parameters", [])
    }
    config["parameters"] = [
        dict(p, name=aliases.get(p.get("name"), p.get("name")))
        for p in config.get("parameters", [])
    ]
    query = config.get("queryString", "")
    for old, new in aliases.items():
        if old and new and old != new:
            query = re.sub(
                rf"\$P(!?)\{{{re.escape(old)}\}}",
                rf"$P\1{{{new}}}",
                query,
                flags=re.IGNORECASE,
            )
    config["queryString"] = query
    for p in config.get("parameters", []):
        key = canonical_parameter_name(p.get("name", ""))
        entry = dictionary.get(key)
        if entry:
            p["name"] = key
            default = str(entry.get("default", "") or "").strip()
            if default and default.upper() != "NULL":
                cls = p.get("class", "java.lang.String")
                if cls in ("java.util.Date", "java.sql.Date") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", default):
                    p["defaultValueExpression"] = f'java.sql.Date.valueOf("{default}")'
                elif cls in ("java.lang.Long", "java.lang.Integer", "java.lang.Double", "java.math.BigDecimal"):
                    p["defaultValueExpression"] = default
                else:
                    p["defaultValueExpression"] = '"' + default.replace("\\", "\\\\").replace('"', '\\"') + '"'
    for filt in config.get("filters", []):
        key = canonical_parameter_name(filt.get("parameter", ""))
        if key in dictionary:
            filt.update({"labelEn": dictionary[key]["labelEn"], "labelAr": dictionary[key]["labelAr"]})
    config["parameterDictionary"] = dictionary
    return config


def strip_sql_comments_and_literals(sql: str) -> str:
    """Blank comments and single-quoted strings while preserving offsets."""
    out=list(sql); i=0; n=len(sql); state="code"
    while i<n:
        if state=="code" and sql.startswith("--",i):
            state="line"; out[i]=out[i+1]=" "; i+=2; continue
        if state=="code" and sql.startswith("/*",i):
            state="block"; out[i]=out[i+1]=" "; i+=2; continue
        if state=="code" and sql[i]=="'": state="string"; out[i]=" "; i+=1; continue
        if state=="line":
            if sql[i] in "\r\n": state="code"
            else: out[i]=" "
            i+=1; continue
        if state=="block":
            if sql.startswith("*/",i): out[i]=out[i+1]=" "; i+=2; state="code"; continue
            out[i]=" "; i+=1; continue
        if state=="string":
            if sql[i]=="'":
                out[i]=" "
                if i+1<n and sql[i+1]=="'": out[i+1]=" "; i+=2; continue
                state="code"; i+=1; continue
            out[i]=" "; i+=1; continue
        i+=1
    return "".join(out)


def find_top_level_keyword(sql: str, keyword: str, start: int = 0) -> int:
    clean=strip_sql_comments_and_literals(sql); depth=0
    words=[re.escape(word) for word in keyword.split()]
    pattern=re.compile(r"\b"+r"\s+".join(words)+r"\b",re.I)
    for m in pattern.finditer(clean,start):
        depth=0
        for ch in clean[start:m.start()]:
            if ch=="(": depth+=1
            elif ch==")": depth=max(0,depth-1)
        if depth==0: return m.start()
    return -1


def split_top_level(text: str, sep: str = ",") -> list:
    clean=strip_sql_comments_and_literals(text); parts=[]; last=0; depth=0
    for i,ch in enumerate(clean):
        if ch=="(": depth+=1
        elif ch==")": depth=max(0,depth-1)
        elif ch==sep and depth==0: parts.append(text[last:i].strip()); last=i+1
    parts.append(text[last:].strip()); return [x for x in parts if x]


def sync_query_order_by(sql: str, groups: list) -> tuple:
    """Append missing group break fields to ORDER BY while preserving comments/semicolon."""
    required = []
    for group in groups or []:
        field = (group or {}).get("codeField", "")
        if field and field.upper() not in {x.upper() for x in required}:
            required.append(field)
    if not required:
        return sql, []
    mpos = find_top_level_keyword(sql, "ORDER BY")
    m = re.search(r"\bORDER\s+BY\b", sql[mpos:], re.I) if mpos >= 0 else None
    if m:
        body_start = mpos + m.end()
        clean_sql = strip_sql_comments_and_literals(sql)
        tail = sql[body_start:]
        clean_tail = clean_sql[body_start:]
        body = clean_tail.split(";", 1)[0]
        existing = {
            re.sub(r"\s+(ASC|DESC)\b.*$", "", x.strip(), flags=re.I)
            .split(".")[-1]
            .strip('"')
            .upper()
            for x in split_top_level(body.rstrip().rstrip(";"))
            if x.strip()
        }
        missing = [f for f in required if f.upper() not in existing]
        if not missing:
            return sql, []
        boundaries = [len(tail)]
        for marker in ("--", "/*", ";"):
            found = tail.find(marker)
            if found >= 0: boundaries.append(found)
        insert_at = body_start + min(boundaries)
        suffix = sql[insert_at:]
        base = sql[:insert_at].rstrip()
        separator = " " if suffix.lstrip().startswith(("--", "/*")) else ""
        updated = base + ", " + ", ".join(missing) + separator + suffix
        return updated, [f"Appended missing ORDER BY columns: {', '.join(missing)}."]
    stripped = sql.rstrip()
    semi = ";" if stripped.endswith(";") else ""
    if semi:
        stripped = stripped[:-1].rstrip()
    return stripped + " ORDER BY " + ", ".join(required) + semi, [
        f"Added ORDER BY columns: {', '.join(required)}."
    ]


def lint_oracle_sql(sql: str, groups=None, fields=None, parameters=None) -> list:
    findings=[]; clean=strip_sql_comments_and_literals(sql)
    def add(code,message,severity="warning",line=None,field=None):
        item={"severity":severity,"code":code,"message":message}
        if line is not None: item["line"]=line
        if field is not None: item["field"]=field
        findings.append(item)
    if re.search(r"\bSELECT\s+\*",clean,re.I): add("SELECT_STAR","SELECT * reduces explicit schema control; list required columns.")
    if re.search(r"\bWHERE\b[^;]*(?:TRUNC|TO_CHAR|UPPER)\s*\(\s*[A-Za-z_][\w$.]*",clean,re.I|re.S): add("FUNCTION_ON_INDEXED_COLUMN","Function wrapping a WHERE column may prevent index use.")
    if re.search(r"\b[A-Za-z_][\w$.]*(?:DATE|DT)\b\s*(?:=|<|>|<=|>=)\s*'",sql,re.I): add("IMPLICIT_DATE_CONVERSION","Date comparison uses a quoted string and may rely on implicit conversion.")
    # Catalog-backed alias check. Only flag tables known to contain HSCD and only when a WHERE exists.
    tables=load_builtin_catalog().get("tables",{}); aliases=[]
    fm=find_top_level_keyword(clean,"FROM")
    if fm>=0:
        fragment=clean[fm:find_top_level_keyword(clean,"WHERE",fm) if find_top_level_keyword(clean,"WHERE",fm)>=0 else len(clean)]
        for table,alias in re.findall(r"\b(?:FROM|JOIN)\s+([A-Za-z0-9_$#\.]+)(?:\s+(?:AS\s+)?([A-Za-z_][\w$#]*))?",fragment,re.I):
            tn=table.split('.')[-1].upper(); al=(alias or tn).upper(); cols={str(c.get('name','')).upper() for c in tables.get(tn,{}).get('columns',[])}
            if 'HSCD' in cols: aliases.append(al)
    where=clean[find_top_level_keyword(clean,"WHERE"):] if find_top_level_keyword(clean,"WHERE")>=0 else ''
    for al in aliases:
        if not re.search(r'\b'+re.escape(al)+r'\s*\.\s*HSCD\s*=|\bHSCD\s*=|\$P\{hscd\}',where,re.I): add("MISSING_HSCD_FILTER",f"Table alias {al} has an HSCD column but no HSCD = $P{{hscd}} predicate.")
    if re.search(r"\(\s*SELECT\b",clean,re.I): add("SCALAR_SUBQUERY","Scalar subquery detected; evaluate replacing it with a LEFT JOIN.")
    parsed_order=parse_oracle_sql(sql).get("orderBy",[]); group_order=[g.get('codeField','') for g in (groups or []) if g.get('codeField')]
    if group_order and [x.upper() for x in parsed_order[:len(group_order)]] != [x.upper() for x in group_order]: add("GROUP_ORDER_MISMATCH","Group order differs from ORDER BY order.")
    elif group_order:
        pass
    if groups:
        for g in groups:
            field=g.get('codeField')
            if field and field.upper() not in {x.upper() for x in parsed_order}: add("MISSING_ORDER_BY",f"Group field {field} is missing from ORDER BY.",field=field)
    param_refs={canonical_parameter_name(x) for x in re.findall(r'\$P!?\{([^}]+)\}',sql)}
    declared={canonical_parameter_name(str(x.get('name') or "")) for x in (parameters or []) if isinstance(x,dict) and x.get('name')}
    if isinstance(fields,dict): declared={canonical_parameter_name(x) for x in fields.get('parameters',[])}
    unused=declared-param_refs
    for p in sorted(unused): add("UNUSED_DECLARED_PARAM",f"Declared parameter {p} is not referenced.","info")
    for p in sorted(param_refs-declared-{"lang","hscd"}): add("UNDECLARED_PARAM",f"Parameter {p} is referenced but not declared.")
    declared_fields=_field_names(fields if isinstance(fields,list) else [])
    for field in sorted(declared_fields):
        if field.endswith("_L") and field[:-2]+"_A" not in declared_fields: add("MISSING_ARABIC_TWIN",f"Displayed bilingual field {field} has no {field[:-2]}_A twin.","info",field)
    return findings


def structural_diff(before: str, after: str) -> dict:
    before_params = set(re.findall(r'<parameter\s+name="([^"]+)"', before))
    after_params = set(re.findall(r'<parameter\s+name="([^"]+)"', after))
    return {
        "renamedParameters": sorted(
            (p, canonical_parameter_name(p))
            for p in before_params
            if canonical_parameter_name(p) != p
        ),
        "addedParameters": sorted(after_params - before_params),
        "removedParameters": sorted(before_params - after_params),
        "sourceDefects": {
            "missingNoData": "<noData>" not in before,
            "nonDejaVuFonts": bool(re.search(r'fontName="(?!DejaVu Sans)', before)),
            "italicArabic": bool(
                re.search(r'isItalic="true"', before)
                and re.search(r'!"L"\.equalsIgnoreCase', before)
            ),
        },
        "unifiedDiff": "".join(
            difflib.unified_diff(
                before.splitlines(True),
                after.splitlines(True),
                fromfile="before.jrxml",
                tofile="after.jrxml",
            )
        ),
    }


def detect_jasper_runtime(jasper_home: str = "") -> dict:
    effective_home = jasper_home or JASPER_HOME_OVERRIDE
    env_jasper = os.environ.get("JASPER_HOME", "")
    env_ireport = os.environ.get("IREPORT_HOME", "")
    javac = shutil.which("javac")
    java = shutil.which("java")
    fast_key = (jasper_home, effective_home, env_jasper, env_ireport, javac, java, id(find_ireport_home))
    now = time.time()
    cached = _RUNTIME_CACHE.get(fast_key)
    if cached and now - cached[0] < 60:
        cached_mtimes = cached[2] if len(cached) > 2 else None
        if cached_mtimes is not None:
            mtimes_ok = True
            for root, prev_mtime in cached_mtimes:
                if not os.path.isdir(root):
                    mtimes_ok = False
                    break
                try:
                    if int(Path(root).stat().st_mtime) != prev_mtime:
                        mtimes_ok = False
                        break
                except OSError:
                    mtimes_ok = False
                    break
            if mtimes_ok:
                return dict(cached[1])
    detected_home = find_ireport_home(effective_home)
    roots = [jasper_home, env_jasper, env_ireport, r"C:\Program Files\Jaspersoft", "/opt/jasperreports"]
    if detected_home:
        roots.append(detected_home.get("jasper_home", ""))
    roots += [str(Path(r) / "ireport" / "modules" / "ext") for r in list(roots) if r]
    key_parts=[]
    for root in roots:
        if root and os.path.isdir(root):
            try: key_parts.append((root, int(Path(root).stat().st_mtime)))
            except OSError: pass
    candidates=list(detected_home.get("jars", [])) if detected_home else []
    for root in roots:
        if root and os.path.isdir(root): candidates.extend(str(p) for p in Path(root).rglob("*.jar"))
    candidates=list(dict.fromkeys(candidates))
    # Only deduplicate core jasperreports(-<version>).jar; keep companion extension JARs
    # such as jasperreports-fonts-5.6.0.jar, jasperreports-functions-5.6.0.jar, and chart themes
    # so PDF font metrics and Arabic glyphs match iReport 5.6.0.
    jasper_jars=[
        x for x in candidates
        if re.fullmatch(r"jasperreports(?:-\d+(?:\.\d+)*)?\.jar", Path(x).name, re.I)
    ]
    warnings=[]
    jasper_jar=None
    jasper_version=None
    if len(jasper_jars)>1:
        def ver(path):
            match=re.search(r"jasperreports-(\d+(?:\.\d+)*)",Path(path).name,re.I)
            return tuple(int(x) for x in match.group(1).split(".")) if match else (0,)
        jasper_jar=max(jasper_jars,key=ver)
        warnings.append("Ignored JasperReports JARs: " + ", ".join(x for x in jasper_jars if x != jasper_jar))
        candidates=[x for x in candidates if x not in jasper_jars or x == jasper_jar]
    elif jasper_jars:
        jasper_jar=jasper_jars[0]
    if jasper_jar:
        match=re.search(r"jasperreports-(\d+(?:\.\d+)*)",Path(jasper_jar).name,re.I)
        jasper_version=match.group(1) if match else None
    jars = sorted(set(candidates))
    font_dirs = []
    for root in roots:
        if root:
            fdir = Path(root) / "ireport" / "fonts"
            if fdir.is_dir() and str(fdir) not in font_dirs:
                font_dirs.append(str(fdir))
    java_major=None
    if javac:
        try:
            version_result=subprocess.run([javac,"-version"],capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=5)
            version_text=(version_result.stderr or "") + " " + (version_result.stdout or "")
            match=re.search(r"(?:javac\s+)?(?:1\.)?(\d+)",version_text)
            if version_result.returncode==0 and match: java_major=int(match.group(1))
        except (OSError,subprocess.SubprocessError):
            pass
    cp_str = _build_jasper_classpath(jars)
    if font_dirs:
        cp_str = os.pathsep.join(font_dirs + ([cp_str] if cp_str else []))
    result={"javac":javac,"java":java,"jars":jars,"classpath":cp_str,"warnings":warnings,"available":bool(javac and java and candidates),"jasperVersion":jasper_version,"jasperJar":jasper_jar,"javaMajor":java_major}
    _RUNTIME_CACHE[fast_key]=(time.time(),result,tuple(key_parts))
    return dict(result)


def check_target_against_runtime(target, runtime) -> list:
    """Return advisory-only warnings for a target/runtime family mismatch."""
    profile=jasper_target_profile(target)
    version=(runtime or {}).get("jasperVersion")
    java_major=(runtime or {}).get("javaMajor")
    warnings=[]
    match=re.match(r"(\d+)",str(version or ""))
    runtime_major=int(match.group(1)) if match else None
    target_major=int(profile["family"].split(".",1)[0]) if profile["family"] in ("6.x","7.x") else None
    if runtime_major is not None and target_major is not None and runtime_major != target_major:
        if runtime_major < target_major:
            warnings.append("Detected JasperReports %s runtime is older than target %s; target-specific compilation may not be supported." % (version,profile["target"]))
        elif runtime_major >= 7 and target_major <= 6:
            warnings.append("Detected JasperReports %s runtime may not load legacy %s JRXML without Studio conversion." % (version,profile["target"]))
    if profile["family"] == "7.x" and java_major is not None:
        warnings.append("Verify the Java requirement of the detected JasperReports version.")
    return warnings


def _jrxml_for_runtime_compile(xml_text: str) -> str:
    """Drop generated explicit group-count declarations that shadow Jasper's built-in counters.

    ``build_jrxml`` output is intentionally left untouched for compatibility. JasperReports
    already exposes ``<groupName>_COUNT`` for each group, so the duplicate user declaration
    can be removed from a temporary compile/preview copy while its expressions remain valid.
    Only the generated Count/Group/Boolean.TRUE pattern is eligible for removal.
    """
    try:
        root = _xml_root(xml_text)
    except (ET.ParseError, TypeError, ValueError):
        return xml_text
    group_names = {
        group.attrib.get("name", "")
        for group in root.findall("group")
        if group.attrib.get("name")
    }
    removable = set()
    for variable in root.findall("variable"):
        name = variable.attrib.get("name", "")
        group_name = name[:-6] if name.endswith("_COUNT") else ""
        expression = variable.find("variableExpression")
        if (
            group_name in group_names
            and variable.attrib.get("calculation") == "Count"
            and variable.attrib.get("resetType") == "Group"
            and variable.attrib.get("resetGroup") == group_name
            and expression is not None
            and (expression.text or "").strip() == "Boolean.TRUE"
        ):
            removable.add(name)
    if not removable:
        removable = set()

    spans = []
    if removable:
        pattern = re.compile(r"<variable\b[^>]*>.*?</variable\s*>", re.S)
        for match in pattern.finditer(xml_text):
            block = match.group(0)
            try:
                element = ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", block, count=1))
            except ET.ParseError:
                continue
            if element.tag == "variable" and element.attrib.get("name") in removable:
                start, end = match.span()
                line_start = xml_text.rfind("\n", 0, start) + 1
                if not xml_text[line_start:start].strip():
                    start = line_start
                while end < len(xml_text) and xml_text[end] in " \t":
                    end += 1
                if end < len(xml_text) and xml_text[end] == "\r":
                    end += 1
                if end < len(xml_text) and xml_text[end] == "\n":
                    end += 1
                spans.append((start, end))

    # Also strip duplicate <parameter name="..."> declarations on the compile copy
    # so legacy JRXML files with repeated parameter tags compile cleanly in JasperReports.
    seen_params = set()
    param_pattern = re.compile(r"<parameter\b[^>]*?(?:/>|>.*?</parameter\s*>)", re.S)
    for match in param_pattern.finditer(xml_text):
        block = match.group(0)
        try:
            element = ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", block, count=1))
        except ET.ParseError:
            continue
        if element.tag == "parameter":
            pname = element.attrib.get("name", "")
            if pname and pname in seen_params:
                start, end = match.span()
                line_start = xml_text.rfind("\n", 0, start) + 1
                if not xml_text[line_start:start].strip():
                    start = line_start
                while end < len(xml_text) and xml_text[end] in " \t":
                    end += 1
                if end < len(xml_text) and xml_text[end] == "\r":
                    end += 1
                if end < len(xml_text) and xml_text[end] == "\n":
                    end += 1
                spans.append((start, end))
            elif pname:
                seen_params.add(pname)

    for start, end in sorted(spans, reverse=True):
        xml_text = xml_text[:start] + xml_text[end:]
    return xml_text


def compile_jrxml_to_jasper(xml_text: str, jasper_home: str = "", target_jasper_version="auto") -> dict:
    """Compile JRXML through JasperReports when javac/java and local JARs are available."""
    runtime = dict(detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE))
    target_warnings = check_target_against_runtime(target_jasper_version, runtime)
    if not runtime.get("available"):
        return {"ok": False, "error": "JasperReports runtime unavailable: javac and JasperReports JARs are required.", "runtime": runtime, "targetWarnings": target_warnings}
    cp = runtime.get("classpath") or _build_jasper_classpath(runtime["jars"])
    helper = "import net.sf.jasperreports.engine.JasperCompileManager; public class CompileHelper { public static void main(String[] a) throws Exception { JasperCompileManager.compileReportToFile(a[0], a[1]); } }"
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "report.jrxml"; out = Path(td) / "report.jasper"; java = Path(td) / "CompileHelper.java"
        write_xml_utf8(src, _jrxml_for_runtime_compile(xml_text)); java.write_text(helper, encoding="utf-8")
        try:
            javac = subprocess.run([runtime["javac"], "-encoding", "UTF-8", "-cp", cp, str(java)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        except subprocess.TimeoutExpired:
            return {"ok": False, "stage": "javac", "error": "timed out", "runtime": runtime, "targetWarnings": target_warnings}
        except OSError as exc:
            return {"ok": False, "stage": "javac", "error": "unable to start javac: %s" % exc, "runtime": runtime, "targetWarnings": target_warnings}
        if javac.returncode != 0:
            return {"ok": False, "stage": "javac", "error": javac.stderr or javac.stdout, "runtime": runtime, "targetWarnings": target_warnings}
        try:
            run = subprocess.run([runtime.get("java") or shutil.which("java") or "java", "-Dfile.encoding=UTF-8", "-cp", os.pathsep.join([td, cp]), "CompileHelper", str(src), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        except subprocess.TimeoutExpired:
            return {"ok": False, "stage": "jasper-compile", "error": "timed out", "runtime": runtime, "targetWarnings": target_warnings}
        except OSError as exc:
            return {"ok": False, "stage": "jasper-compile", "error": "unable to start Java: %s" % exc, "runtime": runtime, "targetWarnings": target_warnings}
        if run.returncode != 0:
            return {"ok": False, "stage": "jasper-compile", "error": run.stderr or run.stdout, "runtime": runtime, "targetWarnings": target_warnings}
        return {"ok": True, "jasperBase64": base64.b64encode(out.read_bytes()).decode("ascii"), "size": out.stat().st_size, "runtime": runtime, "targetWarnings": target_warnings}


PREVIEW_MAX_BYTES = 2 * 1024 * 1024
PREVIEW_TIMEOUT_SECONDS = 120
WORK_DIR_OVERRIDE = str(Path(__file__).with_name("studio_data").resolve())
ALLOWED_JDBC_PREFIXES = ["jdbc:oracle:"]

# These helpers intentionally use only JasperReports public APIs.  They are
# written to a temporary directory and compiled only after the allowlisted
# runtime has been found.  Preview parameters are supplied through a temporary
# properties file; database credentials use stdin and are never written to disk.


def _safe_report_name(value: str) -> str:
    return safe_name(value)


def _xml_root(xml_text: str):
    return ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1))


def _declared_field_specs(xml_text: str) -> list:
    root = _xml_root(xml_text)
    return [{"name": f.attrib.get("name", ""), "class": f.attrib.get("class", "java.lang.String")} for f in root.findall("field") if f.attrib.get("name")]


def _sample_value(name: str, java_class: str, row: int, glossary=None):
    upper = name.upper()
    if upper.endswith("_A"):
        base = upper[:-2]
        for term in glossary or []:
            if str(term.get("en", "")).upper().replace(" ", "_") == base:
                return term.get("ar") or "قيمة عربية"
        return "قيمة عربية %d" % row
    if upper.endswith("_L"):
        return "%s %d" % (upper[:-2].replace("_", " ").title(), row)
    cls = (java_class or "").lower()
    if "boolean" in cls: return row % 2 == 0
    if any(x in cls for x in ("long", "integer", "short", "byte")): return row
    if any(x in cls for x in ("bigdecimal", "double", "float")): return round(row * 10.5, 2)
    if "date" in cls or "time" in cls: return "2026-01-%02dT10:00:00" % (((row - 1) % 28) + 1)
    if upper.endswith(("_DT", "_DATE")): return "2026-01-%02dT10:00:00" % (((row - 1) % 28) + 1)
    if upper.endswith(("_ID", "_NO", "_NUM", "_COUNT")): return row
    return "%s %d" % (name.replace("_", " ").title(), row)


def generate_sample_data(xml_text: str, rows=10, report_name="report", glossary=None, work_dir="") -> dict:
    try: count = max(1, min(int(rows or 10), 1000))
    except (TypeError, ValueError): count = 10
    fields = _declared_field_specs(xml_text)
    data = [{f["name"]: _sample_value(f["name"], f["class"], i, glossary) for f in fields} for i in range(1, count + 1)]
    root = Path(work_dir or WORK_DIR_OVERRIDE).resolve()
    sample_dir = root / "samples"; sample_dir.mkdir(parents=True, exist_ok=True)
    path = sample_dir / (_safe_report_name(report_name) + ".json")
    encoded = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    if len(encoded) > PREVIEW_MAX_BYTES: raise ValueError("Sample data exceeds preview size limit")
    path.write_bytes(encoded)
    return {"ok": True, "rows": data, "rowCount": len(data), "path": str(path), "reportName": _safe_report_name(report_name)}


def _preview_sample_file(sample_data):
    if isinstance(sample_data, (list, dict)):
        rows = sample_data if isinstance(sample_data, list) else sample_data.get("rows", [sample_data])
        return json.dumps(rows, ensure_ascii=False).encode("utf-8"), "json"
    text = str(sample_data or "")
    raw = text.encode("utf-8")
    if text.lstrip().startswith("[") or text.lstrip().startswith("{"): return raw, "json"
    return raw, "csv"


def _unwrap_java_default_literal(expr: str) -> str:
    """Best-effort extraction of a simple scalar literal from a JRXML defaultValueExpression."""
    s = str(expr or "").strip()
    if not s:
        return ""
    m = re.fullmatch(r'"((?:[^"\\]|\\.)*)"', s)
    if m:
        return m.group(1).replace('\\"', '"').replace("\\\\", "\\")
    m = re.fullmatch(r"(?:new\s+java\.math\.BigDecimal|new\s+BigDecimal|Integer\.valueOf|Long\.valueOf|Double\.valueOf)\s*\(\s*\"?([+-]?\d+(?:\.\d+)?)\"?\s*\)", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?[lLdDfF]?", s):
        return re.sub(r"[lLdDfF]$", "", s)
    if s.lower() in ("true", "false"):
        return s.lower()
    return ""


def _extract_jrxml_query_and_params(xml_text: str) -> tuple:
    """Extract (<queryString>, {param_name: {'class': ..., 'default': ...}}) from JRXML."""
    query_text = ""
    declared = {}
    if not xml_text:
        return query_text, declared
    try:
        root = ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1))
    except Exception:
        return query_text, declared
    for elem in root.iter():
        tag = elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag
        if tag == "queryString" and not query_text:
            query_text = (elem.text or "").strip()
        elif tag == "parameter":
            pname = str(elem.attrib.get("name") or "").strip()
            if not pname:
                continue
            pcls = str(elem.attrib.get("class") or "java.lang.String").strip() or "java.lang.String"
            default_val = ""
            for child in elem:
                ctag = child.tag.split("}", 1)[-1] if "}" in child.tag else child.tag
                if ctag == "defaultValueExpression" and child.text:
                    default_val = _unwrap_java_default_literal(child.text)
                    break
            declared[pname] = {"class": pcls, "default": default_val}
    return query_text, declared


def _default_all_data_bind_value(name: str, cls: str, query: str) -> tuple:
    """Return (value, should_relax_bare_comparisons) so an unspecified parameter matches all data."""
    q = str(query or "")
    esc = re.escape(name)
    lower = name.lower()

    # Time range parameters (e.g. from_time / to_time)
    if "time" in lower and cls == "java.lang.String":
        if any(k in lower for k in ("from", "start", "begin")):
            return "00:00", False
        if any(k in lower for k in ("to", "end")):
            return "23:59", False

    # Date / Timestamp range parameters -> wide bounds [1900-01-01 .. 2099-12-31]
    is_date_cls = cls in ("java.util.Date", "java.sql.Date", "java.sql.Timestamp")
    is_date_name = bool(re.search(r"(?:^|_)(?:date|dt)(?:$|_)", lower)) or lower in ("from_date", "to_date", "start_date", "end_date")
    if is_date_cls or is_date_name:
        is_from = (
            any(k in lower for k in ("from", "start", "begin", "min"))
            or bool(re.search(r"(?:>=|>)\s*\$P\{" + esc + r"\}", q, re.IGNORECASE))
            or bool(re.search(r"\bBETWEEN\s+\$P\{" + esc + r"\}\s+AND\b", q, re.IGNORECASE))
        )
        is_to = (
            any(k in lower for k in ("to", "end", "until", "max"))
            or bool(re.search(r"(?:<=|<)\s*\$P\{" + esc + r"\}", q, re.IGNORECASE))
            or bool(re.search(r"\bBETWEEN\s+\S+\s+AND\s+\$P\{" + esc + r"\}", q, re.IGNORECASE))
        )
        if is_from and not is_to:
            if re.search(r"\bCONNECT\s+BY\b", q, re.IGNORECASE):
                import datetime as _dt
                return (_dt.date.today() - _dt.timedelta(days=31)).isoformat(), False
            return "1900-01-01", False
        if is_to and not is_from:
            if re.search(r"\bCONNECT\s+BY\b", q, re.IGNORECASE):
                import datetime as _dt
                return _dt.date.today().isoformat(), False
            return "2099-12-31", False
        if re.search(r"\b(?:IS\s+NULL|NVL\s*\(\s*\$P\{" + esc + r"\}|COALESCE\s*\(\s*\$P\{" + esc + r"\})", q, re.IGNORECASE):
            return "", False
        return "", True

    # SQL already handles NULL via IS NULL / NVL / COALESCE -> bind SQL NULL
    if re.search(r"\$P\{" + esc + r"\}\s+IS\s+NULL|\b(?:NVL|COALESCE)\s*\(\s*\$P\{" + esc + r"\}", q, re.IGNORECASE):
        return "", False

    # SQL uses LIKE $P{p} or $P{p} = '%' -> bind wildcard '%'
    if re.search(r"\bLIKE\s+\$P\{" + esc + r"\}|\$P\{" + esc + r"\}\s*=\s*'%'|'%'?\s*=\s*\$P\{" + esc + r"\}", q, re.IGNORECASE):
        if re.search(r"\bLIKE\s+\$P\{" + esc + r"\}|\$P\{" + esc + r"\}\s*=\s*'%'|'%'\s*=\s*\$P\{" + esc + r"\}", q, re.IGNORECASE):
            return "%", False

    # SQL uses $P{p} = 'ALL' -> bind 'ALL'
    if re.search(r"\$P\{" + esc + r"\}\s*=\s*'ALL'|'ALL'\s*=\s*\$P\{" + esc + r"\}", q, re.IGNORECASE):
        return "ALL", False

    # Bare comparison (e.g. col = $P{hscd}) -> bind SQL NULL and relax bare comparisons in preview SQL
    return "", True


def _inside_unaggregated_select_subquery(sql: str, pos: int) -> bool:
    """Return True if pos lies inside a parenthesized (SELECT ...) scalar subquery without an aggregate/ROWNUM."""
    cursor = pos
    while cursor > 0:
        depth = 0
        open_idx = -1
        for i in range(cursor - 1, -1, -1):
            ch = sql[i]
            if ch == ")":
                depth += 1
            elif ch == "(":
                if depth == 0:
                    open_idx = i
                    break
                depth -= 1
        if open_idx < 0:
            return False
        head = sql[open_idx + 1:pos].lstrip()
        if re.match(r"SELECT\b", head, re.IGNORECASE):
            depth = 1
            close_idx = len(sql)
            for j in range(open_idx + 1, len(sql)):
                if sql[j] == "(":
                    depth += 1
                elif sql[j] == ")":
                    depth -= 1
                    if depth == 0:
                        close_idx = j
                        break
            subq = sql[open_idx + 1:close_idx]
            if re.search(r"\b(?:MAX|MIN|COUNT|SUM|AVG)\s*\(|\bROWNUM\b", subq, re.IGNORECASE):
                return False
            before = sql[:open_idx].rstrip()
            if re.search(r"\b(?:FROM|JOIN|IN|EXISTS|UNION|ALL)\s*$", before, re.IGNORECASE):
                return False
            return True
        cursor = open_idx
    return False


def _relax_unspecified_preview_sql(query: str, relax_params) -> str:
    """Rewrite bare unguarded comparisons on unspecified (blank) parameters to ($P{p} IS NULL OR ...) for live preview only."""
    sql = str(query or "")
    names = [str(n) for n in (relax_params or ()) if n]
    if not sql or not names:
        return sql
    ident_atom = r'(?:"[^"]+"|[A-Za-z_][A-Za-z0-9_$#]*)'
    col_expr = r'(?:[A-Za-z_][A-Za-z0-9_]*\s*\(\s*' + ident_atom + r'(?:\s*\.\s*' + ident_atom + r')*\s*\)|' + ident_atom + r'(?:\s*\.\s*' + ident_atom + r')*)'
    for name in names:
        esc = re.escape(name)
        param_expr = r'(?:[A-Za-z_][A-Za-z0-9_]*\s*\(\s*\$P\{' + esc + r'\}\s*\)|\$P\{' + esc + r'\})'
        # Match <col_expr> (=|>=|<=|>|<) <param_expr>
        pat = re.compile(r'(' + col_expr + r')\s*(=|>=|<=|>|<)\s*(' + param_expr + r')', re.IGNORECASE)

        def _repl(m):
            if _inside_unaggregated_select_subquery(sql, m.start()):
                return m.group(0)
            return "($P{%s} IS NULL OR %s)" % (name, m.group(0))

        sql = pat.sub(_repl, sql)
    return sql


def _build_preview_test_binds(query: str, declared_params: dict, user_params=None, explicit_test_bind=None, lang: str = "L", return_relax: bool = False):
    """Build typed $P{...} binds for live Oracle preview execution.

    Any parameter not explicitly entered by the user defaults to matching all data.
    """
    user_params = user_params if isinstance(user_params, dict) else {}
    explicit = explicit_test_bind if isinstance(explicit_test_bind, dict) else {}
    declared = declared_params if isinstance(declared_params, dict) else {}
    binds = {}
    relax_params = []
    referenced = list(dict.fromkeys(re.findall(r"\$P\{([A-Za-z_][A-Za-z0-9_]*)\}", str(query or ""))))
    for name in referenced:
        if name in explicit:
            entry = explicit[name]
            if isinstance(entry, dict):
                binds[name] = {
                    "class": str(entry.get("class") or declared.get(name, {}).get("class") or "java.lang.String"),
                    "value": "" if entry.get("value") is None else str(entry.get("value")),
                }
            else:
                binds[name] = {
                    "class": str(declared.get(name, {}).get("class") or "java.lang.String"),
                    "value": "" if entry is None else str(entry),
                }
            continue
        cls = str(declared.get(name, {}).get("class") or "java.lang.String")
        if name in user_params and user_params[name] is not None and str(user_params[name]).strip() != "":
            val = str(user_params[name]).strip()
        elif name.lower() == "lang":
            val = "A" if str(lang or "").upper() == "A" else "L"
        else:
            val, should_relax = _default_all_data_bind_value(name, cls, query)
            if should_relax:
                relax_params.append(name)
        binds[name] = {"class": cls, "value": val}
    if return_relax:
        return binds, relax_params
    return binds


_JDBC_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})(?:\.\d+)?$")
_JDBC_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})$")


def _normalize_preview_rows(rows, xml_text: str):
    """Normalize Oracle JDBC timestamp/date strings to yyyy-MM-dd'T'HH:mm:ss for JasperReports JsonDataSource."""
    if not isinstance(rows, list) or not rows:
        return rows
    date_fields = set()
    field_case_map = {}
    if xml_text:
        try:
            root = ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1))
            for elem in root.iter():
                tag = elem.tag.split("}", 1)[-1] if "}" in elem.tag else elem.tag
                if tag == "field":
                    fname = str(elem.attrib.get("name") or "").strip()
                    fcls = str(elem.attrib.get("class") or "").strip()
                    if fname:
                        field_case_map.setdefault(fname.upper(), []).append(fname)
                    if fname and fcls in ("java.util.Date", "java.sql.Date", "java.sql.Timestamp"):
                        date_fields.add(fname)
        except Exception:
            pass
    normalized = []
    for row in rows:
        if not isinstance(row, dict):
            normalized.append(row)
            continue
        out = {}
        for k, v in row.items():
            if isinstance(v, str):
                m = _JDBC_TS_RE.match(v)
                if m:
                    v = f"{m.group(1)}T{m.group(2)}"
                elif k in date_fields or any(fn in date_fields for fn in field_case_map.get(str(k).upper(), ())):
                    m2 = _JDBC_DATE_RE.match(v)
                    if m2:
                        v = f"{m2.group(1)}T00:00:00"
            out[k] = v
            for exact_name in field_case_map.get(str(k).upper(), ()):
                if exact_name not in out:
                    out[exact_name] = v
        normalized.append(out)
    return normalized


def _compile_java_helper(source: str, class_name: str, runtime: dict, td: str) -> dict:
    cp = runtime.get("classpath") or _build_jasper_classpath(runtime.get("jars", []))
    digest = hashlib.sha256(
        (class_name + "\0" + source + "\0" + str(runtime.get("javac") or "") + "\0" + str(runtime.get("jasperJar") or "")).encode("utf-8")
    ).hexdigest()[:16]
    cache_root = Path(WORK_DIR_OVERRIDE or tempfile.gettempdir()).resolve() / ".helper_cache"
    cache_dir = cache_root / f"{class_name}_{digest}"
    cached_class = cache_dir / (class_name + ".class")
    if cached_class.is_file():
        return {"ok": True, "classpath": os.pathsep.join([str(cache_dir), cp]), "cached": True}
    java_file = Path(td) / (class_name + ".java"); java_file.write_text(source, encoding="utf-8")
    try:
        result = subprocess.run([runtime["javac"], "-encoding", "UTF-8", "-cp", cp, str(java_file)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PREVIEW_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired: return {"ok": False, "error": "runtime unavailable: Java compilation timed out"}
    except OSError as exc: return {"ok": False, "error": "runtime unavailable: unable to start javac (%s)" % exc}
    if result.returncode != 0: return {"ok": False, "error": "JasperReports helper compilation failed"}
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        for cls_file in Path(td).glob("*.class"):
            shutil.copy2(cls_file, cache_dir / cls_file.name)
        if cached_class.is_file():
            return {"ok": True, "classpath": os.pathsep.join([str(cache_dir), cp]), "cached": False}
    except OSError:
        pass
    return {"ok": True, "classpath": os.pathsep.join([td, cp]), "cached": False}


def _resolve_subreport_dir(work_dir: str = "") -> str:
    """Return best available directory containing JRXML subreports (with trailing separator)."""
    candidates = [
        Path(__file__).resolve().parent / "reports new version",
        Path(work_dir or WORK_DIR_OVERRIDE or ".").resolve() / "reports",
        Path(work_dir or WORK_DIR_OVERRIDE or ".").resolve(),
    ]
    for c in candidates:
        if c.is_dir():
            return str(c) + os.sep
    return ""


def _resolve_subreport_dir_for_xml(xml_text: str, current_dir: str = "", work_dir: str = "") -> str:
    """If xml_text references a .jasper subreport missing from current_dir, search reports subfolders for it."""
    base_dir = current_dir or _resolve_subreport_dir(work_dir)
    if not xml_text or "subreportExpression" not in xml_text:
        return base_dir
    refs = re.findall(r'([A-Za-z0-9_.\-]+\.jasper)\b', xml_text, re.IGNORECASE)
    if not refs:
        return base_dir
    ref = refs[0]
    stem = ref[:-7] + ".jrxml"
    if base_dir:
        bd = Path(base_dir)
        if (bd / ref).is_file() or (bd / stem).is_file():
            return str(bd) + os.sep
    search_root = Path(__file__).resolve().parent / "reports new version"
    if search_root.is_dir():
        for target in (ref, stem):
            for found in search_root.rglob(target):
                if found.is_file():
                    return str(found.parent) + os.sep
    return base_dir


def _strip_missing_subreports(xml_text: str, subreport_dir: str = "") -> tuple:
    """Remove <subreport> elements whose referenced .jasper/.jrxml does not exist on disk (preview only)."""
    if not xml_text or "<subreport" not in xml_text:
        return xml_text, []
    warnings = []
    base = Path(subreport_dir) if subreport_dir else None

    def _check_block(match):
        block = match.group(0)
        refs = re.findall(r'([A-Za-z0-9_.\-]+\.jasper)\b', block, re.IGNORECASE)
        if not refs:
            return block
        ref = refs[0]
        stem = ref[:-7] + ".jrxml"
        if base and ((base / ref).is_file() or (base / stem).is_file()):
            return block
        warnings.append(f"Omitted missing subreport during preview: {ref}")
        return ""

    cleaned = re.sub(r"<subreport\b[^>]*>.*?</subreport>", _check_block, xml_text, flags=re.S | re.IGNORECASE)
    return cleaned, warnings


def _local_reports_root() -> Path:
    return (Path(__file__).resolve().parent / "reports new version").resolve()


def list_local_reports() -> dict:
    root = _local_reports_root()
    items = []
    if root.is_dir():
        for path in sorted(root.rglob("*.jrxml"), key=lambda p: str(p).lower()):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            folder = path.parent.relative_to(root).as_posix() if path.parent != root else ""
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            items.append({
                "path": rel,
                "name": path.name,
                "folder": folder or "(root)",
                "size": size,
            })
    return {"root": root.name, "count": len(items), "reports": items}


def load_local_report(rel_path: str) -> dict:
    root = _local_reports_root()
    clean = str(rel_path or "").strip().replace("\\", "/")
    if not clean or not clean.lower().endswith(".jrxml"):
        raise ValueError("Invalid report path")
    target = (root / clean).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("Report path outside reports folder") from exc
    if not target.is_file():
        raise ValueError("Report file not found")
    xml_text = decode_xml_bytes(target.read_bytes(), target.name)
    parsed = parse_existing_jrxml(xml_text)
    parsed["sourceXml"] = xml_text
    parsed["fileName"] = target.name
    parsed["localPath"] = target.relative_to(root).as_posix()
    parsed["sourceDir"] = str(target.parent) + os.sep
    return parsed


def _patch_missing_logo_paths(xml_text: str, work_dir: str = "") -> str:
    """Fix unescaped Windows backslash logo paths and substitute a local copy if QRLOGO.png is missing on disk."""
    if not xml_text:
        return xml_text
    # Fix unescaped single-backslash Windows paths inside Java imageExpression string literals (e.g. "C:\HMIS_ORA\IMAGE\QRLOGO.png")
    xml_text = re.sub(
        r'"([A-Za-z]:\\[^"\\]*(?:\\[^"\\]+)+)"',
        lambda m: '"' + m.group(1).replace("\\", "\\\\") + '"',
        xml_text,
    )
    if "QRLOGO.png" not in xml_text and "QRLOGO.PNG" not in xml_text:
        return xml_text
    default_logo = Path(r"C:\HMIS_ORA\IMAGE\QRLOGO.png")
    if default_logo.is_file():
        return xml_text
    for cand in (
        Path(work_dir or WORK_DIR_OVERRIDE or ".").resolve() / "QRLOGO.png",
        Path(__file__).resolve().parent / "QRLOGO.png",
        Path(__file__).resolve().parent / "studio_data" / "QRLOGO.png",
    ):
        if cand.is_file():
            escaped = str(cand).replace("\\", "\\\\")
            return re.sub(r"C:\\\\HMIS_ORA\\\\IMAGE\\\\QRLOGO\.png", lambda _: escaped, xml_text, flags=re.IGNORECASE)
    return xml_text


HMIS_PARAM_LOOKUPS = (
    ({"hscd", "hospital", "hosp_code", "branch", "branch_code"}, "TYHSPTAL", "SELECT DISTINCT HSHSCD AS CODE, HSHSNL AS LABEL_EN, HSHSNA AS LABEL_AR FROM TYHSPTAL ORDER BY HSHSCD"),
    ({"dpcd", "dept", "dept_code", "department", "department_code"}, "TYDEPART", "SELECT DISTINCT DPDPCD AS CODE, DPDPNL AS LABEL_EN, DPDPNA AS LABEL_AR FROM TYDEPART ORDER BY DPDPCD"),
    ({"clinic", "clinic_code", "clcd"}, "TYCLINIC", "SELECT DISTINCT CLCLCD AS CODE, CLCLNL AS LABEL_EN, CLCLNA AS LABEL_AR FROM TYCLINIC ORDER BY CLCLCD"),
    ({"fin_cat", "fccd", "fin_cat_code", "financial_category"}, "AMFINCAT", "SELECT DISTINCT FCFCCD AS CODE, FCFCNL AS LABEL_EN, FCFCNA AS LABEL_AR FROM AMFINCAT ORDER BY FCFCCD"),
    ({"doctor", "doctor_code", "doc_code", "drcd"}, "AMDOCMST", "SELECT DISTINCT DMDRN AS CODE, DMDRNL AS LABEL_EN, DMDRNA AS LABEL_AR FROM AMDOCMST ORDER BY DMDRN"),
    ({"nationality", "nat_code", "nacd"}, "TYNATION", "SELECT DISTINCT NANTCD AS CODE, NANANL AS LABEL_EN, NANANA AS LABEL_AR FROM TYNATION ORDER BY NANTCD"),
)

HMIS_STATIC_PARAM_LOOKUPS = {
    "patient_type": [
        {"code": "I", "labelEn": "Inpatient", "labelAr": "داخلي"},
        {"code": "O", "labelEn": "Outpatient", "labelAr": "خارجي"},
        {"code": "E", "labelEn": "Emergency", "labelAr": "طوارئ"},
    ],
    "iop": [
        {"code": "I", "labelEn": "Inpatient", "labelAr": "داخلي"},
        {"code": "O", "labelEn": "Outpatient", "labelAr": "خارجي"},
        {"code": "E", "labelEn": "Emergency", "labelAr": "طوارئ"},
    ],
}

_PARAM_OPTIONS_CACHE = {}
_PARAM_OPTIONS_TTL_SECONDS = 300.0


def _lookup_spec_for_param(param_name: str):
    lower = str(param_name or "").strip().lower()
    if lower in HMIS_STATIC_PARAM_LOOKUPS:
        return ("static", HMIS_STATIC_PARAM_LOOKUPS[lower])
    for names, table_key, sql in HMIS_PARAM_LOOKUPS:
        if lower in names:
            return (table_key, sql)
    return None


def fetch_param_lookup_options(param_names, creds: dict, jasper_home: str = "", local_peer: bool = True) -> dict:
    """Fetch cached live Oracle dropdown options for standard HMIS report parameters."""
    options = {}
    now = time.time()
    for raw_name in (param_names or []):
        pname = str(raw_name or "").strip()
        if not pname or pname in options:
            continue
        spec = _lookup_spec_for_param(pname)
        if not spec:
            continue
        key, sql_or_items = spec
        if key == "static":
            options[pname] = list(sql_or_items)
            continue
        cache_key = (key, str(creds.get("jdbcUrl") or ""), str(creds.get("username") or ""))
        cached = _PARAM_OPTIONS_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _PARAM_OPTIONS_TTL_SECONDS:
            options[pname] = cached[1]
            continue
        if not creds.get("jdbcUrl") or not creds.get("username"):
            continue
        res = query_database(
            "sample-rows",
            creds["jdbcUrl"], creds["username"], creds.get("password", ""),
            sql_or_items, 200, creds.get("driverJar", ""), creds.get("driverClass", ""),
            jasper_home, {}, allow_external_driver_jar=local_peer,
        )
        if res.get("ok"):
            items = []
            for r in (res.get("rows") or []):
                code = str(r.get("CODE") or "").strip()
                if not code:
                    continue
                items.append({
                    "code": code,
                    "labelEn": str(r.get("LABEL_EN") or "").strip(),
                    "labelAr": str(r.get("LABEL_AR") or "").strip(),
                })
            _PARAM_OPTIONS_CACHE[cache_key] = (now, items)
            options[pname] = items
    return {"ok": True, "options": options}


def preview_report(xml_text: str, sample_data, params=None, lang="both", jasper_home="", target_jasper_version="auto", want_xlsx: bool = False, want_csv: bool = False) -> dict:
    runtime = dict(detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE))
    target_warnings = check_target_against_runtime(target_jasper_version, runtime)
    if not runtime.get("available"):
        return {"ok": False, "error": "runtime unavailable: Java and a JasperReports runtime are required.", "runtime": runtime, "targetWarnings": target_warnings}
    raw, data_type = _preview_sample_file(sample_data)
    if len(raw) > PREVIEW_MAX_BYTES: return {"ok": False, "error": "sample data exceeds 2 MB preview limit", "runtime": runtime, "targetWarnings": target_warnings}
    languages = [lang] if lang in ("L", "A") else ["L", "A"]
    params = dict(params) if isinstance(params, dict) else {}
    sub_dir = _resolve_subreport_dir(WORK_DIR_OVERRIDE)
    if sub_dir and "__studio_subreport_dir" not in params:
        params["__studio_subreport_dir"] = sub_dir
    started = time.time(); outputs = {}
    with tempfile.TemporaryDirectory() as td:
        jrxml = Path(td) / "report.jrxml"; data_file = Path(td) / ("sample.csv" if data_type == "csv" else "sample.json"); prop_file = Path(td) / "params.properties"
        write_xml_utf8(jrxml, _jrxml_for_runtime_compile(_patch_missing_logo_paths(xml_text, WORK_DIR_OVERRIDE))); data_file.write_bytes(raw)
        prop_file.write_text("\n".join("%s=%s" % (k, str(v).replace("\\", "\\\\").replace("\n", " ")) for k, v in params.items() if k != "lang"), encoding="utf-8")
        compiled = _compile_java_helper(PREVIEW_HELPER_JAVA, "PreviewHelper", runtime, td)
        if not compiled.get("ok"): return {"ok": False, "error": compiled.get("error", "runtime unavailable"), "runtime": runtime, "targetWarnings": target_warnings}
        for language in languages:
            pdf = Path(td) / (language + ".pdf")
            html = Path(td) / (language + ".html")
            xlsx = Path(td) / (language + ".xlsx")
            csv_out = Path(td) / (language + ".csv")
            want_html = bool(isinstance(params, dict) and params.get("html"))
            args = [runtime["java"], "-Dfile.encoding=UTF-8", "-cp", compiled["classpath"], "PreviewHelper", str(jrxml), str(data_file), data_type, language, str(prop_file), str(pdf)]
            if want_html: args.append(str(html))
            if want_xlsx: args.append(str(xlsx))
            if want_csv: args.append(str(csv_out))
            try:
                run = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PREVIEW_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired: return {"ok": False, "error": "preview timed out", "runtime": runtime, "targetWarnings": target_warnings}
            except OSError as exc: return {"ok": False, "error": "preview runtime could not start: %s" % exc, "runtime": runtime, "targetWarnings": target_warnings}
            if run.returncode != 0:
                raw_err = (run.stderr or run.stdout or "").strip()
                err_lines = raw_err.splitlines()
                detail = ""
                for idx_ln, ln in enumerate(err_lines):
                    if "Caused by:" in ln or "JRException:" in ln or "JRValidationException:" in ln or "Exception:" in ln:
                        parts = [ln.strip()]
                        for follow in err_lines[idx_ln + 1: idx_ln + 4]:
                            s_follow = follow.strip()
                            if s_follow and not s_follow.startswith("at "):
                                parts.append(s_follow)
                            else:
                                break
                        detail = " ".join(parts)
                if not detail and err_lines:
                    detail = err_lines[-1].strip()
                err_msg = ("preview generation failed: " + detail[:320]) if detail else "preview generation failed"
                return {"ok": False, "error": err_msg, "runtime": runtime, "targetWarnings": target_warnings}
            try: meta = json.loads(run.stdout or "{}")
            except json.JSONDecodeError: meta = {"pages": 0, "warnings": ["Preview helper returned invalid metadata."]}
            item = {"pdfBase64": base64.b64encode(pdf.read_bytes()).decode("ascii"), "pageCount": meta.get("pages", 0), "missingGlyphs": meta.get("missingGlyphs", None), "warnings": meta.get("warnings", [])}
            if want_html and html.is_file(): item["htmlBase64"] = base64.b64encode(html.read_bytes()).decode("utf-8")
            if want_xlsx and xlsx.is_file(): item["xlsxBase64"] = base64.b64encode(xlsx.read_bytes()).decode("ascii")
            if want_csv and csv_out.is_file(): item["csvBase64"] = base64.b64encode(csv_out.read_bytes()).decode("ascii")
            outputs[language] = item
    return {"ok": True, "lang": lang, "outputs": outputs, "timings": {"totalMs": int((time.time() - started) * 1000)}, "warnings": [], "runtime": runtime, "targetWarnings": target_warnings}


def _replace_jrxml_query_for_preview(xml_text: str, new_sql: str) -> str:
    """Replace the first <queryString> body on a temporary preview copy (never mutates saved JRXML)."""
    if not xml_text or not new_sql:
        return xml_text
    safe_sql = str(new_sql).replace("]]>", "]]]]><![CDATA[>")
    return re.sub(
        r"(<queryString\b[^>]*>)([\s\S]*?)(</queryString\s*>)",
        lambda m: f"{m.group(1)}<![CDATA[{safe_sql}]]>{m.group(3)}",
        xml_text,
        count=1,
        flags=re.IGNORECASE,
    )


def preview_report_jdbc(
    xml_text: str,
    jdbc_url: str,
    user: str,
    password: str,
    sql_text: str,
    preview_binds: dict,
    params=None,
    lang="both",
    row_limit=50,
    driver_jar="",
    driver_class="",
    jasper_home="",
    target_jasper_version="auto",
    allow_external_driver_jar=False,
    want_xlsx: bool = False,
    want_csv: bool = False,
) -> dict:
    """Fill and export a JRXML directly against a read-only Oracle JDBC Connection (identical to iReport 5.6.0)."""
    if not any(str(jdbc_url or "").lower().startswith(prefix.lower()) for prefix in ALLOWED_JDBC_PREFIXES):
        return {"ok": False, "status": 400, "error": "JDBC URL is not allowed."}
    _, _, validation_error = _prepare_jdbc_query(sql_text, preview_binds)
    if validation_error:
        return validation_error
    runtime = dict(detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE))
    target_warnings = check_target_against_runtime(target_jasper_version, runtime)
    if not runtime.get("available"):
        return {"ok": False, "error": "runtime unavailable: Java and a JasperReports runtime are required.", "runtime": runtime, "targetWarnings": target_warnings}
    jars = _allowed_jdbc_jars(jasper_home)
    if driver_jar:
        requested = Path(driver_jar).expanduser()
        if requested.is_absolute() and allow_external_driver_jar and requested.suffix.lower() == ".jar" and requested.is_file():
            jars = [str(requested.resolve())]
        else:
            exact = [x for x in jars if Path(x).resolve() == requested.resolve()]
            jars = exact or [x for x in jars if Path(x).name == requested.name]
    if not jars:
        return {"ok": False, "error": "runtime unavailable: allowlisted JDBC driver JAR not found.", "runtime": runtime, "targetWarnings": target_warnings}
    try:
        limit = max(1, min(int(row_limit or 50), 500))
    except (TypeError, ValueError):
        limit = 50
    languages = [lang] if lang in ("L", "A") else ["L", "A"]
    merged_params = {}
    if isinstance(params, dict):
        for k, v in params.items():
            if k != "lang" and v is not None and str(v) != "":
                merged_params[k] = str(v)
    for k, entry in (preview_binds or {}).items():
        if k.lower() == "lang":
            continue
        val = entry.get("value", "") if isinstance(entry, dict) else ("" if entry is None else str(entry))
        if val != "" and k not in merged_params:
            merged_params[k] = str(val)
    sub_dir = _resolve_subreport_dir(WORK_DIR_OVERRIDE)
    requested_sub_dir = merged_params.get("SUBREPORT_DIR", "")
    resolved_sub_dir = _resolve_subreport_dir_for_xml(xml_text, requested_sub_dir or sub_dir, WORK_DIR_OVERRIDE)
    if resolved_sub_dir:
        if requested_sub_dir and resolved_sub_dir != requested_sub_dir:
            merged_params["SUBREPORT_DIR"] = resolved_sub_dir
        if "__studio_subreport_dir" not in merged_params:
            merged_params["__studio_subreport_dir"] = resolved_sub_dir
    started = time.time()
    outputs = {}
    preview_xml, missing_sub_warnings = _strip_missing_subreports(
        _patch_missing_logo_paths(_replace_jrxml_query_for_preview(xml_text, sql_text), WORK_DIR_OVERRIDE),
        resolved_sub_dir,
    )
    if missing_sub_warnings:
        target_warnings = list(target_warnings) + missing_sub_warnings
    compile_xml = _jrxml_for_runtime_compile(preview_xml)
    with tempfile.TemporaryDirectory() as td:
        jrxml = Path(td) / "report.jrxml"
        prop_file = Path(td) / "params.properties"
        write_xml_utf8(jrxml, compile_xml)
        prop_file.write_text(
            "\n".join("%s=%s" % (k, str(v).replace("\\", "\\\\").replace("\n", " ")) for k, v in merged_params.items() if k != "lang"),
            encoding="utf-8",
        )
        compiled = _compile_java_helper(PREVIEW_HELPER_JAVA, "PreviewHelper", runtime, td)
        if not compiled.get("ok"):
            return {"ok": False, "error": compiled.get("error", "runtime unavailable"), "runtime": runtime, "targetWarnings": target_warnings}
        cp = os.pathsep.join([compiled["classpath"]] + jars)
        jdbc_stdin = "\n".join([str(jdbc_url or ""), str(user or ""), str(password or ""), str(driver_class or ""), str(limit)]) + "\n"
        for language in languages:
            pdf = Path(td) / (language + ".pdf")
            xlsx = Path(td) / (language + ".xlsx")
            csv_out = Path(td) / (language + ".csv")
            args = [runtime["java"], "-Dfile.encoding=UTF-8", "-cp", cp, "PreviewHelper", str(jrxml), "", "jdbc", language, str(prop_file), str(pdf)]
            if want_xlsx:
                args.append(str(xlsx))
            if want_csv:
                args.append(str(csv_out))
            try:
                run = subprocess.run(args, input=jdbc_stdin, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PREVIEW_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                return {"ok": False, "error": "preview timed out", "runtime": runtime, "targetWarnings": target_warnings}
            except OSError as exc:
                return {"ok": False, "error": "preview runtime could not start: %s" % exc, "runtime": runtime, "targetWarnings": target_warnings}
            if run.returncode != 0:
                info = classify_helper_error(run.stderr, password)
                raw_err = (run.stderr or run.stdout or "").strip()
                if info.get("oraCode") is not None:
                    failure = {"ok": False, "error": "database operation failed" + (": " + info["detail"] if info.get("detail") else ""), "runtime": runtime, "targetWarnings": target_warnings}
                    for key in ("oraCode", "meaning", "hint"):
                        if info.get(key) is not None:
                            failure[key] = info[key]
                    return failure
                err_lines = raw_err.splitlines()
                detail = ""
                for idx_ln, ln in enumerate(err_lines):
                    if "Caused by:" in ln or "JRException:" in ln or "JRValidationException:" in ln or "Exception:" in ln:
                        parts = [ln.strip()]
                        for follow in err_lines[idx_ln + 1: idx_ln + 4]:
                            s_follow = follow.strip()
                            if s_follow and not s_follow.startswith("at "):
                                parts.append(s_follow)
                            else:
                                break
                        detail = " ".join(parts)
                if not detail and err_lines:
                    detail = err_lines[-1].strip()
                err_msg = ("preview generation failed: " + detail[:320]) if detail else "preview generation failed"
                return {"ok": False, "error": err_msg, "runtime": runtime, "targetWarnings": target_warnings}
            try:
                meta = json.loads(run.stdout or "{}")
            except json.JSONDecodeError:
                meta = {"pages": 0, "warnings": ["Preview helper returned invalid metadata."]}
            outputs[language] = {
                "pdfBase64": base64.b64encode(pdf.read_bytes()).decode("ascii"),
                "pageCount": meta.get("pages", 0),
                "missingGlyphs": meta.get("missingGlyphs", None),
                "warnings": meta.get("warnings", []),
            }
            if want_xlsx and xlsx.is_file():
                outputs[language]["xlsxBase64"] = base64.b64encode(xlsx.read_bytes()).decode("ascii")
            if want_csv and csv_out.is_file():
                outputs[language]["csvBase64"] = base64.b64encode(csv_out.read_bytes()).decode("ascii")
    return {"ok": True, "lang": lang, "outputs": outputs, "timings": {"totalMs": int((time.time() - started) * 1000)}, "warnings": [], "runtime": runtime, "targetWarnings": target_warnings}


def _allowed_jdbc_jars(jasper_home="") -> list:
    runtime = detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE)
    names = ("ojdbc", "oracle", "postgres", "mysql", "mariadb", "sqlserver", "jtds", "db2", "h2", "sqlite", "jdbc")
    return [x for x in runtime.get("jars", []) if any(n in Path(x).name.lower() for n in names) and not Path(x).name.lower().startswith("jasperreports")]


def _prepare_jdbc_query(query, test_bind):
    query = str(query or "")
    clean = strip_sql_comments_and_literals(query)
    clean_lstripped = clean.lstrip()
    first = re.match(r"([A-Za-z]+)", clean_lstripped)
    if not first or first.group(1).upper() not in {"SELECT", "WITH"}:
        return None, None, {"ok": False, "status": 400, "error": "Only SELECT or WITH statements are allowed."}
    if re.search(r"\$P!\{[^}]+\}", clean):
        return None, None, {"ok": False, "status": 400, "error": "Direct $P! parameter substitution is not allowed for database operations."}

    last_code = len(clean.rstrip()) - 1
    if last_code >= 0 and clean[last_code] == ";":
        start = last_code
        end = last_code + 1
        while start > 0 and query[start - 1].isspace():
            start -= 1
        while end < len(query) and query[end].isspace():
            end += 1
        query = query[:start] + query[end:]
        clean = strip_sql_comments_and_literals(query)

    if ";" in clean:
        return None, None, {"ok": False, "status": 400, "error": "Only one SQL statement is allowed per database request."}

    if first.group(1).upper() == "WITH":
        verbs = ("SELECT", "INSERT", "UPDATE", "DELETE", "MERGE")
        positions = [(find_top_level_keyword(clean, verb, 4), verb) for verb in verbs]
        positions = [(pos, verb) for pos, verb in positions if pos >= 0]
        if not positions or min(positions)[1] != "SELECT":
            return None, None, {"ok": False, "status": 400, "error": "WITH queries must end in a SELECT statement."}
    if re.search(r"\bFOR\s+UPDATE\b", clean, re.IGNORECASE):
        return None, None, {"ok": False, "status": 400, "error": "Row-locking SELECT queries are not allowed."}

    binds = test_bind if isinstance(test_bind, dict) else {}
    ordered = []
    replacements = []
    for match in re.finditer(r"\$P\{([^}]+)\}", clean):
        raw_match = query[match.start():match.end()]
        raw_name_match = re.fullmatch(r"\$P\{([^}]+)\}", raw_match)
        if not raw_name_match:
            continue
        raw_name = raw_name_match.group(1)
        name = canonical_parameter_name(raw_name)
        found = binds.get(name, binds.get(raw_name))
        if found is None and name not in binds and raw_name not in binds:
            return None, None, {"ok": False, "status": 400, "error": "Missing test value for parameter %s" % name}
        if isinstance(found, dict):
            java_class = str(found.get("class", found.get("type", "java.lang.String")))
            value = found.get("value", "")
        else:
            java_class = "java.lang.String"
            value = found
        ordered.append({"type": java_class, "value": "" if value is None else str(value)})
        replacements.append((match.start(), match.end(), "?"))
    prepared = query
    for start, end, replacement in reversed(replacements):
        prepared = prepared[:start] + replacement + prepared[end:]
    return prepared, ordered, None


def query_database(mode: str, jdbc_url: str, user: str, password: str, query: str, row_limit=50, driver_jar="", driver_class="", jasper_home="", test_bind=None, allow_external_driver_jar=False) -> dict:
    if mode not in {"introspect", "sample-rows"}:
        return {"ok": False, "status": 400, "error": "Unsupported database operation."}
    if not any(str(jdbc_url or "").lower().startswith(prefix.lower()) for prefix in ALLOWED_JDBC_PREFIXES):
        return {"ok": False, "status": 400, "error": "JDBC URL is not allowed."}
    prepared_query, ordered_binds, validation_error = _prepare_jdbc_query(query, test_bind)
    if validation_error:
        return validation_error
    prepared_query = prepared_query or ""
    ordered_binds = ordered_binds or []
    if strip_sql_comments_and_literals(prepared_query).count("?") != len(ordered_binds):
        return {"ok": False, "status": 400, "error": "Bind count mismatch"}
    runtime = detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE)
    if not runtime.get("available"):
        return {"ok": False, "error": "runtime unavailable: Java and a JasperReports runtime are required.", "runtime": runtime}
    jars = _allowed_jdbc_jars(jasper_home)
    if driver_jar:
        requested = Path(driver_jar).expanduser()
        if requested.is_absolute() and allow_external_driver_jar and requested.suffix.lower() == ".jar" and requested.is_file():
            jars = [str(requested.resolve())]
        else:
            exact = [x for x in jars if Path(x).resolve() == requested.resolve()]
            jars = exact or [x for x in jars if Path(x).name == requested.name]
    if not jars:
        return {"ok": False, "error": "runtime unavailable: allowlisted JDBC driver JAR not found.", "runtime": runtime}
    try: limit = max(1, min(int(row_limit or 50), 200))
    except (TypeError, ValueError): limit = 50
    with tempfile.TemporaryDirectory() as td:
        compiled = _compile_java_helper(QUERY_HELPER_JAVA, "QueryHelper", runtime, td)
        if not compiled.get("ok"): return {"ok": False, "error": compiled.get("error", "runtime unavailable"), "runtime": runtime}
        helper_classpath = compiled.get("classpath") or os.pathsep.join(
            [td, runtime.get("classpath") or _build_jasper_classpath(runtime.get("jars", []))]
        )
        cp = os.pathsep.join([helper_classpath] + jars)
        bind_pairs = []
        for bind_item in ordered_binds:
            encoded_type = base64.b64encode(str(bind_item.get("type", "java.lang.String")).encode("utf-8")).decode("ascii")
            encoded_value = base64.b64encode(str(bind_item.get("value", "")).encode("utf-8")).decode("ascii")
            bind_pairs.append(encoded_type + ":" + encoded_value)
        bind_line = ",".join(bind_pairs)
        bind_json = json.dumps(ordered_binds, ensure_ascii=False, separators=(",", ":"))
        if len(bind_line.encode("ascii")) > 64 * 1024 or len(bind_json.encode("utf-8")) > 64 * 1024:
            return {"ok": False, "status": 400, "error": "Bind values too large"}
        query_b64 = base64.b64encode(prepared_query.encode("utf-8")).decode("ascii")
        stdin = "\n".join([mode, str(jdbc_url or ""), str(user or ""), str(password or ""), query_b64, str(limit), str(driver_class or ""), bind_line]) + "\n"
        try:
            run = subprocess.run([runtime["java"], "-Dfile.encoding=UTF-8", "-cp", cp, "QueryHelper"], input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=PREVIEW_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired: return {"ok": False, "error": "database query timed out", "runtime": runtime}
        except OSError as exc: return {"ok": False, "error": "database runtime could not start: %s" % exc, "runtime": runtime}
        if run.returncode != 0:
            info = classify_helper_error(run.stderr, password)
            net = tcp_preflight(jdbc_url, 3.0)
            if net.get("ok") is False:
                return {"ok": False, "error": "database host unreachable: " + net["detail"], "errorCode": net.get("code"), "hint": "Run the Studio on a computer on the same network as the database.", "runtime": runtime}
            failure = {"ok": False, "error": "database operation failed" + (": " + info["detail"] if info.get("detail") else ""), "runtime": runtime}
            for key in ("oraCode", "meaning", "hint"):
                if info.get(key) is not None: failure[key] = info[key]
            return failure
        try: payload = json.loads(run.stdout or "{}")
        except json.JSONDecodeError as exc:
            raw_out = run.stdout or ""
            reason = "%s at pos %d" % (exc.msg, exc.pos)
            if raw_out and not raw_out.lstrip().startswith("{"):
                reason += "; stdout did not start with '{' (first byte 0x%02x)" % ord(raw_out[0])
            return {"ok": False, "error": "database helper returned invalid metadata (%s)" % reason, "runtime": runtime}
        payload.update({"ok": True, "runtime": runtime})
        return payload


def _load_local_db_config(work_dir: str, args=None) -> dict:
    """Load DB defaults from gitignored db_config.local.json, env vars, then CLI flags."""
    config = {
        "jdbcUrl": "jdbc:oracle:thin:@192.168.1.60:1521:jwebdb",
        "username": "HMIS",
        "password": "",
        "driverJar": r"C:\ojdbc7.jar",
        "driverClass": "oracle.jdbc.driver.OracleDriver",
        "autoConnect": True,
    }
    local_path = Path(work_dir).resolve() / "db_config.local.json"
    if local_path.is_file():
        try:
            stored = json.loads(local_path.read_text(encoding="utf-8"))
            if isinstance(stored, dict):
                for key in ("jdbcUrl", "username", "password", "driverJar", "driverClass"):
                    if isinstance(stored.get(key), str):
                        config[key] = stored[key]
                if "autoConnect" in stored:
                    config["autoConnect"] = bool(stored.get("autoConnect"))
        except (OSError, ValueError, TypeError):
            pass
    env_map = {
        "HMIS_JDBC_URL": "jdbcUrl",
        "HMIS_DB_USER": "username",
        "HMIS_DB_PASSWORD": "password",
        "HMIS_DB_DRIVER_JAR": "driverJar",
        "HMIS_DB_DRIVER_CLASS": "driverClass",
    }
    for env_key, cfg_key in env_map.items():
        if os.environ.get(env_key):
            config[cfg_key] = os.environ[env_key]
    if args is not None:
        if getattr(args, "jdbc_url", ""):
            config["jdbcUrl"] = args.jdbc_url
        if getattr(args, "db_user", ""):
            config["username"] = args.db_user
        if getattr(args, "driver_jar", ""):
            config["driverJar"] = args.driver_jar
        if getattr(args, "driver_class", ""):
            config["driverClass"] = args.driver_class
        if getattr(args, "no_auto_db", False):
            config["autoConnect"] = False
    return config


def _resolve_db_request_credentials(data: dict, server, local_peer: bool) -> dict:
    """Fill omitted DB fields from in-memory startup config only for loopback callers."""
    stored = getattr(server, "db_config", None) if local_peer else None
    stored = stored if isinstance(stored, dict) else {}
    return {
        "jdbcUrl": str(data.get("jdbcUrl") or stored.get("jdbcUrl") or "").strip(),
        "username": str(data.get("username", data.get("user", "")) or stored.get("username") or "").strip(),
        "password": str(data.get("password") if data.get("password") else (stored.get("password") or "")),
        "driverJar": str(data.get("driverJar") or stored.get("driverJar") or "").strip(),
        "driverClass": str(data.get("driverClass") or stored.get("driverClass") or "").strip(),
    }


def _public_db_status(server) -> dict:
    """Return DB connection and cached-catalog status without ever exposing secrets."""
    work_dir = getattr(server, "work_dir", WORK_DIR_OVERRIDE)
    cfg = getattr(server, "db_config", None) or {}
    state = dict(getattr(server, "db_status", None) or {})
    state.setdefault("autoConnect", bool(cfg.get("autoConnect", False)))
    state.setdefault("connected", False)
    state.setdefault("lastError", "")
    state.setdefault("hint", "")
    state.setdefault("oraCode", None)
    state["jdbcUrl"] = str(cfg.get("jdbcUrl") or "")
    state["username"] = str(cfg.get("username") or "")
    state["driverJar"] = str(cfg.get("driverJar") or "")
    state["driverClass"] = str(cfg.get("driverClass") or "")
    state["hasSessionPassword"] = bool(cfg.get("password"))
    state["catalog"] = catalog_status(work_dir)
    rel_path = relationships_cache_path(work_dir)
    state["relationships"] = {
        "cached": rel_path.is_file(),
        "path": str(rel_path),
        "relationshipCount": len(load_oracle_relationships(work_dir)) if rel_path.is_file() else 0,
    }
    return state


def _fetch_oracle_relationships_single_session(jdbc_url: str, user: str, password: str, driver_jar="", driver_class="", jasper_home="", allow_external_driver_jar=True, max_rows=60000) -> dict:
    """Fetch all USER_CONSTRAINTS foreign-key relationships over one read-only JDBC session."""
    if not any(str(jdbc_url or "").lower().startswith(prefix.lower()) for prefix in ALLOWED_JDBC_PREFIXES):
        return {"ok": False, "status": 400, "error": "JDBC URL is not allowed."}
    runtime = detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE)
    if not runtime.get("available"):
        return {"ok": False, "error": "runtime unavailable: Java and a JasperReports runtime are required.", "runtime": runtime}
    jars = _allowed_jdbc_jars(jasper_home)
    if driver_jar:
        requested = Path(driver_jar).expanduser()
        if requested.is_absolute() and allow_external_driver_jar and requested.suffix.lower() == ".jar" and requested.is_file():
            jars = [str(requested.resolve())]
        else:
            exact = [x for x in jars if Path(x).resolve() == requested.resolve()]
            jars = exact or [x for x in jars if Path(x).name == requested.name]
    if not jars:
        return {"ok": False, "error": "runtime unavailable: allowlisted JDBC driver JAR not found.", "runtime": runtime}
    limit = max(1, min(int(max_rows or 60000), 60000))
    with tempfile.TemporaryDirectory() as td:
        compiled = _compile_java_helper(QUERY_HELPER_JAVA, "QueryHelper", runtime, td)
        if not compiled.get("ok"):
            return {"ok": False, "error": compiled.get("error", "runtime unavailable"), "runtime": runtime}
        helper_classpath = compiled.get("classpath") or os.pathsep.join(
            [td, runtime.get("classpath") or _build_jasper_classpath(runtime.get("jars", []))]
        )
        cp = os.pathsep.join([helper_classpath] + jars)
        query_b64 = base64.b64encode(b"SELECT 1 FROM DUAL").decode("ascii")
        stdin = "\n".join(["dump-relationships", str(jdbc_url or ""), str(user or ""), str(password or ""), query_b64, str(limit), str(driver_class or ""), ""]) + "\n"
        try:
            run = subprocess.run([runtime["java"], "-Dfile.encoding=UTF-8", "-cp", cp, "QueryHelper"], input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "Oracle relationships fetch timed out", "runtime": runtime}
        except OSError as exc:
            return {"ok": False, "error": "database runtime could not start: %s" % exc, "runtime": runtime}
        if run.returncode != 0:
            info = classify_helper_error(run.stderr, password)
            failure = {"ok": False, "error": "database operation failed" + (": " + info["detail"] if info.get("detail") else ""), "runtime": runtime}
            for key in ("oraCode", "meaning", "hint"):
                if info.get(key) is not None:
                    failure[key] = info[key]
            return failure
        try:
            payload = json.loads(run.stdout or "{}")
        except json.JSONDecodeError as exc:
            return {"ok": False, "error": "database helper returned invalid relationship metadata (%s at pos %d)" % (exc.msg, exc.pos), "runtime": runtime}
    raw_rows = payload.get("rows")
    if not isinstance(raw_rows, list):
        return {"ok": False, "status": 502, "error": "Oracle relationships helper returned an invalid row list."}
    return {"ok": True, "rows": raw_rows, "relationshipCount": len(raw_rows)}


def _parse_db_schemas(raw) -> list:
    """Parse a comma-separated string or list of Oracle schema names."""
    if not raw:
        return []
    items = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
    out = []
    for item in items:
        val = str(item or "").strip().upper()
        if val and val not in out:
            out.append(val)
    return out


def _fetch_oracle_catalog_single_session(jdbc_url: str, user: str, password: str, driver_jar="", driver_class="", jasper_home="", allow_external_driver_jar=True, max_rows=60000) -> dict:
    """Fetch all USER_TAB_COLUMNS metadata over one read-only JDBC session (fast path)."""
    if not any(str(jdbc_url or "").lower().startswith(prefix.lower()) for prefix in ALLOWED_JDBC_PREFIXES):
        return {"ok": False, "status": 400, "error": "JDBC URL is not allowed."}
    runtime = detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE)
    if not runtime.get("available"):
        return {"ok": False, "error": "runtime unavailable: Java and a JasperReports runtime are required.", "runtime": runtime}
    jars = _allowed_jdbc_jars(jasper_home)
    if driver_jar:
        requested = Path(driver_jar).expanduser()
        if requested.is_absolute() and allow_external_driver_jar and requested.suffix.lower() == ".jar" and requested.is_file():
            jars = [str(requested.resolve())]
        else:
            exact = [x for x in jars if Path(x).resolve() == requested.resolve()]
            jars = exact or [x for x in jars if Path(x).name == requested.name]
    if not jars:
        return {"ok": False, "error": "runtime unavailable: allowlisted JDBC driver JAR not found.", "runtime": runtime}
    limit = max(1, min(int(max_rows or 60000), 60000))
    with tempfile.TemporaryDirectory() as td:
        compiled = _compile_java_helper(QUERY_HELPER_JAVA, "QueryHelper", runtime, td)
        if not compiled.get("ok"):
            return {"ok": False, "error": compiled.get("error", "runtime unavailable"), "runtime": runtime}
        helper_classpath = compiled.get("classpath") or os.pathsep.join(
            [td, runtime.get("classpath") or _build_jasper_classpath(runtime.get("jars", []))]
        )
        cp = os.pathsep.join([helper_classpath] + jars)
        query_b64 = base64.b64encode(b"SELECT 1 FROM DUAL").decode("ascii")
        stdin = "\n".join(["dump-catalog", str(jdbc_url or ""), str(user or ""), str(password or ""), query_b64, str(limit), str(driver_class or ""), ""]) + "\n"
        try:
            run = subprocess.run([runtime["java"], "-Dfile.encoding=UTF-8", "-cp", cp, "QueryHelper"], input=stdin, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        except subprocess.TimeoutExpired:
            return {"ok": False, "error": "Oracle catalog fetch timed out", "runtime": runtime}
        except OSError as exc:
            return {"ok": False, "error": "database runtime could not start: %s" % exc, "runtime": runtime}
        if run.returncode != 0:
            info = classify_helper_error(run.stderr, password)
            failure = {"ok": False, "error": "database operation failed" + (": " + info["detail"] if info.get("detail") else ""), "runtime": runtime}
            for key in ("oraCode", "meaning", "hint"):
                if info.get(key) is not None:
                    failure[key] = info[key]
            return failure
        if len((run.stdout or "").encode("utf-8")) > 32 * 1024 * 1024:
            return {"ok": False, "status": 413, "error": "Oracle schema metadata exceeds the safe catalog payload size; no partial catalog was imported."}
        try:
            payload = json.loads(run.stdout or "{}")
        except json.JSONDecodeError as exc:
            raw_out = run.stdout or ""
            reason = "%s at pos %d" % (exc.msg, exc.pos)
            if raw_out and not raw_out.lstrip().startswith("{"):
                reason += "; stdout did not start with '{' (first byte 0x%02x)" % ord(raw_out[0])
            return {"ok": False, "error": "database helper returned invalid metadata (%s)" % reason, "runtime": runtime}
    raw_rows = payload.get("rows")
    if not isinstance(raw_rows, list):
        return {"ok": False, "status": 502, "error": "Oracle catalog helper returned an invalid row list."}
    if len(raw_rows) > limit:
        return {"ok": False, "status": 413, "error": "Oracle schema exceeds the %s-column safety limit; no partial catalog was imported." % format(limit, ",")}
    from hmis_jrxml_studio.rag.oracle_catalog import _invalid_identifier_examples, _is_recycle_bin_table, _normalize_metadata_row
    filtered = [row for row in raw_rows if not (isinstance(row, dict) and _is_recycle_bin_table(row.get("TABLE_NAME")))]
    normalized = [item for item in (_normalize_metadata_row(row) for row in filtered) if item]
    if len(normalized) != len(filtered):
        examples = _invalid_identifier_examples(filtered)
        return {
            "ok": False,
            "status": 422,
            "error": "Oracle metadata included a table or column name outside the RAG SQL identifier rules; no partial catalog was imported. Examples: " + examples,
        }
    return {
        "ok": True,
        "rows": normalized,
        "rowCount": len(normalized),
        "pageCount": 1,
        "pageSize": len(normalized),
        "complete": True,
    }


def _startup_db_connect_and_cache_catalog(server, args=None) -> dict:
    """Connect to local Oracle once on startup and persist its schema catalog once."""
    work_dir = getattr(server, "work_dir", WORK_DIR_OVERRIDE)
    db_config = _load_local_db_config(work_dir, args)
    server.db_config = db_config
    status = {
        "autoConnect": bool(db_config.get("autoConnect")),
        "connected": False,
        "lastError": "",
        "hint": "",
        "oraCode": None,
    }
    server.db_status = status

    cached = catalog_status(work_dir)
    csv_path = catalog_cache_path(work_dir)
    if cached.get("cached") and not csv_path.is_file() and cached.get("format") == "json.gz":
        legacy = load_oracle_catalog(work_dir)
        if legacy and legacy.get("tables"):
            saved = save_oracle_catalog(
                work_dir,
                catalog_payload_to_rows(legacy),
                jdbc_url=legacy.get("jdbcUrl", ""),
                source=legacy.get("source", "oracle-user-catalog"),
            )
            cached = saved
            print(
                "[OK] Migrated legacy Oracle catalog to CSV: %d tables / %d columns -> %s"
                % (saved["tableCount"], saved["columnCount"], saved["path"])
            )
    if cached.get("cached") and csv_path.is_file():
        invalidate_builtin_catalog_cache()
        print(
            "[OK] Loaded cached Oracle catalog: %d tables / %d columns (%s). Schema will not be re-fetched."
            % (cached["tableCount"], cached["columnCount"], csv_path.name)
        )

    db_allowed = (
        is_loopback_bind(server)
        or bool(getattr(server, "https_enabled", False))
        or bool(getattr(server, "allow_db_over_lan", False))
    )
    if getattr(server, "read_only", False) or not db_allowed or not db_config.get("autoConnect"):
        return _public_db_status(server)
    if not db_config.get("password"):
        if not csv_path.is_file():
            if sys.stdin and sys.stdin.isatty():
                import getpass
                print("[INFO] %s not found; prompting once for Oracle password to create it." % csv_path)
                try:
                    entered = getpass.getpass("Oracle password for %s (%s) [Enter to skip]: " % (db_config["username"], db_config["jdbcUrl"]))
                except (EOFError, KeyboardInterrupt):
                    entered = ""
                if entered:
                    db_config["password"] = entered
            else:
                print(
                    "[INFO] %s not found. Set HMIS_DB_PASSWORD or create studio_data/db_config.local.json "
                    "(see db_config.local.json.example) to fetch tables and columns automatically."
                    % csv_path
                )
        if not db_config.get("password"):
            status["lastError"] = "No startup database password configured."
            return _public_db_status(server)

    driver_jar = db_config.get("driverJar") or ""
    if not driver_jar or not Path(driver_jar).is_file():
        candidates = _allowed_jdbc_jars(getattr(server, "jasper_home_override", ""))
        if not candidates:
            from hmis_jrxml_studio.db_diagnostics import find_driver_jars
            candidates = find_driver_jars([getattr(server, "jasper_home_override", "")])
        if candidates:
            driver_jar = candidates[0]
            db_config["driverJar"] = driver_jar

    probe = query_database(
        "introspect",
        db_config["jdbcUrl"],
        db_config["username"],
        db_config["password"],
        "SELECT 1 AS CONNECTION_TEST FROM DUAL",
        1,
        driver_jar,
        db_config["driverClass"],
        getattr(server, "jasper_home_override", ""),
        allow_external_driver_jar=True,
    )
    if not probe.get("ok"):
        status["connected"] = False
        status["lastError"] = str(probe.get("error") or "Oracle connection failed.")
        status["hint"] = str(probe.get("hint") or "")
        status["oraCode"] = probe.get("oraCode")
        print("[WARN] Automatic Oracle connection failed: %s" % status["lastError"])
        if status["hint"]:
            print("       -> %s" % status["hint"])
        return _public_db_status(server)

    status["connected"] = True
    print("[OK] Connected to Oracle database (%s as %s)." % (db_config["jdbcUrl"], db_config["username"]))

    refresh = bool(getattr(args, "refresh_db_catalog", False)) if args is not None else False
    db_schemas = _parse_db_schemas(getattr(args, "db_schemas", "")) if args is not None else []
    server.db_schemas = list(db_schemas)
    if not csv_path.is_file() or refresh:
        if db_schemas:
            print("[INFO] %s not found (or refresh requested); fetching Oracle tables and columns for schemas %s..." % (csv_path.name, ", ".join(db_schemas)))
            def _read_startup_page(_offset, page_size, sql, binds):
                return query_database(
                    "sample-rows", db_config["jdbcUrl"],
                    db_config["username"], db_config["password"],
                    sql, page_size, driver_jar, db_config["driverClass"],
                    getattr(server, "jasper_home_override", ""), binds,
                    allow_external_driver_jar=True,
                )
            try:
                fetched = fetch_oracle_catalog(_read_startup_page, schemas=db_schemas)
            except ValueError as exc:
                fetched = {"ok": False, "error": str(exc)}
        else:
            print("[INFO] %s not found (or refresh requested); fetching Oracle tables and columns once over a single session..." % csv_path.name)
            fetched = _fetch_oracle_catalog_single_session(
                db_config["jdbcUrl"],
                db_config["username"],
                db_config["password"],
                driver_jar,
                db_config["driverClass"],
                getattr(server, "jasper_home_override", ""),
                allow_external_driver_jar=True,
            )
        if fetched.get("ok"):
            saved = save_oracle_catalog(work_dir, fetched["rows"], jdbc_url=db_config["jdbcUrl"])
            invalidate_builtin_catalog_cache()
            print(
                "[OK] Saved Oracle catalog: %d tables / %d columns -> %s"
                % (saved["tableCount"], saved["columnCount"], saved["path"])
            )
        else:
            status["lastError"] = str(fetched.get("error") or "Oracle catalog fetch failed.")
            print("[WARN] Could not cache Oracle catalog: %s" % status["lastError"])

    rel_path = relationships_cache_path(work_dir)
    if not rel_path.is_file() or refresh:
        print("[INFO] %s not found (or refresh requested); fetching Oracle foreign-key relationships once..." % rel_path.name)
        rel_fetched = _fetch_oracle_relationships_single_session(
            db_config["jdbcUrl"],
            db_config["username"],
            db_config["password"],
            driver_jar,
            db_config["driverClass"],
            getattr(server, "jasper_home_override", ""),
            allow_external_driver_jar=True,
        )
        if rel_fetched.get("ok"):
            rel_saved = save_oracle_relationships(work_dir, rel_fetched["rows"])
            invalidate_builtin_catalog_cache()
            print(
                "[OK] Saved Oracle relationships: %d foreign keys -> %s"
                % (rel_saved["relationshipCount"], rel_saved["path"])
            )
        else:
            print("[WARN] Could not cache Oracle relationships: %s" % rel_fetched.get("error"))
    else:
        rel_count = len(load_oracle_relationships(work_dir))
        print("[OK] Loaded cached Oracle relationships: %d foreign keys (%s)." % (rel_count, rel_path.name))
    return _public_db_status(server)


def _rag_tokens(text: str) -> set:
    raw = re.findall(r"[A-Za-z0-9_\u0600-\u06FF]+", text or "")
    tokens = set()
    for value in raw:
        token = value.lower().strip("_")
        if len(token) < 2:
            continue
        tokens.add(token)
        # Make ordinary English prompts tolerant of plurals and common forms.
        for suffix in ("ing", "ers", "ies", "es", "s"):
            if token.endswith(suffix) and len(token) - len(suffix) >= 3:
                stem = token[:-len(suffix)]
                tokens.add(stem + "y" if suffix == "ies" else stem)
    return tokens


def _rag_normalize_identifier(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def retrieve_report_context(request_text: str, config: Optional[dict] = None, schema_rows: Optional[list] = None) -> list:
    """Retrieve table-aware catalog matches, retaining matcher compatibility."""
    records = build_catalog_index(schema_rows, config or {})
    return retrieve_catalog(request_text, records, load_synonyms())


def _is_doctor_income_by_department_request(request_text: str) -> bool:
    """Recognize the bundled starter-report use case in English or Arabic."""
    normalized = set(normalize_text(request_text))
    tokens = expand_tokens(normalized, load_synonyms())
    doctor_terms = {"doctor", "physician", "provider", "consultant", "clinician", "drcd", "drnm", "طبيب", "طباء", "اطباء"}
    department_terms = {"department", "dept", "dpcd", "dpnm", "قسم", "اداره", "عياده"}
    amount_terms = {"amount", "amt", "revenue", "income", "earning", "earnings", "مبلغ", "ايراد", "ايرادات", "دخل", "اجمالي"}
    return bool(tokens & (doctor_terms | {"doctor"}) and tokens & (department_terms | {"department"}) and tokens & (amount_terms | {"amount"}))


def rag_generate_report(request_text: str, config: Optional[dict] = None, schema_rows: Optional[list] = None) -> dict:
    """Create report configuration and review-only SQL using the offline planner."""
    return _rag_generate_report(request_text, config, schema_rows, None)


def _rag_fallback_config():
    fallback = copy.deepcopy(DEFAULT_CONFIG)
    fallback["reportName"] = "doctor_income_by_department_j"
    fallback["titleEn"] = "Doctor Income by Department"
    fallback["titleAr"] = "دخل الأطباء حسب القسم"
    return fallback


def _prepare_rag_state(request_text, config=None, schema_rows=None, glossary_terms=None, edited_plan=None, edited_sql=None, edit_request="", llm_settings=None, join_schema_rows=None):
    fallback = _rag_fallback_config()
    lint = lambda sql, groups=None, fields=None, parameters=None: lint_oracle_sql(sql, groups, fields, parameters)
    return prepare_rag_state(
        request_text, config, schema_rows, glossary_terms, EMPTY_CONFIG,
        edited_plan, edited_sql, edit_request,
        _is_doctor_income_by_department_request(request_text), fallback,
        lint, parse_oracle_sql, strip_sql_comments_and_literals, llm_settings,
        load_memory(WORK_DIR_OVERRIDE),
        join_catalog_rows=join_schema_rows,
    )


def _rag_profile_payload(state):
    records = state.get("records", [])
    # On very large schemas (e.g. 3,000+ Oracle tables), scope profiles and
    # pairwise join hints to the tables referenced by the plan/retrieved set so
    # responses stay fast and bounded instead of producing millions of pairs.
    if len(records) > 1000:
        plan = state.get("plan") or {}
        scoped_tables = {str(t).upper() for t in (plan.get("tables") or []) if t}
        for key in ("columns", "groups", "measures", "filters"):
            for item in plan.get(key) or []:
                if isinstance(item, dict) and item.get("table"):
                    scoped_tables.add(str(item["table"]).upper())
        for item in state.get("retrieved") or []:
            if isinstance(item, dict) and item.get("table"):
                scoped_tables.add(str(item["table"]).upper())
        scoped_records = [r for r in records if str(r.get("table", "")).upper() in scoped_tables]
    else:
        scoped_tables = None
        scoped_records = records
    profiles = resolve_table_profiles(scoped_records)
    hints = semantic_join_hints(scoped_records, target_tables=scoped_tables)
    join_notes = state.get("sql_draft", {}).get("joinNotes", [])
    conflicts = [
        {"table": table, "conflicts": list(profile.get("conflicts", [])), "severity": "warning"}
        for table, profile in profiles.items() if profile.get("conflicts")
    ]
    return {
        "profiles": profiles,
        "profileConflicts": conflicts,
        "semanticJoinHints": [{"table": a, "column": b, "referencedTable": c, "referencedColumn": d, "reason": e} for a, b, c, d, e in hints],
        "joinNotes": join_notes,
        "joinEvidence": [note for note in join_notes if any(token in note.lower() for token in ("foreign key", "semantic profile", "shared", "weak join", "no catalog join path"))],
    }


def _scope_schema_rows_to_pins(schema_rows, pinned_tables=None, pinned_columns=None):
    """Filter catalog rows to user-pinned tables/columns when supplied."""
    tables = {str(t or "").strip().upper() for t in (pinned_tables or []) if str(t or "").strip()}
    cols = []
    seen_cols = set()
    for item in (pinned_columns or []):
        if isinstance(item, dict):
            t = str(item.get("table") or "").strip().upper()
            c = str(item.get("column") or "").strip().upper()
        elif isinstance(item, str) and "." in item:
            t, c = item.split(".", 1)
            t, c = t.strip().upper(), c.strip().upper()
        else:
            continue
        if t and c and (t, c) not in seen_cols:
            seen_cols.add((t, c))
            cols.append((t, c))
            tables.add(t)
    if not tables:
        return list(schema_rows or []), []
    scoped = [
        r for r in (schema_rows or [])
        if isinstance(r, dict) and str(r.get("TABLE_NAME") or r.get("TABLE") or "").strip().upper() in tables
    ]
    return scoped, cols


def rag_plan_report(request_text, config=None, schema_rows=None, glossary_terms=None, edited_plan=None, edit_request="", llm_settings=None, join_schema_rows=None):
    """Return an offline report plan and SQL draft without building or saving JRXML."""
    state = _prepare_rag_state(request_text, config, schema_rows, glossary_terms, edited_plan, None, edit_request, llm_settings, join_schema_rows=join_schema_rows)
    return {
        "plan": state["plan"], "retrieved": state["retrieved"],
        "sqlFields": state["sql_draft"].get("fields", []),
        "lintFindings": state["lint_findings"], "generationNote": state["generation_note"],
        "hasSchema": state["has_schema"], "changes": state["changes"],
        **_rag_profile_payload(state),
    }


def _rag_generate_report(request_text, config=None, schema_rows=None, glossary_terms=None, edited_plan=None, edited_sql=None, edit_request="", llm_settings=None, join_schema_rows=None):
    state = _prepare_rag_state(request_text, config, schema_rows, glossary_terms, edited_plan, edited_sql, edit_request, llm_settings, join_schema_rows=join_schema_rows)
    base, records, retrieved, plan, sql_draft = (state[k] for k in ("base", "records", "retrieved", "plan", "sql_draft"))
    if state.get("sql_edit_error"):
        return {"config": base, "retrieved": retrieved, "jrxml": "", "audit": {"passed": True, "checks": [], "errors": 0, "warnings": 1}, "generationNote": state["generation_note"], "plan": plan, **_rag_profile_payload(state)}
    if state["fallback"]:
        fallback = state["fallback_config"]
        jrxml = build_jrxml(fallback)
        fallback_context = retrieve_report_context(request_text, fallback, schema_rows)
        return {"config": fallback, "retrieved": fallback_context, "jrxml": jrxml, "audit": audit_jrxml(jrxml), "generationNote": state["generation_note"], "plan": plan, **_rag_profile_payload(state)}
    if not plan.get("sql") or not sql_draft.get("fields"):
        note = state["generation_note"]
        return {"config": base, "retrieved": retrieved, "jrxml": "", "audit": {"passed": True, "checks": [], "errors": 0, "warnings": 1}, "generationNote": note, "plan": plan, **_rag_profile_payload(state)}
    base["reportName"] = "hmis_rag_report_j"
    base["titleEn"] = plan.get("title_en") or "Report"
    base["titleAr"] = plan.get("title_ar") or "تقرير"
    base["queryString"] = plan["sql"]
    base["sortedByEn"] = " > ".join(str(x.get("label_en") or x.get("column") or "") for x in plan.get("groups", []))
    base["sortedByAr"] = " > ".join(str(x.get("label_ar") or "") for x in plan.get("groups", []))
    base["groups"] = []
    base["filters"] = []
    config_columns = []
    config_fields = []
    for output in sql_draft["fields"]:
        source = next((x for x in records if x["table"] == output["table"] and x["column"] == output["column"]), {})
        group = next((x for x in plan.get("groups", []) if x.get("table") == output["table"] and x.get("column") == output["column"]), None)
        measure = next((x for x in plan.get("measures", []) if x.get("table") == output["table"] and (x.get("column") == output["column"] or x.get("aggregation") == "count" and x.get("column") == "*")), None)
        if measure:
            header_en = "Record Count" if measure.get("aggregation") == "count" else "Total " + str(source.get("column_comment_en") or output["column"]).strip()
            measure_plan = next((x for x in plan.get("columns", []) if x.get("table") == output["table"] and x.get("column") == output["column"]), {})
            header_ar = "عدد السجلات" if measure.get("aggregation") == "count" else measure_plan.get("header_ar", "")
            numeric = measure.get("aggregation") in ("sum", "avg", "count")
            java_class = "java.math.BigDecimal" if numeric else source.get("java_class") or guess_java_type(output["column"])
        elif group:
            header_en, header_ar = group.get("label_en", output["column"]), group.get("label_ar", "")
            numeric = False
            java_class = source.get("java_class") or guess_java_type(output["column"])
        else:
            colplan = next((x for x in plan.get("columns", []) if x.get("table") == output["table"] and x.get("column") == output["column"]), {})
            header_en, header_ar = colplan.get("header_en") or output["column"], colplan.get("header_ar", "")
            numeric = False
            java_class = source.get("java_class") or guess_java_type(output["column"])
        field_name = output["field"]
        config_fields.append({"name": field_name, "class": java_class or "java.lang.String"})
        column = {"field": field_name, "headerEn": header_en or field_name, "headerAr": header_ar, "width": 95, "format": "number" if numeric else "text", "isNumeric": bool(numeric)}
        if numeric and any(x in field_name.upper() for x in ("AMT", "AMOUNT", "REVENUE", "TOTAL")):
            column["format"] = "money"
        config_columns.append(column)
    for index, group in enumerate(plan.get("groups", []), 1):
        matched = next((x for x in sql_draft["fields"] if x["table"] == group.get("table") and x["column"] == group.get("column")), None)
        if matched:
            base["groups"].append({"name": "GRP_%d" % index, "codeField": matched["field"], "nameFieldEn": matched["field"], "nameFieldAr": matched["field"], "labelEn": group.get("label_en") or matched["field"], "labelAr": group.get("label_ar", ""), "showCode": False})
    params = []
    seen_params = set()
    for existing in base.get("parameters", []) or []:
        if not isinstance(existing, dict) or not existing.get("name"):
            continue
        item = copy.deepcopy(existing)
        item["name"] = str(item["name"]).lower()
        if item["name"] not in seen_params:
            seen_params.add(item["name"])
            params.append(item)
    for standard in ({"name": "lang", "class": "java.lang.String", "defaultValueExpression": '"L"'}, {"name": "hscd", "class": "java.lang.String", "defaultValueExpression": '"01"'}):
        if standard["name"] not in seen_params:
            seen_params.add(standard["name"])
            params.append(standard)
    for item in plan.get("filters", []):
        name = str(item.get("parameter", "")).lower()
        if name and name not in seen_params:
            seen_params.add(name)
            params.append({"name": name, "class": "java.util.Date" if name in ("from_date", "to_date") else "java.lang.String"})
        name2 = str(item.get("parameter_to", "")).lower()
        if name2 and name2 not in seen_params:
            seen_params.add(name2)
            params.append({"name": name2, "class": "java.util.Date"})
        if item.get("parameter") != "hscd":
            base["filters"].append({"parameter": name, "labelEn": item.get("label_en", "Filter"), "labelAr": item.get("label_ar", "")})
    base["parameters"] = params
    base["fields"] = config_fields
    base["columns"] = config_columns
    base["isEmpty"] = False
    jrxml = build_jrxml(base)
    audit = audit_jrxml(jrxml)
    generation_note = sql_draft.get("confidence", "Review the SQL before use.")
    if plan.get("warnings"):
        generation_note += " " + " ".join(dict.fromkeys(plan["warnings"]))
    return {"config": base, "retrieved": retrieved, "jrxml": jrxml, "audit": audit, "generationNote": generation_note, "plan": plan, **_rag_profile_payload(state)}

def batch_migrate(input_dir: str, output_dir: str, params_sheet: str = "", lint_sql: bool = False, options: Optional[dict] = None) -> dict:
    os.makedirs(output_dir, exist_ok=True)
    options = options or {}
    dictionary = read_parameter_dictionary(params_sheet) if params_sheet else {}
    results = []
    for source in sorted(Path(input_dir).glob("*.jrxml")):
        try:
            raw = read_xml_text(source)
            parsed = parse_existing_jrxml(raw)
            config = {**copy.deepcopy(EMPTY_CONFIG), **parsed}
            config.pop("isEmpty", None)
            if options.get("archetype"):
                config = apply_archetype(options["archetype"], config.get("fields", []), config, matcher=retrieve_report_context)["config"]
            if dictionary:
                config = apply_parameter_dictionary(config, dictionary)
            if options.get("pagePreset"):
                config["pagePreset"] = options["pagePreset"]
            config = apply_page_preset(config)
            output = build_jrxml(config)
            fixes = []
            if options.get("queue"):
                fixed = apply_fixes(output)
                output = fixed["xml"]
                fixes = fixed.get("applied", [])
            target_name = (
                source.stem if source.stem.endswith("_j") else source.stem + "_j"
            )
            target = Path(output_dir) / f"{target_name}.jrxml"
            write_xml_utf8(target, output)
            excel_target = None
            if options.get("excelFriendly"):
                excel_target = target.with_name(target.stem + "_x.jrxml")
                write_xml_utf8(excel_target, excel_friendly_jrxml(output))
            results.append(
                {
                    "source": str(source),
                    "output": str(target),
                    "status": "ok",
                    "fixes": fixes,
                    "excelOutput": str(excel_target) if excel_target else None,
                    "audit": audit_jrxml(output),
                    "diff": structural_diff(raw, output),
                    "lintFindings": lint_oracle_sql(config.get("queryString", ""), config.get("groups"), config.get("fields"), config.get("parameters")) if lint_sql else [],
                }
            )
        except Exception as exc:
            results.append(
                {"source": str(source), "status": "error", "error": str(exc)}
            )
    report = {"inputDir": input_dir, "outputDir": output_dir, "files": results}
    Path(output_dir, "migration_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def process_report_item(item, runtime_home=""):
    """Shared worker used by web and batch queues."""
    report = item.get("report", {})
    config = report.get("config") if isinstance(report.get("config"), dict) else {}
    source_xml = report.get("sourceJrxml", "")
    try:
        if not config and source_xml:
            config = {**copy.deepcopy(EMPTY_CONFIG), **parse_existing_jrxml(source_xml)}
        if not config or not config.get("fields"):
            return {"status": "failed", "stage": "parsed", "message": "No report fields were supplied", "stages": []}
        config = apply_page_preset(config)
        generated = build_jrxml(config)
        fixed = apply_fixes(generated)
        generated = fixed["xml"]
        audit = audit_jrxml(generated, target_jasper_version=config.get("targetJasperVersion", "auto"))
        _add_config_audit_warnings(audit, config)
        runtime = detect_jasper_runtime(runtime_home or "")
        compile_message = "Compilation skipped: runtime unavailable"
        compiled_data = ""
        if runtime.get("available"):
            result = compile_jrxml_to_jasper(generated, runtime_home or "", config.get("targetJasperVersion", "auto"))
            if result.get("ok"):
                compiled_data = result.get("jasperBase64", "")
                compile_message = "Compiled"
            else:
                return {"status": "failed", "stage": "compiled", "message": "Compilation failed", "audit": audit, "jrxml": generated, "fixes": fixed.get("applied", [])}
        return {"status": "compiled", "message": "Ready for delivery", "jrxml": generated, "jasperBase64": compiled_data,
                "audit": audit, "diff": structural_diff(source_xml, generated) if source_xml else None,
                "fixes": fixed.get("applied", []), "stages": [("generated", "Generated"), ("audited", "Audited"), ("compiled", compile_message)]}
    except Exception:
        LOGGER.exception("Queued report processing failed")
        return {"status": "failed", "stage": "processing", "message": "Report processing failed", "stages": []}


def _add_config_audit_warnings(audit, config):
    """Attach opt-in feature warnings to a generated report audit."""
    if not isinstance(audit, dict):
        return audit
    warnings = []
    for chart in config.get("charts", []) or []:
        chart_type = str(chart.get("type", "bar")).lower()
        if chart_type == "pie":
            warnings.append({"name": "Pie chart unsupported", "ruleId": "CHART_PIE_UNSUPPORTED", "severity": "warning", "passed": False, "detail": "Pie charts are not emitted because compatible JasperReports 6.x XML is unavailable."})
        elif chart_type == "bar":
            warnings.append({"name": "Bar chart not rendered", "ruleId": "CHART_BAR_UNIMPLEMENTED", "severity": "warning", "passed": False, "detail": "The bar chart row is configured but no chart output was generated."})
    if config.get("useFragments"):
        package_dir = Path(__file__).parent / "hmis_jrxml_studio" / "fragments"
        work_dir = Path(WORK_DIR_OVERRIDE).resolve()
        user_dir = (work_dir / "fragments").resolve()
        if work_dir not in user_dir.parents:
            raise ValueError("Fragment directory must stay within --work-dir")
        rejected = load_fragment_overrides(package_dir, True, config, user_dir).get("rejected", [])
        if rejected:
            detail = "; ".join("%s/%s: %s" % (item.get("fragment", ""), item.get("elementKey", "*"), item.get("ruleId", "FRAGMENT_SCHEMA")) for item in rejected)
            warnings.append({"name": "Fragment override rejected", "ruleId": "FRAGMENT_OVERRIDE_REJECTED", "severity": "warning", "passed": False, "detail": detail})
    audit.setdefault("checks", []).extend(warnings)
    audit["warnings"] = int(audit.get("warnings", 0)) + len(warnings)
    return audit


def batch_queue_migrate(input_dir, output_dir, params_sheet="", lint_sql=False, options=None, runtime_home="", delivery_timeout=0):
    """Run batch reports through ReportQueue and serialize its final state."""
    options = options or {}
    dictionary = read_parameter_dictionary(params_sheet) if params_sheet else {}
    queued = []
    for source in sorted(Path(input_dir).glob("*.jrxml")):
        try:
            raw = read_xml_text(source)
            parsed = parse_existing_jrxml(raw)
            config = {**copy.deepcopy(EMPTY_CONFIG), **parsed}
            config.pop("isEmpty", None)
            if options.get("archetype"):
                config = apply_archetype(options["archetype"], config.get("fields", []), config, matcher=retrieve_report_context)["config"]
            if dictionary:
                config = apply_parameter_dictionary(config, dictionary)
            if options.get("pagePreset"):
                config["pagePreset"] = options["pagePreset"]
            config = apply_page_preset(config)
            queued.append({"name": source.stem, "config": config, "sourceJrxml": raw, "source": str(source), "lintSql": bool(lint_sql), "excelFriendly": bool(options.get("excelFriendly"))})
        except Exception as exc:
            queued.append({"name": source.stem, "config": {}, "sourceJrxml": "", "source": str(source), "preError": str(exc)})
    def processor(item):
        if item.get("report", {}).get("preError"):
            return {"status": "failed", "stage": "parsed", "message": "Input report could not be parsed", "stages": []}
        result = process_report_item(item, runtime_home)
        source = item.get("report", {})
        if result.get("status") != "failed" and source.get("lintSql"):
            result["lintFindings"] = lint_oracle_sql(source.get("config", {}).get("queryString", ""), source.get("config", {}).get("groups"), source.get("config", {}).get("fields"), source.get("config", {}).get("parameters"))
        return result
    queue = ReportQueue(processor, delivery_mode="auto", delivery_timeout=delivery_timeout, max_items=max(200, len(queued) or 1))
    queue.add(queued, delivery_mode="auto")
    while True:
        final = queue.status(full=True)
        if len(final) == len(queued) and all(x.get("status") in ("delivered", "failed") for x in final):
            break
        time.sleep(0.025)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    for item in final:
        report = item.get("report", {})
        audit = item.get("audit") if isinstance(item.get("audit"), dict) else {}
        output_path = ""
        if item.get("status") == "delivered" and item.get("jrxml"):
            output_path = str(output / (safe_name(item.get("name", "report")) + ".jrxml"))
            write_xml_utf8(output_path, item["jrxml"])
            if report.get("excelFriendly"):
                write_xml_utf8(Path(output_path).with_name(Path(output_path).stem + "_x.jrxml"), excel_friendly_jrxml(item["jrxml"]))
        rows.append({"source": report.get("source", item.get("name", "")), "output": output_path or None, "status": "ok" if item.get("status") == "delivered" else "error", "queueStatus": item.get("status"), "error": item.get("message") if item.get("status") != "delivered" else None, "audit": audit, "fixes": item.get("fixes", []), "diff": item.get("diff"), "lintFindings": report.get("lintFindings", [])})
    report = {"inputDir": str(input_dir), "outputDir": str(output_dir), "files": rows, "queue": queue.status(full=True)}
    (output / "migration_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    html_rows = []
    for row in rows:
        html_rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (xml_escape(Path(row.get("source", "")).name), row.get("status"), row.get("audit", {}).get("errors", "-"), row.get("audit", {}).get("warnings", "-"), xml_escape(", ".join(row.get("fixes", [])) or "none")))
    (output / "queue_report.html").write_text("<!doctype html><meta charset='utf-8'><title>Queue report</title><h1>Batch queue report</h1><table border='1'><thead><tr><th>Report</th><th>Status</th><th>Errors</th><th>Warnings</th><th>Fixes</th></tr></thead><tbody>%s</tbody></table>" % "".join(html_rows), encoding="utf-8")
    return report


# ==============================================================================
# 2. ORACLE SQL & EXISTING JRXML PARSERS
# ==============================================================================
def parse_oracle_sql(sql_text: str) -> dict:
    """Parse top-level SQL clauses without being confused by comments, strings, or subqueries."""
    original = sql_text
    clean = strip_sql_comments_and_literals(original)
    notes=[]; params=[]; seen=set()
    for raw in re.findall(r"\$P!?\{([A-Za-z0-9_]+)\}", original):
        norm=canonical_parameter_name(raw)
        if norm != raw: notes.append(f"Renamed parameter {raw} to {norm}.")
        if norm in seen: continue
        seen.add(norm); cls=guess_parameter_java_type(norm)
        default='new java.util.Date()' if cls=="java.util.Date" else ('"L"' if norm=="lang" else ('"01"' if norm=="hscd" else '"%"'))
        params.append({"name":norm,"class":cls,"defaultValueExpression":default})
    for req,default in (("hscd",'"01"'),("lang",'"L"')):
        if req not in seen: params.insert(0,{"name":req,"class":"java.lang.String","defaultValueExpression":default}); seen.add(req)
    sel=find_top_level_keyword(clean,"SELECT"); frm=find_top_level_keyword(clean,"FROM",sel+6) if sel>=0 else -1
    fields=[]; order=[]
    if sel>=0 and frm>sel:
        body=original[sel+6:frm]
        for idx,expr in enumerate(split_top_level(body),1):
            alias=re.search(r"\bAS\s+[\"]?([A-Za-z_][A-Za-z0-9_$#]*)[\"]?\s*$",expr,re.I)
            if not alias: alias=re.search(r"\)\s+[\"]?([A-Za-z_][A-Za-z0-9_$#]*)[\"]?\s*$",expr,re.I)
            plain=re.fullmatch(r"\s*[\"]?[A-Za-z_][A-Za-z0-9_$#]*[\"]?(?:\s*\.\s*[\"]?[A-Za-z_][A-Za-z0-9_$#]*[\"]?)*\s*",expr)
            name=alias.group(1) if alias else (re.sub(r"[\"]","",expr.strip().split(".")[-1]) if plain else f"COL_{idx}")
            fields.append({"name":name,"class":guess_java_type(name)})
    opos=find_top_level_keyword(clean,"ORDER BY")
    if opos>=0:
        end=len(original);
        order_match=re.search(r"ORDER\s+BY",clean[opos:],re.I)
        order_clean_body=clean[opos+len(order_match.group(0)):end] if order_match else ""
        for item in split_top_level(order_clean_body):
            tok=re.sub(r"\b(ASC|DESC|NULLS\s+FIRST|NULLS\s+LAST)\b","",item,flags=re.I).strip().rstrip(";").strip()
            if re.fullmatch(r"\d+",tok):
                position=int(tok)
                if 1 <= position <= len(fields): order.append(fields[position-1]["name"])
            elif re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$#]*(?:\.[A-Za-z_][A-Za-z0-9_$#]*)?",tok): order.append(tok.split(".")[-1])
    return {"queryString":original,"parameters":params,"fields":fields,"orderBy":order,"filters":filters_from_parameters(params,fields),"columns":columns_from_fields(fields),"groups":groups_from_order(order,fields),"changeNotes":notes}


def _literal_jrxml_text(expression: str) -> str:
    """Decode text only when a JRXML expression is a single Java string literal."""
    if not expression:
        return ""
    match = re.fullmatch(r'\s*"((?:\\.|[^"\\])*)"\s*', expression, re.S)
    if not match:
        return ""
    value = re.sub(
        r"\\u([0-9a-fA-F]{4})",
        lambda found: chr(int(found.group(1), 16)),
        match.group(1),
    )
    escapes = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f"}
    value = re.sub(r'\\([\\"nrtbf])', lambda found: escapes[found.group(1)], value)
    return html_unescape(value)


def parse_existing_jrxml(xml_text: str) -> dict:
    """
    Parses an existing .jrxml file, preserving queryString, parameters, fields,
    and variables faithfully while normalizing HSCD/LANG to lowercase hscd/lang.
    """
    cleaned_xml = re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1)
    root = ET.fromstring(cleaned_xml)

    report_name = root.attrib.get("name", "hmis_report")
    if not report_name.endswith("_j"):
        report_name = f"{report_name}_j"

    page_width = int(root.attrib.get("pageWidth", 595))
    page_height = int(root.attrib.get("pageHeight", 842))
    orientation = root.attrib.get(
        "orientation", "Landscape" if page_width > page_height else "Portrait"
    )
    left_margin = int(root.attrib.get("leftMargin", 36))
    right_margin = int(root.attrib.get("rightMargin", 36))
    top_margin = int(root.attrib.get("topMargin", 28))
    bottom_margin = int(root.attrib.get("bottomMargin", 28))

    title_texts = []
    title_el = root.find("title")
    for section_name in ("title", "pageHeader"):
        section = root.find(section_name)
        if section is None:
            continue
        for st in section.iter("staticText"):
            t_node = st.find("text")
            if t_node is not None and t_node.text and t_node.text.strip():
                txt = html_unescape(t_node.text.strip())
                if txt.lower() not in ("summary", "الملخص"):
                    title_texts.append(txt)
        for text_field in section.iter("textField"):
            txt = _literal_jrxml_text(text_field.findtext("textFieldExpression") or "")
            if txt and txt.lower() not in ("summary", "الملخص"):
                title_texts.append(txt)

    logo_path = ""
    if title_el is not None:
        img_expr = title_el.find(".//imageExpression")
        if img_expr is not None and img_expr.text:
            logo_path = re.sub(r'\\(["\\])', r'\1', img_expr.text.strip().strip('"'))

    parse_warnings = []
    title_en = next(
        (html_unescape(t) for t in title_texts if not re.search(r"[\u0600-\u06FF]", t)),
        "",
    )
    title_ar = next(
        (html_unescape(t) for t in title_texts if re.search(r"[\u0600-\u06FF]", t)),
        "",
    )
    if not title_en:
        parse_warnings.append("English report title could not be recovered")
    if not title_ar:
        parse_warnings.append("Arabic report title could not be recovered")

    kpi_cells = {}
    if title_el is not None:
        for st in title_el.iter("staticText"):
            text_node = st.find("text")
            rep = st.find("reportElement")
            if text_node is None or not text_node.text or rep is None:
                continue
            text = html_unescape(text_node.text.strip())
            if not text:
                continue
            position = (int(rep.attrib.get("y", 0)), int(rep.attrib.get("x", 0)))
            target = "labelAr" if re.search(r"[\u0600-\u06FF]", text) else "labelEn"
            kpi_cells.setdefault(position, {})[target] = text

    parameters = []
    renamed_notes = []
    seen_params = set()
    for p_el in root.findall("parameter"):
        orig_name = p_el.attrib.get("name", "")
        norm_name = (
            orig_name.lower() if orig_name.lower() in ("lang", "hscd") else orig_name
        )
        if orig_name != norm_name:
            renamed_notes.append(
                f"Renamed parameter '{orig_name}' -> '{norm_name}' (Spec v9 lowercase rule)."
            )
        p_class = p_el.attrib.get("class", "java.lang.String")
        def_el = p_el.find("defaultValueExpression")
        def_expr = def_el.text.strip() if (def_el is not None and def_el.text) else None
        is_prompt = p_el.attrib.get("isForPrompting", "true")
        parameters.append(
            {
                "name": norm_name,
                "class": p_class,
                "isForPrompting": is_prompt,
                "defaultValueExpression": def_expr,
            }
        )
        seen_params.add(norm_name)

    for req_p, req_def in [("hscd", '"01"'), ("lang", '"L"')]:
        if req_p not in seen_params:
            parameters.insert(
                0,
                {
                    "name": req_p,
                    "class": "java.lang.String",
                    "isForPrompting": "true",
                    "defaultValueExpression": req_def,
                },
            )

    q_el = root.find("queryString")
    query_str = q_el.text if (q_el is not None and q_el.text is not None) else ""
    query_str = re.sub(
        r"\$P(!?)\{HSCD\}", r"$P\1{hscd}", query_str, flags=re.IGNORECASE
    )
    query_str = re.sub(
        r"\$P(!?)\{LANG\}", r"$P\1{lang}", query_str, flags=re.IGNORECASE
    )

    fields = []
    for f_el in root.findall("field"):
        fields.append(
            {
                "name": f_el.attrib.get("name", ""),
                "class": f_el.attrib.get("class", "java.lang.String"),
            }
        )

    variables = []
    for v_el in root.findall("variable"):
        expr_el = v_el.find("variableExpression")
        init_el = v_el.find("initialValueExpression")
        variables.append(
            {
                "name": v_el.attrib.get("name", ""),
                "class": v_el.attrib.get("class", "java.lang.String"),
                "calculation": v_el.attrib.get("calculation", "Nothing"),
                "resetType": v_el.attrib.get("resetType", "Report"),
                "resetGroup": v_el.attrib.get("resetGroup", ""),
                "expression": (
                    expr_el.text.strip()
                    if (expr_el is not None and expr_el.text)
                    else ""
                ),
                "initialValue": (
                    init_el.text.strip()
                    if (init_el is not None and init_el.text)
                    else ""
                ),
            }
        )

    groups = []
    for g_el in root.findall("group"):
        ge = g_el.find("groupExpression")
        g_expr = ge.text.strip() if (ge is not None and ge.text) else ""
        m_field = re.search(r"\$F\{([A-Za-z0-9_]+)\}", g_expr)
        code_field = m_field.group(1) if m_field else ""
        group = {
            "name": g_el.attrib.get("name", f"GRP_{len(groups)+1}"),
            "codeField": code_field,
            "nameFieldEn": code_field,
            "nameFieldAr": code_field,
            "labelEn": "",
            "labelAr": "",
            "countNounEn": "",
            "countNounAr": "",
            "showCode": True,
        }
        for tf in g_el.findall(".//groupHeader//textField"):
            expression = tf.findtext("textFieldExpression") or ""
            if not expression.strip():
                continue
            refs = re.findall(r"\$F\{([A-Za-z0-9_]+)\}", expression)
            non_code_refs = [name for name in refs if name != code_field]
            if code_field and refs:
                group["showCode"] = code_field in refs
            if non_code_refs:
                is_arabic = bool(re.search(r"[\u0600-\u06FF]", expression))
                preferred = [name for name in non_code_refs if name.endswith("_A" if is_arabic else "_L")]
                target = "nameFieldAr" if is_arabic else "nameFieldEn"
                group[target] = (preferred or non_code_refs)[0 if preferred else -1]
            label_match = re.match(r'\s*"((?:\\.|[^"\\])*)\s*:', expression)
            if label_match:
                label = label_match.group(1).replace('\\"', '"')
                target = "labelAr" if re.search(r"[\u0600-\u06FF]", label) else "labelEn"
                group[target] = label
            noun_match = re.search(r'\+\s*"((?:\\.|[^"\\])*)"\s*$', expression)
            if noun_match:
                noun = noun_match.group(1).replace('\\"', '"').strip()
                target = "countNounAr" if re.search(r"[\u0600-\u06FF]", noun) else "countNounEn"
                group[target] = noun
        if not group["labelEn"] or not group["labelAr"] or not group["countNounEn"] or not group["countNounAr"]:
            missing = [key for key in ("labelEn", "labelAr", "countNounEn", "countNounAr") if not group[key]]
            parse_warnings.append("Group %s metadata could not be recovered: %s" % (group["name"], ", ".join(missing)))
        groups.append(group)

    kpi_rows = {}
    for (y_pos, x_pos), labels in kpi_cells.items():
        if labels.get("labelEn") and labels.get("labelAr"):
            kpi_rows.setdefault(y_pos, []).append((x_pos, labels))
    group_kpi_row = next(
        (sorted(row) for _, row in sorted(kpi_rows.items()) if len(row) >= len(groups) + 1),
        [],
    ) if groups else []
    for index, group in enumerate(groups):
        if index < len(group_kpi_row):
            labels = group_kpi_row[index][1]
            group["kpiLabelEn"] = labels["labelEn"]
            group["kpiLabelAr"] = labels["labelAr"]
    record_count_labels = {}
    if len(group_kpi_row) > len(groups):
        record_count_labels = group_kpi_row[len(groups)][1]

    inferred_filters = filters_from_parameters(parameters, fields)
    sorted_by_en = " > ".join(g.get("labelEn", "") for g in groups if g.get("codeField"))
    sorted_by_ar = " > ".join(g.get("labelAr", "") for g in groups if g.get("codeField"))
    filter_order = []
    for tf in root.findall(".//title//textField"):
        expression = tf.findtext("textFieldExpression") or ""
        labels = list(re.finditer(r"<style[^>]*>(.*?)</style>", expression, re.S))
        for index, style_label in enumerate(labels):
            start = style_label.end()
            end = labels[index + 1].start() if index + 1 < len(labels) else len(expression)
            refs = re.findall(r"\$P\{([^}]+)\}", expression[start:end])
            if refs and refs[0] not in ("lang",) and refs[0] not in filter_order:
                filter_order.append(refs[0])
        marker = re.search(r"</style>\s*(.*?)\s*$", expression, re.S)
        if not marker:
            continue
        text = html_unescape(marker.group(1).strip().strip('"'))
        if "Sorted by:" in expression:
            sorted_by_en = text
        elif "الترتيب حسب:" in expression:
            sorted_by_ar = text
    for filter_item in inferred_filters:
        param_name = filter_item["parameter"]
        for tf in root.findall(".//title//textField"):
            expression = tf.findtext("textFieldExpression") or ""
            if "</style>" not in expression:
                continue
            labels = list(re.finditer(r"<style[^>]*>(.*?)</style>", expression, re.S))
            for index, style_label in enumerate(labels):
                start = style_label.end()
                end = labels[index + 1].start() if index + 1 < len(labels) else len(expression)
                segment = expression[start:end]
                if ("$P{%s}" % param_name) not in segment:
                    continue
                label = re.sub(r"<[^>]+>", "", style_label.group(1)).strip().rstrip(":")
                target = "labelAr" if re.search(r"[\u0600-\u06FF]", label) else "labelEn"
                filter_item[target] = label
                wrapper = ' == null ? "" : String.valueOf('
                wrapper_at = segment.find(wrapper)
                if wrapper_at >= 0:
                    prefix = segment[:wrapper_at]
                    value_match = re.search(r'"\s*\+\s*\((.*)$', prefix, re.S)
                    value = value_match.group(1).strip() if value_match else ""
                    if value and ("String.valueOf(" + value + ")") in segment:
                        expr_key = "exprAr" if target == "labelAr" else "exprEn"
                        filter_item[expr_key] = value
        if filter_item["labelAr"] == filter_item["labelEn"]:
            if param_name.casefold() == "user_id":
                if filter_item["labelEn"].strip().casefold() in ("", "id", "user_id"):
                    filter_item["labelEn"] = "User ID"
                filter_item["labelAr"] = "معرّف المستخدم"
            else:
                parse_warnings.append("Filter %s Arabic label could not be recovered" % param_name)
    if filter_order:
        rank = {name: index for index, name in enumerate(filter_order)}
        inferred_filters.sort(key=lambda item: rank.get(item.get("parameter", ""), len(rank)))

    # Prefer fields actually rendered by the source report and pair bilingual twins.
    rendered = {}
    rendered_sections = []
    detail_nodes = root.findall("detail") + [
        gf for g in root.findall("group") for gf in g.findall("groupFooter")
    ]
    for section in detail_nodes:
        for band in section.findall("band"):
            for element in list(band):
                expression = element.find("textFieldExpression")
                if expression is None or not expression.text:
                    continue
                expr = expression.text.strip()
                rep = element.find("reportElement")
                if rep is None:
                    continue
                branch_expr = rep.findtext("printWhenExpression") or ""
                if re.search(r'!\s*"L"\.equalsIgnoreCase\(\$P\{lang\}\)', branch_expr, re.I):
                    language_branch = "ar"
                elif re.search(r'"L"\.equalsIgnoreCase\(\$P\{lang\}\)', branch_expr, re.I):
                    language_branch = "en"
                else:
                    language_branch = ""
                names = re.findall(r"\$F\{([A-Za-z0-9_]+)\}", expr)
                is_report_count = bool(re.search(r"\$V\{REPORT_COUNT\}", expr, re.I))
                if not names and not is_report_count:
                    continue
                if is_report_count and not names:
                    en = ar = "REPORT_COUNT"
                else:
                    en = next((n for n in names if not n.endswith("_A")), names[0])
                    ar = next(
                        (n for n in names if n.endswith("_A")),
                        (en[:-2] + "_A" if en.endswith("_L") else en),
                    )
                    if en.endswith("_A") and any(n.endswith("_L") for n in names):
                        en = next(n for n in names if n.endswith("_L"))
                    if en.endswith("_A") and en[:-2] + "_L" in {f["name"] for f in fields}:
                        ar, en = en, en[:-2] + "_L"
                fmt = "text"
                pat = element.attrib.get("pattern", "")
                if "HH:mm" in pat:
                    fmt = "datetime"
                elif "dd/MM" in pat or "yyyy" in pat:
                    fmt = "date"
                elif ",##0.00" in pat:
                    fmt = "money"
                elif ",##0" in pat:
                    fmt = "number"
                item = rendered.setdefault(
                    en,
                    {
                        "field": en,
                        "fieldAr": ar,
                        "headerEn": humanize_label(en),
                        "headerAr": humanize_label(ar),
                        "width": (
                            int(rep.attrib.get("width", 80)) if rep is not None else 80
                        ),
                        "_x": int(rep.attrib.get("x", 0)) if rep is not None else 0,
                        "_languageBranch": language_branch,
                        "format": fmt,
                        "isNumeric": fmt in ("money", "number"),
                        "isRowNum": is_report_count or en.upper() in ("ROW_NUM", "ROWNUM"),
                    },
                )
                if ar != en:
                    item["fieldAr"] = ar
                rendered_sections.append(section.tag)
    cells_by_position = {}
    for col in rendered.values():
        position = (col.get("_x", 0), col.get("width", 80))
        cells_by_position.setdefault(position, []).append(col)
    physical_columns = []
    for cell_group in cells_by_position.values():
        row_number = next((col for col in cell_group if col.get("isRowNum")), None)
        english_cell = next((col for col in cell_group if col.get("_languageBranch") == "en"), None)
        arabic_cell = next((col for col in cell_group if col.get("_languageBranch") == "ar"), None)
        if row_number is not None:
            physical_columns.append(row_number)
        elif english_cell is not None and arabic_cell is not None and english_cell is not arabic_cell and english_cell["field"] != arabic_cell["field"]:
            merged_cell = dict(english_cell)
            merged_cell["fieldAr"] = arabic_cell["field"]
            physical_columns.append(merged_cell)
            physical_columns.extend(
                col for col in cell_group if col is not english_cell and col is not arabic_cell
            )
        else:
            physical_columns.extend(cell_group)
    physical_columns.sort(key=lambda col: (col.get("_x", 0), col.get("width", 80)))
    rendered = {index: col for index, col in enumerate(physical_columns)}
    header_nodes = []
    column_header = root.find("columnHeader")
    if column_header is not None:
        header_nodes.extend(column_header.findall(".//staticText"))
        header_nodes.extend(column_header.findall(".//textField"))
    if groups:
        inner = root.findall("group")[-1].find("groupHeader")
        if inner is not None:
            header_nodes.extend(inner.findall(".//staticText"))
            header_nodes.extend(inner.findall(".//textField"))
    for header_node in header_nodes:
        rep = header_node.find("reportElement")
        if rep is None:
            continue
        if header_node.tag == "staticText":
            txt_el = header_node.find("text")
            txt = html_unescape(txt_el.text.strip()) if txt_el is not None and txt_el.text else ""
        else:
            txt = _literal_jrxml_text(header_node.findtext("textFieldExpression") or "")
        if not txt:
            continue
        sx = int(rep.attrib.get("x", 0)); sw = int(rep.attrib.get("width", 0))
        pwe = rep.find("printWhenExpression"); ptxt = pwe.text if pwe is not None and pwe.text else ""
        is_ar = bool(re.search(r'!\s*"L"\.equalsIgnoreCase\(\$P\{lang\}\)', ptxt, re.I)) or bool(re.search(r"[\u0600-\u06FF]", txt))
        for col in rendered.values():
            cx, cw = col.get("_x", 0), col.get("width", 80)
            if max(sx, cx) < min(sx + sw, cx + cw):
                if col.get("isRowNum") and not re.search(r"[A-Za-z\u0600-\u06FF]", txt):
                    col["headerEn"] = txt
                    col["headerAr"] = txt
                else:
                    col["headerAr" if is_ar else "headerEn"] = txt
    for col in rendered.values(): col.pop("_x", None)
    source_columns = list(rendered.values()) or columns_from_fields(fields)
    row_mode = (
        "innermost_group_footer"
        if rendered_sections and "detail" not in rendered_sections and groups
        else "detail"
    )

    declared_params = [p for p in parameters if p["name"] in seen_params]
    query_str, order_notes = sync_query_order_by(query_str, groups[:3])
    renamed_notes.extend(order_notes)
    sorted_label = " > ".join(
        g.get("labelEn") or g.get("codeField", "")
        for g in groups[:3]
        if g.get("codeField")
    )

    return {
        "reportName": report_name,
        "titleEn": title_en,
        "titleAr": title_ar,
        "logoPath": logo_path,
        "sortedByEn": sorted_by_en or sorted_label,
        "sortedByAr": sorted_by_ar,
        "orientation": orientation,
        "pageWidth": page_width,
        "pageHeight": page_height,
        "leftMargin": left_margin,
        "rightMargin": right_margin,
        "topMargin": top_margin,
        "bottomMargin": bottom_margin,
        "queryString": query_str,
        "parameters": parameters,
        "fields": fields,
        "variables": variables,
        "groups": groups[:3],
        "recordCountLabelEn": record_count_labels.get("labelEn", "Total Records"),
        "recordCountLabelAr": record_count_labels.get("labelAr", "إجمالي السجلات"),
        "filters": inferred_filters,
        "columns": source_columns,
        "rowRenderMode": row_mode,
        "changeNotes": renamed_notes,
        "notes": renamed_notes,
        "warnings": parse_warnings,
    }


# ==============================================================================
# 3. SPEC v9 JRXML GENERATOR ENGINE
# ==============================================================================
def _emit_row_cells(
    lines: list,
    columns: list,
    scaled_widths: list,
    table_indent: int,
    row_var: str,
    eval_attrs: str = "",
    use_group_sums: bool = False,
    num_groups: int = 0,
):
    """Emits table data row cells for either <detail> (y=0) or innermost <groupFooter> (y=0)."""
    w = lines.append
    cur_x = table_indent
    for c_idx, col in enumerate(columns):
        cw = scaled_widths[c_idx]
        is_row_num = bool(col.get("isRowNum"))
        fmt = col.get("numberFormat") or col.get("format", "text")
        is_num = col.get("isNumeric") or col.get("format") in ("money", "number") or col.get("numberFormat") in ("integer", "decimal2", "arabic-indic")
        pat_attr = ""
        if fmt in ("money", "currency", "decimal2"):
            pat_attr = ' pattern="#,##0.00"'
        elif fmt in ("number", "integer", "arabic-indic"):
            pat_attr = ' pattern="#,##0"'
        elif fmt == "date":
            pat_attr = ' pattern="dd/MM/yyyy"'
        elif fmt == "datetime":
            pat_attr = ' pattern="dd/MM/yyyy HH:mm"'

        fore_hex = PALETTE["MUTED"] if is_row_num else PALETTE["INK"]
        f_en = col.get("field", "")
        f_ar = col.get("fieldAr") or f_en

        if is_row_num:
            w(f'      <textField{eval_attrs} isBlankWhenNull="true">')
            w(
                f'        <reportElement style="ZebraRowStyle" x="{cur_x}" y="0" width="{cw}" height="17" forecolor="{fore_hex}" uuid="{new_uuid()}"/>'
            )
            w(
                f'        <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.5" lineColor="{PALETTE["BORDER"]}"/></box>'
            )
            w(
                f'        <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5"/></textElement>'
            )
            w(
                f"        <textFieldExpression><![CDATA[$V{{{row_var}}}]]></textFieldExpression>"
            )
            w("      </textField>")
        elif use_group_sums and is_num and num_groups > 0:
            sub_var = f"V_SUB_G{num_groups}_{f_en}"
            w(f'      <textField{eval_attrs}{pat_attr} isBlankWhenNull="true">')
            w(
                f'        <reportElement style="ZebraRowStyle" x="{cur_x}" y="0" width="{cw}" height="17" forecolor="{fore_hex}" uuid="{new_uuid()}"/>'
            )
            w(
                f'        <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.5" lineColor="{PALETTE["BORDER"]}"/></box>'
            )
            w(
                f'        <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5"/></textElement>'
            )
            w(
                f"        <textFieldExpression><![CDATA[$V{{{sub_var}}}]]></textFieldExpression>"
            )
            w("      </textField>")
        elif f_ar != f_en:
            w(f'      <textField{eval_attrs}{pat_attr} isBlankWhenNull="true">')
            w(
                f'        <reportElement style="ZebraRowStyle" x="{cur_x}" y="0" width="{cw}" height="17" forecolor="{fore_hex}" uuid="{new_uuid()}">'
            )
            w(
                f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>"
            )
            w("        </reportElement>")
            w(
                f'        <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.5" lineColor="{PALETTE["BORDER"]}"/></box>'
            )
            w(
                f'        <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5"/></textElement>'
            )
            w(
                f"        <textFieldExpression><![CDATA[$F{{{f_en}}}]]></textFieldExpression>"
            )
            w("      </textField>")

            w(f'      <textField{eval_attrs}{pat_attr} isBlankWhenNull="true">')
            w(
                f'        <reportElement style="ZebraRowStyle" x="{cur_x}" y="0" width="{cw}" height="17" forecolor="{fore_hex}" uuid="{new_uuid()}">'
            )
            w(
                f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>"
            )
            w("        </reportElement>")
            w(
                f'        <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.5" lineColor="{PALETTE["BORDER"]}"/></box>'
            )
            w(
                f'        <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5"/></textElement>'
            )
            w(
                f"        <textFieldExpression><![CDATA[$F{{{f_ar}}} != null ? $F{{{f_ar}}} : $F{{{f_en}}}]]></textFieldExpression>"
            )
            w("      </textField>")
        else:
            w(f'      <textField{eval_attrs}{pat_attr} isBlankWhenNull="true">')
            w(
                f'        <reportElement style="ZebraRowStyle" x="{cur_x}" y="0" width="{cw}" height="17" forecolor="{fore_hex}" uuid="{new_uuid()}"/>'
            )
            w(
                f'        <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.5" lineColor="{PALETTE["BORDER"]}"/></box>'
            )
            w(
                f'        <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5"/></textElement>'
            )
            w(
                f"        <textFieldExpression><![CDATA[$F{{{f_en}}}]]></textFieldExpression>"
            )
            w("      </textField>")
        cur_x += cw


def build_jrxml(config: dict) -> str:
    """
    Generates a complete, schema-valid JasperReports .jrxml file adhering strictly
    to DMS Light Mode Spec v9.
    """
    config = apply_page_preset(config)
    target_plan = target_jasper_adjustments(config)
    report_name = (config.get("reportName") or "hmis_standard_report_j").strip()
    if not report_name.endswith("_j"):
        report_name += "_j"

    orientation = config.get("orientation", "Portrait")
    if orientation == "Landscape":
        page_width = int(config.get("pageWidth", 842))
        page_height = int(config.get("pageHeight", 595))
    else:
        page_width = int(config.get("pageWidth", 595))
        page_height = int(config.get("pageHeight", 842))

    left_margin = int(config.get("leftMargin", 36))
    right_margin = int(config.get("rightMargin", 36))
    top_margin = int(config.get("topMargin", 28))
    bottom_margin = int(config.get("bottomMargin", 28))
    content_width = page_width - left_margin - right_margin

    title_en = config.get("titleEn") or "HMIS Enterprise Summary Report"
    title_ar = config.get("titleAr") or "تقرير ملخص نظام إدارة المستشفيات"
    logo_path = config.get("logoPath", r"C:\HMIS_ORA\IMAGE\QRLOGO.png")
    show_logo = bool(config.get("showLogo", True))
    show_printed_by = bool(config.get("showPrintedBy", True))
    printed_by_expr = config.get(
        "printedByExpr", '$P{make_as} != null ? $P{make_as} : "System User"'
    )
    hosp_en_field = config.get("hospitalEnField") or "HSHSNL"
    hosp_ar_field = config.get("hospitalArField") or "HSHSNA"
    sorted_by_en = config.get("sortedByEn") or "Default Order"
    sorted_by_ar = config.get("sortedByAr") or "الترتيب الافتراضي"

    query_string = (
        config.get("queryString") or ""
    ).strip() or "SELECT 1 AS DUMMY FROM DUAL"
    parameters = []
    _seen_param_names = set()
    for _p in config.get("parameters", []):
        _pname = (_p.get("name") or "") if isinstance(_p, dict) else ""
        if _pname and _pname in _seen_param_names:
            continue
        if _pname:
            _seen_param_names.add(_pname)
        parameters.append(_p)
    fields = list(config.get("fields", []))
    declared_field_names = {str(f.get("name", "")).upper() for f in fields}
    hosp_en_ref = f"$F{{{hosp_en_field}}}" if hosp_en_field.upper() in declared_field_names else "$P{hscd}"
    hosp_ar_ref = f"$F{{{hosp_ar_field}}}" if hosp_ar_field.upper() in declared_field_names else "$P{hscd}"
    orig_variables = list(config.get("variables", []))
    groups = list(config.get("groups", []))[:3]
    query_string, _ = sync_query_order_by(query_string, groups)
    filters = list(config.get("filters", []))
    columns = list(config.get("columns", []))

    param_names = {p["name"] for p in parameters}
    if "make_as" not in param_names and "$P{make_as}" in printed_by_expr:
        printed_by_expr = '"System User"'
    if "hscd" not in param_names:
        parameters.insert(
            0,
            {
                "name": "hscd",
                "class": "java.lang.String",
                "defaultValueExpression": '"01"',
            },
        )
    if "lang" not in param_names:
        parameters.insert(
            1,
            {
                "name": "lang",
                "class": "java.lang.String",
                "defaultValueExpression": '"L"',
            },
        )

    field_names = {f["name"] for f in fields}
    for hf in (hosp_en_field, hosp_ar_field):
        if hf and hf not in field_names:
            fields.append({"name": hf, "class": "java.lang.String"})
            field_names.add(hf)

    # Title size: 21pt default, scale down min 16pt
    avail_title_w = content_width - (100 if show_logo else 0)
    max_title_len = max(len(title_en), len(title_ar), 1)
    est_title_pt = int(avail_title_w / (max_title_len * 0.56))
    title_font_size = max(16, min(21, est_title_pt))

    # Filter Box rows (max 3 pairs per row, Sorted by last; 40pt base + 16pt per extra row)
    filter_rows = []
    for i in range(0, len(filters), 3):
        filter_rows.append(filters[i : i + 3])
    total_filter_rows = len(filter_rows) + 1
    filter_box_height = 40 + max(0, total_filter_rows - 2) * 16

    # KPI Cards
    kpi_cards = []
    for idx, grp in enumerate(groups):
        kpi_cards.append(
            {
                "type": "group_distinct",
                "varName": f"V_KPI_GRP_{idx+1}",
                "expr": f'$F{{{grp["codeField"]}}}',
                "calc": "DistinctCount",
                "class": "java.lang.Long",
                "pattern": "#,##0",
                "labelEn": grp.get("kpiLabelEn")
                or f'Total {grp.get("labelEn", "Groups")}',
                "labelAr": grp.get("kpiLabelAr")
                or f'إجمالي {grp.get("labelAr", "المجموعات")}',
            }
        )

    kpi_cards.append(
        {
            "type": "record_count",
            "varName": "V_KPI_REC_CNT",
            "expr": "$V{REPORT_COUNT}",
            "calc": "Nothing",
            "class": "java.lang.Integer",
            "pattern": "#,##0",
            "labelEn": config.get("recordCountLabelEn", "Total Records"),
            "labelAr": config.get("recordCountLabelAr", "إجمالي السجلات"),
        }
    )

    numeric_cols = [
        c
        for c in columns
        if not c.get("isRowNum")
        and str(c.get("field", "")).upper() not in ("ROW_NUM", "ROWNUM")
        and (c.get("isNumeric") or c.get("format") in ("money", "number"))
    ]
    for col in numeric_cols:
        f_name = col["field"]
        is_money = col.get("format") == "money"
        kpi_cards.append(
            {
                "type": "col_sum",
                "varName": f"V_KPI_SUM_{f_name}",
                "expr": f"$F{{{f_name}}}",
                "calc": "Sum",
                "class": "java.math.BigDecimal" if is_money else "java.lang.Double",
                "pattern": "#,##0.00" if is_money else "#,##0",
                "labelEn": f'Total {col.get("headerEn", f_name)}',
                "labelAr": f'إجمالي {col.get("headerAr", f_name)}',
            }
        )

    cards_per_row = (
        5
        if (orientation == "Landscape" and len(kpi_cards) >= 5)
        else min(4, max(1, len(kpi_cards)))
    )
    kpi_rows = [
        kpi_cards[i : i + cards_per_row]
        for i in range(0, len(kpi_cards), cards_per_row)
    ]
    kpi_font_size = 17 if cards_per_row <= 3 else (15 if cards_per_row == 4 else 14)

    num_groups = len(groups)
    row_render_mode = config.get("rowRenderMode", "detail")
    footer_row_mode = row_render_mode == "innermost_group_footer" and num_groups > 0
    table_indent = 0 if num_groups <= 1 else (17 if num_groups == 2 else 31)
    table_width = content_width - table_indent

    raw_weights = [max(24, int(c.get("width", 80))) for c in columns]
    total_raw = sum(raw_weights) if raw_weights else 1
    scaled_widths = [int(round(w * table_width / total_raw)) for w in raw_weights]
    if scaled_widths:
        diff = table_width - sum(scaled_widths)
        scaled_widths[-1] += diff

    header_height = (
        26
        if any(
            len(c.get("headerEn", "")) > 14 or len(c.get("headerAr", "")) > 14
            for c in columns
        )
        else 17
    )
    row_var = "V_GRP_ROW_NUM" if num_groups > 0 else "REPORT_COUNT"
    innermost_group_name = groups[-1]["name"] if num_groups > 0 else ""

    lines = []
    w = lines.append

    w('<?xml version="1.0" encoding="UTF-8"?>')
    if target_plan["target"] != "auto":
        note = " ".join(target_plan["warnings"]) if target_plan["warnings"] else "Legacy JRXML constructs retained for the selected target."
        w(f'<!-- JasperReports target {xml_escape(target_plan["target"])}: {xml_escape(note)} -->')
    w(
        f'<jasperReport xmlns="http://jasperreports.sourceforge.net/jasperreports" '
        f'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        f'xsi:schemaLocation="http://jasperreports.sourceforge.net/jasperreports '
        f'http://jasperreports.sourceforge.net/xsd/jasperreport.xsd" '
        f'name="{xml_escape(report_name)}" language="java" '
        f'pageWidth="{page_width}" pageHeight="{page_height}" '
        f'orientation="{orientation}" whenNoDataType="NoDataSection" '
        f'columnWidth="{content_width}" leftMargin="{left_margin}" rightMargin="{right_margin}" '
        f'topMargin="{top_margin}" bottomMargin="{bottom_margin}" uuid="{new_uuid()}">'
    )

    w('  <property name="ireport.zoom" value="1.0"/>')
    w('  <property name="ireport.x" value="0"/>')
    w('  <property name="ireport.y" value="0"/>')
    w(f'  <style name="ZebraRowStyle" mode="Opaque" backcolor="{PALETTE["WHITE"]}">')
    w("    <conditionalStyle>")
    w(
        f"      <conditionExpression><![CDATA[$V{{{row_var}}} != null && ($V{{{row_var}}}.intValue() % 2 == 0)]]></conditionExpression>"
    )
    w(f'      <style mode="Opaque" backcolor="{PALETTE["ZEBRA"]}"/>')
    w("    </conditionalStyle>")
    w("  </style>")

    for p in parameters:
        p_name = p["name"]
        p_cls = p.get("class", "java.lang.String")
        is_pr = p.get("isForPrompting", "true")
        def_ex = p.get("defaultValueExpression")
        if def_ex:
            w(
                f'  <parameter name="{xml_escape(p_name)}" class="{xml_escape(p_cls)}" isForPrompting="{is_pr}">'
            )
            w(
                f"    <defaultValueExpression><![CDATA[{def_ex}]]></defaultValueExpression>"
            )
            w("  </parameter>")
        else:
            w(
                f'  <parameter name="{xml_escape(p_name)}" class="{xml_escape(p_cls)}" isForPrompting="{is_pr}"/>'
            )

    w("  <queryString><![CDATA[" + query_string + "]]></queryString>")

    for f in fields:
        w(
            f'  <field name="{xml_escape(f["name"])}" class="{xml_escape(f.get("class", "java.lang.String"))}"/>'
        )

    seen_vars = set()
    for v in orig_variables:
        v_name = v["name"]
        if not v_name or v_name in seen_vars:
            continue
        seen_vars.add(v_name)
        rg_attr = (
            f' resetGroup="{xml_escape(v["resetGroup"])}"'
            if v.get("resetGroup")
            else ""
        )
        w(
            f'  <variable name="{xml_escape(v_name)}" class="{xml_escape(v.get("class", "java.lang.String"))}" '
            f'calculation="{xml_escape(v.get("calculation", "Nothing"))}" '
            f'resetType="{xml_escape(v.get("resetType", "Report"))}"{rg_attr}>'
        )
        if v.get("expression"):
            w(
                f'    <variableExpression><![CDATA[{v["expression"]}]]></variableExpression>'
            )
        if v.get("initialValue"):
            w(
                f'    <initialValueExpression><![CDATA[{v["initialValue"]}]]></initialValueExpression>'
            )
        w("  </variable>")

    if num_groups > 0 and "V_GRP_ROW_NUM" not in seen_vars:
        seen_vars.add("V_GRP_ROW_NUM")
        if footer_row_mode:
            reset_type = "Group" if num_groups >= 2 else "Report"
            reset_group_attr = f' resetGroup="{xml_escape(groups[-2]["name"])}"' if num_groups >= 2 else ""
            increment_attrs = f' incrementType="Group" incrementGroup="{xml_escape(innermost_group_name)}"'
        else:
            reset_type = "Group"
            reset_group_attr = f' resetGroup="{xml_escape(innermost_group_name)}"'
            increment_attrs = ""
        w(
            f'  <variable name="V_GRP_ROW_NUM" class="java.lang.Integer" '
            f'calculation="Count"{increment_attrs} resetType="{reset_type}"{reset_group_attr}>'
        )
        w("    <variableExpression><![CDATA[Boolean.TRUE]]></variableExpression>")
        w(
            "    <initialValueExpression><![CDATA[new Integer(0)]]></initialValueExpression>"
        )
        w("  </variable>")

    for kc in kpi_cards:
        if kc["type"] == "record_count":
            continue
        vn = kc["varName"]
        if vn not in seen_vars:
            seen_vars.add(vn)
            w(
                f'  <variable name="{vn}" class="{kc["class"]}" '
                f'calculation="{kc["calc"]}" resetType="Report">'
            )
            w(f'    <variableExpression><![CDATA[{kc["expr"]}]]></variableExpression>')
            w("  </variable>")

    for g_idx, grp in enumerate(groups):
        g_name = grp["name"]
        for col in numeric_cols:
            f_name = col["field"]
            vn = f"V_SUB_G{g_idx+1}_{f_name}"
            if vn not in seen_vars:
                seen_vars.add(vn)
                is_money = col.get("format") == "money"
                cls = "java.math.BigDecimal" if is_money else "java.lang.Double"
                w(
                    f'  <variable name="{vn}" class="{cls}" '
                    f'calculation="Sum" resetType="Group" resetGroup="{xml_escape(g_name)}">'
                )
                w(
                    f"    <variableExpression><![CDATA[$F{{{f_name}}}]]></variableExpression>"
                )
                w("  </variable>")

    for grp in groups:
        g_name = grp["name"]
        count_name = f"{g_name}_COUNT"
        if count_name not in seen_vars:
            seen_vars.add(count_name)
            w(
                f'  <variable name="{xml_escape(count_name)}" class="java.lang.Integer" '
                f'calculation="Count" resetType="Group" resetGroup="{xml_escape(g_name)}">'
            )
            w("    <variableExpression><![CDATA[Boolean.TRUE]]></variableExpression>")
            w("  </variable>")

    level_styles = [
        {
            "indent": 0,
            "height": 22,
            "fill": PALETTE["TEAL"],
            "txt_color": PALETTE["WHITE"],
            "cnt_color": PALETTE["WHITE"],
            "txt_size": 10.5,
        },
        {
            "indent": 17,
            "height": 20,
            "fill": PALETTE["TEAL_LIGHT"],
            "txt_color": PALETTE["INK"],
            "cnt_color": PALETTE["TEAL"],
            "txt_size": 9.5,
        },
        {
            "indent": 31,
            "height": 18,
            "fill": PALETTE["GREY"],
            "txt_color": PALETTE["INK"],
            "cnt_color": PALETTE["TEAL"],
            "txt_size": 9,
        },
    ]

    for g_idx, grp in enumerate(groups):
        g_name = grp["name"]
        code_f = grp["codeField"]
        name_en_f = grp.get("nameFieldEn") or code_f
        name_ar_f = grp.get("nameFieldAr") or name_en_f
        lbl_en = grp.get("labelEn", humanize_label(code_f))
        lbl_ar = grp.get("labelAr", "المجموعة")
        noun_en = grp.get("countNounEn", "records")
        noun_ar = grp.get("countNounAr", "سجل")
        st = level_styles[g_idx]
        is_innermost = g_idx == (num_groups - 1)
        is_level2 = g_idx == 1

        bar_x = st["indent"]
        bar_w = content_width - bar_x
        bar_h = st["height"]
        gh_height = bar_h + (header_height + 4 if is_innermost else 6)

        w(f'  <group name="{xml_escape(g_name)}" isReprintHeaderOnEachPage="true">')
        w(f"    <groupExpression><![CDATA[$F{{{code_f}}}]]></groupExpression>")
        w("    <groupHeader>")
        w(f'      <band height="{gh_height}" splitType="Prevent">')

        if is_level2 or (num_groups == 3 and g_idx == 2):
            w(
                f"        <rectangle>"
                f'<reportElement x="14" y="0" width="3" height="{gh_height}" '
                f'backcolor="{PALETTE["TEAL"]}" mode="Opaque" uuid="{new_uuid()}"/>'
                f'<graphicElement><pen lineWidth="0.0"/></graphicElement></rectangle>'
            )

        w(
            f"        <rectangle>"
            f'<reportElement x="{bar_x}" y="0" width="{bar_w}" height="{bar_h}" '
            f'backcolor="{st["fill"]}" mode="Opaque" uuid="{new_uuid()}"/>'
            f'<graphicElement><pen lineWidth="0.0"/></graphicElement></rectangle>'
        )

        if grp.get("showCode", True):
            en_grp_expr = (
                f'"{xml_escape(lbl_en)}: [" + ($F{{{code_f}}} == null ? "" : $F{{{code_f}}}) + "] " + '
                f'($F{{{name_en_f}}} == null ? "" : $F{{{name_en_f}}})'
            )
        else:
            en_grp_expr = f'"{xml_escape(lbl_en)}: " + ($F{{{name_en_f}}} == null ? "" : $F{{{name_en_f}}})' 
        w('        <textField isBlankWhenNull="true">')
        w(
            f'          <reportElement x="{bar_x + 10}" y="0" width="{bar_w - 140}" height="{bar_h}" forecolor="{st["txt_color"]}" uuid="{new_uuid()}">'
        )
        w(
            f"            <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>"
        )
        w("          </reportElement>")
        w(
            f'          <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="{st["txt_size"]}" isBold="true"/></textElement>'
        )
        w(
            f"          <textFieldExpression><![CDATA[{en_grp_expr}]]></textFieldExpression>"
        )
        w("        </textField>")

        w(
            f'        <textField evaluationTime="Group" evaluationGroup="{xml_escape(g_name)}" isBlankWhenNull="true">'
        )
        w(
            f'          <reportElement x="{bar_x + bar_w - 130}" y="0" width="120" height="{bar_h}" forecolor="{st["cnt_color"]}" uuid="{new_uuid()}">'
        )
        w(
            f"            <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>"
        )
        w("          </reportElement>")
        w(
            f'          <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
        )
        w(
            f'          <textFieldExpression><![CDATA[$V{{{g_name}_COUNT}} + " {xml_escape(noun_en)}"]]></textFieldExpression>'
        )
        w("        </textField>")

        if grp.get("showCode", True):
            ar_grp_expr = (
                f'"{xml_escape(lbl_ar)}: [" + ($F{{{code_f}}} == null ? "" : $F{{{code_f}}}) + "] " + '
                f'($F{{{name_ar_f}}} != null ? $F{{{name_ar_f}}} : ($F{{{name_en_f}}} == null ? "" : $F{{{name_en_f}}}))'
            )
        else:
            ar_grp_expr = f'"{xml_escape(lbl_ar)}: " + ($F{{{name_ar_f}}} != null ? $F{{{name_ar_f}}} : ($F{{{name_en_f}}} == null ? "" : $F{{{name_en_f}}}))' 
        w('        <textField isBlankWhenNull="true">')
        w(
            f'          <reportElement x="{bar_x + 10}" y="0" width="{bar_w - 140}" height="{bar_h}" forecolor="{st["txt_color"]}" uuid="{new_uuid()}">'
        )
        w(
            f"            <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>"
        )
        w("          </reportElement>")
        w(
            f'          <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="{st["txt_size"]}" isBold="true"/></textElement>'
        )
        w(
            f"          <textFieldExpression><![CDATA[{ar_grp_expr}]]></textFieldExpression>"
        )
        w("        </textField>")

        w(
            f'        <textField evaluationTime="Group" evaluationGroup="{xml_escape(g_name)}" isBlankWhenNull="true">'
        )
        w(
            f'          <reportElement x="{bar_x + bar_w - 130}" y="0" width="120" height="{bar_h}" forecolor="{st["cnt_color"]}" uuid="{new_uuid()}">'
        )
        w(
            f"            <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>"
        )
        w("          </reportElement>")
        w(
            f'          <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
        )
        w(
            f'          <textFieldExpression><![CDATA[$V{{{g_name}_COUNT}} + " {xml_escape(noun_ar)}"]]></textFieldExpression>'
        )
        w("        </textField>")

        if is_innermost and columns:
            th_y = bar_h + 4
            cur_x = table_indent
            for c_idx, col in enumerate(columns):
                cw = scaled_widths[c_idx]
                h_en = xml_escape(col.get("headerEn", col["field"]))
                h_ar = xml_escape(col.get("headerAr", h_en))
                w("        <staticText>")
                w(
                    f'          <reportElement x="{cur_x}" y="{th_y}" width="{cw}" height="{header_height}" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
                )
                w(
                    f"            <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>"
                )
                w("          </reportElement>")
                w(
                    f'          <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.8" lineColor="{PALETTE["BORDER"]}"/></box>'
                )
                w(
                    f'          <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8" isBold="true"/></textElement>'
                )
                w(f"          <text><![CDATA[{h_en}]]></text>")
                w("        </staticText>")

                w("        <staticText>")
                w(
                    f'          <reportElement x="{cur_x}" y="{th_y}" width="{cw}" height="{header_height}" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
                )
                w(
                    f"            <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>"
                )
                w("          </reportElement>")
                w(
                    f'          <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.8" lineColor="{PALETTE["BORDER"]}"/></box>'
                )
                w(
                    f'          <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8" isBold="true"/></textElement>'
                )
                w(f"          <text><![CDATA[{h_ar}]]></text>")
                w("        </staticText>")
                cur_x += cw

        w("      </band>")
        w("    </groupHeader>")

        w("    <groupFooter>")
        if is_innermost and columns:
            sub_y = 18 if footer_row_mode else 0
            band_h = 36 if footer_row_mode else 32
            stripe_h = 36 if footer_row_mode else 18
            w(f'      <band height="{band_h}" splitType="Prevent">')
            if num_groups >= 2:
                w(
                    f"        <rectangle>"
                    f'<reportElement x="14" y="0" width="3" height="{stripe_h}" '
                    f'backcolor="{PALETTE["TEAL"]}" mode="Opaque" uuid="{new_uuid()}"/>'
                    f'<graphicElement><pen lineWidth="0.0"/></graphicElement></rectangle>'
                )

            if footer_row_mode:
                _emit_row_cells(
                    lines=lines,
                    columns=columns,
                    scaled_widths=scaled_widths,
                    table_indent=table_indent,
                    row_var=row_var,
                    eval_attrs=f' evaluationTime="Group" evaluationGroup="{xml_escape(innermost_group_name)}"',
                    use_group_sums=True,
                    num_groups=num_groups,
                )

            w(
                f"        <rectangle>"
                f'<reportElement x="{table_indent}" y="{sub_y}" width="{table_width}" height="18" '
                f'backcolor="{PALETTE["GREY"]}" mode="Opaque" uuid="{new_uuid()}"/>'
                f'<graphicElement><pen lineWidth="0.0"/></graphicElement></rectangle>'
            )
            first_num_idx = next(
                (
                    i
                    for i, c in enumerate(columns)
                    if c.get("isNumeric") or c.get("format") in ("money", "number")
                ),
                len(columns),
            )
            lbl_span_w = (
                sum(scaled_widths[:first_num_idx])
                if first_num_idx > 0
                else scaled_widths[0]
            )

            if lbl_span_w > 0:
                w("        <staticText>")
                w(
                    f'          <reportElement x="{table_indent}" y="{sub_y}" width="{lbl_span_w}" height="18" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
                )
                w(
                    f"            <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>"
                )
                w("          </reportElement>")
                w('          <box leftPadding="8" rightPadding="8"/>')
                w(
                    f'          <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
                )
                w("          <text><![CDATA[Subtotal:]]></text>")
                w("        </staticText>")

                w("        <staticText>")
                w(
                    f'          <reportElement x="{table_indent}" y="{sub_y}" width="{lbl_span_w}" height="18" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
                )
                w(
                    f"            <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>"
                )
                w("          </reportElement>")
                w('          <box leftPadding="8" rightPadding="8"/>')
                w(
                    f'          <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
                )
                w("          <text><![CDATA[الإجمالي الفرعي:]]></text>")
                w("        </staticText>")

            cur_x = table_indent + lbl_span_w
            start_col = first_num_idx if first_num_idx > 0 else 1
            for c_idx in range(start_col, len(columns)):
                col = columns[c_idx]
                cw = scaled_widths[c_idx]
                is_num = col.get("isNumeric") or col.get("numberFormat") in ("integer", "decimal2", "arabic-indic") or col.get("format") in (
                    "money",
                    "number",
                )
                if is_num and col.get("subtotal", True):
                    vn = f'V_SUB_G{g_idx+1}_{col["field"]}'
                    pat = "#,##0.00" if (col.get("numberFormat") or col.get("format")) in ("money", "decimal2") else "#,##0"
                    w(
                        f'        <textField evaluationTime="Group" evaluationGroup="{xml_escape(g_name)}" pattern="{pat}" isBlankWhenNull="true">'
                    )
                    w(
                        f'          <reportElement x="{cur_x}" y="{sub_y}" width="{cw}" height="18" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}"/>'
                    )
                    w('          <box leftPadding="4" rightPadding="4"/>')
                    w(
                        f'          <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
                    )
                    w(
                        f"          <textFieldExpression><![CDATA[$V{{{vn}}}]]></textFieldExpression>"
                    )
                    w("        </textField>")
                cur_x += cw
            w("      </band>")
        else:
            w('      <band height="14"/>')
        w("    </groupFooter>")
        w("  </group>")

    logo_x = content_width - 90
    title_block_w = content_width - (100 if show_logo else 0)
    top_rule_y = 100 if show_logo else 48
    summary_lbl_y = top_rule_y + 8
    filter_box_y = summary_lbl_y + 20
    kpi_start_y = filter_box_y + filter_box_height + 16
    kpi_total_h = len(kpi_rows) * 40 + max(0, len(kpi_rows) - 1) * 8
    title_band_h = kpi_start_y + kpi_total_h + 14

    w("  <title>")
    w(f'    <band height="{title_band_h}" splitType="Stretch">')

    if show_logo:
        w(
            '      <image scaleImage="RetainShape" hAlign="Center" vAlign="Middle" onErrorType="Blank">'
        )
        w(
            f'        <reportElement x="{logo_x}" y="0" width="90" height="80" uuid="{new_uuid()}"/>'
        )
        logo_path_expr = str(logo_path).replace("\\", "\\\\").replace('"', '\\"')
        w(
            f'        <imageExpression><![CDATA["{xml_escape(logo_path_expr)}"]]></imageExpression>'
        )
        w("      </image>")

        esc_hosp_en = styled_escape_expr(hosp_en_ref)
        w('      <textField isBlankWhenNull="true">')
        w(
            f'        <reportElement x="{logo_x}" y="82" width="90" height="16" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
        )
        w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
        w("        </reportElement>")
        w(
            f'        <textElement textAlignment="Center" verticalAlignment="Middle" markup="styled"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
        )
        w(
            f"""        <textFieldExpression><![CDATA[($F{{{hosp_en_field}}} == null ? "Main Hospital" : "<style {STYLE_FONT_ATTRS} size='" + ($F{{{hosp_en_field}}}.length() <= 14 ? "9" : ($F{{{hosp_en_field}}}.length() <= 20 ? "8" : "7")) + "'>" + {esc_hosp_en} + "</style>")]]></textFieldExpression>"""
        )
        w("      </textField>")

        esc_hosp_ar = styled_escape_expr(hosp_ar_ref)
        w('      <textField isBlankWhenNull="true">')
        w(
            f'        <reportElement x="{logo_x}" y="82" width="90" height="16" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
        )
        w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
        w("        </reportElement>")
        w(
            f'        <textElement textAlignment="Center" verticalAlignment="Middle" markup="styled"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
        )
        w(
            f"""        <textFieldExpression><![CDATA[($F{{{hosp_ar_field}}} != null ? "<style {STYLE_FONT_ATTRS} size='" + ($F{{{hosp_ar_field}}}.length() <= 14 ? "9" : ($F{{{hosp_ar_field}}}.length() <= 20 ? "8" : "7")) + "'>" + {esc_hosp_ar} + "</style>" : ($F{{{hosp_en_field}}} != null ? {esc_hosp_en} : "المستشفى الرئيسي"))]]></textFieldExpression>"""
        )
        w("      </textField>")

    w("      <staticText>")
    w(
        f'        <reportElement x="0" y="0" width="{title_block_w}" height="28" forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="{title_font_size}" isBold="true"/></textElement>'
    )
    w(f"        <text><![CDATA[{xml_escape(title_en)}]]></text>")
    w("      </staticText>")

    w("      <staticText>")
    w(
        f'        <reportElement x="0" y="0" width="{title_block_w}" height="28" forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="{title_font_size}" isBold="true"/></textElement>'
    )
    w(f"        <text><![CDATA[{xml_escape(title_ar)}]]></text>")
    w("      </staticText>")

    w('      <textField pattern="dd/MM/yyyy HH:mm">')
    w(
        f'        <reportElement x="0" y="30" width="{title_block_w}" height="12" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
    )
    w(
        '        <textFieldExpression><![CDATA["Printed at: " + new java.text.SimpleDateFormat("dd/MM/yyyy HH:mm").format(new java.util.Date())]]></textFieldExpression>'
    )
    w("      </textField>")

    w("      <textField>")
    w(
        f'        <reportElement x="0" y="30" width="{title_block_w}" height="12" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
    )
    w(
        '        <textFieldExpression><![CDATA["تاريخ الطباعة: " + new java.text.SimpleDateFormat("dd/MM/yyyy HH:mm").format(new java.util.Date())]]></textFieldExpression>'
    )
    w("      </textField>")

    if show_printed_by:
        w('      <textField isBlankWhenNull="true">')
        w(
            f'        <reportElement x="0" y="42" width="{title_block_w}" height="12" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
        )
        w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
        w("        </reportElement>")
        w(
            f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
        )
        w(
            f'        <textFieldExpression><![CDATA["Printed by: " + ({printed_by_expr})]]></textFieldExpression>'
        )
        w("      </textField>")

        w('      <textField isBlankWhenNull="true">')
        w(
            f'        <reportElement x="0" y="42" width="{title_block_w}" height="12" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
        )
        w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
        w("        </reportElement>")
        w(
            f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
        )
        w(
            f'        <textFieldExpression><![CDATA["طبع بواسطة: " + ({printed_by_expr})]]></textFieldExpression>'
        )
        w("      </textField>")

    w(
        f'      <line><reportElement x="0" y="{top_rule_y}" width="{content_width}" height="1" '
        f'forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}"/>'
        f'<graphicElement><pen lineWidth="2.5" lineColor="{PALETTE["TEAL"]}"/></graphicElement></line>'
    )

    w("      <staticText>")
    w(
        f'        <reportElement x="0" y="{summary_lbl_y}" width="{content_width}" height="16" forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="10.5" isBold="true"/></textElement>'
    )
    w("        <text><![CDATA[Summary]]></text>")
    w("      </staticText>")

    w("      <staticText>")
    w(
        f'        <reportElement x="0" y="{summary_lbl_y}" width="{content_width}" height="16" forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="10.5" isBold="true"/></textElement>'
    )
    w("        <text><![CDATA[الملخص]]></text>")
    w("      </staticText>")

    w(
        f'      <rectangle><reportElement x="0" y="{filter_box_y}" width="{content_width}" height="{filter_box_height}" '
        f'backcolor="{PALETTE["GREY"]}" mode="Opaque" uuid="{new_uuid()}"/>'
        f'<graphicElement><pen lineWidth="0.0"/></graphicElement></rectangle>'
    )

    fb_inner_w = content_width - 20
    for r_idx, row_pairs in enumerate(filter_rows):
        row_y = filter_box_y + 4 + r_idx * 16
        en_parts = []
        ar_parts = []
        for pair in row_pairs:
            lbl_e = xml_escape(pair.get("labelEn", "Filter"))
            lbl_a = xml_escape(pair.get("labelAr", lbl_e))
            val_e = pair.get("exprEn", '"All"')
            val_a = pair.get("exprAr", '"الكل"')
            en_parts.append(
                f'"<style {STYLE_FONT_ATTRS} forecolor=\'{PALETTE["MUTED"]}\' isBold=\'true\'>{lbl_e}:</style> " + {styled_escape_expr(val_e)}'
            )
            ar_parts.append(
                f'"<style {STYLE_FONT_ATTRS} forecolor=\'{PALETTE["MUTED"]}\' isBold=\'true\'>{lbl_a}:</style> " + {styled_escape_expr(val_a)}'
            )
        en_row_expr = f' + "{PAIR_GAP}" + '.join(en_parts)
        ar_row_expr = f' + "{PAIR_GAP}" + '.join(ar_parts)

        w('      <textField isBlankWhenNull="true">')
        w(
            f'        <reportElement x="10" y="{row_y}" width="{fb_inner_w}" height="15" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
        )
        w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
        w("        </reportElement>")
        w(
            f'        <textElement textAlignment="Left" verticalAlignment="Middle" markup="styled"><font {FONT_ATTRS} size="8.5"/></textElement>'
        )
        w(
            f"        <textFieldExpression><![CDATA[{en_row_expr}]]></textFieldExpression>"
        )
        w("      </textField>")

        w('      <textField isBlankWhenNull="true">')
        w(
            f'        <reportElement x="10" y="{row_y}" width="{fb_inner_w}" height="15" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
        )
        w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
        w("        </reportElement>")
        w(
            f'        <textElement textAlignment="Right" verticalAlignment="Middle" markup="styled"><font {FONT_ATTRS} size="8.5"/></textElement>'
        )
        w(
            f"        <textFieldExpression><![CDATA[{ar_row_expr}]]></textFieldExpression>"
        )
        w("      </textField>")

    sort_y = filter_box_y + 4 + len(filter_rows) * 16
    w('      <textField isBlankWhenNull="true">')
    w(
        f'        <reportElement x="10" y="{sort_y}" width="{fb_inner_w}" height="15" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle" markup="styled"><font {FONT_ATTRS} size="8.5"/></textElement>'
    )
    w(
        f'        <textFieldExpression><![CDATA["<style {STYLE_FONT_ATTRS} forecolor=\'{PALETTE["MUTED"]}\' isBold=\'true\'>Sorted by:</style> {xml_escape(sorted_by_en)}"]]></textFieldExpression>'
    )
    w("      </textField>")

    w('      <textField isBlankWhenNull="true">')
    w(
        f'        <reportElement x="10" y="{sort_y}" width="{fb_inner_w}" height="15" forecolor="{PALETTE["INK"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle" markup="styled"><font {FONT_ATTRS} size="8.5"/></textElement>'
    )
    w(
        f'        <textFieldExpression><![CDATA["<style {STYLE_FONT_ATTRS} forecolor=\'{PALETTE["MUTED"]}\' isBold=\'true\'>الترتيب حسب:</style> {xml_escape(sorted_by_ar)}"]]></textFieldExpression>'
    )
    w("      </textField>")

    for kr_idx, k_row in enumerate(kpi_rows):
        ky = kpi_start_y + kr_idx * 48
        n_c = len(k_row)
        card_w = int((content_width - (n_c - 1) * 8) / n_c)
        for c_idx, card in enumerate(k_row):
            kx = c_idx * (card_w + 8)
            cw_actual = (content_width - kx) if c_idx == (n_c - 1) else card_w
            raw_ref = (
                card["expr"]
                if card["type"] == "record_count"
                else f'$V{{{card["varName"]}}}'
            )
            zero_lit = "0.00" if card["pattern"] == "#,##0.00" else "0"
            fmt_expr = f'({raw_ref} == null ? "{zero_lit}" : new java.text.DecimalFormat("{card["pattern"]}").format({raw_ref}))'

            w(
                f'      <rectangle><reportElement x="{kx}" y="{ky}" width="{cw_actual}" height="40" '
                f'backcolor="{PALETTE["WHITE"]}" mode="Opaque" uuid="{new_uuid()}"/>'
                f'<graphicElement><pen lineWidth="0.8" lineColor="{PALETTE["BORDER"]}"/></graphicElement></rectangle>'
            )
            w('      <textField evaluationTime="Report" isBlankWhenNull="true">')
            w(
                f'        <reportElement x="{kx + 10}" y="{ky + 4}" width="{cw_actual - 16}" height="20" forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}"/>'
            )
            w(
                f'        <textElement textAlignment="Left" verticalAlignment="Middle" markup="styled"><font {FONT_ATTRS} size="{kpi_font_size}" isBold="true"/></textElement>'
            )
            w(
                f'        <textFieldExpression><![CDATA["<style {STYLE_FONT_ATTRS} size=\'" + ({fmt_expr}.length() <= 8 ? "17" : ({fmt_expr}.length() <= 11 ? "15" : ({fmt_expr}.length() <= 14 ? "14" : "13"))) + "\'>" + {fmt_expr} + "</style>"]]></textFieldExpression>'
            )
            w("      </textField>")

            w("      <staticText>")
            w(
                f'        <reportElement x="{kx + 10}" y="{ky + 24}" width="{cw_actual - 16}" height="12" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
            )
            w(
                f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>"
            )
            w("        </reportElement>")
            w(
                f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
            )
            w(f'        <text><![CDATA[{xml_escape(card["labelEn"])}]]></text>')
            w("      </staticText>")

            w("      <staticText>")
            w(
                f'        <reportElement x="{kx + 10}" y="{ky + 24}" width="{cw_actual - 16}" height="12" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
            )
            w(
                f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>"
            )
            w("        </reportElement>")
            w(
                f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
            )
            w(f'        <text><![CDATA[{xml_escape(card["labelAr"])}]]></text>')
            w("      </staticText>")

    w("    </band>")
    w("  </title>")

    w("  <pageHeader>")
    w('    <band height="24" splitType="Stretch">')
    w(
        "      <printWhenExpression><![CDATA[$V{PAGE_NUMBER}.intValue() > 1]]></printWhenExpression>"
    )
    w("      <staticText>")
    w(
        f'        <reportElement x="0" y="2" width="{content_width - 150}" height="18" forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="11" isBold="true"/></textElement>'
    )
    w(f"        <text><![CDATA[{xml_escape(title_en)}]]></text>")
    w("      </staticText>")

    w("      <staticText>")
    w(
        f'        <reportElement x="0" y="2" width="{content_width - 150}" height="18" forecolor="{PALETTE["TEAL"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="11" isBold="true"/></textElement>'
    )
    w(f"        <text><![CDATA[{xml_escape(title_ar)}]]></text>")
    w("      </staticText>")

    w('      <textField isBlankWhenNull="true">')
    w(
        f'        <reportElement x="{content_width - 145}" y="2" width="145" height="18" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
    )
    w(
        f"        <textFieldExpression><![CDATA[$F{{{hosp_en_field}}}]]></textFieldExpression>"
    )
    w("      </textField>")

    w('      <textField isBlankWhenNull="true">')
    w(
        f'        <reportElement x="{content_width - 145}" y="2" width="145" height="18" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8.5" isBold="true"/></textElement>'
    )
    w(
        f"        <textFieldExpression><![CDATA[$F{{{hosp_ar_field}}} != null ? $F{{{hosp_ar_field}}} : $F{{{hosp_en_field}}}]]></textFieldExpression>"
    )
    w("      </textField>")

    w(
        f'      <line><reportElement x="0" y="22" width="{content_width}" height="1" '
        f'forecolor="{PALETTE["BORDER"]}" uuid="{new_uuid()}"/>'
        f'<graphicElement><pen lineWidth="0.8" lineColor="{PALETTE["BORDER"]}"/></graphicElement></line>'
    )
    w("    </band>")
    w("  </pageHeader>")

    if num_groups == 0 and columns:
        w("  <columnHeader>")
        w(f'    <band height="{header_height}" splitType="Stretch">')
        cur_x = 0
        for c_idx, col in enumerate(columns):
            cw = scaled_widths[c_idx]
            h_en = xml_escape(col.get("headerEn", col["field"]))
            h_ar = xml_escape(col.get("headerAr", h_en))
            w("      <staticText>")
            w(
                f'        <reportElement x="{cur_x}" y="0" width="{cw}" height="{header_height}" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
            )
            w(
                f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>"
            )
            w("        </reportElement>")
            w(
                f'        <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.8" lineColor="{PALETTE["BORDER"]}"/></box>'
            )
            w(
                f'        <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8" isBold="true"/></textElement>'
            )
            w(f"        <text><![CDATA[{h_en}]]></text>")
            w("      </staticText>")

            w("      <staticText>")
            w(
                f'        <reportElement x="{cur_x}" y="0" width="{cw}" height="{header_height}" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
            )
            w(
                f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>"
            )
            w("        </reportElement>")
            w(
                f'        <box leftPadding="4" rightPadding="4"><bottomPen lineWidth="0.8" lineColor="{PALETTE["BORDER"]}"/></box>'
            )
            w(
                f'        <textElement textAlignment="Center" verticalAlignment="Middle"><font {FONT_ATTRS} size="8" isBold="true"/></textElement>'
            )
            w(f"        <text><![CDATA[{h_ar}]]></text>")
            w("      </staticText>")
            cur_x += cw
        w("    </band>")
        w("  </columnHeader>")

    if not footer_row_mode:
        w("  <detail>")
        w('    <band height="17" splitType="Prevent">')
        if num_groups >= 2:
            w(
                f'      <rectangle><reportElement x="14" y="0" width="3" height="17" '
                f'backcolor="{PALETTE["TEAL"]}" mode="Opaque" uuid="{new_uuid()}"/>'
                f'<graphicElement><pen lineWidth="0.0"/></graphicElement></rectangle>'
            )
        _emit_row_cells(
            lines=lines,
            columns=columns,
            scaled_widths=scaled_widths,
            table_indent=table_indent,
            row_var=row_var,
        )
        w("    </band>")
        w("  </detail>")

    w("  <pageFooter>")
    w('    <band height="20" splitType="Stretch">')
    w(
        f'      <line><reportElement x="0" y="2" width="{content_width}" height="1" '
        f'forecolor="{PALETTE["BORDER"]}" uuid="{new_uuid()}"/>'
        f'<graphicElement><pen lineWidth="0.6" lineColor="{PALETTE["BORDER"]}"/></graphicElement></line>'
    )
    w("      <staticText>")
    w(
        f'        <reportElement x="0" y="5" width="180" height="14" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}"/>'
    )
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8" isItalic="true"/></textElement>'
    )
    w("        <text><![CDATA[DMS - HMIS]]></text>")
    w("      </staticText>")

    w("      <textField>")
    w(
        f'        <reportElement x="{content_width - 180}" y="5" width="135" height="14" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
    )
    w(
        '        <textFieldExpression><![CDATA["Page " + $V{PAGE_NUMBER} + " of "]]></textFieldExpression>'
    )
    w("      </textField>")
    w('      <textField evaluationTime="Report">')
    w(
        f'        <reportElement x="{content_width - 45}" y="5" width="45" height="14" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
    )
    w("        <textFieldExpression><![CDATA[$V{PAGE_NUMBER}]]></textFieldExpression>")
    w("      </textField>")

    w("      <textField>")
    w(
        f'        <reportElement x="{content_width - 180}" y="5" width="135" height="14" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
    )
    w(
        '        <textFieldExpression><![CDATA["صفحة " + $V{PAGE_NUMBER} + " من "]]></textFieldExpression>'
    )
    w("      </textField>")
    w('      <textField evaluationTime="Report">')
    w(
        f'        <reportElement x="{content_width - 45}" y="5" width="45" height="14" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="8"/></textElement>'
    )
    w("        <textFieldExpression><![CDATA[$V{PAGE_NUMBER}]]></textFieldExpression>")
    w("      </textField>")
    w("    </band>")
    w("  </pageFooter>")

    w("  <summary>")
    w('    <band height="36" splitType="Prevent">')
    w(
        f'      <rectangle><reportElement x="0" y="10" width="{content_width}" height="26" '
        f'backcolor="{PALETTE["TEAL"]}" mode="Opaque" uuid="{new_uuid()}"/>'
        f'<graphicElement><pen lineWidth="0.0"/></graphicElement></rectangle>'
    )
    kpi_var_names = {k["varName"] for k in kpi_cards}
    existing_var_names = {str(v.get("name", "")) for v in orig_variables}
    first_numeric = next(
        (
            i
            for i, c in enumerate(columns)
            if not c.get("isRowNum")
            and str(c.get("field", "")).upper() not in ("ROW_NUM", "ROWNUM")
            and (c.get("isNumeric") or c.get("format") in ("money", "number"))
        ),
        len(columns),
    )
    label_width = sum(scaled_widths[:first_numeric]) if first_numeric else 0
    for branch, align, label in ((EN_EXPR, "Left", "Grand Total"), (AR_EXPR, "Right", "الإجمالي العام")):
        w("      <staticText>")
        w(f'        <reportElement x="{table_indent}" y="10" width="{label_width}" height="26" forecolor="{PALETTE["WHITE"]}" uuid="{new_uuid()}">')
        w(f"          <printWhenExpression><![CDATA[{branch}]]></printWhenExpression>")
        w("        </reportElement>")
        w(f'        <textElement textAlignment="{align}" verticalAlignment="Middle"><font {FONT_ATTRS} size="11.5" isBold="true"/></textElement>')
        w(f"        <text><![CDATA[{label}]]></text>")
        w("      </staticText>")
    cur_x = table_indent
    for idx, col in enumerate(columns):
        cw = scaled_widths[idx]
        var_name = f'V_KPI_SUM_{col["field"]}'
        is_row_num_col = bool(col.get("isRowNum")) or str(col.get("field", "")).upper() in ("ROW_NUM", "ROWNUM")
        has_sum_var = var_name in kpi_var_names or var_name in existing_var_names
        if (
            not is_row_num_col
            and has_sum_var
            and (col.get("isNumeric") or col.get("numberFormat") in ("integer", "decimal2", "arabic-indic") or col.get("format") in ("money", "number"))
            and col.get("grandTotal", True)
        ):
            fmt = "#,##0.00" if col.get("format") == "money" else "#,##0"
            for branch, align in ((EN_EXPR, "Right"), (AR_EXPR, "Left")):
                w(f'      <textField evaluationTime="Report" pattern="{fmt}" isBlankWhenNull="true">')
                w(f'        <reportElement x="{cur_x}" y="10" width="{cw}" height="26" forecolor="{PALETTE["WHITE"]}" uuid="{new_uuid()}">')
                w(f"          <printWhenExpression><![CDATA[{branch}]]></printWhenExpression>")
                w("        </reportElement>")
                w(f'        <textElement textAlignment="{align}" verticalAlignment="Middle"><font {FONT_ATTRS} size="11.5" isBold="true"/></textElement>')
                w(f"        <textFieldExpression><![CDATA[$V{{{var_name}}}]]></textFieldExpression>")
                w("      </textField>")
        cur_x += cw
    w("    </band>")
    w("  </summary>")

    w("  <noData>")
    w('    <band height="44" splitType="Prevent">')
    w(
        f'      <rectangle><reportElement x="0" y="8" width="{content_width}" height="28" '
        f'backcolor="{PALETTE["WHITE"]}" mode="Opaque" uuid="{new_uuid()}"/>'
        f'<graphicElement><pen lineWidth="0.8" lineStyle="Dashed" lineColor="{PALETTE["BORDER"]}"/></graphicElement></rectangle>'
    )
    w("      <staticText>")
    w(
        f'        <reportElement x="10" y="8" width="{content_width - 20}" height="28" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{EN_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Left" verticalAlignment="Middle"><font {FONT_ATTRS} size="9" isItalic="true"/></textElement>'
    )
    w("        <text><![CDATA[No data found matching your search criteria.]]></text>")
    w("      </staticText>")

    w("      <staticText>")
    w(
        f'        <reportElement x="10" y="8" width="{content_width - 20}" height="28" forecolor="{PALETTE["MUTED"]}" uuid="{new_uuid()}">'
    )
    w(f"          <printWhenExpression><![CDATA[{AR_EXPR}]]></printWhenExpression>")
    w("        </reportElement>")
    w(
        f'        <textElement textAlignment="Right" verticalAlignment="Middle"><font {FONT_ATTRS} size="9"/></textElement>'
    )
    w("        <text><![CDATA[عفواً، لا توجد بيانات مطابقة لشروط البحث.]]></text>")
    w("      </staticText>")
    w("    </band>")
    w("  </noData>")

    w("</jasperReport>")
    output = "\n".join(lines)
    if config.get("kpiLayout") in ("strip", "compact"):
        output = apply_kpi_layout(output, config)
    if config.get("arabicIndicDigits") or any(c.get("arabicIndicDigits") for c in columns):
        output = apply_arabic_indic_digits(output, config)
    if config.get("useFragments"):
        package_dir = Path(__file__).parent / "hmis_jrxml_studio" / "fragments"
        work_dir = Path(WORK_DIR_OVERRIDE).resolve()
        user_dir = (work_dir / "fragments").resolve()
        if work_dir not in user_dir.parents:
            raise ValueError("Fragment directory must stay within --work-dir")
        loaded = load_fragment_overrides(package_dir, True, config, user_dir)
        overrides = loaded["overrides"]
        overrides = {"header": fragment_header(config, overrides), "footer": fragment_footer(config, overrides), "continuation": fragment_continuation(config, overrides), "noData": fragment_nodata(config, overrides)}
        output = apply_fragment_xml(output, config, overrides)
    return output


# ==============================================================================
# PHASE 1 QUALITY GATES: DATA-DRIVEN RULES, FIXES, AND GOLDENS
# ==============================================================================


def load_spec_rules(path=""):
    candidate = Path(path) if path else Path(__file__).with_name("spec_rules.json")
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
        if not isinstance(data, list): raise ValueError("rules must be a list")
        allowed = {"regex_absent","regex_present","attr_equals","declared_references","font_all_dejavu","arabic_not_italic","nodata_present","xml_well_formed","uuid_unique","lowercase_params","declared_references_fields","declared_references_params"}
        valid=[]
        for rule in data:
            if not isinstance(rule, dict) or not rule.get("id") or rule.get("check") not in allowed: continue
            if rule.get("severity") not in {"error","warning","info"}: continue
            valid.append({"id":rule["id"],"title":rule.get("title",rule["id"]),"severity":rule["severity"],"check":rule["check"],"params":rule.get("params",{}),"fix":rule.get("fix")})
        if valid: return valid
    except (OSError, ValueError, json.JSONDecodeError):
        pass
    return copy.deepcopy(DEFAULT_SPEC_RULES)

SPEC_RULES = load_spec_rules()

def _rule_by_title(rules, title):
    return next((r for r in rules if r.get("title")==title or r.get("id")==title), {})

def _xml_rule_metadata(title, rules):
    r=_rule_by_title(rules,title)
    return {"ruleId":r.get("id"),"severity":r.get("severity","error"),"fixAvailable":r.get("fix") or False}


def _audit_counts(checks):
    errors=sum(1 for c in checks if not c.get("passed") and c.get("severity", "error") == "error")
    warnings=sum(1 for c in checks if not c.get("passed") and c.get("severity", "error") == "warning")
    return errors, warnings


def _evaluate_generic_rule(rule, xml_text, root):
    params=rule.get("params")
    check=rule.get("check")
    if not isinstance(params, dict):
        return False, "Invalid params: expected an object."
    try:
        if check in ("regex_absent", "regex_present"):
            pattern=params.get("pattern", params.get("regex"))
            if not isinstance(pattern, str) or not pattern:
                return False, "Invalid params: pattern must be a non-empty string."
            found=re.search(pattern, xml_text, re.S) is not None
            passed=(not found) if check == "regex_absent" else found
            return passed, ("Pattern found." if found else "Pattern not found.")
        if check == "attr_equals":
            element=params.get("element", params.get("tag"))
            attribute=params.get("attribute")
            expected=params.get("expected", params.get("value"))
            if not all(isinstance(x, str) and x for x in (element, attribute)) or expected is None:
                return False, "Invalid params: element, attribute, and expected are required."
            nodes=list(root.iter(element))
            passed=bool(nodes) and all(node.attrib.get(attribute) == str(expected) for node in nodes)
            return passed, ("All matching elements have the expected attribute." if passed else "Attribute value mismatch or element not found.")
        return False, "Invalid or unsupported generic check type."
    except (re.error, TypeError, ValueError) as exc:
        return False, "Invalid params: %s." % type(exc).__name__

def _replace_xml_attr_value(text, attr, value):
    return re.sub(r'('+re.escape(attr)+r'=)(["\'])(.*?)(\2)', lambda m:m.group(1)+m.group(2)+value+m.group(2), text)

def _minimal_nodata(column_width):
    return ('  <noData>\n    <band height="44">\n'
            f'      <staticText><reportElement x="10" y="8" width="{max(1,column_width-20)}" height="28" uuid="{new_uuid()}"/><textElement><font {FONT_ATTRS} size="9"/></textElement><text><![CDATA[No data found.]]></text></staticText>\n'
            '    </band>\n  </noData>\n')

def _fix_dejavu(xml):
    required = dict(re.findall(r'([A-Za-z][A-Za-z0-9]*)="([^"]*)"', FONT_ATTRS))

    def rewrite_tag(match, tag):
        attrs = match.group(1) or ""
        actual = {
            name: value for name, _quote, value in re.findall(
                r'([A-Za-z][A-Za-z0-9]*)\s*=\s*(["\'])(.*?)\2', attrs
            )
        }
        if not any(name in actual for name in required):
            return match.group(0)
        if all(actual.get(name) == value for name, value in required.items()):
            return match.group(0)
        self_closing = bool(re.search(r"/\s*$", attrs))
        attrs = re.sub(r"/\s*$", "", attrs)
        attrs = re.sub(r'\s+(?:fontName|pdfFontName|pdfEncoding|isPdfEmbedded)\s*=\s*(?:"[^"]*"|\'[^\']*\')', "", attrs, flags=re.I)
        attrs = attrs.strip()
        suffix = " />" if self_closing else ">"
        return "<%s%s%s" % (tag, (" " + attrs) if attrs else "", " " + FONT_ATTRS + suffix)

    xml = re.sub(r"<font\b([^>]*)>", lambda m: rewrite_tag(m, "font"), xml, flags=re.I)
    xml = re.sub(r"<style\b([^>]*)>", lambda m: rewrite_tag(m, "style"), xml, flags=re.I)
    return xml


def _parse_fix_xml(xml):
    return ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", xml, count=1))


def _collect_references(root):
    expression_text = "\n".join(
        el.text or "" for el in root.iter()
        if el.tag in {"textFieldExpression", "variableExpression", "initialValueExpression", "printWhenExpression", "groupExpression"}
    )
    query_text = root.findtext("queryString", "") or ""
    parameter_source = expression_text + "\n" + query_text
    declared_params = {p.attrib.get("name", "") for p in root.findall("parameter")}
    declared_fields = {f.attrib.get("name", "") for f in root.findall("field")}
    declared_vars = {v.attrib.get("name", "") for v in root.findall("variable")}
    return {
        "parameters": sorted(set(re.findall(r"\$P!?\{([^}]+)\}", parameter_source)) - declared_params - BUILTIN_PARAMETER_NAMES),
        "fields": sorted(set(re.findall(r"\$F\{([^}]+)\}", expression_text)) - declared_fields - BUILTIN_FIELD_NAMES),
        "variables": sorted(set(re.findall(r"\$V\{([^}]+)\}", expression_text)) - declared_vars - BUILTIN_FIELD_NAMES),
    }

def apply_fixes(xml_text: str, fix_ids=None, verify=True) -> dict:
    requested=set(fix_ids or ["add_nodata","force_dejavu","strip_arabic_italic","declare_references","order_by_groups","lowercase_lang_hscd"])
    xml=xml_text; applied=[]; skipped=[]; skipped_reasons={}
    def do(fid, fn):
        nonlocal xml
        if fid not in requested: return
        before=xml
        try: candidate=fn(xml)
        except Exception as exc:
            candidate=before; reason="fix raised %s" % type(exc).__name__
        else:
            reason="no change"
        if candidate != before and verify:
            try:
                _parse_fix_xml(candidate)
                before_passed=sum(bool(c.get("passed")) for c in audit_jrxml(before).get("checks", []))
                after_passed=sum(bool(c.get("passed")) for c in audit_jrxml(candidate).get("checks", []))
                if after_passed < before_passed:
                    candidate=before; reason="verification reduced passing audit checks (%d to %d)" % (before_passed, after_passed)
            except ET.ParseError as exc:
                candidate=before; reason="XML ParseError: %s" % exc
            except Exception as exc:
                candidate=before; reason="verification failed: %s" % type(exc).__name__
        if candidate != before:
            xml=candidate; applied.append(fid)
            if getattr(fn, "_skip_reason", ""):
                skipped_reasons[fid]=fn._skip_reason
        else:
            skipped.append(fid); skipped_reasons[fid]=getattr(fn, "_skip_reason", "") or reason
    def add_nodata(x):
        if re.search(r'<jasperReport\b[^>]*\bwhenNoDataType\s*=', x, re.I):
            x=re.sub(r'(<jasperReport\b[^>]*\bwhenNoDataType\s*=\s*)(["\'])[^"\']*\2', r'\1"NoDataSection"', x, count=1, flags=re.I)
        else:
            x=re.sub(r'(<jasperReport\b[^>]*)(>)', lambda m: m.group(1)+' whenNoDataType="NoDataSection"'+m.group(2), x, count=1)
        if '<noData' not in x:
            width_match = re.search(r'columnWidth="(\d+)"', x)
            width = int(width_match.group(1)) if width_match else 500
            x=x.replace('</jasperReport>',_minimal_nodata(width)+'</jasperReport>')
        return x
    def strip_ar(x):
        # Restrict the change to elements whose reportElement print condition is Arabic.
        def clean_element(m):
            block=m.group(0)
            if re.search(r'!\s*"L"\.equalsIgnoreCase\(\$P\{(?:lang|LANG)\}\)', block, re.I):
                return re.sub(r'\s+isItalic="true"', '', block, flags=re.I)
            return block
        return re.sub(r'<(?:staticText|textField)\b.*?</(?:staticText|textField)>', clean_element, x, flags=re.S|re.I)
    def declare(x):
        try: root=ET.fromstring(re.sub(r'\sxmlns="[^"]+"','',x,count=1))
        except ET.ParseError: return x
        refs=_collect_references(root); missing_p=refs["parameters"]; missing_f=refs["fields"]
        if not missing_p and not missing_f: return x
        query=root.findtext('queryString','') or ''
        returned_fields=set()
        if query.strip():
            try: returned_fields={str(f.get('name','')).upper() for f in parse_oracle_sql(query).get('fields', [])}
            except Exception: returned_fields=set()
        skipped_query=[]
        missing_f=[n for n in missing_f if n.upper() in returned_fields or not returned_fields]
        skipped_query=[n for n in refs["fields"] if n not in missing_f]
        setattr(declare, "_skip_reason", "Skipped undeclared fields not present in the parseable SELECT list: %s" % ", ".join(skipped_query) if skipped_query else "")
        ins=''
        for n in missing_p: ins+=f'  <parameter name="{xml_escape(n)}" class="{guess_parameter_java_type(n)}"/>\n'
        for n in missing_f: ins+=f'  <field name="{xml_escape(n)}" class="{guess_java_type(n)}"/>\n'
        q_start=x.find('<queryString')
        if missing_p:
            pos=q_start if q_start >= 0 else x.find('</jasperReport>')
            x=x[:pos]+''.join(f'  <parameter name="{xml_escape(n)}" class="{guess_parameter_java_type(n)}"/>\n' for n in missing_p)+x[pos:]
        if missing_f:
            q_end=x.find('</queryString>')
            pos=q_end+len('</queryString>') if q_end >= 0 else x.find('</jasperReport>')
            x=x[:pos]+'\n'+''.join(f'  <field name="{xml_escape(n)}" class="{guess_java_type(n)}"/>\n' for n in missing_f)+x[pos:]
        return x
    def order_groups(x):
        try: root=ET.fromstring(re.sub(r'\sxmlns="[^"]+"','',x,count=1))
        except ET.ParseError: return x
        groups=[]
        for g in root.findall('group'):
            m=re.search(r'\$F\{([^}]+)\}', ''.join(g.findtext('groupExpression','')))
            if m: groups.append({'codeField':m.group(1)})
        q=root.findtext('queryString','')
        if not groups: return x
        new,_=sync_query_order_by(q,groups)
        if new==q: return x
        return re.sub(r'(<queryString[^>]*>)(.*?)(</queryString>)', lambda m:m.group(1)+new+m.group(3),x,count=1,flags=re.S)
    def lower(x):
        x=re.sub(r'(<parameter\b[^>]*name=)(["\'])(?:LANG|HSCD)(\2)',lambda m:m.group(1)+m.group(2)+('lang' if m.group(0).upper().find('LANG')>=0 else 'hscd')+m.group(2),x,flags=re.I)
        x=re.sub(r'\$P(!?)\{(?:LANG|HSCD)\}',lambda m:'$P'+m.group(1)+'{'+('lang' if m.group(0).upper().endswith('LANG}') else 'hscd')+'}',x,flags=re.I)
        if not re.search(r'<parameter\b[^>]*name=["\']hscd["\']',x,re.I):
            pos=x.find('<queryString'); pos=pos if pos>=0 else x.find('</jasperReport>')
            x=x[:pos]+'  <parameter name="hscd" class="java.lang.String"/>\n'+x[pos:]
        return x
    do('add_nodata',add_nodata); do('force_dejavu',_fix_dejavu); do('strip_arabic_italic',strip_ar); do('declare_references',declare); do('order_by_groups',order_groups); do('lowercase_lang_hscd',lower)
    return {"xml":xml,"applied":applied,"skipped":skipped,"skippedReasons":skipped_reasons}

def _canonicalize_golden(text):
    return re.sub(r'uuid="[^"]+"','uuid="UUID"',text).replace('\r\n','\n')

def check_goldens(directory):
    root=Path(directory); results=[]
    if not root.exists() or not root.is_dir():
        return [(root, False, "Golden directory does not exist: %s" % root)]
    inputs=sorted(root.glob('*.input.jrxml'))
    if not inputs:
        return [(root, False, "No golden cases found in %s" % root)]
    for inp in inputs:
        expected=inp.with_name(inp.name.replace('.input.jrxml','.expected.jrxml'))
        if not expected.exists(): results.append((inp,False,'missing expected file')); continue
        try: generated=build_jrxml({**copy.deepcopy(EMPTY_CONFIG),**parse_existing_jrxml(inp.read_text(encoding='utf-8'))})
        except Exception as exc: results.append((inp,False,str(exc))); continue
        expected_text=expected.read_text(encoding='utf-8')
        if _canonicalize_golden(generated)!=_canonicalize_golden(expected_text):
            results.append((inp,False,''.join(difflib.unified_diff(_canonicalize_golden(expected_text).splitlines(True),_canonicalize_golden(generated).splitlines(True),fromfile=str(expected),tofile='generated'))))
        else: results.append((inp,True,''))
    return results

# ==============================================================================
# 4. SPEC v9 XML & COMPLIANCE AUDITOR
# ==============================================================================
def audit_jrxml(xml_text: str, spec_rules=None, target_jasper_version="auto", runtime=None) -> dict:
    """Runs automated Spec v9 checks against a generated JRXML string."""
    checks = []
    rules = spec_rules if spec_rules is not None else SPEC_RULES

    def add_check(name: str, passed: bool, detail: str):
        item = {"name": name, "passed": passed, "detail": detail}
        item.update(_xml_rule_metadata(name, rules))
        checks.append(item)

    try:
        cleaned = re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1)
        root = ET.fromstring(cleaned)
        add_check("Well-Formed XML Schema", True, "Parsed cleanly with ElementTree.")
    except ET.ParseError as exc:
        add_check("Well-Formed XML Schema", False, f"XML ParseError: {exc}")
        errors, warnings = _audit_counts(checks)
        return {"passed": False, "checks": checks, "errors": errors, "warnings": warnings}

    query_node = root.find("queryString")
    query_present = query_node is not None and bool((query_node.text or "").strip())
    add_check("Non-empty queryString", query_present, "SQL query is present." if query_present else "JRXML queryString is empty; the report has no SQL source.")
    checks[-1].update({"ruleId": "query_string_present", "severity": "warning", "fixAvailable": False})

    uuids = [el.attrib["uuid"] for el in root.iter() if "uuid" in el.attrib]
    unique_ok = len(uuids) == len(set(uuids)) and len(uuids) > 0
    add_check(
        "Unique Element UUIDs",
        unique_ok,
        f"{len(uuids)} UUIDs checked; {len(uuids) - len(set(uuids))} duplicates.",
    )

    p_names = {p.attrib.get("name", "") for p in root.findall("parameter")}
    params_ok = (
        ("lang" in p_names)
        and ("hscd" in p_names)
        and ("LANG" not in p_names)
        and ("HSCD" not in p_names)
    )
    add_check(
        "Lowercase Parameters (lang, hscd)",
        params_ok,
        f"Declared parameters: {', '.join(sorted(p_names))}",
    )

    fonts = list(root.iter("font"))
    bad_fonts = [
        f
        for f in fonts
        if f.attrib.get("fontName") != "DejaVu Sans"
        or f.attrib.get("pdfFontName") != "DejaVu Sans"
        or f.attrib.get("pdfEncoding") != "Identity-H"
        or f.attrib.get("isPdfEmbedded") != "true"
    ]
    add_check(
        "DejaVu Sans Identity-H Embedded Font",
        len(bad_fonts) == 0,
        f"Verified {len(fonts)} <font> tags; {len(bad_fonts)} non-compliant.",
    )

    ar_italic_violations = 0
    for el in root.iter():
        if el.tag in ("staticText", "textField"):
            rep_el = el.find("reportElement")
            pwe = rep_el.find("printWhenExpression") if rep_el is not None else None
            is_ar = (
                pwe is not None
                and pwe.text
                and '!"L".equalsIgnoreCase($P{lang})' in pwe.text
            )
            f_el = el.find(".//font")
            if (
                is_ar
                and f_el is not None
                and f_el.attrib.get("isItalic", "false").lower() == "true"
            ):
                ar_italic_violations += 1
    add_check(
        "Zero Italic on Arabic Text (No Square Glyphs)",
        ar_italic_violations == 0,
        f"{ar_italic_violations} Arabic elements with isItalic='true'.",
    )

    no_data_attr = root.attrib.get("whenNoDataType") == "NoDataSection"
    no_data_band = root.find("noData") is not None
    add_check(
        "Mandatory <noData> Section",
        no_data_attr and no_data_band,
        f"whenNoDataType='{root.attrib.get('whenNoDataType')}', <noData> present={no_data_band}.",
    )

    bad_style_tf = [tf for tf in root.iter("textField") if "style" in tf.attrib]
    add_check(
        "Schema-Safe Style Placement",
        len(bad_style_tf) == 0,
        f"{len(bad_style_tf)} <textField> tags with illegal direct style attribute.",
    )

    refs = _collect_references(root)
    unresolved = sum(len(v) for v in refs.values())
    add_check(
        "Expression Symbol Resolution",
        unresolved == 0,
        "No undeclared symbols." if unresolved == 0 else f"Unresolved symbols: {refs}",
    )
    add_check("Declared Field References", not refs["fields"], "All $F references are declared." if not refs["fields"] else f"Undeclared fields: {refs['fields']}")
    add_check("Declared Parameter References", not refs["parameters"], "All $P references are declared." if not refs["parameters"] else f"Undeclared parameters: {refs['parameters']}")

    en_rects = []
    ar_rects = []
    for el in root.iter():
        if el.tag in ("staticText", "textField"):
            rep = el.find("reportElement")
            pwe = rep.find("printWhenExpression") if rep is not None else None
            if rep is not None and pwe is not None and pwe.text:
                rect = (
                    rep.attrib.get("x"),
                    rep.attrib.get("y"),
                    rep.attrib.get("width"),
                    rep.attrib.get("height"),
                )
                if '!"L".equalsIgnoreCase($P{lang})' in pwe.text:
                    ar_rects.append(rect)
                elif '"L".equalsIgnoreCase($P{lang})' in pwe.text:
                    en_rects.append(rect)
    parity_ok = len(en_rects) == len(ar_rects) and en_rects == ar_rects
    add_check(
        "EN/AR Twin Non-Mirrored Geometry Parity",
        parity_ok,
        f"{len(en_rects)} EN elements matched 1:1 in (x, y, w, h) with {len(ar_rects)} AR twins.",
    )

    overlaps = []
    for band in root.iter("band"):
        items = []
        for el in list(band):
            if el.tag not in ("textField", "staticText", "image"):
                continue
            rep = el.find("reportElement")
            if rep is None:
                continue
            try:
                x, y = int(rep.attrib.get("x", 0)), int(rep.attrib.get("y", 0))
                width, height = int(rep.attrib.get("width", 0)), int(
                    rep.attrib.get("height", 0)
                )
            except ValueError:
                continue
            pwe = rep.find("printWhenExpression")
            branch = (pwe.text or "") if pwe is not None else ""
            items.append((x, y, width, height, branch, el.tag))
        for i, a in enumerate(items):
            for b in items[i + 1 :]:
                if a[4] and b[4] and a[4] != b[4]:
                    continue
                if (
                    a[0] < b[0] + b[2]
                    and b[0] < a[0] + a[2]
                    and a[1] < b[1] + b[3]
                    and b[1] < a[1] + a[3]
                ):
                    overlaps.append((a[0], a[1], b[0], b[1]))
    add_check(
        "Band Element Overlap Detection",
        len(overlaps) == 0,
        (
            "No unintended sibling overlaps."
            if not overlaps
            else f"Detected {len(overlaps)} sibling overlaps: {overlaps[:4]}"
        ),
    )

    column_width = int(root.attrib.get("columnWidth", 0) or 0)
    width_ok = column_width > 0 and all(
        int(rep.attrib.get("x", 0)) + int(rep.attrib.get("width", 0)) <= column_width
        for rep in root.iter("reportElement")
        if rep.attrib.get("x", "").isdigit() and rep.attrib.get("width", "").isdigit()
    )
    add_check(
        "Table Width Budget Check",
        width_ok,
        f"Rendered elements stay within columnWidth={column_width}.",
    )

    javac = shutil.which("javac")
    add_check(
        "Optional javac Expression Verification",
        True,
        (
            "javac available; JRXML expressions retained for runtime verification."
            if javac
            else "javac not found; optional compilation check skipped."
        ),
    )

    profile = jasper_target_profile(target_jasper_version)
    target_issues = []
    legacy_format = bool(re.search(r"<queryString\b[^>]*>\s*<!\[CDATA\[", xml_text, re.S))
    if profile["family"] == "7.x" and legacy_format:
        target_issues.extend(profile.get("compatibility", []))
    if profile.get("minor_version_differences") == "unverified":
        target_issues.append({"construct": "minor_version_differences", "status": "unverified", "severity": "warning", "message": "Exact minor-version element and attribute differences are unverified without the matching JasperReports JAR."})
    runtime_info = dict(runtime) if runtime is not None else dict(detect_jasper_runtime())
    runtime_target_warnings = check_target_against_runtime(target_jasper_version, runtime_info)
    target_issues.extend({"construct": "detected_runtime", "status": "warning", "severity": "warning", "message": warning} for warning in runtime_target_warnings)
    target_detail = "Target auto/current runtime: no target-specific changes applied."
    if profile["target"] != "auto":
        target_detail = f"Target {profile['target']} ({profile['parser']}). " + ("; ".join(x["message"] for x in target_issues) if target_issues else "No known unsupported constructs detected.")
    elif runtime_target_warnings:
        target_detail += " Detected runtime: " + "; ".join(runtime_target_warnings)
    if runtime_info.get("jasperVersion"):
        target_detail += " Detected JasperReports runtime %s." % runtime_info["jasperVersion"]
    add_check("target_compat", not target_issues, target_detail)
    checks[-1].update({"ruleId": "target_compat", "severity": "warning" if target_issues else "info", "fixAvailable": False, "target": profile["target"], "issues": target_issues, "targetWarnings": runtime_target_warnings})

    evaluated_ids={c.get("ruleId") for c in checks}
    for rule in rules:
        if rule.get("check") not in {"regex_absent", "regex_present", "attr_equals"} or rule.get("id") in evaluated_ids:
            continue
        passed, detail = _evaluate_generic_rule(rule, xml_text, root)
        add_check(rule.get("title", rule.get("id", "Custom rule")), passed, detail)

    errors, warnings = _audit_counts(checks)
    overall = errors == 0
    return {"passed": overall, "checks": checks, "errors": errors, "warnings": warnings}


# ==============================================================================
# 5. EMPTY INITIAL CONFIGURATION & SAMPLE TEMPLATE
# ==============================================================================


# ==============================================================================
# 6. EMBEDDED HTML STUDIO UI
# ==============================================================================


# ==============================================================================
# 7. HTTP SERVER HANDLER
# ==============================================================================
def initial_html_bytes(llm_settings=None) -> bytes:
    """Render the static shell once with an empty initial workspace."""
    global _INITIAL_HTML_CACHE
    if _INITIAL_HTML_CACHE is None:
        html = WEB_UI_HTML.replace(
            "__INITIAL_CONFIG__", json.dumps(EMPTY_CONFIG, ensure_ascii=False)
        ).replace("__SAMPLE_CONFIG__", json.dumps(DEFAULT_CONFIG, ensure_ascii=False))
        _INITIAL_HTML_CACHE = html.encode("utf-8")
    settings = llm_settings or {}
    if settings.get("model") or settings.get("embed_model"):
        disclosure = '<div class="preview-note" role="note">Optional model transmission is enabled. The report request and retrieved schema names, types, and comments will leave this machine. Query results, sample rows, credentials, and JDBC URLs are never sent.</div>'
        return _INITIAL_HTML_CACHE.replace(b"__LLM_DISCLOSURE__", disclosure.encode("utf-8"))
    return _INITIAL_HTML_CACHE.replace(b"__LLM_DISCLOSURE__", b"")


def allowed_jasper_roots(extra_home: str = "") -> list:
    roots = [extra_home, os.environ.get("JASPER_HOME", ""), r"C:\Program Files\Jaspersoft", "/opt/jasperreports"]
    return [str(Path(x).resolve()) for x in roots if x]


def is_allowed_jasper_home(value: str, allowlist=None) -> bool:
    if not value: return True
    candidate = Path(value).resolve()
    roots = allowlist or allowed_jasper_roots(JASPER_HOME_OVERRIDE)
    return any(candidate == Path(root) or Path(root) in candidate.parents for root in roots)


def resolve_params_path(value: str, params_dir: str) -> Path:
    if not value or not params_dir: raise ValueError("Invalid parameter sheet path")
    raw = Path(value)
    if raw.is_absolute(): raise ValueError("Invalid parameter sheet path")
    base = Path(params_dir).resolve(); candidate = (base / raw).resolve()
    if base not in candidate.parents: raise ValueError("Invalid parameter sheet path")
    if candidate.suffix.lower() not in (".csv", ".xlsx"): raise ValueError("Invalid parameter sheet path")
    if not candidate.is_file() or candidate.stat().st_size > MAX_REQUEST_BYTES: raise ValueError("Invalid parameter sheet path")
    return candidate


def request_allowed(handler) -> bool:
    server = handler.server
    port = server.server_port
    bound = str(server.server_address[0])
    allowed_hosts = {"localhost", "127.0.0.1", bound}
    if bound in ("0.0.0.0", "::"): allowed_hosts.add(detect_lan_ip())
    host_header = (handler.headers.get("Host") or "").split(":", 1)[0].lower()
    if host_header not in {x.lower() for x in allowed_hosts}: return False
    origin = handler.headers.get("Origin")
    if origin:
        try: origin_host = urlparse(origin).hostname
        except ValueError: return False
        if not origin_host or origin_host.lower() not in {x.lower() for x in allowed_hosts}: return False
        origin_port = urlparse(origin).port
        if origin_port and origin_port != port: return False
    return True


def is_loopback_bind(server) -> bool:
    """Return whether the server is bound only to a recognized loopback address."""
    address = getattr(server, "server_address", ())
    host = str(address[0] if isinstance(address, (tuple, list)) and address else "").strip()
    if host.lower().rstrip(".") == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        return address.is_loopback
    except ValueError:
        return False


class StudioHTTPServer(ThreadingHTTPServer):
    """Threading HTTP server with the per-instance Studio configuration."""

    params_dir: str
    work_dir: str
    jasper_home_override: str
    jasper_allowlist: list
    allow_db_over_lan: bool
    access_token: str
    read_only: bool
    https_enabled: bool
    audit_log: AuditLog
    rate_limiter: TokenBucketLimiter
    project_store: ProjectStore
    report_queue: ReportQueue
    glossary_store: GlossaryStore
    parameter_dictionary: dict
    current_project: dict
    history_limit: int


class StudioRequestHandler(BaseHTTPRequestHandler):
    server: StudioHTTPServer

    def __init__(self, *args, **kwargs):
        self._request_started = time.monotonic()
        self._audit_report_name = None
        super().__init__(*args, **kwargs)

    def handle_one_request(self):
        self._request_started = time.monotonic()
        self._audit_report_name = None
        super().handle_one_request()

    def end_headers(self):
        for name, value in security_headers().items():
            self.send_header(name, value)
        super().end_headers()

    def log_request(self, code="-", size="-"):
        audit_log = getattr(self.server, "audit_log", None)
        if audit_log:
            try:
                audit_log.write(
                    self.client_address[0] if self.client_address else "",
                    self.command,
                    self.path,
                    int(code) if str(code).isdigit() else 0,
                    int((time.monotonic() - self._request_started) * 1000),
                    self._audit_report_name,
                )
            except (OSError, ValueError, TypeError):
                LOGGER.exception("Audit log write failed")

    def log_message(self, format, *args):
        pass

    def _authenticated(self, path):
        expected = getattr(self.server, "access_token", "")
        if not expected:
            return True
        parsed = urlparse(self.path)
        token_values = parse_qs(parsed.query).get("token", [])
        if self.command == "GET" and path in ("/", "/index.html") and token_values:
            if len(token_values) == 1 and token_matches(token_values[0], expected):
                secure = "; Secure" if getattr(self.server, "https_enabled", False) else ""
                self.send_response(303)
                self.send_header("Set-Cookie", "hmis_studio_token=%s; Path=/; HttpOnly; SameSite=Strict; Max-Age=43200%s" % (token_values[0], secure))
                self.send_header("Location", "/")
                self.end_headers()
                return "redirect"
        if request_has_token(self.headers, expected, self.headers.get("Cookie", "")):
            return True
        if path.startswith("/api/"):
            self._send_json({"ok": False, "error": "Authentication required"}, 401)
        else:
            self.send_response(401)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Authentication required")
        return False

    def _rate_limit(self, path):
        heavy = {
            "/api/compile-jasper", "/api/preview", "/api/db/introspect",
            "/api/db/sample-rows", "/api/db/catalog", "/api/db/param-options", "/api/queue/add", "/api/rag-plan", "/api/rag-generate",
        }
        if path not in heavy:
            return True
        limiter = getattr(self.server, "rate_limiter", None)
        if limiter is None:
            return True
        allowed, retry_after = limiter.consume(self.client_address[0] if self.client_address else "unknown")
        if allowed:
            return True
        body = json.dumps({"ok": False, "error": "Rate limit exceeded"}).encode("utf-8")
        self.send_response(429)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Retry-After", str(retry_after))
        self.end_headers()
        self.wfile.write(body)
        return False

    def _read_only_blocked(self, path):
        if not getattr(self.server, "read_only", False):
            return False
        exact = {
            "/api/preview", "/api/sample-data/generate", "/api/compile-jasper",
            "/api/db/introspect", "/api/db/sample-rows", "/api/apply-params-sheet",
            "/api/db/catalog", "/api/db/param-options",
            "/api/queue/add", "/api/queue/mark-delivered", "/api/queue/retry",
            "/api/queue/cancel", "/api/project/save", "/api/project/delete",
            "/api/project/autosave",
            "/api/glossary", "/api/glossary/seed-from-catalog", "/api/glossary/import",
            "/api/params-dict", "/api/queue/skip", "/api/project/undo", "/api/project/redo",
            "/api/project/history", "/api/project/restore-version",
            "/api/project/push-undo",
            "/api/rag-generate", "/api/rag-memory/delete", "/api/rag-eval/history", "/api/rag-eval/history/delete",
        }
        return path in exact

    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not request_allowed(self): self.send_error(403, "Forbidden"); return
        path = urlparse(self.path).path
        auth = self._authenticated(path)
        if auth != True:
            return
        if path in ("/", "/index.html"):
            rendered_html = initial_html_bytes(getattr(self.server, "llm_settings", {}))
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(rendered_html)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(rendered_html)
        elif path == "/favicon.ico":
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif path == "/api/catalog":
            qs = parse_qs(urlparse(self.path).query)
            query = qs.get("q", [""])[0]
            try: limit = int(qs.get("limit", [300])[0])
            except ValueError: limit = 300
            catalog = load_builtin_catalog()
            total_columns = sum(
                len(t.get("columns", [])) for t in (catalog.get("tables") or {}).values() if isinstance(t, dict)
            )
            self._send_json({
                "available": bool(catalog.get("tableCount")),
                "tableCount": catalog.get("tableCount", 0),
                "totalColumns": total_columns,
                "format": str(catalog.get("format") or ""),
                "rows": builtin_catalog_rows(query, limit),
            })
        elif path == "/api/catalog/tables":
            qs = parse_qs(urlparse(self.path).query)
            prefix = qs.get("q", [""])[0]
            scope = qs.get("scope", ["tables"])[0]
            try: page = int(qs.get("page", [1])[0])
            except ValueError: page = 1
            try: page_size = int(qs.get("pageSize", [50])[0])
            except ValueError: page_size = 50
            self._send_json(catalog_tables_page(prefix, page, page_size, scope=scope))
        elif path == "/api/catalog/table-columns":
            qs = parse_qs(urlparse(self.path).query)
            table_name = qs.get("table", [""])[0]
            result = catalog_table_columns(table_name)
            self._send_json(result, 200 if result.get("found") else 404)
        elif path == "/api/catalog/table-relations":
            qs = parse_qs(urlparse(self.path).query)
            table_name = qs.get("table", [""])[0]
            self._send_json({"tableName": table_name, "relations": catalog_table_relations(table_name)})
        elif path == "/api/db/status":
            self._send_json(_public_db_status(self.server))
        elif path == "/api/local-reports":
            self._send_json(list_local_reports())
        elif path == "/api/runtime":
            runtime = dict(detect_jasper_runtime(getattr(self.server, "jasper_home_override", "")))
            runtime["jdbcJars"] = _allowed_jdbc_jars(getattr(self.server, "jasper_home_override", "")) if runtime.get("available") else []
            runtime["dbAllowed"] = is_loopback_bind(self.server) or bool(getattr(self.server, "https_enabled", False)) or bool(getattr(self.server, "allow_db_over_lan", False))
            runtime.update({"readOnly": bool(getattr(self.server, "read_only", False)), "authRequired": bool(getattr(self.server, "access_token", "")), "https": bool(getattr(self.server, "https_enabled", False))})
            runtime["historyLimit"] = int(getattr(self.server, "history_limit", 100))
            report_queue = getattr(self.server, "report_queue", None)
            runtime["queue"] = report_queue.counts() if report_queue else {}
            project_store = getattr(self.server, "project_store", None)
            runtime["autosaveKey"] = bool(project_store.recover_autosave()) if project_store else False
            runtime["dbStatus"] = _public_db_status(self.server)
            runtime["targetWarnings"] = check_target_against_runtime("auto", runtime)
            self._send_json(runtime)
        elif path == "/api/rag-eval/corpus":
            corpus_path = Path(__file__).with_name("examples") / "rag_eval_15.json"
            self._send_json({"source": "examples/rag_eval_15.json", "cases": load_cases(corpus_path)})
        elif path == "/api/rag-eval/history":
            self._send_json({"runs": load_history(self.server.work_dir)})
        elif path == "/api/rag-eval/analytics":
            metric = parse_qs(urlparse(self.path).query).get("metric", ["precision"])[0]
            self._send_json(eval_history_analytics(self.server.work_dir, metric))
        elif path == "/api/project/list":
            self._send_json({"projects": self.server.project_store.list_projects()})
        elif path == "/api/project/autosave/recover":
            autosave = self.server.project_store.recover_autosave()
            saved = self.server.project_store.list_projects()
            latest_saved = max((x.get("updatedAt", "") for x in saved), default="")
            if autosave and autosave.get("updatedAt", "") <= latest_saved:
                autosave = None
            self._send_json({"autosave": autosave})
        elif path == "/api/queue/status":
            full = parse_qs(urlparse(self.path).query).get("full", [""])[0] == "1"
            self._send_json({"items": self.server.report_queue.status(full=full)})
        elif path == "/api/queue/item":
            item_id = parse_qs(urlparse(self.path).query).get("id", [""])[0]
            item = self.server.report_queue.item(item_id)
            self._send_json({"item": item} if item else {"error": "Not found"}, 200 if item else 404)
        elif path == "/api/glossary":
            self._send_json(self.server.glossary_store.get())
        elif path == "/api/rag-memory":
            self._send_json({"mappings": load_memory(self.server.work_dir)})
        elif path == "/api/glossary/export":
            body = export_glossary_csv(self.server.glossary_store.get()["terms"]).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", "attachment; filename=glossary.csv")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/params-dict":
            self._send_json({"dictionary": self.server.parameter_dictionary})
        elif path == "/api/params-dict/export":
            import csv as _csv
            import io as _io
            stream = _io.StringIO(newline="")
            writer = _csv.writer(stream)
            writer.writerow(("name", "labelEn", "labelAr", "class", "default", "description", "usedBy"))
            used = parameter_used_by(self.server.parameter_dictionary, (self.server.current_project or {}).get("reports", []))
            for name, item in self.server.parameter_dictionary.items():
                writer.writerow((name, item.get("labelEn", ""), item.get("labelAr", ""), item.get("class", ""), item.get("default", ""), item.get("description", ""), "; ".join(used.get(name, []))))
            body = ("\ufeff" + stream.getvalue()).encode("utf-8")
            self.send_response(200); self.send_header("Content-Type", "text/csv; charset=utf-8"); self.send_header("Content-Disposition", "attachment; filename=parameter-dictionary.csv"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        elif path == "/api/params-dict/used-by":
            project = self.server.current_project or {}
            self._send_json({"usedBy": parameter_used_by(self.server.parameter_dictionary, project.get("reports", []))})
        elif path == "/api/archetypes":
            self._send_json({"archetypes": list_archetypes()})
        elif path in ("/api/fragments", "/api/fragment-overrides"):
            package_dir = Path(__file__).parent / "hmis_jrxml_studio" / "fragments"
            user_dir = (Path(self.server.work_dir) / "fragments").resolve()
            work_dir = Path(self.server.work_dir).resolve()
            if work_dir not in user_dir.parents:
                raise ValueError("Fragment directory must stay within --work-dir")
            loaded = load_fragment_overrides(package_dir, True, {}, user_dir)
            raw = {}
            for root in (package_dir, user_dir):
                for fragment_path in root.glob("*.json") if root.is_dir() else []:
                    raw[fragment_path.stem] = fragment_path.read_text(encoding="utf-8")
            self._send_json({"overrides": loaded["overrides"], "rejected": loaded["rejected"], "raw": raw, "folder": str(user_dir)})
        else:
            self.send_error(404, "Not Found")

    def _post_project_routes(self, path: str, data: dict) -> bool:
        if path == "/api/project/save":
            project = data.get("project", data)
            saved = self.server.project_store.save(project)
            self.server.current_project = saved
            self.server.parameter_dictionary = normalize_dictionary(saved.get("parameterDictionary", {}))
            self._send_json({"ok": True, "project": saved})
        elif path == "/api/project/load":
            loaded = self.server.project_store.load(data.get("name", ""))
            self.server.current_project = loaded
            self.server.parameter_dictionary = normalize_dictionary(loaded.get("parameterDictionary", {}))
            self._send_json({"ok": True, "project": loaded})
        elif path == "/api/project/delete":
            self.server.project_store.delete(data.get("name", ""))
            self._send_json({"ok": True})
        elif path == "/api/project/autosave":
            self.server.project_store.autosave(data.get("workspace", {}))
            self._send_json({"ok": True})
        elif path in ("/api/project/undo", "/api/project/redo"):
            report_id = data.get("reportId", "active")
            operation = self.server.project_store.undo if path.endswith("undo") else self.server.project_store.redo
            config = operation(report_id, data.get("current", {}))
            self._send_json({"ok": config is not None, "config": config})
        elif path == "/api/project/push-undo":
            self.server.project_store.push_config(data.get("reportId", "active"), data.get("config", {}), self.server.current_project)
            self._send_json({"ok": True})
        elif path == "/api/project/history":
            report_id = data.get("reportId", "active")
            if data.get("jrxml") is not None:
                versions = self.server.project_store.add_version(report_id, data.get("jrxml", ""), data.get("note", "Generated"), data.get("config"), data.get("audit"), self.server.current_project)
            else:
                versions = self.server.project_store.versions(report_id)
            self._send_json({"versions": [{"timestamp": x["timestamp"], "note": x["note"]} for x in versions]})
        elif path in ("/api/project/restore-version", "/api/project/compare-version"):
            version = self.server.project_store.restore_version(data.get("reportId", "active"), int(data.get("index", -1)))
            if path.endswith("compare-version"):
                self._send_json(structural_diff(version["jrxml"], data.get("current", "")))
            else:
                self._send_json(version)
        elif path == "/api/queue/add":
            self._send_json({"items": self.server.report_queue.add(data.get("reports", []), data.get("deliveryMode"))})
        elif path == "/api/queue/mark-delivered":
            self._send_json({"item": self.server.report_queue.mark_delivered(data.get("id", ""))})
        elif path == "/api/queue/retry":
            self._send_json({"item": self.server.report_queue.retry(data.get("id", ""))})
        elif path == "/api/queue/cancel":
            self._send_json({"item": self.server.report_queue.cancel(data.get("id", ""))})
        elif path == "/api/queue/skip":
            self._send_json({"item": self.server.report_queue.skip(data.get("id", ""))})
        elif path == "/api/logout":
            body = json.dumps({"ok": True}).encode("utf-8")
            self.send_response(200)
            self.send_header("Set-Cookie", "hmis_studio_token=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict" + ("; Secure" if getattr(self.server, "https_enabled", False) else ""))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        elif path == "/api/glossary":
            self._send_json(self.server.glossary_store.save(data.get("terms", [])))
        elif path == "/api/glossary/seed-from-catalog":
            self._send_json(self.server.glossary_store.seed_from_catalog(builtin_catalog_rows("", 60000)))
        elif path == "/api/glossary/import":
            filename = Path(str(data.get("filename") or "uploaded glossary.csv")).name
            rows, encoding = import_glossary_csv_with_encoding(base64.b64decode(data.get("content", ""), validate=True), filename)
            result = self.server.glossary_store.save(rows)
            result["encoding"] = encoding
            self._send_json(result)
        elif path == "/api/rag-memory/delete":
            self._send_json(delete_mappings(self.server.work_dir, data.get("indexes", []), data.get("keys", [])))
        elif path == "/api/params-dict":
            self.server.parameter_dictionary = normalize_dictionary(data.get("dictionary", {}))
            if self.server.current_project:
                self.server.current_project["parameterDictionary"] = self.server.parameter_dictionary
                self.server.current_project = self.server.project_store.save(self.server.current_project)
            result = {"ok": True, "dictionary": self.server.parameter_dictionary}
            if isinstance(data.get("config"), dict):
                result["config"] = apply_parameter_dictionary(data["config"], self.server.parameter_dictionary)
            self._send_json(result)
        else:
            return False
        return True

    def _post_authoring_routes(self, path: str, data: dict) -> bool:
        if path == "/api/archetype/apply":
            self._send_json(apply_archetype(data.get("id", ""), data.get("fields", []), data.get("config", {}), matcher=retrieve_report_context))
        elif path == "/api/rag-eval":
            cases = data.get("cases", [])
            if not isinstance(cases, list):
                raise ValueError("cases must be a JSON list")
            if len(cases) > 100:
                raise ValueError("cases may contain at most 100 items")
            schema_rows = data.get("schemaRows") or builtin_catalog_rows(data.get("schemaQuery", ""), 60000)
            def offline(request):
                return rag_plan_report(request, schema_rows=schema_rows, llm_settings={}).get("plan", {})
            self._send_json({"ok": True, "mode": "offline", "evaluation": evaluate_cases(cases, offline)})
        elif path == "/api/rag-eval/history":
            self._send_json({"run": save_run(self.server.work_dir, data.get("name", "Unnamed run"), data.get("evaluation", {}), data.get("mode", "offline"))})
        elif path == "/api/rag-eval/history/delete":
            self._send_json(delete_runs(self.server.work_dir, data.get("ids", [])))
        elif path == "/api/rag-eval/compare":
            self._send_json(compare_runs(self.server.work_dir, data.get("leftId", ""), data.get("rightId", "")))
        elif path == "/api/rag-eval/quality-gates":
            self._send_json(evaluate_quality_gates(self.server.work_dir, data.get("runId"), data.get("summary"), data.get("thresholds"), data.get("baselineId")))
        elif path == "/api/sql-draft":
            catalog_rows = data.get("schemaRows") or builtin_catalog_rows(data.get("schemaQuery", ""), 60000)
            draft = draft_sql(data.get("request", ""), catalog_rows, data.get("groups", []), lambda sql: lint_oracle_sql(sql, data.get("groups"), data.get("fields"), data.get("parameters")), terms=self.server.glossary_store.get().get("terms", []))
            self._send_json(draft)
        elif path == "/api/auto-width":
            cfg = apply_page_preset(data.get("config", {}))
            default_page_width = 842 if cfg.get("orientation") == "Landscape" else 595
            content_width = int(cfg.get("pageWidth", default_page_width)) - int(cfg.get("leftMargin", 36)) - int(cfg.get("rightMargin", 36))
            report = auto_column_widths_report(cfg.get("columns", []), content_width, data.get("catalogRows", []))
            self._send_json(report)
        elif path == "/api/fragment-overrides":
            fragment_dir = (Path(self.server.work_dir) / "fragments").resolve()
            work_dir = Path(self.server.work_dir).resolve()
            if work_dir not in fragment_dir.parents:
                raise ValueError("Fragment directory must stay within --work-dir")
            self._send_json({"overrides": load_fragment_overrides(fragment_dir)})
        elif path in ("/api/rag-plan", "/api/rag-generate"):
            raw_schema_rows = data.get("schemaRows") or builtin_catalog_rows(data.get("schemaQuery", ""), 60000)
            pinned_tables = data.get("pinnedTables") if isinstance(data.get("pinnedTables"), list) else []
            pinned_columns = data.get("pinnedColumns") if isinstance(data.get("pinnedColumns"), list) else []
            schema_rows, normalized_pinned_cols = _scope_schema_rows_to_pins(raw_schema_rows, pinned_tables, pinned_columns)
            if not schema_rows and (pinned_tables or pinned_columns):
                schema_rows = raw_schema_rows
            glossary_store = getattr(self.server, "glossary_store", None)
            terms = glossary_store.get().get("terms", []) if glossary_store else []
            has_pins = bool(pinned_tables or pinned_columns)
            join_rows = raw_schema_rows if has_pins else None
            if path == "/api/rag-plan":
                result = rag_plan_report(data.get("request", ""), data.get("config", {}), schema_rows, terms, data.get("plan"), data.get("editRequest", ""), getattr(self.server, "llm_settings", {}), join_schema_rows=join_rows)
                if normalized_pinned_cols and isinstance(result.get("plan"), dict) and not data.get("plan"):
                    existing = {(str(c.get("table", "")).upper(), str(c.get("column", "")).upper()) for c in result["plan"].get("columns", [])}
                    added_pin = False
                    for t, c in normalized_pinned_cols:
                        if (t, c) not in existing:
                            result["plan"].setdefault("columns", []).append({"table": t, "column": c, "field": c, "header_en": c, "header_ar": "", "reason": "pinned by user", "score": 1.0})
                            existing.add((t, c))
                            added_pin = True
                    result["plan"]["tables"] = sorted({str(x).upper() for x in result["plan"].get("tables", [])} | {t for t, _ in normalized_pinned_cols})
                    if added_pin:
                        result = rag_plan_report(data.get("request", ""), data.get("config", {}), schema_rows, terms, result["plan"], data.get("editRequest", ""), getattr(self.server, "llm_settings", {}), join_schema_rows=join_rows)
                self._send_json(result)
            else:
                result = _rag_generate_report(data.get("request", ""), data.get("config", {}), schema_rows, terms, data.get("plan"), data.get("sql"), data.get("editRequest", ""), getattr(self.server, "llm_settings", {}), join_schema_rows=join_rows)
                if data.get("planEdited") is True and result.get("jrxml"):
                    records = build_catalog_index(schema_rows, data.get("config", {}))
                    result["memoryMappingsSaved"] = learn_mappings(data.get("request", ""), result.get("plan", {}), records, self.server.work_dir)
                self._send_json(result)
        elif path == "/api/generate":
            self._post_generate(data)
        else:
            return False
        return True

    def _post_generate(self, data: dict) -> None:
        config = apply_page_preset(data)
        if data.get("useGlossary"):
            config = translate_config(config, self.server.glossary_store.get()["terms"])
        jrxml_str = build_jrxml(config)
        audit_res = audit_jrxml(jrxml_str, target_jasper_version=data.get("targetJasperVersion", "auto"))
        _add_config_audit_warnings(audit_res, config)
        payload = {"jrxml": jrxml_str, "audit": audit_res}
        charts = config.get("charts", [])
        if charts:
            declared = {str(f.get("name", "")) for f in config.get("fields", [])}
            chart_fields = [name for chart in charts for name in (chart.get("categoryField"), chart.get("valueField")) if name]
            missing = sorted(set(chart_fields) - declared)
            check = {"name": "Chart Fields Declared", "ruleId": "CHART_FIELDS_DECLARED", "severity": "error" if missing else "info", "passed": not missing, "detail": "Undeclared chart fields: " + ", ".join(missing) if missing else "All chart fields are declared."}
            audit_res["checks"].append(check)
            audit_res["errors"] += int(bool(missing))
            audit_res["passed"] = audit_res["errors"] == 0
        for label in untranslated_labels(config):
            audit_res["checks"].append({"name": "Arabic label translated", "ruleId": label["code"], "severity": "warning", "passed": False, "detail": "Arabic label has no Arabic characters: " + label["label"]})
            audit_res["warnings"] = audit_res.get("warnings", 0) + 1
        if data.get("excelFriendly"):
            payload["excelJrxml"] = excel_friendly_jrxml(jrxml_str)
        if data.get("sourceJrxml"):
            payload["diff"] = structural_diff(data["sourceJrxml"], jrxml_str)
        report_id = str(data.get("reportId") or data.get("reportName") or "active")
        self.server.project_store.add_version(report_id, jrxml_str, data.get("changeNote", "Generated"), config, audit_res, self.server.current_project)
        self._send_json(payload)

    def _post_compute_routes(self, path: str, data: dict) -> bool:
        if path == "/api/preview":
            xml_text = data.get("xml", "")
            params = data.get("params", {}) if isinstance(data.get("params"), dict) else {}
            lang = data.get("lang", "both")
            jasper_home = getattr(self.server, "jasper_home_override", "")
            target_ver = data.get("targetJasperVersion", "auto")
            want_xlsx = bool(data.get("includeXlsx") or str(data.get("exportFormat") or "").lower() == "xlsx")
            want_csv = bool(data.get("includeCsv") or str(data.get("exportFormat") or "").lower() == "csv")
            data_source = str(data.get("dataSource") or "sample").strip().lower()
            if data_source not in ("sample", "database", "auto"):
                data_source = "sample"
            try:
                row_limit = max(1, min(int(data.get("rowLimit", data.get("limit", 50)) or 50), 500))
            except (TypeError, ValueError):
                row_limit = 50
            raw_sample = data.get("sampleData", [])
            used_source = "sample"
            db_fallback_error = ""
            query_columns = []
            if data_source in ("database", "auto"):
                client_address = getattr(self, "client_address", None)
                peer = client_address[0] if client_address else ""
                local_peer = peer in ("127.0.0.1", "::1")
                creds = _resolve_db_request_credentials(data, self.server, local_peer)
                if local_peer and (not creds.get("jdbcUrl") or not creds.get("password")):
                    local_cfg = load_local_db_config(getattr(self.server, "work_dir", WORK_DIR_OVERRIDE))
                    if isinstance(local_cfg, dict):
                        for k in ("jdbcUrl", "username", "password", "driverJar", "driverClass"):
                            if not creds.get(k) and local_cfg.get(k):
                                creds[k] = str(local_cfg.get(k) or "").strip() if k != "password" else str(local_cfg.get(k) or "")
                jrxml_sql, declared_params = _extract_jrxml_query_and_params(xml_text)
                sql_text = str(data.get("sql") or jrxml_sql or "").strip()
                if not sql_text:
                    db_res = {"ok": False, "status": 400, "error": "Report JRXML has no <queryString> SQL to execute against Oracle."}
                elif not creds.get("jdbcUrl") or not creds.get("username"):
                    db_res = {"ok": False, "status": 400, "error": "Oracle JDBC URL and username are not configured. Set them in Oracle Data or studio_data/db_config.local.json."}
                else:
                    preview_binds, relax_params = _build_preview_test_binds(
                        sql_text, declared_params, user_params=params,
                        explicit_test_bind=data.get("testBind"), lang=lang, return_relax=True,
                    )
                    exec_sql = _relax_unspecified_preview_sql(sql_text, relax_params) if relax_params else sql_text
                    jdbc_res = preview_report_jdbc(
                        xml_text,
                        creds["jdbcUrl"], creds["username"], creds["password"],
                        exec_sql, preview_binds, params=params, lang=lang, row_limit=row_limit,
                        driver_jar=creds["driverJar"], driver_class=creds["driverClass"],
                        jasper_home=jasper_home, target_jasper_version=target_ver,
                        allow_external_driver_jar=local_peer,
                        want_xlsx=want_xlsx,
                        want_csv=want_csv,
                    )
                    if jdbc_res.get("ok"):
                        jdbc_res["dataSourceUsed"] = "database"
                        jdbc_res["fillMode"] = "jdbc"
                        jdbc_res["rowLimit"] = row_limit
                        self._send_json(jdbc_res, 200)
                        return True
                    if "Unknown column name" in str(jdbc_res.get("error") or ""):
                        db_res = query_database(
                            "sample-rows",
                            creds["jdbcUrl"], creds["username"], creds["password"],
                            exec_sql, row_limit, creds["driverJar"], creds["driverClass"],
                            jasper_home, preview_binds, allow_external_driver_jar=local_peer,
                        )
                    else:
                        db_res = jdbc_res
                if db_res.get("ok"):
                    raw_sample = db_res.get("rows", [])
                    query_columns = db_res.get("columns", [])
                    used_source = "database"
                else:
                    db_err = str(db_res.get("error") or "Live Oracle query failed.")
                    if data_source == "database":
                        fail_payload = {
                            "ok": False,
                            "error": db_err,
                            "dataSourceUsed": "database",
                        }
                        for k in ("oraCode", "meaning", "hint"):
                            if db_res.get(k) is not None:
                                fail_payload[k] = db_res.get(k)
                        self._send_json(fail_payload, db_res.get("status", 200))
                        return True
                    db_fallback_error = db_err
                    if not raw_sample:
                        gen = generate_sample_data(xml_text, min(row_limit, 50), data.get("reportName", "report"), None, getattr(self.server, "work_dir", WORK_DIR_OVERRIDE))
                        if gen.get("ok"):
                            raw_sample = gen.get("rows", [])
            if isinstance(raw_sample, list):
                raw_sample = _normalize_preview_rows(raw_sample, xml_text)
            encoded_sample = json.dumps(raw_sample, ensure_ascii=False).encode("utf-8") if not isinstance(raw_sample, str) else raw_sample.encode("utf-8")
            if len(encoded_sample) > PREVIEW_MAX_BYTES:
                self._send_json({"ok": False, "error": "sample data exceeds 2 MB preview limit"}, 413)
                return True
            result = preview_report(xml_text, raw_sample, params, lang, jasper_home, target_ver, want_xlsx=want_xlsx, want_csv=want_csv)
            result["dataSourceUsed"] = used_source
            result["rowCount"] = len(raw_sample) if isinstance(raw_sample, list) else 0
            if query_columns:
                result["queryColumns"] = query_columns
            if db_fallback_error:
                result["dbFallbackError"] = db_fallback_error
                result.setdefault("warnings", []).append("Live Oracle query failed (%s); fell back to synthetic sample data." % db_fallback_error)
            self._send_json(result, 503 if not result.get("ok") and str(result.get("error", "")).startswith("runtime unavailable") else 200)
        elif path == "/api/sample-data/generate":
            result = generate_sample_data(data.get("xml", ""), data.get("rows", 10), data.get("reportName", "report"), data.get("glossary"), getattr(self.server, "work_dir", WORK_DIR_OVERRIDE))
            self._send_json(result)
        elif path in ("/api/db/introspect", "/api/db/sample-rows"):
            client_address = getattr(self, "client_address", None)
            peer = client_address[0] if client_address else ""
            local_peer = peer in ("127.0.0.1", "::1")
            creds = _resolve_db_request_credentials(data, self.server, local_peer)
            result = query_database("introspect" if path.endswith("introspect") else "sample-rows", creds["jdbcUrl"], creds["username"], creds["password"], data.get("sql", data.get("query", "")), data.get("limit", 50), creds["driverJar"], creds["driverClass"], getattr(self.server, "jasper_home_override", ""), data.get("testBind", {}), allow_external_driver_jar=local_peer)
            status = result.get("status", 503 if not result.get("ok") and str(result.get("error", "")).startswith("runtime unavailable") else 200)
            self._send_json(result, status)
        elif path == "/api/db/param-options":
            client_address = getattr(self, "client_address", None)
            peer = client_address[0] if client_address else ""
            local_peer = peer in ("127.0.0.1", "::1")
            creds = _resolve_db_request_credentials(data, self.server, local_peer)
            if local_peer and (not creds.get("jdbcUrl") or not creds.get("password")):
                local_cfg = load_local_db_config(getattr(self.server, "work_dir", WORK_DIR_OVERRIDE))
                if isinstance(local_cfg, dict):
                    for k in ("jdbcUrl", "username", "password", "driverJar", "driverClass"):
                        if not creds.get(k) and local_cfg.get(k):
                            creds[k] = str(local_cfg.get(k) or "").strip() if k != "password" else str(local_cfg.get(k) or "")
            names = data.get("names") if isinstance(data.get("names"), list) else []
            result = fetch_param_lookup_options(names, creds, getattr(self.server, "jasper_home_override", ""), local_peer=local_peer)
            self._send_json(result, 200)
        elif path == "/api/db/catalog":
            client_address = getattr(self, "client_address", None)
            peer = client_address[0] if client_address else ""
            local_peer = peer in ("127.0.0.1", "::1")
            work_dir = getattr(self.server, "work_dir", None)
            refresh = bool(data.get("refresh") or data.get("force"))
            if work_dir and not refresh and data.get("useCachedIfPresent"):
                cached = load_oracle_catalog(work_dir)
                if cached and cached.get("tables"):
                    cached_rows = catalog_payload_to_rows(cached)
                    self._send_json({
                        "ok": True,
                        "rows": cached_rows,
                        "rowCount": len(cached_rows),
                        "pageCount": 0,
                        "pageSize": 0,
                        "complete": True,
                        "fromCache": True,
                        "savedCatalog": catalog_status(work_dir),
                    }, 200)
                    return True
            creds = _resolve_db_request_credentials(data, self.server, local_peer)
            req_schemas = _parse_db_schemas(data.get("schemas")) if "schemas" in data else list(getattr(self.server, "db_schemas", []) or [])
            def read_page(_offset, page_size, sql, binds):
                return query_database(
                    "sample-rows", creds["jdbcUrl"],
                    creds["username"], creds["password"],
                    sql, page_size, creds["driverJar"], creds["driverClass"],
                    getattr(self.server, "jasper_home_override", ""), binds,
                    allow_external_driver_jar=local_peer,
                )
            try:
                result = fetch_oracle_catalog(read_page, schemas=req_schemas or None)
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
                return True
            if result.get("ok") and work_dir and not bool(getattr(self.server, "read_only", False)):
                try:
                    saved = save_oracle_catalog(work_dir, result["rows"], jdbc_url=creds["jdbcUrl"])
                    invalidate_builtin_catalog_cache()
                    result["savedCatalog"] = saved
                except (OSError, ValueError) as exc:
                    result["cacheWarning"] = str(exc)
            status = result.get("status", 200 if result.get("ok") else 503)
            self._send_json(result, status)
        else:
            return False
        return True

    def _post_sql_routes(self, path: str, data: dict) -> bool:
        if path == "/api/parse-sql":
            self._send_json(parse_oracle_sql(data.get("sql", "")))
        elif path == "/api/lint-sql":
            self._send_json({"findings": lint_oracle_sql(data.get("sql", ""), data.get("groups"), data.get("fields"), data.get("parameters"))})
        elif path == "/api/fix":
            before = data.get("xml", "")
            result = apply_fixes(before, data.get("fixIds"))
            result["audit"] = audit_jrxml(result["xml"])
            result["structuralDiff"] = structural_diff(before, result["xml"])
            self._send_json(result)
        elif path == "/api/parse-params-sheet":
            source = resolve_params_path(data.get("path", ""), getattr(self.server, "params_dir", PARAMS_DIR_OVERRIDE))
            dictionary, encoding = read_parameter_dictionary_with_encoding(source)
            self._send_json({"dictionary": dictionary, "encoding": encoding})
        elif path == "/api/apply-params-sheet":
            raw_bytes = base64.b64decode(data.get("content", ""), validate=True)
            filename = Path(str(data.get("filename") or "uploaded parameter sheet")).name
            source = io.BytesIO(raw_bytes)
            source.name = filename
            dictionary, encoding = read_parameter_dictionary_with_encoding(source)
            self._send_json({"dictionary": dictionary, "encoding": encoding, "config": apply_parameter_dictionary(data.get("config", {}), dictionary)})
        elif path == "/api/diff":
            self._send_json(structural_diff(data.get("before", ""), data.get("after", "")))
        elif path == "/api/parse-schema":
            raw_bytes = base64.b64decode(data.get("content", ""), validate=True)
            filename = Path(str(data.get("filename") or "uploaded schema")).name
            source = io.BytesIO(raw_bytes)
            source.name = filename
            self._send_json(parse_schema_export(source))
        elif path == "/api/fix-order-by":
            updated, notes = sync_query_order_by(data.get("sql", ""), data.get("groups", []))
            self._send_json({"sql": updated, "changeNotes": notes})
        elif path == "/api/parse-jrxml":
            if data.get("xmlBase64") is not None:
                filename = Path(str(data.get("filename") or "uploaded.jrxml")).name
                xml_text = decode_xml_bytes(base64.b64decode(data.get("xmlBase64", ""), validate=True), filename)
                parsed = parse_existing_jrxml(xml_text)
                parsed["sourceXml"] = xml_text
                self._send_json(parsed)
            else:
                self._send_json(parse_existing_jrxml(data.get("xml", "")))
        elif path == "/api/local-reports/load":
            self._send_json(load_local_report(data.get("path", "")))
        else:
            return False
        return True

    def _post_runtime_routes(self, path: str, data: dict) -> bool:
        if path == "/api/runtime":
            requested_home = data.get("jasperHome", "") or ""
            allowlist = getattr(self.server, "jasper_allowlist", allowed_jasper_roots())
            if not is_allowed_jasper_home(requested_home, allowlist):
                raise ValueError("Invalid JasperReports home")
            if "jasperHome" in data:
                setattr(self.server, "jasper_home_override", requested_home)
            runtime = dict(detect_jasper_runtime(getattr(self.server, "jasper_home_override", "")))
            runtime["jdbcJars"] = _allowed_jdbc_jars(getattr(self.server, "jasper_home_override", "")) if runtime.get("available") else []
            runtime["dbAllowed"] = is_loopback_bind(self.server) or bool(getattr(self.server, "https_enabled", False)) or bool(getattr(self.server, "allow_db_over_lan", False))
            runtime.update({"readOnly": bool(getattr(self.server, "read_only", False)), "authRequired": bool(getattr(self.server, "access_token", "")), "https": bool(getattr(self.server, "https_enabled", False))})
            report_queue = getattr(self.server, "report_queue", None)
            runtime["queue"] = report_queue.counts() if report_queue else {}
            project_store = getattr(self.server, "project_store", None)
            runtime["autosaveKey"] = bool(project_store.recover_autosave()) if project_store else False
            runtime["targetWarnings"] = check_target_against_runtime("auto", runtime)
            self._send_json(runtime)
        elif path == "/api/compile-jasper":
            requested_home = data.get("jasperHome", "") or ""
            allowlist = getattr(self.server, "jasper_allowlist", allowed_jasper_roots())
            if not is_allowed_jasper_home(requested_home, allowlist):
                raise ValueError("Invalid JasperReports home")
            result = compile_jrxml_to_jasper(data.get("xml", ""), requested_home or getattr(self.server, "jasper_home_override", ""), data.get("targetJasperVersion", "auto"))
            self._send_json(result)
        elif path == "/api/validate-jasper":
            self._post_validate_jasper(data)
        else:
            return False
        return True

    def _post_validate_jasper(self, data: dict) -> None:
        file_name = Path(data.get("fileName", "report.jasper")).name
        if Path(file_name).suffix.lower() != ".jasper":
            raise ValueError("Only compiled .jasper files are accepted")
        raw_bytes = base64.b64decode(data.get("content", ""), validate=True)
        if not raw_bytes:
            raise ValueError(".jasper file is empty")
        if len(raw_bytes) > MAX_REQUEST_BYTES:
            raise ValueError(".jasper file is too large")
        self._send_json({"ok": True, "size": len(raw_bytes), "sha256": hashlib.sha256(raw_bytes).hexdigest(), "fileName": file_name, "format": "jasper-binary"})

    def _post_bundle_routes(self, path: str, data: dict) -> bool:
        if path != "/api/bundle-zip":
            return False
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in data.get("files", []):
                fname = Path(item.get("filename", "report_j.jrxml")).name
                if item.get("binary") or item.get("contentBase64"):
                    zf.writestr(fname, base64.b64decode(item.get("contentBase64", "")))
                else:
                    zf.writestr(fname, item.get("content", ""))
        self._send_json({"zipBase64": base64.b64encode(buf.getvalue()).decode("ascii")})
        return True

    def _dispatch_post(self, path: str, data: dict) -> None:
        handlers = (
            self._post_project_routes,
            self._post_authoring_routes,
            self._post_compute_routes,
            self._post_sql_routes,
            self._post_runtime_routes,
            self._post_bundle_routes,
        )
        for handler in handlers:
            if handler(path, data):
                return
        self.send_error(404, "Not Found")

    def do_POST(self) -> None:
        if not request_allowed(self): self.send_error(403, "Forbidden"); return
        path = urlparse(self.path).path
        if not self._authenticated(path):
            return
        if self._read_only_blocked(path):
            self._send_json({"ok": False, "error": "Studio is in read-only mode"}, 403)
            return
        if not self._rate_limit(path):
            return
        if not (self.headers.get("Content-Type", "").lower().split(";", 1)[0] == "application/json"):
            self.send_error(415, "Unsupported Media Type"); return
        if path in ("/api/db/introspect", "/api/db/sample-rows", "/api/db/catalog", "/api/db/param-options") and not (
            is_loopback_bind(self.server) or bool(getattr(self.server, "https_enabled", False)) or bool(getattr(self.server, "allow_db_over_lan", False))
        ):
            self._send_json({"ok": False, "error": "Database tools on a non-loopback bind require HTTPS or --allow-db-over-lan."}, 403)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
        except (TypeError, ValueError):
            self._send_json({"error": "Invalid Content-Length"}, 400)
            return
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._send_json({"error": f"Request body exceeds {MAX_REQUEST_BYTES} bytes"}, 413)
            return
        try:
            raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        except UnicodeDecodeError:
            self._send_json({"error": "Request body must be UTF-8"}, 400)
            return
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            self._send_json({"error": "Invalid JSON body"}, 400)
            return
        if not isinstance(data, dict):
            LOGGER.error("Invalid request: expected a JSON object")
            self._send_json({"error": "Invalid request"}, 400)
            return
        config = data.get("config", {})
        self._audit_report_name = data.get("reportName") or (config.get("reportName") if isinstance(config, dict) else None)
        try:
            self._dispatch_post(path, data)
        except ValueError as exc:
            if str(exc).startswith("Could not decode "):
                self._send_json({"error": str(exc)}, 400)
                return
            if path == "/api/rag-generate":
                LOGGER.info("Report generation request rejected: %s", exc)
                self._send_json({"error": "Invalid request"}, 400)
                return
            LOGGER.warning("Invalid request on %s: %s", path, exc)
            self._send_json({"error": "Invalid request"}, 400)
        except (KeyError, TypeError, ET.ParseError) as exc:
            LOGGER.warning("Invalid request on %s: %s", path, exc)
            self._send_json({"error": "Invalid request"}, 400)
        except Exception:
            LOGGER.exception("Server error")
            self._send_json({"error": "Server error"}, 500)

# ==============================================================================
# 8. ENTRY POINT (WEB UI + CLI BATCH MODE)
# ==============================================================================
def detect_lan_ip() -> str:
    """Return the best local LAN address for sharing the bound web server."""
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        address = probe.getsockname()[0]
        probe.close()
        if address and not address.startswith("127."):
            return address
    except OSError:
        pass
    try:
        address = socket.gethostbyname(socket.gethostname())
        if address and not address.startswith("127."):
            return address
    except OSError:
        pass
    return "127.0.0.1"


def main():
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description="HMIS JRXML Report Studio & Generator (DMS Light Mode Spec v9)"
    )
    parser.add_argument(
        "input_jrxml", nargs="?", help="Optional input .jrxml file to restyle via CLI"
    )
    parser.add_argument("-o", "--output", help="Output .jrxml path for CLI mode")
    parser.add_argument("--title-en", help="English report title")
    parser.add_argument("--title-ar", help="Arabic report title")
    parser.add_argument(
        "--port", type=int, default=8765, help="HTTP server port (default: 8765)"
    )
    parser.add_argument(
        "--host", default="127.0.0.1", help="HTTP bind address (use 0.0.0.0 to allow LAN access; default: 127.0.0.1)"
    )
    parser.add_argument(
        "--allow-db-over-lan", action="store_true", default=False,
        help="Explicitly allow database endpoints on non-loopback binds without HTTPS",
    )
    parser.add_argument("--token", help="Require this access token for all HTTP routes")
    parser.add_argument("--read-only", action="store_true", help="Block disk writes, Java execution, and database connections")
    parser.add_argument("--https", nargs="+", metavar="CERT_OR_AUTO", help="Enable HTTPS with CERT KEY, or --https auto for a local self-signed certificate")
    parser.add_argument("--no-audit-log", action="store_true", help="Disable the rotating studio_data/audit.log")
    parser.add_argument("--rate-limit", type=int, default=20, help="Per-IP rate limit for heavy endpoints, requests per minute (default: 20)")
    parser.add_argument(
        "--no-browser", action="store_true", help="Do not auto-open browser"
    )
    parser.add_argument(
        "--params-sheet", help="REPORTPARAMETERS.xlsx or CSV dictionary"
    )
    parser.add_argument("--params-dir", help="Sandbox directory for parameter sheets (default: ./params next to the script)")
    parser.add_argument("--work-dir", help="Sandbox directory for generated sample data (default: ./studio_data next to the script)")
    parser.add_argument(
        "--batch-dir", help="Batch input directory containing JRXML files"
    )
    parser.add_argument("--out-dir", help="Batch output directory")
    parser.add_argument(
        "--lint-sql",
        action="store_true",
        help="Lint the input report SQL and print findings",
    )
    parser.add_argument(
        "--jasper-home",
        default=None,
        help="JasperReports/Jaspersoft installation directory (auto-detected when omitted)",
    )
    parser.add_argument("--java-home", default=None, help="JDK installation directory (takes precedence over JAVA_HOME)")
    parser.add_argument("--compile-jasper", action="store_true", help="Compile generated JRXML to .jasper when available")
    parser.add_argument("--spec-rules", help="Override data-driven Spec v9 rules JSON")
    parser.add_argument("--check", nargs="?", const="golden", metavar="DIR", help="Check committed golden JRXML outputs")
    parser.add_argument("--golden-update", metavar="DIR", help="Regenerate golden expected JRXML files")
    parser.add_argument("--db-check", action="store_true", help="Test the Oracle JDBC connection step by step (run on a machine that can reach the database)")
    parser.add_argument("--jdbc-url", default="jdbc:oracle:thin:@192.168.1.60:1521:jwebdb", help="JDBC URL for --db-check")
    parser.add_argument("--db-user", default="", help="Database user for --db-check")
    parser.add_argument("--driver-jar", default="", help="Path to ojdbc jar for --db-check")
    parser.add_argument("--driver-class", default="", help="JDBC driver class for --db-check (default: auto)")
    parser.add_argument("--no-auto-db", action="store_true", help="Skip automatic local Oracle connection and one-time catalog caching on startup")
    parser.add_argument("--refresh-db-catalog", action="store_true", help="Re-fetch and overwrite the cached Oracle tables/columns catalog on startup")
    parser.add_argument("--db-schemas", default="", help="Comma-separated Oracle schema names to include in catalog refresh (e.g. HMIS,FMIS); omit to query USER_TAB_COLUMNS")
    parser.add_argument("--audit-only", metavar="FILE", help="Audit a JRXML file without generating output")
    parser.add_argument("--target-jasper-version", default="auto", help="JRXML compatibility target: auto, 6.x, 6.20.6, 7.x, or 7.0.x")
    parser.add_argument("--queue", action="store_true", help="Write a serialized queue summary for --batch-dir")
    parser.add_argument("--queue-delivery-timeout", type=float, default=0, metavar="SECONDS", help="Fail a waiting manual queue item after N seconds (0 waits forever)")
    parser.add_argument("--history-limit", type=int, default=100, help="Maximum in-memory undo snapshots per report")
    parser.add_argument("--page-preset", choices=sorted(PAGE_PRESETS), help="Opt-in A4/A3 page and margin preset")
    parser.add_argument("--excel-friendly", action="store_true", help="Also write an Excel-friendly _x.jrxml derivative")
    parser.add_argument("--archetype", help="Apply a built-in archetype to fields parsed from input JRXML")
    parser.add_argument("--describe", help="Describe a report to plan or generate with the offline catalog RAG")
    parser.add_argument("--schema", help="TOAD schema export (.csv or .xlsx) for --describe")
    parser.add_argument("--out", help="Output JRXML path for --describe (separate from the existing --output)")
    parser.add_argument("--plan-only", action="store_true", help="Print the offline ReportPlan JSON without creating JRXML")
    parser.add_argument("--llm-url", default="http://127.0.0.1:11434/v1", help="OpenAI-compatible endpoint base URL (default: local Ollama)")
    parser.add_argument("--llm-model", default="", help="Optional chat model name; enables model-assisted report planning")
    parser.add_argument("--llm-allow-remote", action="store_true", help="Allow transmitting request and retrieved schema metadata to a non-localhost endpoint")
    parser.add_argument("--llm-embed-model", default="", help="Optional embeddings model; enables semantic reranking and local metadata-vector caching")
    parser.add_argument("--rag-eval", metavar="FILE", help="Evaluate offline RAG plans from a JSON case list")
    parser.add_argument("--rag-quality-threshold", action="append", default=[], metavar="METRIC=VALUE", help="Add an aggregate RAG quality gate; repeatable (for example precision=0.80)")
    parser.add_argument("--rag-quality-json-out", metavar="FILE", help="Write an aggregate-only RAG quality JSON artifact")
    parser.add_argument("--rag-quality-verify", metavar="FILE", help="Verify a Phase 10 aggregate quality artifact against --rag-eval input")
    parser.add_argument("--rag-quality-compare", nargs=2, metavar=("LEFT", "RIGHT"), help="Compare two aggregate RAG quality artifacts")
    args = parser.parse_args()
    global JASPER_HOME_OVERRIDE, PARAMS_DIR_OVERRIDE, WORK_DIR_OVERRIDE, SPEC_RULES
    WORK_DIR_OVERRIDE = str(Path(args.work_dir or Path(__file__).with_name("studio_data")).resolve())
    cache_root = Path(WORK_DIR_OVERRIDE)
    llm_settings = {"url": args.llm_url, "model": args.llm_model, "embed_model": args.llm_embed_model, "allow_remote": args.llm_allow_remote, "cache_path": str(cache_root / "rag_embeddings.json")}
    if args.spec_rules: SPEC_RULES=load_spec_rules(args.spec_rules)
    if args.rag_quality_compare:
        try:
            comparison = compare_quality_artifacts(args.rag_quality_compare[0], args.rag_quality_compare[1])
        except (OSError, ValueError, TypeError) as exc:
            parser.error(str(exc))
        print(json.dumps(comparison, ensure_ascii=False, indent=2, sort_keys=True))
        sys.exit(0 if comparison["compatible"] and not comparison["regressed"] else 5)
    if args.rag_eval:
        if any((args.describe is not None, args.input_jrxml, args.batch_dir, args.audit_only, args.check, args.golden_update, args.output)):
            parser.error("--rag-eval cannot be combined with report generation, audit, batch, or golden modes")
        try:
            cases = load_cases(args.rag_eval)
            schema_rows = parse_schema_export(args.schema)["rows"] if args.schema else builtin_catalog_rows("", 60000)
        except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
            parser.error("could not read RAG evaluation input: %s" % exc)
        if args.rag_quality_verify:
            try:
                expected = parse_threshold_specs(args.rag_quality_threshold) if args.rag_quality_threshold else None
                verification = verify_quality_artifact(args.rag_quality_verify, args.rag_eval, expected)
            except (OSError, ValueError, TypeError) as exc:
                parser.error(str(exc))
            print(json.dumps(verification, ensure_ascii=False, indent=2, sort_keys=True))
            sys.exit(0 if verification["valid"] else 4)
        def offline(request):
            return rag_plan_report(request, schema_rows=schema_rows, llm_settings={})["plan"]
        model = None
        if args.llm_model:
            def model(request):
                return rag_plan_report(request, schema_rows=schema_rows, llm_settings=llm_settings)["plan"]
        if args.rag_quality_json_out and not args.rag_quality_threshold:
            parser.error("--rag-quality-json-out requires at least one --rag-quality-threshold")
        try:
            thresholds = parse_threshold_specs(args.rag_quality_threshold)
        except ValueError as exc:
            parser.error(str(exc))
        evaluation = evaluate_cases(cases, offline, model)
        if thresholds:
            offline_summary = evaluation.get("offline", {})
            quality = evaluate_quality_gates(WORK_DIR_OVERRIDE, summary=offline_summary, thresholds=thresholds)
            artifact = {"evaluation": {"offline": aggregate_summary(offline_summary)}, "provenance": provenance(args.rag_eval, len(cases), thresholds), "quality": quality}
            output = json.dumps(artifact, ensure_ascii=False, indent=2, sort_keys=True)
            print(output)
            if args.rag_quality_json_out:
                output_path = Path(args.rag_quality_json_out)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(output + "\n", encoding="utf-8")
            sys.exit(0 if quality["passed"] else 3)
        print(json.dumps(evaluation, ensure_ascii=False, indent=2))
        sys.exit(0)
    if args.rag_quality_threshold or args.rag_quality_json_out or args.rag_quality_verify or args.rag_quality_compare:
        parser.error("RAG quality options require --rag-eval")
    if args.describe is not None:
        if not args.describe.strip():
            parser.error("--describe requires a non-empty request")
        if args.input_jrxml or args.batch_dir or args.audit_only or args.golden_update or args.check or args.output:
            parser.error("--describe cannot be combined with input JRXML, --batch-dir, audit/golden modes, or --output; use --out for its JRXML")
        if args.plan_only and args.out:
            parser.error("--plan-only prints JSON to stdout; omit --out")
        if not args.plan_only and not args.out:
            parser.error("--out is required with --describe unless --plan-only is set")
        if args.schema:
            try:
                schema_result = parse_schema_export(args.schema)
                schema_rows = schema_result["rows"]
                print("[INFO] Schema input encoding: %s" % schema_result["encoding"], file=sys.stderr)
            except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError) as exc:
                parser.error("could not read --schema: %s" % exc)
        else:
            schema_rows = builtin_catalog_rows("", 60000)
        if args.plan_only:
            result = rag_plan_report(args.describe, schema_rows=schema_rows, llm_settings=llm_settings)
            print(json.dumps(result["plan"], ensure_ascii=False, indent=2))
            sys.exit(0)
        result = _rag_generate_report(args.describe, schema_rows=schema_rows, llm_settings=llm_settings)
        if not result.get("jrxml"):
            print(json.dumps({"plan": result.get("plan", {}), "generationNote": result.get("generationNote", "No JRXML was created.")}, ensure_ascii=False, indent=2), file=sys.stderr)
            sys.exit(1)
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        write_xml_utf8(out_path, result["jrxml"])
        print("[OK] Generated JRXML from the reviewed offline SQL draft -> %s" % out_path)
        print(result.get("generationNote", "Review the SQL before use."))
        sys.exit(0)
    if args.schema or args.out or args.plan_only:
        parser.error("--schema, --out, and --plan-only require --describe")
    if args.db_check:
        import getpass
        password = os.environ.get("HMIS_DB_PASSWORD") or getpass.getpass("Database password (not stored): ")
        user = args.db_user or input("Database user: ").strip()
        jar = args.driver_jar
        if not jar:
            jars = find_driver_jars([args.jasper_home] if getattr(args, "jasper_home", "") else [])
            print("No --driver-jar given. ojdbc jars found: " + (", ".join(jars) if jars else "none"))
            jar = jars[0] if jars else ""
            if jar: print("Using " + jar)
        result = run_connection_check(args.jdbc_url, user, password, jar, args.driver_class, getattr(args, "java_home", "") or "")
        print(format_db_check_report(result)); sys.exit(0 if result["ok"] else 1)
    if args.audit_only:
        result=audit_jrxml(read_xml_text(args.audit_only), target_jasper_version=args.target_jasper_version); print(json.dumps(result,ensure_ascii=False,indent=2)); print("Report-Maker 5: %d ok, %d failed, %d warnings" % (int(bool(result["passed"])), int(not result["passed"]), int(result.get("warnings", 0)))); sys.exit(0 if result["passed"] else 1)
    if args.golden_update:
        Path(args.golden_update).mkdir(parents=True, exist_ok=True)
        for inp in sorted(Path(args.golden_update).glob("*.input.jrxml")):
            expected=inp.with_name(inp.name.replace(".input.jrxml",".expected.jrxml")); cfg={**copy.deepcopy(EMPTY_CONFIG),**parse_existing_jrxml(read_xml_text(inp))}; write_xml_utf8(expected, build_jrxml(cfg))
        print(f"[OK] Golden files updated in {args.golden_update}"); print("Report-Maker 5: 1 ok, 0 failed, 0 warnings"); sys.exit(0)
    if args.check:
        results=check_goldens(args.check)
        for p,ok,detail in results:
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {p}: {detail}")
        passed = sum(1 for _p, ok, _detail in results if ok)
        print("Report-Maker 5: %d ok, %d failed, 0 warnings" % (passed, len(results) - passed))
        sys.exit(0 if results and all(ok for _,ok,_ in results) else 1)
    runtime_setup = (
        auto_configure_jasper_environment(args.jasper_home, args.java_home)
        if args.java_home else auto_configure_jasper_environment(args.jasper_home)
    )
    detected_ireport = runtime_setup.get("ireport") or {}
    JASPER_HOME_OVERRIDE = (
        args.jasper_home
        or detected_ireport.get("jasper_home")
        or os.environ.get("JASPER_HOME", "")
    )
    PARAMS_DIR_OVERRIDE = str(Path(args.params_dir or Path(__file__).with_name("params")).resolve())
    WORK_DIR_OVERRIDE = str(Path(args.work_dir or Path(__file__).with_name("studio_data")).resolve())

    if args.batch_dir:
        if not args.out_dir:
            parser.error("--out-dir is required with --batch-dir")
        if args.params_sheet:
            _dictionary, sheet_encoding = read_parameter_dictionary_with_encoding(args.params_sheet)
            print("[INFO] Parameter sheet encoding: %s" % sheet_encoding, file=sys.stderr)
        batch_options = {
            "pagePreset": args.page_preset,
            "excelFriendly": args.excel_friendly,
            "archetype": args.archetype,
        }
        if args.queue:
            report = batch_queue_migrate(args.batch_dir, args.out_dir, args.params_sheet or "", args.lint_sql, batch_options, JASPER_HOME_OVERRIDE, args.queue_delivery_timeout)
        else:
            report = batch_migrate(args.batch_dir, args.out_dir, args.params_sheet or "", args.lint_sql, batch_options)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("Report | Status | Errors | Warnings | Fixes")
        for item in report.get("files", []):
            audit = item.get("audit", {})
            print("%s | %s | %s | %s | %s" % (Path(item.get("source", "")).name, item.get("status", "error"), audit.get("errors", "-"), audit.get("warnings", "-"), ",".join(item.get("fixes", [])) or "none"))
        if args.queue:
            rows = []
            for item in report.get("files", []):
                audit = item.get("audit", {})
                diff = item.get("diff", {})
                rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td><details><summary>Structural diff</summary><pre>%s</pre></details></td></tr>" % (
                    xml_escape(Path(item.get("source", "")).name), xml_escape(item.get("status", "error")),
                    audit.get("errors", "-"), audit.get("warnings", "-"), xml_escape(", ".join(item.get("fixes", [])) or "none"),
                    xml_escape(diff.get("unifiedDiff", ""))))
            html = "<!doctype html><meta charset='utf-8'><title>Queue report</title><h1>Batch queue report</h1><table border='1'><thead><tr><th>Report</th><th>Status</th><th>Errors</th><th>Warnings</th><th>Fixes</th><th>Diff</th></tr></thead><tbody>%s</tbody></table>" % "".join(rows)
            Path(args.out_dir, "queue_report.html").write_text(html, encoding="utf-8")
        ok_count = sum(1 for item in report.get("files", []) if item.get("status") == "ok")
        warning_count = sum(int(item.get("audit", {}).get("warnings", 0) or 0) for item in report.get("files", []))
        print("Report-Maker 5: %d ok, %d failed, %d warnings" % (ok_count, len(report.get("files", [])) - ok_count, warning_count))
        sys.exit(
            0 if all(item.get("status") == "ok" for item in report["files"]) else 1
        )

    if args.input_jrxml:
        raw_xml = read_xml_text(args.input_jrxml)
        parsed = parse_existing_jrxml(raw_xml)
        cfg = {**copy.deepcopy(EMPTY_CONFIG), **parsed}
        cfg.pop("isEmpty", None)
        if args.archetype:
            cfg = apply_archetype(args.archetype, cfg.get("fields", []), cfg, matcher=retrieve_report_context)["config"]
        if args.params_sheet:
            dictionary, sheet_encoding = read_parameter_dictionary_with_encoding(args.params_sheet)
            print("[INFO] Parameter sheet encoding: %s" % sheet_encoding, file=sys.stderr)
            cfg = apply_parameter_dictionary(cfg, dictionary)
        if args.title_en:
            cfg["titleEn"] = args.title_en
        if args.title_ar:
            cfg["titleAr"] = args.title_ar
        if args.target_jasper_version != "auto":
            cfg["targetJasperVersion"] = args.target_jasper_version
        if args.page_preset:
            cfg["pagePreset"] = args.page_preset
        cfg["printedByExpr"] = cfg.get("printedByExpr") or '$P{make_as} != null ? $P{make_as} : "System User"'
        declared = {f.get("name", "").upper() for f in cfg.get("fields", [])}
        if (cfg.get("hospitalEnField") or "").upper() not in declared: cfg["hospitalEnField"] = "$P{hscd}"
        if (cfg.get("hospitalArField") or "").upper() not in declared: cfg["hospitalArField"] = "$P{hscd}"
        if not cfg.get("columns"):
            cfg["columns"] = [
                {
                    "field": fld["name"],
                    "headerEn": humanize_label(fld["name"]),
                    "headerAr": fld["name"],
                    "width": 80,
                    "format": "text",
                }
                for fld in cfg.get("fields", [])[:7]
            ]
        out_xml = build_jrxml(cfg)
        if args.excel_friendly:
            cfg["excelFriendly"] = True
        if args.lint_sql:
            print(
                json.dumps(
                    lint_oracle_sql(
                        cfg.get("queryString", ""), cfg.get("groups"), cfg.get("fields"), cfg.get("parameters")
                    ),
                    ensure_ascii=False,
                    indent=2,
                )
            )
        audit_res = audit_jrxml(out_xml, target_jasper_version=cfg.get("targetJasperVersion", args.target_jasper_version))
        _add_config_audit_warnings(audit_res, cfg)
        out_path = args.output or f"{cfg['reportName']}.jrxml"
        write_xml_utf8(out_path, out_xml)
        if args.excel_friendly:
            write_xml_utf8(Path(out_path).with_name(Path(out_path).stem + "_x.jrxml"), excel_friendly_jrxml(out_xml))
        if args.compile_jasper:
            compiled = compile_jrxml_to_jasper(out_xml, args.jasper_home or "")
            if compiled.get("ok"):
                jasper_path = str(Path(out_path).with_suffix(".jasper"))
                Path(jasper_path).write_bytes(base64.b64decode(compiled["jasperBase64"]))
                print(f"[OK] Compiled Jasper binary -> {jasper_path}")
            else:
                print(f"[WARN] Jasper compilation skipped/failed: {compiled.get('error')}")
        print(f"[OK] Generated Spec v9 JRXML -> {out_path}")
        for chk in audit_res["checks"]:
            status = "PASS" if chk["passed"] else "FAIL"
            print(f"  [{status}] {chk['name']}: {chk['detail']}")
        print("Report-Maker 5: %d ok, %d failed, %d warnings" % (int(bool(audit_res["passed"])), int(not audit_res["passed"]), int(audit_res.get("warnings", 0))))
        sys.exit(0 if audit_res["passed"] else 1)

    if args.lint_sql:
        findings = lint_oracle_sql(
            DEFAULT_CONFIG.get("queryString", ""),
            DEFAULT_CONFIG.get("groups"),
            DEFAULT_CONFIG.get("fields"),
        )
        print(json.dumps(findings, ensure_ascii=False, indent=2))
        print("Report-Maker 5: 1 ok, 0 failed, %d warnings" % sum(1 for item in findings if item.get("severity") == "warning"))
        sys.exit(0)

    server = cast(
        StudioHTTPServer,
        ThreadingHTTPServer((args.host, args.port), StudioRequestHandler),
    )
    server.llm_settings = dict(llm_settings)
    if args.read_only:
        server.llm_settings["cache_path"] = ""
    server.params_dir = PARAMS_DIR_OVERRIDE
    server.work_dir = WORK_DIR_OVERRIDE
    server.jasper_home_override = JASPER_HOME_OVERRIDE
    server.jasper_allowlist = allowed_jasper_roots(args.jasper_home)
    server.allow_db_over_lan = bool(args.allow_db_over_lan)
    if args.rate_limit < 1:
        parser.error("--rate-limit must be at least 1")
    server.read_only = bool(args.read_only)
    server.https_enabled = False
    https_args = args.https or []
    cert_path = key_path = ""
    if https_args:
        if len(https_args) == 1 and https_args[0].lower() == "auto":
            try:
                cert_path, key_path = create_self_signed_certificate(args.host, WORK_DIR_OVERRIDE)
            except (OSError, RuntimeError, ValueError) as exc:
                parser.error(str(exc))
        elif len(https_args) == 2:
            cert_path, key_path = https_args
        else:
            parser.error("--https expects CERT KEY or the single value auto")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        try:
            context.load_cert_chain(certfile=cert_path, keyfile=key_path)
        except (OSError, ssl.SSLError) as exc:
            parser.error("Unable to load HTTPS certificate/key: %s" % type(exc).__name__)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        server.https_enabled = True
    server.access_token = args.token or (new_access_token() if is_non_loopback(args.host) else "")
    server.audit_log = AuditLog(WORK_DIR_OVERRIDE, enabled=not args.no_audit_log)
    server.rate_limiter = TokenBucketLimiter(args.rate_limit)
    server.project_store = ProjectStore(WORK_DIR_OVERRIDE, max_history=args.history_limit, autosave_token=server.access_token)
    server.history_limit = max(1, args.history_limit)
    server.glossary_store = GlossaryStore(WORK_DIR_OVERRIDE)
    server.parameter_dictionary = {}
    server.current_project = {}

    def process_queued_report(item):
        return process_report_item(item, getattr(server, "jasper_home_override", ""))
        # Retained compatibility implementation below is unreachable by design.
        report = item.get("report", {})
        config = report.get("config") if isinstance(report.get("config"), dict) else {}
        source_xml = report.get("sourceJrxml", "")
        try:
            if not config and source_xml:
                config = {**copy.deepcopy(EMPTY_CONFIG), **parse_existing_jrxml(source_xml)}
            if not config or not config.get("fields"):
                return {"status": "failed", "stage": "parsed", "message": "No report fields were supplied", "stages": []}
            config = apply_page_preset(config)
            generated = build_jrxml(config)
            fixed = apply_fixes(generated)
            generated = fixed["xml"]
            audit = audit_jrxml(generated, target_jasper_version=config.get("targetJasperVersion", "auto"))
            runtime = detect_jasper_runtime(getattr(server, "jasper_home_override", ""))
            compile_message = "Compilation skipped: runtime unavailable"
            compiled_data = ""
            if runtime.get("available"):
                result = compile_jrxml_to_jasper(generated, getattr(server, "jasper_home_override", ""), config.get("targetJasperVersion", "auto"))
                if result.get("ok"):
                    compiled_data = result.get("jasperBase64", "")
                    compile_message = "Compiled"
                else:
                    return {"status": "failed", "stage": "compiled", "message": "Compilation failed", "audit": audit, "jrxml": generated, "fixes": fixed.get("applied", [])}
            stages = [("generated", "Generated"), ("audited", "Audited"), ("compiled", compile_message)]
            return {"status": "compiled", "message": "Ready for delivery", "jrxml": generated, "jasperBase64": compiled_data,
                    "audit": audit, "diff": structural_diff(source_xml, generated) if source_xml else None,
                    "fixes": fixed.get("applied", []), "stages": stages}
        except Exception:
            LOGGER.exception("Queued report processing failed")
            return {"status": "failed", "stage": "processing", "message": "Report processing failed", "stages": []}

    server.report_queue = ReportQueue(process_queued_report, delivery_mode="manual", delivery_timeout=args.queue_delivery_timeout)
    _startup_db_connect_and_cache_catalog(server, args)
    browser_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    scheme = "https" if server.https_enabled else "http"
    url = f"{scheme}://{browser_host}:{args.port}"
    print(f"HMIS JRXML Report Studio (Spec v9) running at {url}")
    if args.host in ("0.0.0.0", "::"):
        lan_url = f"{scheme}://{detect_lan_ip()}:{args.port}"
        print(f"LAN URL: {lan_url}")
        print("Access token: %s" % server.access_token)
        print("Share this login URL with users on the same network: %s/?token=%s" % (lan_url, server.access_token))
    elif is_non_loopback(args.host):
        print("Access token: %s" % server.access_token)
        print("Share this login URL: %s/?token=%s" % (url, server.access_token))
    elif server.access_token:
        print("Share this login URL: %s/?token=%s" % (url, server.access_token))
    if server.allow_db_over_lan:
        if getattr(server, "https_enabled", False):
            print("WARNING: Database tools are explicitly enabled over LAN.")
        else:
            print("WARNING: Database tools are explicitly enabled over LAN over cleartext HTTP; credentials are not encrypted in transit unless HTTPS is enabled.")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        browser_url = url + ("/?token=" + server.access_token if server.access_token else "")
        threading.Timer(0.6, lambda: webbrowser.open(browser_url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down HMIS JRXML Studio...")
        server.server_close()


if __name__ == "__main__":
    main()
