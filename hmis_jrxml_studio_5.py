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
import copy
import csv
import difflib
import hashlib
import gzip
import io
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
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

try:
    import winreg
except ImportError:
    winreg = None

# Modular implementation components; public names stay available from this script.
from hmis_jrxml_studio.constants import (
    AMOUNT_SUFFIX_TOKENS,
    AMOUNT_TOKENS,
    AR_EXPR,
    CODE_SUFFIX_TOKENS,
    DATE_SUFFIX_TOKENS,
    DATE_TYPE_TOKENS,
    EN_EXPR,
    FONT_ATTRS,
    INTEGER_SUFFIX_TOKENS,
    INTEGER_TOKENS,
    MAX_REQUEST_BYTES,
    PAIR_GAP,
    PALETTE,
    STYLE_FONT_ATTRS,
)
from hmis_jrxml_studio.config_defaults import DEFAULT_CONFIG, EMPTY_CONFIG
from hmis_jrxml_studio.jasper_compat import (
    JASPER_TARGETS as JASPER_TARGETS,
    jasper_target_profile,
    normalize_target_jasper_version as normalize_target_jasper_version,
    target_jasper_adjustments,
)
from hmis_jrxml_studio.java_helpers import PREVIEW_HELPER_JAVA, QUERY_HELPER_JAVA
from hmis_jrxml_studio.runtime_detection import (
    _build_jasper_classpath as _build_jasper_classpath,
    _collect_jasper_jars as _collect_jasper_jars,
    _jdk8_sort_key as _jdk8_sort_key,
    _verify_jdk_dir as _verify_jdk_dir,
    find_ireport_home,
    find_jdk8,
)
from hmis_jrxml_studio.spec_rules import (
    BUILTIN_FIELD_NAMES,
    BUILTIN_PARAMETER_NAMES,
    DEFAULT_SPEC_RULES,
)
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
LOGGER = logging.getLogger("hmis_jrxml_studio")
_DATABASE_CATALOG_CACHE = None
_DATABASE_COLUMN_TYPE_INDEX = None
_DATABASE_COLUMN_TYPE_INDEX_SOURCE = None
DATABASE_CATALOG_FILENAME = "hmis_database_catalog.json.gz"
_RUNTIME_CACHE = {}


def auto_configure_jasper_environment(
    explicit_jasper_home=None, explicit_java_home=None
):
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
            jdk_info = {
                "jdk_home": str(Path(candidate).resolve()),
                "java": verified[0],
                "javac": verified[1],
            }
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
            entry
            for entry in path_entries
            if os.path.normcase(os.path.abspath(entry or os.curdir))
            != normalized_jdk_bin
        ]
        os.environ["PATH"] = os.pathsep.join([jdk_bin] + remaining)
        print("[OK] JDK selected from %s: %s" % (jdk_source, jdk_home))
    else:
        print(
            "[WARN] No JDK with javac found. Install a JDK to enable preview/compilation."
        )

    ireport_info = find_ireport_home(explicit_jasper_home)
    if ireport_info:
        os.environ["JASPER_HOME"] = ireport_info["jasper_home"]
        print(
            "[OK] iReport/Jasper runtime detected: %s (%s JARs)"
            % (ireport_info["jasper_home"], len(ireport_info["jars"]))
        )
    else:
        print(
            "[WARN] iReport/JasperReports installation with jasperreports-*.jar not found."
        )
    return {"jdk": jdk_info, "ireport": ireport_info}


def load_builtin_catalog() -> dict:
    global _DATABASE_CATALOG_CACHE, _DATABASE_COLUMN_TYPE_INDEX, _DATABASE_COLUMN_TYPE_INDEX_SOURCE
    if _DATABASE_CATALOG_CACHE is not None:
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
    if (
        _DATABASE_COLUMN_TYPE_INDEX is not None
        and _DATABASE_COLUMN_TYPE_INDEX_SOURCE is catalog
    ):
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


def builtin_catalog_rows(query: str = "", limit: int = 300) -> list:
    catalog = load_builtin_catalog()
    q = (query or "").strip().lower()
    rows = []
    for table_name, table in catalog.get("tables", {}).items():
        for col in table.get("columns", []):
            row = {
                "OWNER": table.get("owner", ""),
                "OBJECT_TYPE": table.get("objectType", "TABLE"),
                "TABLE_NAME": table_name,
                "TABLE_COMMENTS": table.get("comment", ""),
                "COLUMN_NAME": col.get("name", ""),
                "COLUMN_COMMENTS": col.get("comment", ""),
                "DATA_TYPE": col.get("dataType", ""),
                "JAVA_CLASS": col.get("javaClass", ""),
                "DATA_LENGTH": col.get("length", ""),
                "DATA_PRECISION": col.get("precision", ""),
                "DATA_SCALE": col.get("scale", ""),
                "NULLABLE": col.get("nullable", ""),
            }
            if not q or q in json.dumps(row, ensure_ascii=False).lower():
                rows.append(row)
            if len(rows) >= max(1, min(int(limit or 300), 20000)):
                return rows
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
    return (
        "java.util.Date"
        if tokens & DATE_TYPE_TOKENS or normalized.endswith(("_DT", "_DATE"))
        else "java.lang.String"
    )


def guess_java_type(oracle_col: str, catalog_lookup=None) -> str:
    """Infer a Jasper Java type from a catalog consensus or identifier tokens."""
    name = str(oracle_col or "").upper()
    if catalog_lookup:
        lookup = catalog_lookup(name) if callable(catalog_lookup) else catalog_lookup
        if isinstance(lookup, dict):
            value = lookup.get(name) or lookup.get(oracle_col)
            if not value:
                value = next(
                    (
                        value
                        for key, value in lookup.items()
                        if str(key).upper() == name
                    ),
                    None,
                )
            if value:
                return value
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
    if (
        last_token in {"VISIT", "VISITS"}
        and identifier_parts
        and identifier_parts[0] in {"TOTAL", "NUM", "NO"}
    ):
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
    for param in parameters:
        name = param.get("name", "")
        if not name or name == "lang":
            continue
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
    "p_make_as": "make_as",
    "make_as": "make_as",
    "user_id": "make_as",
    "p_user_id": "make_as",
    "p_drcd": "drcd",
    "drcd": "drcd",
    "doctor_code": "drcd",
    "p_doctor_code": "drcd",
    "p_thdpcd": "thdpcd",
    "thdpcd": "thdpcd",
    "service_code": "thdpcd",
    "p_service_code": "thdpcd",
    "p_patient_type": "patient_type",
    "patient_type": "patient_type",
    "pat_type": "patient_type",
    "p_pat_type": "patient_type",
}


def canonical_parameter_name(name: str) -> str:
    clean = (name or "").strip().lower()
    return PARAM_ALIASES.get(clean, clean[2:] if clean.startswith("p_") else clean)


