"""Proven HMIS report-pattern loader and matcher for offline RAG."""
import json
import re
from pathlib import Path

from .text import normalize_text

DEFAULT_PATTERNS_PATH = Path(__file__).with_name("report_patterns.json")
DEFAULT_EXEMPLARS_PATH = Path(__file__).with_name("report_exemplars.json")
_PARAM_RE = re.compile(r"\$P!?\{")
_TABLE_COL_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9_$#]*)\.([A-Za-z][A-Za-z0-9_$#]*)\b")


def load_report_patterns(path=None):
    """Load proven report blueprints from JSON."""
    source = Path(path) if path else DEFAULT_PATTERNS_PATH
    if not source.is_file():
        return []
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    patterns = payload.get("patterns", []) if isinstance(payload, dict) else []
    return [p for p in patterns if isinstance(p, dict) and p.get("id") and p.get("baseTable")]


def load_report_exemplars(path=None):
    """Load metadata-only production report exemplars from JSON."""
    source = Path(path) if path else DEFAULT_EXEMPLARS_PATH
    if not source.is_file():
        return []
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    items = payload.get("exemplars", []) if isinstance(payload, dict) else []
    return [e for e in items if isinstance(e, dict) and e.get("id") and e.get("tables")]


def match_report_exemplars(request, exemplars=None, available_tables=None, limit=3):
    """Return the top matching production report exemplars for ``request``."""
    req_tokens = set(normalize_text(str(request or "")))
    if not req_tokens:
        return []
    allowed = {str(t).upper().strip() for t in available_tables} if available_tables is not None else None
    scored = []
    for ex in (exemplars if exemplars is not None else load_report_exemplars()):
        ex_tables = [str(t).upper().strip() for t in (ex.get("tables") or []) if str(t).strip()]
        if allowed is not None and not any(t in allowed for t in ex_tables):
            continue
        text = " ".join((
            str(ex.get("titleEn") or ""),
            str(ex.get("titleAr") or ""),
            str(ex.get("domain") or "").replace("_", " "),
            str(ex.get("id") or "").replace("_", " "),
        ))
        ex_tokens = set(normalize_text(text))
        overlap = req_tokens & ex_tokens
        if len(overlap) >= 2:
            score = len(overlap) / float(max(1, len(req_tokens)))
            scored.append((len(overlap), score, ex))
    scored.sort(key=lambda item: (-item[0], -item[1], item[2].get("id", "")))
    return [dict(item[2], matchedTokenCount=item[0]) for item in scored[:max(1, int(limit))]]


def match_report_pattern(request, patterns=None, available_tables=None, min_matches=2):
    """Return the best matching report blueprint for ``request``, or ``None``.

    When ``available_tables`` is supplied, a pattern only matches if its
    ``baseTable`` is present in that table set.
    """
    req_tokens = set(normalize_text(str(request or "")))
    if not req_tokens:
        return None
    allowed = {str(t).upper().strip() for t in available_tables} if available_tables is not None else None
    best = None
    best_score = 0
    for pattern in (patterns if patterns is not None else load_report_patterns()):
        base = str(pattern.get("baseTable") or "").upper().strip()
        if allowed is not None and base not in allowed:
            continue
        keywords = []
        for kw in pattern.get("keywords") or []:
            kw_tokens = normalize_text(str(kw))
            if kw_tokens:
                keywords.append((str(kw), set(kw_tokens)))
        matched = [label for label, kw_toks in keywords if kw_toks <= req_tokens]
        score = len(matched)
        if score >= min_matches and score > best_score:
            best_score = score
            result = dict(pattern)
            result["matchedKeywords"] = matched
            result["matchScore"] = score
            best = result
    return best


