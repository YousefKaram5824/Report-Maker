"""Deterministic semantic metadata for normalized HMIS catalog records.

The semantic layer is additive: raw catalog identifiers and source metadata remain
unchanged, while this module supplies stable roles and presentation hints for later
profile resolution.
"""
import re
from typing import Iterable

from .text import normalize_text


_ROLE_RULES = (
    ("tenant_key", ("hscd", "tenant", "tenant_id", "hospital_code")),
    ("hospital_code", ("hospital_code", "hospital_id", "hosp_code")),
    ("hospital_name", ("hospital_name", "hospital", "hospital_nm", "hosp_name")),
    ("patient_name", ("patient_name", "patient_nm", "patname", "pat_nm")),
    ("medical_number", ("medical_number", "medical_no", "medical_id", "mrn", "patient_id", "patid")),
    ("account_number", ("account_number", "account_no", "account_id", "acct_no")),
    ("doctor_code", ("doctor_code", "doctor_id", "doctor_no", "drcd", "dr_id")),
    ("doctor_name", ("doctor_name", "doctor_nm", "physician_name", "drnm", "dr_nm")),
    ("clinic_code", ("clinic_code", "clinic_id", "clinic_no", "clcd", "cl_id")),
    ("clinic_name", ("clinic_name", "clinic_nm", "service_name", "clnm", "cl_nm")),
    ("resource_code", ("resource_code", "resource_id", "resource_no")),
    ("resource_name", ("resource_name", "resource_nm")),
    ("department_code", ("department_code", "department_id", "department_no", "dept_code", "depcd", "dpcd")),
    ("department_name", ("department_name", "department_nm", "dept_name", "depnm", "dpnm")),
    ("pharmacy", ("pharmacy", "pharmacy_code", "pharmacy_id")),
    ("warehouse", ("warehouse", "warehouse_code", "warehouse_id")),
    ("drug", ("drug", "drug_code", "drug_id", "medicine", "medication")),
    ("batch", ("batch", "batch_no", "lot", "lot_no")),
    ("expiry_date", ("expiry_date", "expiration_date", "expiry", "expire_date")),
    ("financial_category", ("financial_category", "finance_category", "category_code", "category_name")),
    ("insurance_company", ("insurance_company", "insurer", "insurance")),
    ("payer", ("payer", "payor")),
    ("net_amount", ("net_amount", "net_amt", "netamnt", "net")),
    ("gross_amount", ("gross_amount", "gross_amt", "grossamnt", "gross")),
    ("discount", ("discount", "discount_amount", "discount_amt")),
    ("tax", ("tax", "tax_amount", "tax_amt", "vat")),
    ("amount", ("amount", "amt", "charge", "charge_amount", "fee", "price", "cost", "revenue", "income")),
    ("quantity", ("quantity", "qty", "count_qty")),
    ("appointment_date", ("appointment_date", "appointment_dt", "booking_date")),
    ("appointment_time", ("appointment_time", "appointment_tm", "booking_time")),
    ("visit_date", ("visit_date", "visit_dt", "encounter_date", "encounter_dt")),
    ("admission_date", ("admission_date", "admit_date", "admission_dt")),
    ("discharge_date", ("discharge_date", "discharge_dt")),
    ("bed", ("bed", "bed_code", "bed_id")),
    ("nursing_station", ("nursing_station", "nursing", "ward")),
    ("transaction", ("transaction", "transaction_id", "transaction_no", "trans_id")),
    ("transfer_source", ("transfer_source", "source_department", "from_department")),
    ("transfer_destination", ("transfer_destination", "destination_department", "to_department")),
    ("date", ("date", "date_id", "datetime", "timestamp", "_dt", "_date")),
    ("code", ("code", "_cd", "_id", "_no", "number")),
    ("description", ("description", "desc", "details", "text")),
    ("status", ("status", "state", "active")),
    ("count", ("count", "record_count", "total_count")),
    ("measure", ("measure", "value", "total", "sum")),
)

_ROLE_ALIASES = {
    "tenant_key": ["tenant", "hospital code", "hospital tenant", "HSCD"],
    "hospital_name": ["hospital", "facility", "hospital name"],
    "patient_name": ["patient", "patient name", "مريض", "اسم المريض"],
    "medical_number": ["medical number", "medical no", "MRN", "patient number"],
    "account_number": ["account number", "account no", "account"],
    "doctor_name": ["doctor", "physician", "doctor name", "طبيب", "الطبيب"],
    "clinic_name": ["clinic", "service", "clinic name", "عيادة"],
    "department_name": ["department", "dept", "department name", "قسم", "القسم"],
    "drug": ["drug", "medicine", "medication", "دواء"],
    "expiry_date": ["expiry date", "expiration date", "تاريخ الانتهاء"],
    "amount": ["amount", "charge", "fee", "price", "revenue", "income", "مبلغ", "إيراد"],
    "net_amount": ["net amount", "net", "صافي"],
    "gross_amount": ["gross amount", "gross", "إجمالي"],
    "quantity": ["quantity", "qty", "كمية"],
    "appointment_date": ["appointment date", "booking date", "موعد"],
    "visit_date": ["visit date", "encounter date", "تاريخ الزيارة"],
    "admission_date": ["admission date", "تاريخ الدخول"],
    "discharge_date": ["discharge date", "تاريخ الخروج"],
    "status": ["status", "state", "حالة"],
    "count": ["count", "number", "عدد"],
}