def read_parameter_dictionary(source) -> dict:
    """Read REPORTPARAMETERS.xlsx or CSV from a path or binary file-like object."""
    if hasattr(source, "read"):
        raw = source.read()
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        source_name = getattr(source, "name", "")
    else:
        source_name = str(source)
        if str(source).lower().endswith(".csv"):
            with open(source, "r", encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            return _parameter_rows_to_dictionary(rows)
        raw = Path(source).read_bytes()
    if source_name.lower().endswith(".csv") or not raw.startswith(b"PK"):
        text = raw.decode("utf-8-sig")
        return _parameter_rows_to_dictionary(list(csv.DictReader(io.StringIO(text))))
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
    return _parameter_rows_to_dictionary(rows)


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
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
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
                if cls in ("java.util.Date", "java.sql.Date") and re.fullmatch(
                    r"\d{4}-\d{2}-\d{2}", default
                ):
                    p["defaultValueExpression"] = f'java.sql.Date.valueOf("{default}")'
                elif cls in (
                    "java.lang.Long",
                    "java.lang.Integer",
                    "java.lang.Double",
                    "java.math.BigDecimal",
                ):
                    p["defaultValueExpression"] = default
                else:
                    p["defaultValueExpression"] = (
                        '"' + default.replace("\\", "\\\\").replace('"', '\\"') + '"'
                    )
    for filt in config.get("filters", []):
        key = canonical_parameter_name(filt.get("parameter", ""))
        if key in dictionary:
            filt.update(
                {
                    "labelEn": dictionary[key]["labelEn"],
                    "labelAr": dictionary[key]["labelAr"],
                }
            )
    config["parameterDictionary"] = dictionary
    return config


def strip_sql_comments_and_literals(sql: str) -> str:
    """Blank comments and single-quoted strings while preserving offsets."""
    out = list(sql)
    i = 0
    n = len(sql)
    state = "code"
    while i < n:
        if state == "code" and sql.startswith("--", i):
            state = "line"
            out[i] = out[i + 1] = " "
            i += 2
            continue
        if state == "code" and sql.startswith("/*", i):
            state = "block"
            out[i] = out[i + 1] = " "
            i += 2
            continue
        if state == "code" and sql[i] == "'":
            state = "string"
            out[i] = " "
            i += 1
            continue
        if state == "line":
            if sql[i] in "\r\n":
                state = "code"
            else:
                out[i] = " "
            i += 1
            continue
        if state == "block":
            if sql.startswith("*/", i):
                out[i] = out[i + 1] = " "
                i += 2
                state = "code"
                continue
            out[i] = " "
            i += 1
            continue
        if state == "string":
            if sql[i] == "'":
                out[i] = " "
                if i + 1 < n and sql[i + 1] == "'":
                    out[i + 1] = " "
                    i += 2
                    continue
                state = "code"
                i += 1
                continue
            out[i] = " "
            i += 1
            continue
        i += 1
    return "".join(out)


def find_top_level_keyword(sql: str, keyword: str, start: int = 0) -> int:
    clean = strip_sql_comments_and_literals(sql)
    depth = 0
    words = [re.escape(word) for word in keyword.split()]
    pattern = re.compile(r"\b" + r"\s+".join(words) + r"\b", re.I)
    for m in pattern.finditer(clean, start):
        depth = 0
        for ch in clean[start : m.start()]:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth = max(0, depth - 1)
        if depth == 0:
            return m.start()
    return -1


def split_top_level(text: str, sep: str = ",") -> list:
    clean = strip_sql_comments_and_literals(text)
    parts = []
    last = 0
    depth = 0
    for i, ch in enumerate(clean):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == sep and depth == 0:
            parts.append(text[last:i].strip())
            last = i + 1
    parts.append(text[last:].strip())
    return [x for x in parts if x]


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
            if found >= 0:
                boundaries.append(found)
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
    findings = []
    clean = strip_sql_comments_and_literals(sql)

    def add(code, message, severity="warning", line=None, field=None):
        item = {"severity": severity, "code": code, "message": message}
        if line is not None:
            item["line"] = line
        if field is not None:
            item["field"] = field
        findings.append(item)

    if re.search(r"\bSELECT\s+\*", clean, re.I):
        add(
            "SELECT_STAR",
            "SELECT * reduces explicit schema control; list required columns.",
        )
    if re.search(
        r"\bWHERE\b[^;]*(?:TRUNC|TO_CHAR|UPPER)\s*\(\s*[A-Za-z_][\w$.]*",
        clean,
        re.I | re.S,
    ):
        add(
            "FUNCTION_ON_INDEXED_COLUMN",
            "Function wrapping a WHERE column may prevent index use.",
        )
    if re.search(r"\b[A-Za-z_][\w$.]*(?:DATE|DT)\b\s*(?:=|<|>|<=|>=)\s*'", sql, re.I):
        add(
            "IMPLICIT_DATE_CONVERSION",
            "Date comparison uses a quoted string and may rely on implicit conversion.",
        )
    # Catalog-backed alias check. Only flag tables known to contain HSCD and only when a WHERE exists.
    tables = load_builtin_catalog().get("tables", {})
    aliases = []
    fm = find_top_level_keyword(clean, "FROM")
    if fm >= 0:
        fragment = clean[
            fm : (
                find_top_level_keyword(clean, "WHERE", fm)
                if find_top_level_keyword(clean, "WHERE", fm) >= 0
                else len(clean)
            )
        ]
        for table, alias in re.findall(
            r"\b(?:FROM|JOIN)\s+([A-Za-z0-9_$#\.]+)(?:\s+(?:AS\s+)?([A-Za-z_][\w$#]*))?",
            fragment,
            re.I,
        ):
            tn = table.split(".")[-1].upper()
            al = (alias or tn).upper()
            cols = {
                str(c.get("name", "")).upper()
                for c in tables.get(tn, {}).get("columns", [])
            }
            if "HSCD" in cols:
                aliases.append(al)
    where = (
        clean[find_top_level_keyword(clean, "WHERE") :]
        if find_top_level_keyword(clean, "WHERE") >= 0
        else ""
    )
    for al in aliases:
        if not re.search(
            r"\b" + re.escape(al) + r"\s*\.\s*HSCD\s*=|\bHSCD\s*=|\$P\{hscd\}",
            where,
            re.I,
        ):
            add(
                "MISSING_HSCD_FILTER",
                f"Table alias {al} has an HSCD column but no HSCD = $P{{hscd}} predicate.",
            )
    if re.search(r"\(\s*SELECT\b", clean, re.I):
        add(
            "SCALAR_SUBQUERY",
            "Scalar subquery detected; evaluate replacing it with a LEFT JOIN.",
        )
    parsed_order = parse_oracle_sql(sql).get("orderBy", [])
    group_order = [g.get("codeField", "") for g in (groups or []) if g.get("codeField")]
    if group_order and [x.upper() for x in parsed_order[: len(group_order)]] != [
        x.upper() for x in group_order
    ]:
        add("GROUP_ORDER_MISMATCH", "Group order differs from ORDER BY order.")
    elif group_order:
        pass
    if groups:
        for g in groups:
            field = g.get("codeField")
            if field and field.upper() not in {x.upper() for x in parsed_order}:
                add(
                    "MISSING_ORDER_BY",
                    f"Group field {field} is missing from ORDER BY.",
                    field=field,
                )
    param_refs = {
        canonical_parameter_name(x) for x in re.findall(r"\$P!?\{([^}]+)\}", sql)
    }
    declared = {
        canonical_parameter_name(x.get("name"))
        for x in (parameters or [])
        if isinstance(x, dict) and x.get("name")
    }
    if isinstance(fields, dict):
        declared = {canonical_parameter_name(x) for x in fields.get("parameters", [])}
    unused = declared - param_refs
    for p in sorted(unused):
        add(
            "UNUSED_DECLARED_PARAM",
            f"Declared parameter {p} is not referenced.",
            "info",
        )
    for p in sorted(param_refs - declared - {"lang", "hscd"}):
        add("UNDECLARED_PARAM", f"Parameter {p} is referenced but not declared.")
    declared_fields = _field_names(fields if isinstance(fields, list) else [])
    for field in sorted(declared_fields):
        if field.endswith("_L") and field[:-2] + "_A" not in declared_fields:
            add(
                "MISSING_ARABIC_TWIN",
                f"Displayed bilingual field {field} has no {field[:-2]}_A twin.",
                "info",
                field,
            )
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
    detected_home = find_ireport_home(jasper_home or JASPER_HOME_OVERRIDE)
    roots = [
        jasper_home,
        os.environ.get("JASPER_HOME", ""),
        os.environ.get("IREPORT_HOME", ""),
        r"C:\Program Files\Jaspersoft",
        "/opt/jasperreports",
    ]
    if detected_home:
        roots.append(detected_home.get("jasper_home", ""))
    roots += [str(Path(r) / "ireport" / "modules" / "ext") for r in list(roots) if r]
    javac = shutil.which("javac")
    java = shutil.which("java")
    key_parts = []
    for root in roots:
        if root and os.path.isdir(root):
            try:
                key_parts.append((root, int(Path(root).stat().st_mtime)))
            except OSError:
                pass
    key = (
        jasper_home,
        os.environ.get("JASPER_HOME", ""),
        os.environ.get("IREPORT_HOME", ""),
        javac,
        java,
        tuple(key_parts),
    )
    cached = _RUNTIME_CACHE.get(key)
    if cached and time.time() - cached[0] < 60:
        return dict(cached[1])
    candidates = list(detected_home.get("jars", [])) if detected_home else []
    for root in roots:
        if root and os.path.isdir(root):
            candidates.extend(str(p) for p in Path(root).rglob("*.jar"))
    candidates = list(dict.fromkeys(candidates))
    jasper_jars = [
        x
        for x in candidates
        if Path(x).name.lower().startswith("jasperreports")
        and Path(x).suffix.lower() == ".jar"
    ]
    warnings = []
    jasper_jar = None
    jasper_version = None
    if len(jasper_jars) > 1:

        def ver(path):
            match = re.search(r"jasperreports-(\d+(?:\.\d+)*)", Path(path).name, re.I)
            return tuple(int(x) for x in match.group(1).split(".")) if match else (0,)

        jasper_jar = max(jasper_jars, key=ver)
        warnings.append(
            "Ignored JasperReports JARs: "
            + ", ".join(x for x in jasper_jars if x != jasper_jar)
        )
        candidates = [x for x in candidates if x not in jasper_jars or x == jasper_jar]
    elif jasper_jars:
        jasper_jar = jasper_jars[0]
    if jasper_jar:
        match = re.search(r"jasperreports-(\d+(?:\.\d+)*)", Path(jasper_jar).name, re.I)
        jasper_version = match.group(1) if match else None
    jars = sorted(set(candidates))
    java_major = None
    if javac:
        try:
            version_result = subprocess.run(
                [javac, "-version"], capture_output=True, text=True, timeout=5
            )
            version_text = (
                (version_result.stderr or "") + " " + (version_result.stdout or "")
            )
            match = re.search(r"(?:javac\s+)?(?:1\.)?(\d+)", version_text)
            if version_result.returncode == 0 and match:
                java_major = int(match.group(1))
        except (OSError, subprocess.SubprocessError):
            pass
    result = {
        "javac": javac,
        "java": java,
        "jars": jars,
        "classpath": _build_jasper_classpath(jars),
        "warnings": warnings,
        "available": bool(javac and java and candidates),
        "jasperVersion": jasper_version,
        "jasperJar": jasper_jar,
        "javaMajor": java_major,
    }
    _RUNTIME_CACHE[key] = (time.time(), result)
    return dict(result)


def check_target_against_runtime(target, runtime) -> list:
    """Return advisory-only warnings for a target/runtime family mismatch."""
    profile = jasper_target_profile(target)
    version = (runtime or {}).get("jasperVersion")
    java_major = (runtime or {}).get("javaMajor")
    warnings = []
    match = re.match(r"(\d+)", str(version or ""))
    runtime_major = int(match.group(1)) if match else None
    target_major = (
        int(profile["family"].split(".", 1)[0])
        if profile["family"] in ("6.x", "7.x")
        else None
    )
    if (
        runtime_major is not None
        and target_major is not None
        and runtime_major != target_major
    ):
        if runtime_major < target_major:
            warnings.append(
                "Detected JasperReports %s runtime is older than target %s; target-specific compilation may not be supported."
                % (version, profile["target"])
            )
        elif runtime_major >= 7 and target_major <= 6:
            warnings.append(
                "Detected JasperReports %s runtime may not load legacy %s JRXML without Studio conversion."
                % (version, profile["target"])
            )
    if profile["family"] == "7.x" and java_major is not None:
        warnings.append(
            "Verify the Java requirement of the detected JasperReports version."
        )
    return warnings


def compile_jrxml_to_jasper(
    xml_text: str, jasper_home: str = "", target_jasper_version="auto"
) -> dict:
    """Compile JRXML through JasperReports when javac/java and local JARs are available."""
    runtime = dict(detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE))
    target_warnings = check_target_against_runtime(target_jasper_version, runtime)
    if not runtime.get("available"):
        return {
            "ok": False,
            "error": "JasperReports runtime unavailable: javac and JasperReports JARs are required.",
            "runtime": runtime,
            "targetWarnings": target_warnings,
        }
    cp = runtime.get("classpath") or _build_jasper_classpath(runtime["jars"])
    helper = "import net.sf.jasperreports.engine.JasperCompileManager; public class CompileHelper { public static void main(String[] a) throws Exception { JasperCompileManager.compileReportToFile(a[0], a[1]); } }"
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "report.jrxml"
        out = Path(td) / "report.jasper"
        java = Path(td) / "CompileHelper.java"
        src.write_text(xml_text, encoding="utf-8")
        java.write_text(helper, encoding="utf-8")
        try:
            javac = subprocess.run(
                [runtime["javac"], "-cp", cp, str(java)],
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "stage": "javac",
                "error": "timed out",
                "runtime": runtime,
                "targetWarnings": target_warnings,
            }
        except OSError as exc:
            return {
                "ok": False,
                "stage": "javac",
                "error": "unable to start javac: %s" % exc,
                "runtime": runtime,
                "targetWarnings": target_warnings,
            }
        if javac.returncode != 0:
            return {
                "ok": False,
                "stage": "javac",
                "error": javac.stderr or javac.stdout,
                "runtime": runtime,
                "targetWarnings": target_warnings,
            }
        try:
            run = subprocess.run(
                [
                    runtime.get("java") or shutil.which("java") or "java",
                    "-cp",
                    os.pathsep.join([td, cp]),
                    "CompileHelper",
                    str(src),
                    str(out),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "stage": "jasper-compile",
                "error": "timed out",
                "runtime": runtime,
                "targetWarnings": target_warnings,
            }
        except OSError as exc:
            return {
                "ok": False,
                "stage": "jasper-compile",
                "error": "unable to start Java: %s" % exc,
                "runtime": runtime,
                "targetWarnings": target_warnings,
            }
        if run.returncode != 0:
            return {
                "ok": False,
                "stage": "jasper-compile",
                "error": run.stderr or run.stdout,
                "runtime": runtime,
                "targetWarnings": target_warnings,
            }
        return {
            "ok": True,
            "jasperBase64": base64.b64encode(out.read_bytes()).decode("ascii"),
            "size": out.stat().st_size,
            "runtime": runtime,
            "targetWarnings": target_warnings,
        }


PREVIEW_MAX_BYTES = 2 * 1024 * 1024
PREVIEW_TIMEOUT_SECONDS = 120
WORK_DIR_OVERRIDE = str(Path(__file__).with_name("studio_data").resolve())
ALLOWED_JDBC_PREFIXES = ["jdbc:oracle:"]

# These helpers intentionally use only JasperReports public APIs.  They are
# written to a temporary directory and compiled only after the allowlisted
# runtime has been found.  Preview parameters are supplied through a temporary
# properties file; database credentials use stdin and are never written to disk.


def _safe_report_name(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value or "report")).strip("._")
    return (name or "report")[:120]


def _xml_root(xml_text: str):
    return ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1))


def _declared_field_specs(xml_text: str) -> list:
    root = _xml_root(xml_text)
    return [
        {
            "name": f.attrib.get("name", ""),
            "class": f.attrib.get("class", "java.lang.String"),
        }
        for f in root.findall("field")
        if f.attrib.get("name")
    ]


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
    if "boolean" in cls:
        return row % 2 == 0
    if any(x in cls for x in ("long", "integer", "short", "byte")):
        return row
    if any(x in cls for x in ("bigdecimal", "double", "float")):
        return round(row * 10.5, 2)
    if "date" in cls or "time" in cls:
        return "2026-01-%02dT10:00:00" % (((row - 1) % 28) + 1)
    if upper.endswith(("_DT", "_DATE")):
        return "2026-01-%02dT10:00:00" % (((row - 1) % 28) + 1)
    if upper.endswith(("_ID", "_NO", "_NUM", "_COUNT")):
        return row
    return "%s %d" % (name.replace("_", " ").title(), row)


def generate_sample_data(
    xml_text: str, rows=10, report_name="report", glossary=None, work_dir=""
) -> dict:
    try:
        count = max(1, min(int(rows or 10), 1000))
    except (TypeError, ValueError):
        count = 10
    fields = _declared_field_specs(xml_text)
    data = [
        {f["name"]: _sample_value(f["name"], f["class"], i, glossary) for f in fields}
        for i in range(1, count + 1)
    ]
    root = Path(work_dir or WORK_DIR_OVERRIDE).resolve()
    sample_dir = root / "samples"
    sample_dir.mkdir(parents=True, exist_ok=True)
    path = sample_dir / (_safe_report_name(report_name) + ".json")
    encoded = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    if len(encoded) > PREVIEW_MAX_BYTES:
        raise ValueError("Sample data exceeds preview size limit")
    path.write_bytes(encoded)
    return {
        "ok": True,
        "rows": data,
        "rowCount": len(data),
        "path": str(path),
        "reportName": _safe_report_name(report_name),
    }


