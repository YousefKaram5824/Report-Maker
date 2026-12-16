"""Evaluation helpers for offline and optional model-assisted RAG planning."""
import json
from pathlib import Path


def _names(items, keys):
    result = set()
    for item in items or []:
        if isinstance(item, str):
            result.add(item.upper())
        elif isinstance(item, dict):
            table = str(item.get("table", "")).upper().strip()
            column = str(item.get("column", item.get("field", ""))).upper().strip()
            if "table.column" in keys and table and column:
                result.add(f"{table}.{column}")
            elif column:
                result.add(column)
    return result


def _plan_tables(plan):
    tables = {str(x).upper() for x in plan.get("tables", []) if str(x).strip()}
    for key in ("columns", "groups", "measures", "filters"):
        for item in plan.get(key, []) or []:
            if isinstance(item, dict) and item.get("table"):
                tables.add(str(item["table"]).upper())
    return tables


def _plan_columns(plan):
    values = set()
    for key in ("columns", "groups", "measures", "filters"):
        for item in plan.get(key, []) or []:
            if not isinstance(item, dict):
                continue
            table = str(item.get("table", "")).upper().strip()
            column = str(item.get("column", item.get("field", ""))).upper().strip()
            if table and column and column != "*":
                values.add(f"{table}.{column}")
    return values


def _language_bucket(request):
    """Classify a request for aggregate reporting without changing planning."""
    text = str(request or "")
    has_arabic = any("\u0600" <= char <= "\u06ff" for char in text)
    has_latin = any(("a" <= char.lower() <= "z") for char in text)
    if has_arabic and has_latin:
        return "mixed"
    return "ar" if has_arabic else "en"


def _annotate_result(result):
    result["language"] = _language_bucket(result.get("request", ""))
    result["passed"] = not result.get("error") and all(
        result.get(key, 0.0) >= 1.0 for key in ("precision", "recall", "tableAccuracy")
    )
    return result


def score_plan(plan, expected_tables, expected_columns):
    predicted_tables = _plan_tables(plan)
    predicted_columns = _plan_columns(plan)
    tables = _names(expected_tables, {"table"})
    columns = _names(expected_columns, {"table.column"})
    table_tp = len(predicted_tables & tables)
    column_tp = len(predicted_columns & columns)
    table_precision = table_tp / len(predicted_tables) if predicted_tables else (1.0 if not tables else 0.0)
    table_recall = table_tp / len(tables) if tables else 1.0
    precision = column_tp / len(predicted_columns) if predicted_columns else (1.0 if not columns else 0.0)
    recall = column_tp / len(columns) if columns else 1.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "tableAccuracy": round(1.0 if predicted_tables == tables else table_recall, 4),
        "tablePrecision": round(table_precision, 4),
        "tableRecall": round(table_recall, 4),
        "predictedTables": sorted(predicted_tables),
        "predictedColumns": sorted(predicted_columns),
    }


def evaluate_cases(cases, planner, model_planner=None):
    """Evaluate a list of cases using planner(request) -> ReportPlan."""
    modes = {"offline": []}
    if model_planner is not None:
        modes["model"] = []
    for case in cases:
        request = str(case.get("request", "")).strip()
        if not request:
            continue
        expected_tables = case.get("expected_tables", [])
        expected_columns = case.get("expected_columns", [])
        for mode, fn in (("offline", planner), ("model", model_planner)):
            if fn is None:
                continue
            try:
                plan = fn(request) or {}
                result = score_plan(plan, expected_tables, expected_columns)
                result["request"] = request
                result["error"] = ""
            except Exception as exc:
                result = {"request": request, "precision": 0.0, "recall": 0.0, "tableAccuracy": 0.0, "error": str(exc)}
            modes[mode].append(_annotate_result(result))
    summary = {}
    for mode, rows in modes.items():
        if not rows:
            summary[mode] = {"cases": 0, "passed": 0, "failed": 0, "errors": 0, "precision": 0.0, "recall": 0.0, "tableAccuracy": 0.0, "languageBreakdown": {}, "results": []}
            continue
        language_rows = {}
        for row in rows:
            language_rows.setdefault(row["language"], []).append(row)
        language_breakdown = {}
        for language, language_items in language_rows.items():
            language_breakdown[language] = {
                "cases": len(language_items),
                "passed": sum(1 for item in language_items if item.get("passed")),
                "failed": sum(1 for item in language_items if not item.get("passed")),
                "precision": round(sum(item.get("precision", 0.0) for item in language_items) / len(language_items), 4),
                "recall": round(sum(item.get("recall", 0.0) for item in language_items) / len(language_items), 4),
            }
        summary[mode] = {
            "cases": len(rows),
            "passed": sum(1 for item in rows if item.get("passed")),
            "failed": sum(1 for item in rows if not item.get("passed")),
            "errors": sum(1 for item in rows if item.get("error")),
            "precision": round(sum(x["precision"] for x in rows) / len(rows), 4),
            "recall": round(sum(x["recall"] for x in rows) / len(rows), 4),
            "tableAccuracy": round(sum(x["tableAccuracy"] for x in rows) / len(rows), 4),
            "languageBreakdown": language_breakdown,
            "results": rows,
        }
    return summary


def load_cases(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Evaluation file must contain a JSON list")
    return data