_MODULE_VOCABULARY = {
    "outpatient": ("outpatient", "visit", "appointment", "clinic", "encounter"),
    "patient_accounting": ("account", "billing", "finance", "invoice", "payer", "insurance", "payment"),
    "pharmacy": ("pharmacy", "drug", "medicine", "medication", "warehouse", "stock", "batch"),
    "inpatient": ("inpatient", "admission", "discharge", "bed", "nursing", "ward", "transfer"),
}

_ENTITY_VOCABULARY = {
    "hospital": ("hospital", "facility", "hosp"),
    "patient": ("patient", "pat", "mrn", "medical"),
    "doctor": ("doctor", "physician", "dr"),
    "clinic": ("clinic", "service"),
    "department": ("department", "dept", "dpcd", "dpnm"),
    "pharmacy": ("pharmacy", "drug", "medicine", "medication"),
    "warehouse": ("warehouse", "stock", "store"),
    "account": ("account", "billing", "invoice", "payer"),
    "visit": ("visit", "encounter", "appointment"),
    "inpatient": ("admission", "discharge", "bed", "ward", "nursing"),
    "transaction": ("transaction", "transfer", "payment"),
}


def _compact(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value or "").casefold()).strip("_")


def _tokens(*values: object) -> set[str]:
    return set(normalize_text(" ".join(str(x or "") for x in values)))


def _compile_hints(hints: tuple[str, ...]):
    compiled = []
    for hint in hints:
        is_suffix = hint.startswith("_")
        suffix = hint[1:] if is_suffix else ""
        compact = _compact(hint)
        toks = frozenset(normalize_text(hint))
        compiled.append((is_suffix, suffix, compact, toks))
    return tuple(compiled)


_COMPILED_ROLE_RULES = tuple((role, _compile_hints(hints)) for role, hints in _ROLE_RULES)
_COMPILED_MODULE_VOCAB = tuple((module, _compile_hints(hints)) for module, hints in _MODULE_VOCABULARY.items())
_COMPILED_ENTITY_VOCAB = tuple((entity, _compile_hints(hints)) for entity, hints in _ENTITY_VOCABULARY.items())
_ROLE_ALIAS_TOKENS = {role: tuple(aliases) for role, aliases in _ROLE_ALIASES.items()}
_NUMERIC_TYPES = ("number", "numeric", "decimal", "integer", "long", "double", "float", "bigdecimal")
_DATE_HINTS = ("date", "time", "dt", "timestamp")
_CODE_SUFFIXES = ("cd", "id", "no", "code")
_HAS_ARABIC_RE = re.compile(r"[\u0600-\u06ff]")
_PHARMACY_TABLE_HINTS = ("drug", "pharm", "pcy", "medic", "item", "formulary")


def _is_pharmacy_table(table: str, comments: str) -> bool:
    low = (str(table or "") + " " + str(comments or "")).casefold()
    return any(hint in low for hint in _PHARMACY_TABLE_HINTS)


def _detect_module(table: str, comments: str) -> str:
    tokens = _tokens(table, comments)
    compact = _compact(table)
    for module, compiled in _COMPILED_MODULE_VOCAB:
        for _is_suffix, _suffix, hint_compact, hint_tokens in compiled:
            if hint_tokens and hint_tokens <= tokens:
                return module
            if hint_compact and hint_compact in compact:
                return module
    return ""


def _detect_entity(role: str, column: str, comments: str) -> str:
    if role:
        prefix = role.rsplit("_", 1)[0] if "_" in role else role
        if prefix in _ENTITY_VOCABULARY:
            return prefix
    tokens = _tokens(column, comments)
    compact = _compact(column)
    for entity, compiled in _COMPILED_ENTITY_VOCAB:
        for _is_suffix, _suffix, hint_compact, hint_tokens in compiled:
            if (hint_tokens and hint_tokens <= tokens) or (hint_compact and hint_compact in compact):
                return entity
    return ""


def _pair_column(column: str, raw: dict) -> str:
    explicit = raw.get("PAIRED_COLUMN", raw.get("pairedColumn", raw.get("PAIR_COLUMN", "")))
    if explicit:
        return str(explicit).strip().upper()
    upper = column.upper()
    if upper.endswith("_L"):
        return upper[:-2] + "_A"
    if upper.endswith("_A"):
        return upper[:-2] + "_L"
    if upper.endswith("NL"):
        return upper[:-2] + "NA"
    if upper.endswith("NA"):
        return upper[:-2] + "NL"
    return ""


def _label_en(column: str, comment: str, role: str) -> str:
    if comment.strip():
        return comment.strip()
    if role in _ROLE_ALIASES:
        return _ROLE_ALIASES[role][0].title()
    value = re.sub(r"(?:_L|_A|NL|NA)$", "", column.upper())
    parts = re.findall(r"[A-Z]+|[0-9]+", value)
    return " ".join(part.title() for part in parts) or value


