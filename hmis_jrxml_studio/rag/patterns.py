"""Proven HMIS report-pattern loader and matcher for offline RAG."""
import json
import re
from pathlib import Path

from .text import normalize_text

DEFAULT_PATTERNS_PATH = Path(__file__).with_name("report_patterns.json")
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

    if tokens & {"department", "dept", "قسم", "القسم"}:
        add(("TYDEPART",))
    if tokens & {"doctor", "physician", "طبيب", "اطباء", "أطباء"}:
        add(("AMDOCMST",))
    if tokens & {"service", "services", "خدمة", "خدمات"}:
        add(("AMCHARGE",))
    if tokens & {"patient", "patients", "مريض", "مرضى", "المرضى"}:
        add(("AMPATBIO", "PATIENT"), 0.2)
    if tokens & {"bill", "cost", "tax", "فاتورة", "ضريبة"}:
        add(("BILL_DATA",), 0.2)
    if tokens & {"admission", "discharge", "admit", "inpatient", "دخول", "خروج", "تنويم"}:
        add(("AMCASDTA", "AJDADMIT"), 0.24)
    if tokens & {"nursing", "station", "ward", "تمريض", "محطة", "جناح"}:
        add(("AMNRSSTN", "AJDADMIT"), 0.24)
    if tokens & {"drug", "drugs", "medicine", "pharmacy", "دواء", "ادويه", "أدوية", "صيدلية"}:
        add(("PMDRGMST",), 0.24)
    if tokens & {"route", "routes", "administration", "طريق", "طرق", "اعطاء", "إعطاء"}:
        add(("PYADMROT", "PMDRGMST"), 0.24)
    if tokens & {"appointment", "appointments", "booking", "clinic", "موعد", "مواعيد", "حجز", "عيادة"}:
        add(("BMAPNBOK",), 0.28)
    if tokens & {"status", "حالة"}:
        add(("BYAPNSTS",), 0.22)
    if tokens & {"clinic", "عيادة"}:
        add(("TYCLINIC",), 0.2)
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