def _preview_sample_file(sample_data):
    if isinstance(sample_data, (list, dict)):
        rows = (
            sample_data
            if isinstance(sample_data, list)
            else sample_data.get("rows", [sample_data])
        )
        return json.dumps(rows, ensure_ascii=False).encode("utf-8"), "json"
    text = str(sample_data or "")
    raw = text.encode("utf-8")
    if text.lstrip().startswith("[") or text.lstrip().startswith("{"):
        return raw, "json"
    return raw, "csv"


def _compile_java_helper(source: str, class_name: str, runtime: dict, td: str) -> dict:
    java_file = Path(td) / (class_name + ".java")
    java_file.write_text(source, encoding="utf-8")
    cp = runtime.get("classpath") or _build_jasper_classpath(runtime.get("jars", []))
    try:
        result = subprocess.run(
            [runtime["javac"], "-cp", cp, str(java_file)],
            capture_output=True,
            text=True,
            timeout=PREVIEW_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "runtime unavailable: Java compilation timed out"}
    except OSError as exc:
        return {
            "ok": False,
            "error": "runtime unavailable: unable to start javac (%s)" % exc,
        }
    if result.returncode != 0:
        return {"ok": False, "error": "JasperReports helper compilation failed"}
    return {"ok": True, "classpath": os.pathsep.join([td, cp])}


def preview_report(
    xml_text: str,
    sample_data,
    params=None,
    lang="both",
    jasper_home="",
    target_jasper_version="auto",
) -> dict:
    runtime = dict(detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE))
    target_warnings = check_target_against_runtime(target_jasper_version, runtime)
    if not runtime.get("available"):
        return {
            "ok": False,
            "error": "runtime unavailable: Java and a JasperReports runtime are required.",
            "runtime": runtime,
            "targetWarnings": target_warnings,
        }
    raw, data_type = _preview_sample_file(sample_data)
    if len(raw) > PREVIEW_MAX_BYTES:
        return {
            "ok": False,
            "error": "sample data exceeds 2 MB preview limit",
            "runtime": runtime,
            "targetWarnings": target_warnings,
        }
    languages = [lang] if lang in ("L", "A") else ["L", "A"]
    params = params if isinstance(params, dict) else {}
    started = time.time()
    outputs = {}
    with tempfile.TemporaryDirectory() as td:
        jrxml = Path(td) / "report.jrxml"
        data_file = Path(td) / ("sample.csv" if data_type == "csv" else "sample.json")
        prop_file = Path(td) / "params.properties"
        jrxml.write_text(xml_text, encoding="utf-8")
        data_file.write_bytes(raw)
        prop_file.write_text(
            "\n".join(
                "%s=%s" % (k, str(v).replace("\\", "\\\\").replace("\n", " "))
                for k, v in params.items()
                if k != "lang"
            ),
            encoding="utf-8",
        )
        compiled = _compile_java_helper(
            PREVIEW_HELPER_JAVA, "PreviewHelper", runtime, td
        )
        if not compiled.get("ok"):
            return {
                "ok": False,
                "error": compiled.get("error", "runtime unavailable"),
                "runtime": runtime,
                "targetWarnings": target_warnings,
            }
        for language in languages:
            pdf = Path(td) / (language + ".pdf")
            html = Path(td) / (language + ".html")
            want_html = bool(isinstance(params, dict) and params.get("html"))
            args = [
                runtime["java"],
                "-cp",
                compiled["classpath"],
                "PreviewHelper",
                str(jrxml),
                str(data_file),
                data_type,
                language,
                str(prop_file),
                str(pdf),
            ]
            if want_html:
                args.append(str(html))
            try:
                run = subprocess.run(
                    args,
                    capture_output=True,
                    text=True,
                    timeout=PREVIEW_TIMEOUT_SECONDS,
                )
            except subprocess.TimeoutExpired:
                return {
                    "ok": False,
                    "error": "preview timed out",
                    "runtime": runtime,
                    "targetWarnings": target_warnings,
                }
            except OSError as exc:
                return {
                    "ok": False,
                    "error": "preview runtime could not start: %s" % exc,
                    "runtime": runtime,
                    "targetWarnings": target_warnings,
                }
            if run.returncode != 0:
                return {
                    "ok": False,
                    "error": "preview generation failed",
                    "runtime": runtime,
                    "targetWarnings": target_warnings,
                }
            try:
                meta = json.loads(run.stdout or "{}")
            except json.JSONDecodeError:
                meta = {
                    "pages": 0,
                    "warnings": ["Preview helper returned invalid metadata."],
                }
            item = {
                "pdfBase64": base64.b64encode(pdf.read_bytes()).decode("ascii"),
                "pageCount": meta.get("pages", 0),
                "missingGlyphs": meta.get("missingGlyphs", None),
                "warnings": meta.get("warnings", []),
            }
            if want_html and html.is_file():
                item["htmlBase64"] = base64.b64encode(html.read_bytes()).decode("utf-8")
            outputs[language] = item
    return {
        "ok": True,
        "lang": lang,
        "outputs": outputs,
        "timings": {"totalMs": int((time.time() - started) * 1000)},
        "warnings": [],
        "runtime": runtime,
        "targetWarnings": target_warnings,
    }


def _allowed_jdbc_jars(jasper_home="") -> list:
    runtime = detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE)
    names = (
        "ojdbc",
        "oracle",
        "postgres",
        "mysql",
        "mariadb",
        "sqlserver",
        "jtds",
        "db2",
        "h2",
        "sqlite",
        "jdbc",
    )
    return [
        x
        for x in runtime.get("jars", [])
        if any(n in Path(x).name.lower() for n in names)
        and not Path(x).name.lower().startswith("jasperreports")
    ]


def _prepare_jdbc_query(query, test_bind):
    query = str(query or "")
    clean = strip_sql_comments_and_literals(query)
    clean_lstripped = clean.lstrip()
    first = re.match(r"([A-Za-z]+)", clean_lstripped)
    if not first or first.group(1).upper() not in {"SELECT", "WITH"}:
        return (
            None,
            None,
            {
                "ok": False,
                "status": 400,
                "error": "Only SELECT or WITH statements are allowed.",
            },
        )
    if re.search(r"\$P!\{[^}]+\}", clean):
        return (
            None,
            None,
            {
                "ok": False,
                "status": 400,
                "error": "Direct $P! parameter substitution is not allowed for database operations.",
            },
        )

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

    binds = test_bind if isinstance(test_bind, dict) else {}
    ordered = []
    replacements = []
    for match in re.finditer(r"\$P\{([^}]+)\}", clean):
        raw_match = query[match.start() : match.end()]
        raw_name_match = re.fullmatch(r"\$P\{([^}]+)\}", raw_match)
        if not raw_name_match:
            continue
        raw_name = raw_name_match.group(1)
        name = canonical_parameter_name(raw_name)
        found = binds.get(name, binds.get(raw_name))
        if found is None and name not in binds and raw_name not in binds:
            return (
                None,
                None,
                {
                    "ok": False,
                    "status": 400,
                    "error": "Missing test value for parameter %s" % name,
                },
            )
        if isinstance(found, dict):
            java_class = str(found.get("class", found.get("type", "java.lang.String")))
            value = found.get("value", "")
        else:
            java_class = "java.lang.String"
            value = found
        ordered.append(
            {"type": java_class, "value": "" if value is None else str(value)}
        )
        replacements.append((match.start(), match.end(), "?"))
    prepared = query
    for start, end, replacement in reversed(replacements):
        prepared = prepared[:start] + replacement + prepared[end:]
    return prepared, ordered, None