def _label_ar(comment: str, role: str) -> str:
    if comment.strip():
        return comment.strip()
    # Do not synthesize Arabic from an English role. Glossary and paired-column
    # resolution remain available in the plan layer when explicitly configured.
    return ""


def _detect_role(column: str, table: str, comments: str, java_type: str, col_compact=None, col_tokens=None) -> str:
    compact = col_compact if col_compact is not None else _compact(column)
    tokens = col_tokens if col_tokens is not None else _tokens(column, comments)
    pharmacy_ctx = _is_pharmacy_table(table, comments)
    if pharmacy_ctx and compact in ("drcd", "dr_cd"):
        return "drug"
    for role, compiled in _COMPILED_ROLE_RULES:
        if pharmacy_ctx and role == "doctor_code" and compact in ("drcd", "dr_cd"):
            continue
        for is_suffix, suffix, hint_compact, hint_tokens in compiled:
            if is_suffix and compact.endswith(suffix):
                return role
            if hint_compact and hint_compact in compact:
                return role
            if hint_tokens and hint_tokens <= tokens:
                return role
    numeric = str(java_type).casefold()
    if any(x in numeric for x in _NUMERIC_TYPES):
        return "measure"
    if any(x in compact for x in _DATE_HINTS):
        return "date"
    if compact.endswith(_CODE_SUFFIXES):
        return "code"
    return ""


def enrich_catalog_records(records: Iterable[dict]) -> list[dict]:
    """Return records with deterministic additive semantic metadata."""
    items = [dict(record) for record in records]
    table_meta_cache = {}
    for item in items:
        raw = item.get("raw") if isinstance(item.get("raw"), dict) else {}
        table = str(item.get("table", "")).upper()
        column = str(item.get("column", "")).upper()
        table_comment = " ".join(x for x in (
            str(item.get("table_comment_en", "")),
            str(item.get("table_comment_ar", "")),
            str(item.get("table_domain", "")),
            str(item.get("table_purpose", "")),
        ) if x)
        col_comment = " ".join(x for x in (
            str(item.get("column_comment_en", "")),
            str(item.get("column_comment_ar", "")),
            str(item.get("column_purpose", "")),
        ) if x)
        comments = (table_comment + " " + col_comment).strip()
        col_compact = _compact(column)
        col_comment_tokens = _tokens(column, col_comment)
        if not table_comment:
            cached_t = table_meta_cache.get(table)
            if cached_t is None:
                t_tokens = frozenset(_tokens(table))
                t_compact = _compact(table)
                t_mod = ""
                for mod, compiled in _COMPILED_MODULE_VOCAB:
                    if any((ht and ht <= t_tokens) or (hc and hc in t_compact) for _s, _sf, hc, ht in compiled):
                        t_mod = mod
                        break
                cached_t = (t_tokens, t_mod)
                table_meta_cache[table] = cached_t
            t_tokens, t_mod = cached_t
            all_tokens = col_comment_tokens | t_tokens if t_tokens else col_comment_tokens
            module = t_mod if not col_comment else _detect_module(table, comments)
        else:
            all_tokens = _tokens(table, comments)
            module = _detect_module(table, comments)
        role = _detect_role(column, table, comments, item.get("java_class") or item.get("type"), col_compact=col_compact, col_tokens=all_tokens)
        pair = _pair_column(column, raw)
        language = "ar" if column.endswith(("_A", "NA")) else ("en" if column.endswith(("_L", "NL")) else "")
        entity = ""
        if role:
            prefix = role.rsplit("_", 1)[0] if "_" in role else role
            if prefix in _ENTITY_VOCABULARY:
                entity = prefix
        if not entity:
            for ent, compiled in _COMPILED_ENTITY_VOCAB:
                if any((ht and ht <= col_comment_tokens) or (hc and hc in col_compact) for _s, _sf, hc, ht in compiled):
                    entity = ent
                    break
        aliases = list(dict.fromkeys(_ROLE_ALIAS_TOKENS.get(role, ()) + tuple(x for x in (item.get("column_comment_en"), item.get("column_comment_ar")) if x)))
        item.update({
            "module": module,
            "entity": entity,
            "role": role,
            "language": language,
            "pairedColumn": pair,
            "labelEn": _label_en(column, str(item.get("column_comment_en", "")), role),
            "labelAr": _label_ar(str(item.get("column_comment_ar", "")), role),
            "isTenantKey": column.casefold() == "hscd" or role == "tenant_key",
            "isIdentifier": role.endswith(("_code", "_number")) or role in {"code", "account_number", "medical_number"},
            "isMeasure": role in {"amount", "net_amount", "gross_amount", "discount", "tax", "quantity", "count", "measure"},
            "isDate": role.endswith("_date") or role in {"date", "appointment_time"},
            "aliases": aliases,
        })
    keys = {(x.get("table"), x.get("column")) for x in items}
    for item in items:
        pair = item.get("pairedColumn", "")
        if pair and (item.get("table"), pair) not in keys:
            item["pairedColumn"] = ""
    return items