def pattern_column_boosts(pattern, request=""):
    """Return ``(table_boosts, key_metric_boosts)`` for a matched pattern.

    HMIS dimensions often use opaque identifiers, so lexical retrieval alone
    can omit the department, doctor, station, or status lookup table. Keep
    the base-table boost and promote only dimensions implied by the request.
    """
    if not isinstance(pattern, dict):
        return {}, set()
    base = str(pattern.get("baseTable") or "").upper().strip()
    tables = {str(t).upper().strip() for t in (pattern.get("tables") or []) if str(t).strip()}
    if base:
        tables.add(base)
    tokens = set(normalize_text(str(request or "")))
    table_boosts = {base: 0.34} if base else {}

    def add(names, boost=0.22):
        for name in names:
            table = str(name).upper().strip()
            if table in tables:
                table_boosts[table] = max(table_boosts.get(table, 0.0), boost)

    def has_any(*terms):
        return bool(tokens & set(normalize_text(" ".join(terms))))

    if has_any("department", "dept", "قسم", "القسم", "أقسام", "الأقسام"):
        add(("TYDEPART",))
    if has_any("doctor", "physician", "طبيب", "أطباء", "الأطباء"):
        add(("AMDOCMST",))
    if has_any("service", "services", "خدمة", "خدمات", "الخدمات"):
        add(("AMCHARGE",))
    if has_any("charge", "charges", "price", "credit", "deposit", "receipt", "inventory", "expiry", "expired", "stock", "تسعيرة", "قائمة", "اسعار", "ائتمان", "ايصال", "مخزون", "صلاحية"):
        add(("AMCHARGE", "AHTRNHST"), 0.26)
    if has_any("price", "tariff", "تسعيرة", "اسعار", "الاسعار"):
        add(("AMCHARGE", "TYDEPART"), 0.28)
    if has_any("outpatient", "account", "temporary", "خارجية", "حساب", "مؤقت"):
        add(("AMPATACT", "AMPATBIO"), 0.26)
    if has_any("patient", "patients", "مريض", "مرضى", "المريض", "المرضى"):
        add(("AMPATBIO", "PATIENT"), 0.2)
    if has_any("bill", "cost", "tax", "final", "فاتورة", "فواتير", "الفاتورة", "الفواتير", "نهائية", "ضريبة"):
        add(("BILL_DATA", "AHTRNHST", "AMPATACT"), 0.2)
    if has_any("admission", "discharge", "admit", "inpatient", "دخول", "خروج", "تنويم"):
        add(("AMCASDTA", "AJDADMIT", "AMPATACT"), 0.24)
    if has_any("nursing", "station", "ward", "تمريض", "محطة", "جناح"):
        add(("AMNRSSTN", "AJDADMIT"), 0.24)
    if has_any("drug", "drugs", "medicine", "pharmacy", "دواء", "أدوية", "الأدوية", "صيدلية", "الصيدلية"):
        add(("PMDRGMST",), 0.28)
    if has_any("dispense", "dispensed", "return", "returned", "sales", "transaction", "transactions", "warehouse", "transfer", "صرف", "مصروفة", "مرتجع", "مرتجعة", "مبيعات", "مخزن", "مستودع"):
        add(("PHTRNHST", "AHTRNHST", "PMDRGMST"), 0.28)
    if has_any("route", "routes", "administration", "طريق", "طرق", "إعطاء"):
        add(("PYADMROT", "PMDRGMST"), 0.24)
    if has_any("appointment", "appointments", "booking", "slip", "clinic", "daily", "future", "موعد", "مواعيد", "المواعيد", "حجز", "عيادة", "العيادة", "عيادات", "العيادات"):
        add(("BMAPNBOK",), 0.28)
        add(("BMPHYSICALRES",), 0.26)
        add(("BMRSCMST",), 0.2)
    if has_any("slip",):
        add(("BMAPNBOK", "AMCHARGE"), 0.28)
    if has_any("status", "حالة", "الحالة"):
        add(("BYAPNSTS", "BMRSCMST"), 0.22)
    if has_any("clinic", "عيادة", "العيادة", "عيادات", "العيادات"):
        add(("TYCLINIC",), 0.2)
    if has_any("resource", "resources", "مورد", "موارد"):
        add(("BMAPNBOK", "BMPHYSICALRES", "BMRSCMST"), 0.26)
    if has_any("credit", "insurance", "payer", "ائتمان", "تأمين", "فئة"):
        add(("AMFINCAT", "INSURANCE_COMPANY_VIEW"), 0.22)
    if has_any("bed", "beds", "occupancy", "census", "سرير", "أسرة", "إشغال", "مقيمين"):
        add(("AMRABMST", "AMNRSSTN", "AJDADMIT"), 0.24)
    if has_any("warehouse", "stock", "inventory", "transfer", "expired", "expiry", "مخزون", "مخزن", "مستودع", "نقل", "صلاحية"):
        add(("INV_STP_WAREHOUSE", "INV_TRN_TRANSACTION_WAREHOUSE", "INV_STP_ITEM_MASTER", "DMS_STP_BRANCH", "PHTRNHST"), 0.24)
    if has_any("surgery", "surgical", "operation", "operating", "عملية", "عمليات", "جراحة"):
        add(("RTOPRTRN", "RYOPRPRC", "RYOPRTYP"), 0.24)
    metrics = {str(m).upper().strip() for m in (pattern.get("keyMetrics") or []) if str(m).strip()}
    return table_boosts, metrics


def split_standard_filters(pattern):
    """Separate parameter-free SQL guards from parameterized filter suggestions."""
    if not isinstance(pattern, dict):
        return [], []
    auto_guards = []
    param_guards = []
    for expr in pattern.get("standardFilters") or []:
        text = str(expr or "").strip()
        if not text:
            continue
        if _PARAM_RE.search(text):
            param_guards.append(text)
        else:
            auto_guards.append(text)
    return auto_guards, param_guards


def rewrite_guard_for_aliases(expr, aliases, columns_by_table):
    """Rewrite ``TABLE.COLUMN`` in a guard expression to active SQL aliases.

    Returns an empty string if any referenced table/column is missing from the
    current query's ``aliases`` / ``columns_by_table``.
    """
    text = str(expr or "").strip()
    if not text or _PARAM_RE.search(text):
        return ""
    refs = _TABLE_COL_RE.findall(text)
    if not refs:
        return ""
    for table, col in refs:
        t_up, c_up = table.upper(), col.upper()
        if t_up not in aliases or c_up not in columns_by_table.get(t_up, set()):
            return ""

    def _sub(match):
        t_up, c_up = match.group(1).upper(), match.group(2).upper()
        return f"{aliases[t_up]}.{c_up}"

    return _TABLE_COL_RE.sub(_sub, text)