def query_database(
    mode: str,
    jdbc_url: str,
    user: str,
    password: str,
    query: str,
    row_limit=50,
    driver_jar="",
    driver_class="",
    jasper_home="",
    test_bind=None,
) -> dict:
    if not any(
        str(jdbc_url or "").lower().startswith(prefix.lower())
        for prefix in ALLOWED_JDBC_PREFIXES
    ):
        return {"ok": False, "status": 400, "error": "JDBC URL is not allowed."}
    prepared_query, ordered_binds, validation_error = _prepare_jdbc_query(
        query, test_bind
    )
    if validation_error:
        return validation_error
    if strip_sql_comments_and_literals(prepared_query).count("?") != len(ordered_binds):
        return {"ok": False, "status": 400, "error": "Bind count mismatch"}
    runtime = detect_jasper_runtime(jasper_home or JASPER_HOME_OVERRIDE)
    if not runtime.get("available"):
        return {
            "ok": False,
            "error": "runtime unavailable: Java and a JasperReports runtime are required.",
            "runtime": runtime,
        }
    jars = _allowed_jdbc_jars(jasper_home)
    if driver_jar:
        requested = Path(driver_jar).name
        jars = [x for x in jars if Path(x).name == requested]
    if not jars:
        return {
            "ok": False,
            "error": "runtime unavailable: allowlisted JDBC driver JAR not found.",
            "runtime": runtime,
        }
    try:
        limit = max(1, min(int(row_limit or 50), 200))
    except (TypeError, ValueError):
        limit = 50
    with tempfile.TemporaryDirectory() as td:
        compiled = _compile_java_helper(QUERY_HELPER_JAVA, "QueryHelper", runtime, td)
        if not compiled.get("ok"):
            return {
                "ok": False,
                "error": compiled.get("error", "runtime unavailable"),
                "runtime": runtime,
            }
        helper_classpath = compiled.get("classpath") or os.pathsep.join(
            [
                td,
                runtime.get("classpath")
                or _build_jasper_classpath(runtime.get("jars", [])),
            ]
        )
        cp = os.pathsep.join([helper_classpath] + jars)
        bind_pairs = []
        for bind_item in ordered_binds:
            encoded_type = base64.b64encode(
                str(bind_item.get("type", "java.lang.String")).encode("utf-8")
            ).decode("ascii")
            encoded_value = base64.b64encode(
                str(bind_item.get("value", "")).encode("utf-8")
            ).decode("ascii")
            bind_pairs.append(encoded_type + ":" + encoded_value)
        bind_line = ",".join(bind_pairs)
        bind_json = json.dumps(ordered_binds, ensure_ascii=False, separators=(",", ":"))
        if (
            len(bind_line.encode("ascii")) > 64 * 1024
            or len(bind_json.encode("utf-8")) > 64 * 1024
        ):
            return {"ok": False, "status": 400, "error": "Bind values too large"}
        query_b64 = base64.b64encode(prepared_query.encode("utf-8")).decode("ascii")
        stdin = (
            "\n".join(
                [
                    mode,
                    str(jdbc_url or ""),
                    str(user or ""),
                    str(password or ""),
                    query_b64,
                    str(limit),
                    str(driver_class or ""),
                    bind_line,
                ]
            )
            + "\n"
        )
        try:
            run = subprocess.run(
                [runtime["java"], "-cp", cp, "QueryHelper"],
                input=stdin,
                capture_output=True,
                text=True,
                timeout=PREVIEW_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            return {
                "ok": False,
                "error": "database query timed out",
                "runtime": runtime,
            }
        except OSError as exc:
            return {
                "ok": False,
                "error": "database runtime could not start: %s" % exc,
                "runtime": runtime,
            }
        if run.returncode != 0:
            return {
                "ok": False,
                "error": "database operation failed",
                "runtime": runtime,
            }
        try:
            payload = json.loads(run.stdout or "{}")
        except json.JSONDecodeError:
            return {
                "ok": False,
                "error": "database helper returned invalid metadata",
                "runtime": runtime,
            }
        payload.update({"ok": True, "runtime": runtime})
        return payload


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
                stem = token[: -len(suffix)]
                tokens.add(stem + "y" if suffix == "ies" else stem)
    return tokens


def _rag_normalize_identifier(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").lower())


def retrieve_report_context(
    request_text: str, config: dict = None, schema_rows: list = None
) -> list:
    """Retrieve relevant fields/columns with forgiving natural-language matching."""
    config = config or {}
    query_tokens = _rag_tokens(request_text)
    synonym_groups = {
        "amount": {
            "amount",
            "amounts",
            "revenue",
            "revenues",
            "total",
            "totals",
            "net",
            "gross",
            "share",
            "cost",
            "fee",
            "fees",
            "price",
            "value",
            "values",
            "charge",
            "charges",
            "مبلغ",
            "إيراد",
            "اجمالي",
            "الإجمالي",
        },
        "patient": {
            "patient",
            "patients",
            "person",
            "people",
            "medical",
            "mrn",
            "visit",
            "مريض",
            "المريض",
            "زيارة",
        },
        "doctor": {
            "doctor",
            "doctors",
            "physician",
            "provider",
            "consultant",
            "clinician",
            "طبيب",
            "دكتور",
        },
        "department": {
            "department",
            "departments",
            "dept",
            "clinic",
            "clinics",
            "unit",
            "section",
            "قسم",
            "عيادة",
        },
        "date": {
            "date",
            "dates",
            "day",
            "month",
            "year",
            "time",
            "period",
            "daily",
            "monthly",
            "تاريخ",
            "يوم",
            "شهر",
            "سنة",
        },
        "insurance": {
            "insurance",
            "insurer",
            "payer",
            "company",
            "policy",
            "تأمين",
            "شركة",
        },
        "name": {"name", "names", "title", "description", "label", "اسم", "وصف"},
        "code": {"code", "codes", "id", "number", "no", "رقم", "رمز"},
    }
    expanded = set(query_tokens)
    active_intents = set()
    for intent, words in synonym_groups.items():
        if query_tokens & words:
            active_intents.add(intent)
            expanded |= words
    records = []
    seen = set()
    for field in config.get("fields", []) or []:
        name = str(field.get("name", ""))
        key = name.upper()
        if not name or key in seen:
            continue
        seen.add(key)
        records.append(
            {
                "name": name,
                "class": field.get("class", "java.lang.String"),
                "text": " ".join(map(str, field.values())),
                "source": "current-report",
            }
        )
    for col in config.get("columns", []) or []:
        name = str(col.get("field", col.get("name", "")))
        key = name.upper()
        if not name or key in seen:
            continue
        seen.add(key)
        records.append(
            {
                "name": name,
                "class": col.get("class", "java.lang.String"),
                "column": col,
                "text": " ".join(map(str, col.values())),
                "source": "current-report",
            }
        )
    for row in schema_rows or []:
        name = str(row.get("COLUMN_NAME", "")).strip()
        key = name.upper()
        if (
            not name
            or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$#]*", name)
            or key in seen
        ):
            continue
        seen.add(key)
        records.append(
            {
                "name": name,
                "class": row.get("JAVA_CLASS") or guess_java_type(name),
                "text": " ".join(map(str, row.values())),
                "source": "catalog",
            }
        )
    ranked = []
    query_identifier = _rag_normalize_identifier(" ".join(query_tokens))
    for rec in records:
        field_name = rec["name"].lower()
        words = _rag_tokens(field_name + " " + rec.get("text", ""))
        name_norm = _rag_normalize_identifier(field_name)
        score = 0
        score += 3 * len(words & expanded)
        if field_name in query_tokens or name_norm in {
            _rag_normalize_identifier(x) for x in query_tokens
        }:
            score += 8
        if (
            any(
                token in field_name
                for token in (
                    "amt",
                    "amount",
                    "total",
                    "revenue",
                    "share",
                    "cost",
                    "fee",
                    "price",
                    "charge",
                )
            )
            and "amount" in active_intents
        ):
            score += 6
        if (
            any(
                token in field_name for token in ("date", "dt", "time", "year", "month")
            )
            and "date" in active_intents
        ):
            score += 5
        if (
            any(token in field_name for token in ("name", "desc", "title"))
            and "name" in active_intents
        ):
            score += 4
        if (
            any(token in field_name for token in ("dpcd", "dept", "department"))
            and "department" in active_intents
        ):
            score += 5
        if (
            any(token in field_name for token in ("drcd", "doctor", "physician"))
            and "doctor" in active_intents
        ):
            score += 5
        if (
            any(token in field_name for token in ("pat", "patient", "mrn", "visit"))
            and "patient" in active_intents
        ):
            score += 4
        # Whole-phrase matching handles prompts such as "patient name" and
        # identifiers written with spaces instead of underscores.
        if name_norm and name_norm == query_identifier:
            score += 10
        elif (
            name_norm
            and len(name_norm) >= 4
            and (name_norm in query_identifier or query_identifier in name_norm)
        ):
            score += 6
        if (
            name_norm
            and len(name_norm) >= 4
            and any(
                name_norm in _rag_normalize_identifier(t)
                or _rag_normalize_identifier(t) in name_norm
                for t in query_tokens
                if len(t) >= 4
            )
        ):
            score += 4
        ranked.append((score, rec))
    ranked.sort(
        key=lambda item: (
            -item[0],
            item[1]["source"] != "current-report",
            item[1]["name"].lower(),
        )
    )
    matches = [{**rec, "score": score} for score, rec in ranked if score > 0][:24]
    # A vague prompt should still produce a report. Prefer fields already present
    # in the active report, then fall back to the catalog instead of failing.
    if not matches:
        matches = [{**rec, "score": 0} for _, rec in ranked[:24]]
    return matches


def _is_doctor_income_by_department_request(request_text: str) -> bool:
    """Recognize the bundled starter-report use case when no schema is loaded."""
    tokens = _rag_tokens(request_text)
    doctor_terms = {"doctor", "physician", "provider"}
    department_terms = {"department", "dept", "clinic", "unit"}
    income_terms = {
        "income",
        "incomes",
        "revenue",
        "revenues",
        "earning",
        "earnings",
        "amount",
        "amounts",
    }
    return bool(
        tokens & doctor_terms and tokens & department_terms and tokens & income_terms
    )


def rag_generate_report(
    request_text: str, config: dict = None, schema_rows: list = None
) -> dict:
    """Create a new report config from a natural-language request and retrieved context."""
    if not (request_text or "").strip():
        raise ValueError("request is required")
    base = copy.deepcopy(EMPTY_CONFIG)
    base.pop("isEmpty", None)
    if config and not config.get("isEmpty"):
        base.update(copy.deepcopy(config))
    context = retrieve_report_context(request_text, base, schema_rows)
    if not context:
        if _is_doctor_income_by_department_request(request_text):
            # This bundled HMIS example already defines a complete query,
            # department filter, bilingual labels, and doctor/department groups.
            # Reuse it intact rather than inventing schema identifiers.
            base = copy.deepcopy(DEFAULT_CONFIG)
            base["reportName"] = "doctor_income_by_department_j"
            base["titleEn"] = "Doctor Income by Department"
            base["titleAr"] = "دخل الأطباء حسب القسم"
            context = retrieve_report_context(request_text, base, schema_rows)
            jrxml = build_jrxml(base)
            return {
                "config": base,
                "retrieved": context,
                "jrxml": jrxml,
                "audit": audit_jrxml(jrxml),
                "generationNote": (
                    "Used the bundled HMIS doctor-revenue starter template. "
                    "Verify its HMIS table/column names and income definitions against your database."
                ),
            }
        raise ValueError(
            "No matching fields were found. Load a JRXML report, SQL query, or schema export first."
        )
    selected_names = {x["name"].upper() for x in context[:12]}
    for item in context:
        item["selected"] = item["name"].upper() in selected_names
    existing_cols = {
        str(c.get("field", "")).upper(): c for c in base.get("columns", []) or []
    }
    columns = []
    seen_columns = set()
    for item in context[:12]:
        name = item["name"]
        if name.upper() in seen_columns:
            continue
        seen_columns.add(name.upper())
        col = copy.deepcopy(existing_cols.get(name.upper(), item.get("column", {})))
        col.setdefault("field", name)
        col.setdefault("headerEn", humanize_label(name))
        col.setdefault("headerAr", humanize_label(name))
        col.setdefault("width", 95)
        cls = str(item.get("class", ""))
        numeric = bool(col.get("isNumeric")) or cls.lower() in (
            "java.lang.integer",
            "java.lang.long",
            "java.lang.double",
            "java.math.bigdecimal",
        )
        if any(
            x in name.lower()
            for x in ("amt", "amount", "total", "revenue", "share", "cost", "fee")
        ):
            numeric = True
        col["isNumeric"] = numeric
        if numeric and not col.get("format"):
            col["format"] = (
                "money"
                if any(
                    x in name.lower()
                    for x in ("amt", "amount", "revenue", "cost", "fee")
                )
                else "number"
            )
        columns.append(col)
    requested_groups = [
        x
        for x in columns
        if x.get("field", "").upper() in selected_names
        and any(
            t in x.get("field", "").lower()
            for t in ("dpcd", "department", "dr_cd", "drcd", "doctor", "date")
        )
    ]
    base["filters"] = []
    base["columns"] = columns
    declared_names = {x["field"].upper() for x in columns}
    for group in requested_groups[:2]:
        for key in ("field", "codeField", "labelField"):
            value = group.get(key)
            if value and value.upper() not in declared_names:
                columns.append(
                    {
                        "field": value,
                        "headerEn": humanize_label(value),
                        "headerAr": humanize_label(value),
                        "width": 95,
                        "format": "text",
                        "isNumeric": False,
                    }
                )
                declared_names.add(value.upper())
    base["columns"] = columns
    source_field_classes = {
        str(f.get("name", "")).upper(): f.get("class", "java.lang.String")
        for f in (config or {}).get("fields", []) or []
    }
    field_names = []
    existing_field_names = {
        str(f.get("name", "")).upper() for f in (config or {}).get("fields", []) or []
    }
    for x in columns:
        name = x["field"]
        candidates = [name]
        if name.upper().endswith("_L"):
            candidates.append(name[:-2] + "_A")
        elif name.upper().endswith("_A"):
            candidates.append(name[:-2] + "_L")
        for candidate in candidates:
            if (
                candidate
                and (
                    candidate.upper() == name.upper()
                    or candidate.upper() in selected_names
                    or candidate.upper() in existing_field_names
                )
                and candidate.upper() not in {n.upper() for n in field_names}
            ):
                field_names.append(candidate)
    base["fields"] = [
        {
            "name": name,
            "class": source_field_classes.get(name.upper(), "java.lang.String"),
        }
        for name in field_names
    ]
    base["groups"] = [
        {
            "name": x["field"],
            "codeField": x["field"],
            "labelField": x["field"],
            "showCode": True,
        }
        for x in requested_groups[:2]
    ]
    base["reportName"] = "hmis_rag_report_j"
    base["titleEn"] = request_text.strip().splitlines()[0][:100]
    base["titleAr"] = base["titleEn"]
    base["sortedByEn"] = " > ".join(x["field"] for x in requested_groups)
    base["sortedByAr"] = base["sortedByEn"]
    base["isEmpty"] = False
    jrxml = build_jrxml(base)
    return {
        "config": base,
        "retrieved": context,
        "jrxml": jrxml,
        "audit": audit_jrxml(jrxml),
    }


def batch_migrate(
    input_dir: str, output_dir: str, params_sheet: str = "", lint_sql: bool = False
) -> dict:
    os.makedirs(output_dir, exist_ok=True)
    dictionary = read_parameter_dictionary(params_sheet) if params_sheet else {}
    results = []
    for source in sorted(Path(input_dir).glob("*.jrxml")):
        try:
            raw = source.read_text(encoding="utf-8")
            parsed = parse_existing_jrxml(raw)
            config = {**copy.deepcopy(EMPTY_CONFIG), **parsed}
            config.pop("isEmpty", None)
            if dictionary:
                config = apply_parameter_dictionary(config, dictionary)
            output = build_jrxml(config)
            target_name = (
                source.stem if source.stem.endswith("_j") else source.stem + "_j"
            )
            target = Path(output_dir) / f"{target_name}.jrxml"
            target.write_text(output, encoding="utf-8")
            results.append(
                {
                    "source": str(source),
                    "output": str(target),
                    "status": "ok",
                    "audit": audit_jrxml(output),
                    "diff": structural_diff(raw, output),
                    "lintFindings": (
                        lint_oracle_sql(
                            config.get("queryString", ""),
                            config.get("groups"),
                            config.get("fields"),
                            config.get("parameters"),
                        )
                        if lint_sql
                        else []
                    ),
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


# ==============================================================================
# 2. ORACLE SQL & EXISTING JRXML PARSERS
# ==============================================================================
def parse_oracle_sql(sql_text: str) -> dict:
    """Parse top-level SQL clauses without being confused by comments, strings, or subqueries."""
    original = sql_text
    clean = strip_sql_comments_and_literals(original)
    notes = []
    params = []
    seen = set()
    for raw in re.findall(r"\$P!?\{([A-Za-z0-9_]+)\}", original):
        norm = canonical_parameter_name(raw)
        if norm != raw:
            notes.append(f"Renamed parameter {raw} to {norm}.")
        if norm in seen:
            continue
        seen.add(norm)
        cls = guess_parameter_java_type(norm)
        default = (
            "new java.util.Date()"
            if cls == "java.util.Date"
            else ('"L"' if norm == "lang" else ('"01"' if norm == "hscd" else '"%"'))
        )
        params.append({"name": norm, "class": cls, "defaultValueExpression": default})
    for req, default in (("hscd", '"01"'), ("lang", '"L"')):
        if req not in seen:
            params.insert(
                0,
                {
                    "name": req,
                    "class": "java.lang.String",
                    "defaultValueExpression": default,
                },
            )
            seen.add(req)
    sel = find_top_level_keyword(clean, "SELECT")
    frm = find_top_level_keyword(clean, "FROM", sel + 6) if sel >= 0 else -1
    fields = []
    order = []
    if sel >= 0 and frm > sel:
        body = original[sel + 6 : frm]
        for idx, expr in enumerate(split_top_level(body), 1):
            alias = re.search(
                r"\bAS\s+[\"]?([A-Za-z_][A-Za-z0-9_$#]*)[\"]?\s*$", expr, re.I
            )
            if not alias:
                alias = re.search(
                    r"\)\s+[\"]?([A-Za-z_][A-Za-z0-9_$#]*)[\"]?\s*$", expr, re.I
                )
            plain = re.fullmatch(
                r"\s*[\"]?[A-Za-z_][A-Za-z0-9_$#]*[\"]?(?:\s*\.\s*[\"]?[A-Za-z_][A-Za-z0-9_$#]*[\"]?)*\s*",
                expr,
            )
            name = (
                alias.group(1)
                if alias
                else (
                    re.sub(r"[\"]", "", expr.strip().split(".")[-1])
                    if plain
                    else f"COL_{idx}"
                )
            )
            fields.append({"name": name, "class": guess_java_type(name)})
    opos = find_top_level_keyword(clean, "ORDER BY")
    if opos >= 0:
        end = len(original)
        order_match = re.search(r"ORDER\s+BY", clean[opos:], re.I)
        order_clean_body = (
            clean[opos + len(order_match.group(0)) : end] if order_match else ""
        )
        for item in split_top_level(order_clean_body):
            tok = (
                re.sub(
                    r"\b(ASC|DESC|NULLS\s+FIRST|NULLS\s+LAST)\b", "", item, flags=re.I
                )
                .strip()
                .rstrip(";")
                .strip()
            )
            if re.fullmatch(r"\d+", tok):
                position = int(tok)
                if 1 <= position <= len(fields):
                    order.append(fields[position - 1]["name"])
            elif re.fullmatch(
                r"[A-Za-z_][A-Za-z0-9_$#]*(?:\.[A-Za-z_][A-Za-z0-9_$#]*)?", tok
            ):
                order.append(tok.split(".")[-1])
    return {
        "queryString": original,
        "parameters": params,
        "fields": fields,
        "orderBy": order,
        "filters": filters_from_parameters(params, fields),
        "columns": columns_from_fields(fields),
        "groups": groups_from_order(order, fields),
        "changeNotes": notes,
    }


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
    if title_el is not None:
        for st in title_el.iter("staticText"):
            t_node = st.find("text")
            if t_node is not None and t_node.text and t_node.text.strip():
                txt = t_node.text.strip()
                if txt.lower() not in ("summary", "الملخص"):
                    title_texts.append(txt)

    logo_path = ""
    if title_el is not None:
        img_expr = title_el.find(".//imageExpression")
        if img_expr is not None and img_expr.text:
            logo_path = img_expr.text.strip().strip('"')

    title_en = next(
        (t for t in title_texts if not re.search(r"[\u0600-\u06FF]", t)),
        humanize_label(report_name.removesuffix("_j")),
    )
    title_ar = next(
        (t for t in title_texts if re.search(r"[\u0600-\u06FF]", t)),
        title_en,
    )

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
        groups.append(
            {
                "name": g_el.attrib.get("name", f"GRP_{len(groups)+1}"),
                "codeField": code_field,
                "nameFieldEn": code_field,
                "nameFieldAr": code_field,
                "labelEn": humanize_label(
                    code_field or g_el.attrib.get("name", "Group")
                ),
                "labelAr": "المجموعة",
                "countNounEn": "records",
                "countNounAr": "سجل",
            }
        )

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
                names = re.findall(r"\$F\{([A-Za-z0-9_]+)\}", expr)
                if not names:
                    continue
                en = next((n for n in names if not n.endswith("_A")), names[0])
                ar = next(
                    (n for n in names if n.endswith("_A")),
                    (en[:-2] + "_A" if en.endswith("_L") else en),
                )
                if en.endswith("_A") and any(n.endswith("_L") for n in names):
                    en = next(n for n in names if n.endswith("_L"))
                if en.endswith("_A") and en[:-2] + "_L" in {f["name"] for f in fields}:
                    ar, en = en, en[:-2] + "_L"
                rep = element.find("reportElement")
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
                        "format": fmt,
                        "isNumeric": fmt in ("money", "number"),
                    },
                )
                if ar != en:
                    item["fieldAr"] = ar
                rendered_sections.append(section.tag)
    header_nodes = []
    column_header = root.find("columnHeader")
    if column_header is not None:
        header_nodes.extend(column_header.findall(".//staticText"))
    if groups:
        inner = root.findall("group")[-1].find("groupHeader")
        if inner is not None:
            header_nodes.extend(inner.findall(".//staticText"))
    for st in header_nodes:
        txt_el = st.find("text")
        rep = st.find("reportElement")
        if txt_el is None or not txt_el.text or rep is None:
            continue
        txt = txt_el.text.strip()
        sx = int(rep.attrib.get("x", 0))
        sw = int(rep.attrib.get("width", 0))
        pwe = rep.find("printWhenExpression")
        ptxt = pwe.text if pwe is not None and pwe.text else ""
        is_ar = '!?"L".equalsIgnoreCase($P{lang})' in ptxt or bool(
            re.search(r"[\u0600-\u06FF]", txt)
        )
        for col in rendered.values():
            cx, cw = col.get("_x", 0), col.get("width", 80)
            if max(sx, cx) < min(sx + sw, cx + cw):
                col["headerAr" if is_ar else "headerEn"] = txt
                break
    for col in rendered.values():
        col.pop("_x", None)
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
        "sortedByEn": sorted_label,
        "sortedByAr": sorted_label,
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
        "filters": filters_from_parameters(declared_params, fields),
        "columns": source_columns,
        "rowRenderMode": row_mode,
        "changeNotes": renamed_notes,
        "notes": renamed_notes,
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
        fmt = col.get("format", "text")
        is_num = col.get("isNumeric") or fmt in ("money", "number")
        pat_attr = ""
        if fmt == "money":
            pat_attr = ' pattern="#,##0.00"'
        elif fmt == "number":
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
    parameters = list(config.get("parameters", []))
    fields = list(config.get("fields", []))
    declared_field_names = {str(f.get("name", "")).upper() for f in fields}
    hosp_en_ref = (
        f"$F{{{hosp_en_field}}}"
        if hosp_en_field.upper() in declared_field_names
        else "$P{hscd}"
    )
    hosp_ar_ref = (
        f"$F{{{hosp_ar_field}}}"
        if hosp_ar_field.upper() in declared_field_names
        else "$P{hscd}"
    )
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
            "labelEn": "Total Records",
            "labelAr": "إجمالي السجلات",
        }
    )

    numeric_cols = [
        c
        for c in columns
        if c.get("isNumeric") or c.get("format") in ("money", "number")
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
        note = (
            " ".join(target_plan["warnings"])
            if target_plan["warnings"]
            else "Legacy JRXML constructs retained for the selected target."
        )
        w(
            f'<!-- JasperReports target {xml_escape(target_plan["target"])}: {xml_escape(note)} -->'
        )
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
            reset_group_attr = (
                f' resetGroup="{xml_escape(groups[-2]["name"])}"'
                if num_groups >= 2
                else ""
            )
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
                is_num = col.get("isNumeric") or col.get("format") in (
                    "money",
                    "number",
                )
                if is_num:
                    vn = f'V_SUB_G{g_idx+1}_{col["field"]}'
                    pat = "#,##0.00" if col.get("format") == "money" else "#,##0"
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
        w(
            f'        <imageExpression><![CDATA["{xml_escape(logo_path)}"]]></imageExpression>'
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
    first_numeric = next(
        (
            i
            for i, c in enumerate(columns)
            if c.get("isNumeric") or c.get("format") in ("money", "number")
        ),
        len(columns),
    )
    label_width = sum(scaled_widths[:first_numeric]) if first_numeric else 0
    for branch, align, label in (
        (EN_EXPR, "Left", "Grand Total"),
        (AR_EXPR, "Right", "الإجمالي العام"),
    ):
        w("      <staticText>")
        w(
            f'        <reportElement x="{table_indent}" y="10" width="{label_width}" height="26" forecolor="{PALETTE["WHITE"]}" uuid="{new_uuid()}">'
        )
        w(f"          <printWhenExpression><![CDATA[{branch}]]></printWhenExpression>")
        w("        </reportElement>")
        w(
            f'        <textElement textAlignment="{align}" verticalAlignment="Middle"><font {FONT_ATTRS} size="11.5" isBold="true"/></textElement>'
        )
        w(f"        <text><![CDATA[{label}]]></text>")
        w("      </staticText>")
    cur_x = table_indent
    for idx, col in enumerate(columns):
        cw = scaled_widths[idx]
        if col.get("isNumeric") or col.get("format") in ("money", "number"):
            fmt = "#,##0.00" if col.get("format") == "money" else "#,##0"
            var_name = f'V_KPI_SUM_{col["field"]}'
            for branch, align in ((EN_EXPR, "Right"), (AR_EXPR, "Left")):
                w(
                    f'      <textField evaluationTime="Report" pattern="{fmt}" isBlankWhenNull="true">'
                )
                w(
                    f'        <reportElement x="{cur_x}" y="10" width="{cw}" height="26" forecolor="{PALETTE["WHITE"]}" uuid="{new_uuid()}">'
                )
                w(
                    f"          <printWhenExpression><![CDATA[{branch}]]></printWhenExpression>"
                )
                w("        </reportElement>")
                w(
                    f'        <textElement textAlignment="{align}" verticalAlignment="Middle"><font {FONT_ATTRS} size="11.5" isBold="true"/></textElement>'
                )
                w(
                    f"        <textFieldExpression><![CDATA[$V{{{var_name}}}]]></textFieldExpression>"
                )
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
    return "\n".join(lines)


# ==============================================================================
# PHASE 1 QUALITY GATES: DATA-DRIVEN RULES, FIXES, AND GOLDENS
# ==============================================================================


def load_spec_rules(path=""):
    candidate = Path(path) if path else Path(__file__).with_name("spec_rules.json")
    try:
        data = json.loads(candidate.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("rules must be a list")
        allowed = {
            "regex_absent",
            "regex_present",
            "attr_equals",
            "declared_references",
            "font_all_dejavu",
            "arabic_not_italic",
            "nodata_present",
            "xml_well_formed",
            "uuid_unique",
            "lowercase_params",
            "declared_references_fields",
            "declared_references_params",
        }
        valid = []
        for rule in data:
            if (
                not isinstance(rule, dict)
                or not rule.get("id")
                or rule.get("check") not in allowed
            ):
                continue
            if rule.get("severity") not in {"error", "warning", "info"}:
                continue
            valid.append(
                {
                    "id": rule["id"],
                    "title": rule.get("title", rule["id"]),
                    "severity": rule["severity"],
                    "check": rule["check"],
                    "params": rule.get("params", {}),
                    "fix": rule.get("fix"),
                }
            )
        if valid:
            return valid
    except (OSError, ValueError, json.JSONDecodeError):
        pass
    return copy.deepcopy(DEFAULT_SPEC_RULES)


SPEC_RULES = load_spec_rules()


def _rule_by_title(rules, title):
    return next(
        (r for r in rules if r.get("title") == title or r.get("id") == title), {}
    )


def _xml_rule_metadata(title, rules):
    r = _rule_by_title(rules, title)
    return {
        "ruleId": r.get("id"),
        "severity": r.get("severity", "error"),
        "fixAvailable": r.get("fix") or False,
    }


def _audit_counts(checks):
    errors = sum(
        1
        for c in checks
        if not c.get("passed") and c.get("severity", "error") == "error"
    )
    warnings = sum(
        1
        for c in checks
        if not c.get("passed") and c.get("severity", "error") == "warning"
    )
    return errors, warnings


def _evaluate_generic_rule(rule, xml_text, root):
    params = rule.get("params")
    check = rule.get("check")
    if not isinstance(params, dict):
        return False, "Invalid params: expected an object."
    try:
        if check in ("regex_absent", "regex_present"):
            pattern = params.get("pattern", params.get("regex"))
            if not isinstance(pattern, str) or not pattern:
                return False, "Invalid params: pattern must be a non-empty string."
            found = re.search(pattern, xml_text, re.S) is not None
            passed = (not found) if check == "regex_absent" else found
            return passed, ("Pattern found." if found else "Pattern not found.")
        if check == "attr_equals":
            element = params.get("element", params.get("tag"))
            attribute = params.get("attribute")
            expected = params.get("expected", params.get("value"))
            if (
                not all(isinstance(x, str) and x for x in (element, attribute))
                or expected is None
            ):
                return (
                    False,
                    "Invalid params: element, attribute, and expected are required.",
                )
            nodes = list(root.iter(element))
            passed = bool(nodes) and all(
                node.attrib.get(attribute) == str(expected) for node in nodes
            )
            return passed, (
                "All matching elements have the expected attribute."
                if passed
                else "Attribute value mismatch or element not found."
            )
        return False, "Invalid or unsupported generic check type."
    except (re.error, TypeError, ValueError) as exc:
        return False, "Invalid params: %s." % type(exc).__name__


def _replace_xml_attr_value(text, attr, value):
    return re.sub(
        r"(" + re.escape(attr) + r'=)(["\'])(.*?)(\2)',
        lambda m: m.group(1) + m.group(2) + value + m.group(2),
        text,
    )


def _minimal_nodata(column_width):
    return (
        '  <noData>\n    <band height="44">\n'
        f'      <staticText><reportElement x="10" y="8" width="{max(1,column_width-20)}" height="28" uuid="{new_uuid()}"/><textElement><font {FONT_ATTRS} size="9"/></textElement><text><![CDATA[No data found.]]></text></staticText>\n'
        "    </band>\n  </noData>\n"
    )


def _fix_dejavu(xml):
    required = dict(re.findall(r'([A-Za-z][A-Za-z0-9]*)="([^"]*)"', FONT_ATTRS))

    def rewrite_tag(match, tag):
        attrs = match.group(1) or ""
        actual = {
            name: value
            for name, _quote, value in re.findall(
                r'([A-Za-z][A-Za-z0-9]*)\s*=\s*(["\'])(.*?)\2', attrs
            )
        }
        if not any(name in actual for name in required):
            return match.group(0)
        if all(actual.get(name) == value for name, value in required.items()):
            return match.group(0)
        self_closing = bool(re.search(r"/\s*$", attrs))
        attrs = re.sub(r"/\s*$", "", attrs)
        attrs = re.sub(
            r'\s+(?:fontName|pdfFontName|pdfEncoding|isPdfEmbedded)\s*=\s*(?:"[^"]*"|\'[^\']*\')',
            "",
            attrs,
            flags=re.I,
        )
        attrs = attrs.strip()
        suffix = " />" if self_closing else ">"
        return "<%s%s%s" % (
            tag,
            (" " + attrs) if attrs else "",
            " " + FONT_ATTRS + suffix,
        )

    xml = re.sub(r"<font\b([^>]*)>", lambda m: rewrite_tag(m, "font"), xml, flags=re.I)
    xml = re.sub(
        r"<style\b([^>]*)>", lambda m: rewrite_tag(m, "style"), xml, flags=re.I
    )
    return xml


def _parse_fix_xml(xml):
    return ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", xml, count=1))


def _collect_references(root):
    expression_text = "\n".join(
        el.text or ""
        for el in root.iter()
        if el.tag
        in {
            "textFieldExpression",
            "variableExpression",
            "initialValueExpression",
            "printWhenExpression",
            "groupExpression",
        }
    )
    query_text = root.findtext("queryString", "") or ""
    parameter_source = expression_text + "\n" + query_text
    declared_params = {p.attrib.get("name", "") for p in root.findall("parameter")}
    declared_fields = {f.attrib.get("name", "") for f in root.findall("field")}
    declared_vars = {v.attrib.get("name", "") for v in root.findall("variable")}
    return {
        "parameters": sorted(
            set(re.findall(r"\$P!?\{([^}]+)\}", parameter_source))
            - declared_params
            - BUILTIN_PARAMETER_NAMES
        ),
        "fields": sorted(
            set(re.findall(r"\$F\{([^}]+)\}", expression_text))
            - declared_fields
            - BUILTIN_FIELD_NAMES
        ),
        "variables": sorted(
            set(re.findall(r"\$V\{([^}]+)\}", expression_text))
            - declared_vars
            - BUILTIN_FIELD_NAMES
        ),
    }


def apply_fixes(xml_text: str, fix_ids=None, verify=True) -> dict:
    requested = set(
        fix_ids
        or [
            "add_nodata",
            "force_dejavu",
            "strip_arabic_italic",
            "declare_references",
            "order_by_groups",
            "lowercase_lang_hscd",
        ]
    )
    xml = xml_text
    applied = []
    skipped = []
    skipped_reasons = {}

    def do(fid, fn):
        nonlocal xml
        if fid not in requested:
            return
        before = xml
        try:
            candidate = fn(xml)
        except Exception as exc:
            candidate = before
            reason = "fix raised %s" % type(exc).__name__
        else:
            reason = "no change"
        if candidate != before and verify:
            try:
                _parse_fix_xml(candidate)
                before_passed = sum(
                    bool(c.get("passed")) for c in audit_jrxml(before).get("checks", [])
                )
                after_passed = sum(
                    bool(c.get("passed"))
                    for c in audit_jrxml(candidate).get("checks", [])
                )
                if after_passed < before_passed:
                    candidate = before
                    reason = "verification reduced passing audit checks (%d to %d)" % (
                        before_passed,
                        after_passed,
                    )
            except ET.ParseError as exc:
                candidate = before
                reason = "XML ParseError: %s" % exc
            except Exception as exc:
                candidate = before
                reason = "verification failed: %s" % type(exc).__name__
        if candidate != before:
            xml = candidate
            applied.append(fid)
            if getattr(fn, "_skip_reason", ""):
                skipped_reasons[fid] = fn._skip_reason
        else:
            skipped.append(fid)
            skipped_reasons[fid] = getattr(fn, "_skip_reason", "") or reason

    def add_nodata(x):
        if re.search(r"<jasperReport\b[^>]*\bwhenNoDataType\s*=", x, re.I):
            x = re.sub(
                r'(<jasperReport\b[^>]*\bwhenNoDataType\s*=\s*)(["\'])[^"\']*\2',
                r'\1"NoDataSection"',
                x,
                count=1,
                flags=re.I,
            )
        else:
            x = re.sub(
                r"(<jasperReport\b[^>]*)(>)",
                lambda m: m.group(1) + ' whenNoDataType="NoDataSection"' + m.group(2),
                x,
                count=1,
            )
        if "<noData" not in x:
            width = (re.search(r'columnWidth="(\d+)"', x) or [None, "500"])[1]
            x = x.replace(
                "</jasperReport>", _minimal_nodata(int(width)) + "</jasperReport>"
            )
        return x

    def strip_ar(x):
        # Restrict the change to elements whose reportElement print condition is Arabic.
        def clean_element(m):
            block = m.group(0)
            if re.search(
                r'!\s*"L"\.equalsIgnoreCase\(\$P\{(?:lang|LANG)\}\)', block, re.I
            ):
                return re.sub(r'\s+isItalic="true"', "", block, flags=re.I)
            return block

        return re.sub(
            r"<(?:staticText|textField)\b.*?</(?:staticText|textField)>",
            clean_element,
            x,
            flags=re.S | re.I,
        )

    def declare(x):
        try:
            root = ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", x, count=1))
        except ET.ParseError:
            return x
        refs = _collect_references(root)
        missing_p = refs["parameters"]
        missing_f = refs["fields"]
        if not missing_p and not missing_f:
            return x
        query = root.findtext("queryString", "") or ""
        returned_fields = set()
        if query.strip():
            try:
                returned_fields = {
                    str(f.get("name", "")).upper()
                    for f in parse_oracle_sql(query).get("fields", [])
                }
            except Exception:
                returned_fields = set()
        skipped_query = []
        missing_f = [
            n for n in missing_f if n.upper() in returned_fields or not returned_fields
        ]
        skipped_query = [n for n in refs["fields"] if n not in missing_f]
        declare._skip_reason = (
            "Skipped undeclared fields not present in the parseable SELECT list: %s"
            % ", ".join(skipped_query)
            if skipped_query
            else ""
        )
        ins = ""
        for n in missing_p:
            ins += f'  <parameter name="{xml_escape(n)}" class="{guess_parameter_java_type(n)}"/>\n'
        for n in missing_f:
            ins += f'  <field name="{xml_escape(n)}" class="{guess_java_type(n)}"/>\n'
        q_start = x.find("<queryString")
        if missing_p:
            pos = q_start if q_start >= 0 else x.find("</jasperReport>")
            x = (
                x[:pos]
                + "".join(
                    f'  <parameter name="{xml_escape(n)}" class="{guess_parameter_java_type(n)}"/>\n'
                    for n in missing_p
                )
                + x[pos:]
            )
        if missing_f:
            q_end = x.find("</queryString>")
            pos = (
                q_end + len("</queryString>")
                if q_end >= 0
                else x.find("</jasperReport>")
            )
            x = (
                x[:pos]
                + "\n"
                + "".join(
                    f'  <field name="{xml_escape(n)}" class="{guess_java_type(n)}"/>\n'
                    for n in missing_f
                )
                + x[pos:]
            )
        return x

    def order_groups(x):
        try:
            root = ET.fromstring(re.sub(r'\sxmlns="[^"]+"', "", x, count=1))
        except ET.ParseError:
            return x
        groups = []
        for g in root.findall("group"):
            m = re.search(r"\$F\{([^}]+)\}", "".join(g.findtext("groupExpression", "")))
            if m:
                groups.append({"codeField": m.group(1)})
        q = root.findtext("queryString", "")
        if not groups:
            return x
        new, _ = sync_query_order_by(q, groups)
        if new == q:
            return x
        return re.sub(
            r"(<queryString[^>]*>)(.*?)(</queryString>)",
            lambda m: m.group(1) + new + m.group(3),
            x,
            count=1,
            flags=re.S,
        )

    def lower(x):
        x = re.sub(
            r'(<parameter\b[^>]*name=)(["\'])(?:LANG|HSCD)(\2)',
            lambda m: m.group(1)
            + m.group(2)
            + ("lang" if m.group(0).upper().find("LANG") >= 0 else "hscd")
            + m.group(2),
            x,
            flags=re.I,
        )
        x = re.sub(
            r"\$P(!?)\{(?:LANG|HSCD)\}",
            lambda m: "$P"
            + m.group(1)
            + "{"
            + ("lang" if m.group(0).upper().endswith("LANG}") else "hscd")
            + "}",
            x,
            flags=re.I,
        )
        if not re.search(r'<parameter\b[^>]*name=["\']hscd["\']', x, re.I):
            pos = x.find("<queryString")
            pos = pos if pos >= 0 else x.find("</jasperReport>")
            x = (
                x[:pos]
                + '  <parameter name="hscd" class="java.lang.String"/>\n'
                + x[pos:]
            )
        return x

    do("add_nodata", add_nodata)
    do("force_dejavu", _fix_dejavu)
    do("strip_arabic_italic", strip_ar)
    do("declare_references", declare)
    do("order_by_groups", order_groups)
    do("lowercase_lang_hscd", lower)
    return {
        "xml": xml,
        "applied": applied,
        "skipped": skipped,
        "skippedReasons": skipped_reasons,
    }


def _canonicalize_golden(text):
    return re.sub(r'uuid="[^"]+"', 'uuid="UUID"', text).replace("\r\n", "\n")


def check_goldens(directory):
    root = Path(directory)
    results = []
    if not root.exists() or not root.is_dir():
        return [(root, False, "Golden directory does not exist: %s" % root)]
    inputs = sorted(root.glob("*.input.jrxml"))
    if not inputs:
        return [(root, False, "No golden cases found in %s" % root)]
    for inp in inputs:
        expected = inp.with_name(inp.name.replace(".input.jrxml", ".expected.jrxml"))
        if not expected.exists():
            results.append((inp, False, "missing expected file"))
            continue
        try:
            generated = build_jrxml(
                {
                    **copy.deepcopy(EMPTY_CONFIG),
                    **parse_existing_jrxml(inp.read_text(encoding="utf-8")),
                }
            )
        except Exception as exc:
            results.append((inp, False, str(exc)))
            continue
        if _canonicalize_golden(generated) != _canonicalize_golden(
            expected.read_text(encoding="utf-8")
        ):
            results.append(
                (
                    inp,
                    False,
                    "".join(
                        difflib.unified_diff(
                            _canonicalize_golden(expected.read_text()).splitlines(True),
                            _canonicalize_golden(generated).splitlines(True),
                            fromfile=str(expected),
                            tofile="generated",
                        )
                    ),
                )
            )
        else:
            results.append((inp, True, ""))
    return results


# ==============================================================================
# 4. SPEC v9 XML & COMPLIANCE AUDITOR
# ==============================================================================
def audit_jrxml(
    xml_text: str, spec_rules=None, target_jasper_version="auto", runtime=None
) -> dict:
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
        return {
            "passed": False,
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
        }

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
    add_check(
        "Declared Field References",
        not refs["fields"],
        (
            "All $F references are declared."
            if not refs["fields"]
            else f"Undeclared fields: {refs['fields']}"
        ),
    )
    add_check(
        "Declared Parameter References",
        not refs["parameters"],
        (
            "All $P references are declared."
            if not refs["parameters"]
            else f"Undeclared parameters: {refs['parameters']}"
        ),
    )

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
    legacy_format = bool(
        re.search(r"<queryString\b[^>]*>\s*<!\[CDATA\[", xml_text, re.S)
    )
    if profile["family"] == "7.x" and legacy_format:
        target_issues.extend(profile.get("compatibility", []))
    if profile.get("minor_version_differences") == "unverified":
        target_issues.append(
            {
                "construct": "minor_version_differences",
                "status": "unverified",
                "severity": "warning",
                "message": "Exact minor-version element and attribute differences are unverified without the matching JasperReports JAR.",
            }
        )
    runtime_info = (
        dict(runtime) if runtime is not None else dict(detect_jasper_runtime())
    )
    runtime_target_warnings = check_target_against_runtime(
        target_jasper_version, runtime_info
    )
    target_issues.extend(
        {
            "construct": "detected_runtime",
            "status": "warning",
            "severity": "warning",
            "message": warning,
        }
        for warning in runtime_target_warnings
    )
    target_detail = "Target auto/current runtime: no target-specific changes applied."
    if profile["target"] != "auto":
        target_detail = f"Target {profile['target']} ({profile['parser']}). " + (
            "; ".join(x["message"] for x in target_issues)
            if target_issues
            else "No known unsupported constructs detected."
        )
    elif runtime_target_warnings:
        target_detail += " Detected runtime: " + "; ".join(runtime_target_warnings)
    if runtime_info.get("jasperVersion"):
        target_detail += (
            " Detected JasperReports runtime %s." % runtime_info["jasperVersion"]
        )
    add_check("target_compat", True, target_detail)
    checks[-1].update(
        {
            "ruleId": "target_compat",
            "severity": "warning" if target_issues else "info",
            "fixAvailable": False,
            "target": profile["target"],
            "issues": target_issues,
            "targetWarnings": runtime_target_warnings,
        }
    )

    evaluated_ids = {c.get("ruleId") for c in checks}
    for rule in rules:
        if (
            rule.get("check") not in {"regex_absent", "regex_present", "attr_equals"}
            or rule.get("id") in evaluated_ids
        ):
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
def initial_html_bytes() -> bytes:
    """Render the static shell once with an empty initial workspace."""
    global _INITIAL_HTML_CACHE
    if _INITIAL_HTML_CACHE is None:
        html = WEB_UI_HTML.replace(
            "__INITIAL_CONFIG__", json.dumps(EMPTY_CONFIG, ensure_ascii=False)
        ).replace("__SAMPLE_CONFIG__", json.dumps(DEFAULT_CONFIG, ensure_ascii=False))
        _INITIAL_HTML_CACHE = html.encode("utf-8")
    return _INITIAL_HTML_CACHE


def allowed_jasper_roots(extra_home: str = "") -> list:
    roots = [
        extra_home,
        os.environ.get("JASPER_HOME", ""),
        r"C:\Program Files\Jaspersoft",
        "/opt/jasperreports",
    ]
    return [str(Path(x).resolve()) for x in roots if x]


def is_allowed_jasper_home(value: str, allowlist=None) -> bool:
    if not value:
        return True
    candidate = Path(value).resolve()
    roots = allowlist or allowed_jasper_roots(JASPER_HOME_OVERRIDE)
    return any(
        candidate == Path(root) or Path(root) in candidate.parents for root in roots
    )


def resolve_params_path(value: str, params_dir: str) -> Path:
    if not value or not params_dir:
        raise ValueError("Invalid parameter sheet path")
    raw = Path(value)
    if raw.is_absolute():
        raise ValueError("Invalid parameter sheet path")
    base = Path(params_dir).resolve()
    candidate = (base / raw).resolve()
    if base not in candidate.parents:
        raise ValueError("Invalid parameter sheet path")
    if candidate.suffix.lower() not in (".csv", ".xlsx"):
        raise ValueError("Invalid parameter sheet path")
    if not candidate.is_file() or candidate.stat().st_size > MAX_REQUEST_BYTES:
        raise ValueError("Invalid parameter sheet path")
    return candidate


def request_allowed(handler) -> bool:
    server = handler.server
    port = server.server_port
    bound = str(server.server_address[0])
    allowed_hosts = {"localhost", "127.0.0.1", bound}
    if bound in ("0.0.0.0", "::"):
        allowed_hosts.add(detect_lan_ip())
    host_header = (handler.headers.get("Host") or "").split(":", 1)[0].lower()
    if host_header not in {x.lower() for x in allowed_hosts}:
        return False
    origin = handler.headers.get("Origin")
    if origin:
        try:
            origin_host = urlparse(origin).hostname
        except ValueError:
            return False
        if not origin_host or origin_host.lower() not in {
            x.lower() for x in allowed_hosts
        }:
            return False
        origin_port = urlparse(origin).port
        if origin_port and origin_port != port:
            return False
    return True


def is_loopback_bind(server) -> bool:
    """Return whether the server is bound only to a recognized loopback address."""
    address = getattr(server, "server_address", ())
    host = str(
        address[0] if isinstance(address, (tuple, list)) and address else ""
    ).strip()
    if host.lower().rstrip(".") == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
        if (
            isinstance(address, ipaddress.IPv6Address)
            and address.ipv4_mapped is not None
        ):
            address = address.ipv4_mapped
        return address.is_loopback
    except ValueError:
        return False


class StudioRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not request_allowed(self):
            self.send_error(403, "Forbidden")
            return
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            rendered_html = initial_html_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(rendered_html)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(rendered_html)
        elif path == "/api/catalog":
            query = parse_qs(urlparse(self.path).query).get("q", [""])[0]
            try:
                limit = int(parse_qs(urlparse(self.path).query).get("limit", [300])[0])
            except ValueError:
                limit = 300
            catalog = load_builtin_catalog()
            self._send_json(
                {
                    "available": bool(catalog.get("tableCount")),
                    "tableCount": catalog.get("tableCount", 0),
                    "rows": builtin_catalog_rows(query, limit),
                }
            )
        elif path == "/api/runtime":
            runtime = dict(
                detect_jasper_runtime(getattr(self.server, "jasper_home_override", ""))
            )
            runtime["jdbcJars"] = (
                _allowed_jdbc_jars(getattr(self.server, "jasper_home_override", ""))
                if runtime.get("available")
                else []
            )
            runtime["dbAllowed"] = is_loopback_bind(self.server) or bool(
                getattr(self.server, "allow_db_over_lan", False)
            )
            runtime["targetWarnings"] = check_target_against_runtime("auto", runtime)
            self._send_json(runtime)
        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        if not request_allowed(self):
            self.send_error(403, "Forbidden")
            return
        if not (
            self.headers.get("Content-Type", "").lower().split(";", 1)[0]
            == "application/json"
        ):
            self.send_error(415, "Unsupported Media Type")
            return
        path = urlparse(self.path).path
        if path in ("/api/db/introspect", "/api/db/sample-rows") and not (
            is_loopback_bind(self.server)
            or bool(getattr(self.server, "allow_db_over_lan", False))
        ):
            self._send_json(
                {
                    "ok": False,
                    "error": "Database tools require the Studio to be bound to localhost.",
                },
                403,
            )
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
        except (TypeError, ValueError):
            self._send_json({"error": "Invalid Content-Length"}, 400)
            return
        if length < 0 or length > MAX_REQUEST_BYTES:
            self._send_json(
                {"error": f"Request body exceeds {MAX_REQUEST_BYTES} bytes"}, 413
            )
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

        try:
            if path == "/api/rag-generate":
                schema_rows = data.get("schemaRows") or builtin_catalog_rows(
                    data.get("schemaQuery", ""), 20000
                )
                self._send_json(
                    rag_generate_report(
                        data.get("request", ""), data.get("config", {}), schema_rows
                    )
                )
            elif path == "/api/preview":
                raw_sample = data.get("sampleData", [])
                encoded_sample = (
                    json.dumps(raw_sample, ensure_ascii=False).encode("utf-8")
                    if not isinstance(raw_sample, str)
                    else raw_sample.encode("utf-8")
                )
                if len(encoded_sample) > PREVIEW_MAX_BYTES:
                    self._send_json(
                        {
                            "ok": False,
                            "error": "sample data exceeds 2 MB preview limit",
                        },
                        413,
                    )
                    return
                result = preview_report(
                    data.get("xml", ""),
                    raw_sample,
                    data.get("params", {}),
                    data.get("lang", "both"),
                    getattr(self.server, "jasper_home_override", ""),
                    data.get("targetJasperVersion", "auto"),
                )
                self._send_json(
                    result,
                    (
                        503
                        if not result.get("ok")
                        and str(result.get("error", "")).startswith(
                            "runtime unavailable"
                        )
                        else 200
                    ),
                )
            elif path == "/api/sample-data/generate":
                result = generate_sample_data(
                    data.get("xml", ""),
                    data.get("rows", 10),
                    data.get("reportName", "report"),
                    data.get("glossary"),
                    getattr(self.server, "work_dir", WORK_DIR_OVERRIDE),
                )
                self._send_json(result)
            elif path in ("/api/db/introspect", "/api/db/sample-rows"):
                result = query_database(
                    "introspect" if path.endswith("introspect") else "sample-rows",
                    data.get("jdbcUrl", ""),
                    data.get("username", data.get("user", "")),
                    data.get("password", ""),
                    data.get("sql", data.get("query", "")),
                    data.get("limit", 50),
                    data.get("driverJar", ""),
                    data.get("driverClass", ""),
                    getattr(self.server, "jasper_home_override", ""),
                    data.get("testBind", {}),
                )
                status = result.get(
                    "status",
                    (
                        503
                        if not result.get("ok")
                        and str(result.get("error", "")).startswith(
                            "runtime unavailable"
                        )
                        else 200
                    ),
                )
                self._send_json(result, status)
            elif path == "/api/generate":
                jrxml_str = build_jrxml(data)
                audit_res = audit_jrxml(
                    jrxml_str,
                    target_jasper_version=data.get("targetJasperVersion", "auto"),
                )
                payload = {"jrxml": jrxml_str, "audit": audit_res}
                if data.get("sourceJrxml"):
                    payload["diff"] = structural_diff(data["sourceJrxml"], jrxml_str)
                self._send_json(payload)
            elif path == "/api/parse-sql":
                parsed = parse_oracle_sql(data.get("sql", ""))
                self._send_json(parsed)
            elif path == "/api/lint-sql":
                self._send_json(
                    {
                        "findings": lint_oracle_sql(
                            data.get("sql", ""),
                            data.get("groups"),
                            data.get("fields"),
                            data.get("parameters"),
                        )
                    }
                )
            elif path == "/api/fix":
                before = data.get("xml", "")
                result = apply_fixes(before, data.get("fixIds"))
                result["audit"] = audit_jrxml(result["xml"])
                result["structuralDiff"] = structural_diff(before, result["xml"])
                self._send_json(result)
            elif path == "/api/parse-params-sheet":
                source = resolve_params_path(
                    data.get("path", ""),
                    getattr(self.server, "params_dir", PARAMS_DIR_OVERRIDE),
                )
                self._send_json({"dictionary": read_parameter_dictionary(source)})
            elif path == "/api/apply-params-sheet":
                raw_bytes = base64.b64decode(data.get("content", ""))
                dictionary = read_parameter_dictionary(io.BytesIO(raw_bytes))
                self._send_json(
                    {
                        "dictionary": dictionary,
                        "config": apply_parameter_dictionary(
                            data.get("config", {}), dictionary
                        ),
                    }
                )
            elif path == "/api/diff":
                self._send_json(
                    structural_diff(data.get("before", ""), data.get("after", ""))
                )
            elif path == "/api/runtime":
                requested_home = data.get("jasperHome", "") or ""
                allowlist = getattr(
                    self.server, "jasper_allowlist", allowed_jasper_roots()
                )
                if not is_allowed_jasper_home(requested_home, allowlist):
                    raise ValueError("Invalid JasperReports home")
                if "jasperHome" in data:
                    self.server.jasper_home_override = requested_home
                runtime = dict(
                    detect_jasper_runtime(
                        getattr(self.server, "jasper_home_override", "")
                    )
                )
                runtime["jdbcJars"] = (
                    _allowed_jdbc_jars(getattr(self.server, "jasper_home_override", ""))
                    if runtime.get("available")
                    else []
                )
                runtime["dbAllowed"] = is_loopback_bind(self.server) or bool(
                    getattr(self.server, "allow_db_over_lan", False)
                )
                runtime["targetWarnings"] = check_target_against_runtime(
                    "auto", runtime
                )
                self._send_json(runtime)
            elif path == "/api/compile-jasper":
                requested_home = data.get("jasperHome", "") or ""
                if not is_allowed_jasper_home(
                    requested_home,
                    getattr(self.server, "jasper_allowlist", allowed_jasper_roots()),
                ):
                    raise ValueError("Invalid JasperReports home")
                self._send_json(
                    compile_jrxml_to_jasper(
                        data.get("xml", ""),
                        requested_home
                        or getattr(self.server, "jasper_home_override", ""),
                        data.get("targetJasperVersion", "auto"),
                    )
                )
            elif path == "/api/validate-jasper":
                file_name = Path(data.get("fileName", "report.jasper")).name
                if Path(file_name).suffix.lower() != ".jasper":
                    raise ValueError("Only compiled .jasper files are accepted")
                raw_bytes = base64.b64decode(data.get("content", ""), validate=True)
                if not raw_bytes:
                    raise ValueError(".jasper file is empty")
                if len(raw_bytes) > MAX_REQUEST_BYTES:
                    raise ValueError(".jasper file is too large")
                self._send_json(
                    {
                        "ok": True,
                        "size": len(raw_bytes),
                        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                        "fileName": file_name,
                        "format": "jasper-binary",
                    }
                )
            elif path == "/api/parse-schema":
                raw_bytes = base64.b64decode(data.get("content", ""))
                self._send_json(parse_schema_export(io.BytesIO(raw_bytes)))
            elif path == "/api/fix-order-by":
                updated, notes = sync_query_order_by(
                    data.get("sql", ""), data.get("groups", [])
                )
                self._send_json({"sql": updated, "changeNotes": notes})
            elif path == "/api/parse-jrxml":
                parsed = parse_existing_jrxml(data.get("xml", ""))
                self._send_json(parsed)
            elif path == "/api/bundle-zip":
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                    for item in data.get("files", []):
                        fname = Path(item.get("filename", "report_j.jrxml")).name
                        if item.get("binary") or item.get("contentBase64"):
                            zf.writestr(
                                fname, base64.b64decode(item.get("contentBase64", ""))
                            )
                        else:
                            zf.writestr(fname, item.get("content", ""))
                self._send_json(
                    {"zipBase64": base64.b64encode(buf.getvalue()).decode("ascii")}
                )
            else:
                self.send_error(404, "Not Found")
        except ValueError as exc:
            if path == "/api/rag-generate":
                LOGGER.info("Report generation request rejected: %s", exc)
                self._send_json({"error": str(exc)}, 400)
                return
            LOGGER.exception("Invalid request")
            self._send_json({"error": "Invalid request"}, 400)
        except (KeyError, TypeError, ET.ParseError):
            LOGGER.exception("Invalid request")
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
        "--host",
        default="127.0.0.1",
        help="HTTP bind address (use 0.0.0.0 to allow LAN access; default: 127.0.0.1)",
    )
    parser.add_argument(
        "--allow-db-over-lan",
        action="store_true",
        default=False,
        help="Allow database endpoints on non-loopback binds (credentials travel over cleartext HTTP)",
    )
    parser.add_argument(
        "--no-browser", action="store_true", help="Do not auto-open browser"
    )
    parser.add_argument(
        "--params-sheet", help="REPORTPARAMETERS.xlsx or CSV dictionary"
    )
    parser.add_argument(
        "--params-dir",
        help="Sandbox directory for parameter sheets (default: ./params next to the script)",
    )
    parser.add_argument(
        "--work-dir",
        help="Sandbox directory for generated sample data (default: ./studio_data next to the script)",
    )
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
    parser.add_argument(
        "--java-home",
        default=None,
        help="JDK installation directory (takes precedence over JAVA_HOME)",
    )
    parser.add_argument(
        "--compile-jasper",
        action="store_true",
        help="Compile generated JRXML to .jasper when available",
    )
    parser.add_argument("--spec-rules", help="Override data-driven Spec v9 rules JSON")
    parser.add_argument(
        "--check",
        nargs="?",
        const="golden",
        metavar="DIR",
        help="Check committed golden JRXML outputs",
    )
    parser.add_argument(
        "--golden-update", metavar="DIR", help="Regenerate golden expected JRXML files"
    )
    parser.add_argument(
        "--audit-only",
        metavar="FILE",
        help="Audit a JRXML file without generating output",
    )
    parser.add_argument(
        "--target-jasper-version",
        default="auto",
        help="JRXML compatibility target: auto, 6.x, 6.20.6, 7.x, or 7.0.x",
    )
    args = parser.parse_args()
    global JASPER_HOME_OVERRIDE, PARAMS_DIR_OVERRIDE, WORK_DIR_OVERRIDE, SPEC_RULES
    if args.spec_rules:
        SPEC_RULES = load_spec_rules(args.spec_rules)
    if args.audit_only:
        result = audit_jrxml(
            Path(args.audit_only).read_text(encoding="utf-8"),
            target_jasper_version=args.target_jasper_version,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(0 if result["passed"] else 1)
    if args.golden_update:
        Path(args.golden_update).mkdir(parents=True, exist_ok=True)
        for inp in sorted(Path(args.golden_update).glob("*.input.jrxml")):
            expected = inp.with_name(
                inp.name.replace(".input.jrxml", ".expected.jrxml")
            )
            cfg = {
                **copy.deepcopy(EMPTY_CONFIG),
                **parse_existing_jrxml(inp.read_text(encoding="utf-8")),
            }
            expected.write_text(build_jrxml(cfg), encoding="utf-8")
        print(f"[OK] Golden files updated in {args.golden_update}")
        sys.exit(0)
    if args.check:
        results = check_goldens(args.check)
        for p, ok, detail in results:
            status = "PASS" if ok else "FAIL"
            print(f"[{status}] {p}: {detail}")
        sys.exit(0 if results and all(ok for _, ok, _ in results) else 1)
    runtime_setup = (
        auto_configure_jasper_environment(args.jasper_home, args.java_home)
        if args.java_home
        else auto_configure_jasper_environment(args.jasper_home)
    )
    detected_ireport = runtime_setup.get("ireport") or {}
    JASPER_HOME_OVERRIDE = (
        args.jasper_home
        or detected_ireport.get("jasper_home")
        or os.environ.get("JASPER_HOME", "")
    )
    PARAMS_DIR_OVERRIDE = str(
        Path(args.params_dir or Path(__file__).with_name("params")).resolve()
    )
    WORK_DIR_OVERRIDE = str(
        Path(args.work_dir or Path(__file__).with_name("studio_data")).resolve()
    )

    if args.batch_dir:
        if not args.out_dir:
            parser.error("--out-dir is required with --batch-dir")
        report = batch_migrate(
            args.batch_dir, args.out_dir, args.params_sheet or "", args.lint_sql
        )
        print(json.dumps(report, ensure_ascii=False, indent=2))
        sys.exit(
            0 if all(item.get("status") == "ok" for item in report["files"]) else 1
        )

    if args.input_jrxml:
        with open(args.input_jrxml, "r", encoding="utf-8") as f:
            raw_xml = f.read()
        parsed = parse_existing_jrxml(raw_xml)
        cfg = {**copy.deepcopy(EMPTY_CONFIG), **parsed}
        cfg.pop("isEmpty", None)
        if args.params_sheet:
            cfg = apply_parameter_dictionary(
                cfg, read_parameter_dictionary(args.params_sheet)
            )
        if args.title_en:
            cfg["titleEn"] = args.title_en
        if args.title_ar:
            cfg["titleAr"] = args.title_ar
        if args.target_jasper_version != "auto":
            cfg["targetJasperVersion"] = args.target_jasper_version
        cfg["printedByExpr"] = (
            cfg.get("printedByExpr")
            or '$P{make_as} != null ? $P{make_as} : "System User"'
        )
        declared = {f.get("name", "").upper() for f in cfg.get("fields", [])}
        if (cfg.get("hospitalEnField") or "").upper() not in declared:
            cfg["hospitalEnField"] = "$P{hscd}"
        if (cfg.get("hospitalArField") or "").upper() not in declared:
            cfg["hospitalArField"] = "$P{hscd}"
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
        if args.lint_sql:
            print(
                json.dumps(
                    lint_oracle_sql(
                        cfg.get("queryString", ""),
                        cfg.get("groups"),
                        cfg.get("fields"),
                        cfg.get("parameters"),
                    ),
                    ensure_ascii=False,
                    indent=2,
                )
            )
        audit_res = audit_jrxml(
            out_xml,
            target_jasper_version=cfg.get(
                "targetJasperVersion", args.target_jasper_version
            ),
        )
        out_path = args.output or f"{cfg['reportName']}.jrxml"
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(out_xml)
        if args.compile_jasper:
            compiled = compile_jrxml_to_jasper(out_xml, args.jasper_home or "")
            if compiled.get("ok"):
                jasper_path = str(Path(out_path).with_suffix(".jasper"))
                Path(jasper_path).write_bytes(
                    base64.b64decode(compiled["jasperBase64"])
                )
                print(f"[OK] Compiled Jasper binary -> {jasper_path}")
            else:
                print(
                    f"[WARN] Jasper compilation skipped/failed: {compiled.get('error')}"
                )
        print(f"[OK] Generated Spec v9 JRXML -> {out_path}")
        for chk in audit_res["checks"]:
            status = "PASS" if chk["passed"] else "FAIL"
            print(f"  [{status}] {chk['name']}: {chk['detail']}")
        sys.exit(0 if audit_res["passed"] else 1)

    if args.lint_sql:
        findings = lint_oracle_sql(
            DEFAULT_CONFIG.get("queryString", ""),
            DEFAULT_CONFIG.get("groups"),
            DEFAULT_CONFIG.get("fields"),
        )
        print(json.dumps(findings, ensure_ascii=False, indent=2))
        sys.exit(0)

    server = ThreadingHTTPServer((args.host, args.port), StudioRequestHandler)
    server.params_dir = PARAMS_DIR_OVERRIDE
    server.work_dir = WORK_DIR_OVERRIDE
    server.jasper_home_override = JASPER_HOME_OVERRIDE
    server.jasper_allowlist = allowed_jasper_roots(args.jasper_home)
    server.allow_db_over_lan = bool(args.allow_db_over_lan)
    browser_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{browser_host}:{args.port}"
    print(f"HMIS JRXML Report Studio (Spec v9) running at {url}")
    if args.host in ("0.0.0.0", "::"):
        lan_url = f"http://{detect_lan_ip()}:{args.port}"
        print(f"LAN URL: {lan_url}")
        print("WARNING: LAN mode has no authentication; use only on a trusted network.")
        print("Share the LAN URL with users on the same network.")
    if server.allow_db_over_lan:
        print(
            "WARNING: Database tools are enabled over LAN; JDBC credentials travel in cleartext HTTP."
        )
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down HMIS JRXML Studio...")
        server.server_close()


if __name__ == "__main__":
    main()
