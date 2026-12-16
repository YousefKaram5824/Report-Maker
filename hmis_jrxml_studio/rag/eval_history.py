"""Bounded, aggregate-only persistence for offline RAG evaluation runs."""
import json
import os
import threading
import time
import uuid
from pathlib import Path

_SCHEMA_VERSION = 1
_MAX_RUNS = 20
_MAX_BYTES = 512 * 1024
_LOCK = threading.RLock()
ANALYTICS_METRICS = ("precision", "recall", "tableAccuracy", "passed", "failed", "errors", "cases")


def history_path(work_dir):
    return Path(work_dir).resolve() / "rag_eval_history.json"


def _summary(value):
    if not isinstance(value, dict):
        return {}
    allowed = ("cases", "passed", "failed", "errors", "precision", "recall", "tableAccuracy", "languageBreakdown")
    result = {key: value[key] for key in allowed if key in value}
    result.setdefault("cases", 0)
    result.setdefault("passed", 0)
    result.setdefault("failed", 0)
    result.setdefault("errors", 0)
    result.setdefault("precision", 0.0)
    result.setdefault("recall", 0.0)
    result.setdefault("tableAccuracy", 0.0)
    result.setdefault("languageBreakdown", {})
    return result


def load_history(work_dir):
    path = history_path(work_dir)
    try:
        if path.stat().st_size > _MAX_BYTES:
            return []
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return []
    if not isinstance(payload, dict) or payload.get("schemaVersion") != _SCHEMA_VERSION:
        return []
    runs = []
    for item in payload.get("runs", [])[:_MAX_RUNS]:
        if not isinstance(item, dict):
            continue
        run_id = str(item.get("id", "")).strip()
        if not run_id:
            continue
        runs.append({
            "id": run_id,
            "name": str(item.get("name", "Unnamed run"))[:80],
            "createdAt": str(item.get("createdAt", ""))[:40],
            "mode": str(item.get("mode", "offline"))[:20],
            "summary": _summary(item.get("summary", {})),
        })
    return runs


def _save(work_dir, runs):
    path = history_path(work_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps({"schemaVersion": _SCHEMA_VERSION, "runs": runs[-_MAX_RUNS:]}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(str(temporary), str(path))


def save_run(work_dir, name, evaluation, mode="offline"):
    summary = _summary((evaluation or {}).get(mode, {}) if isinstance(evaluation, dict) else {})
    run = {"id": uuid.uuid4().hex[:16], "name": str(name or "Unnamed run").strip()[:80] or "Unnamed run", "createdAt": str(int(time.time())), "mode": str(mode or "offline")[:20], "summary": summary}
    with _LOCK:
        runs = load_history(work_dir)
        runs.append(run)
        _save(work_dir, runs)
    return run


def delete_runs(work_dir, ids):
    wanted = {str(value) for value in (ids or [])}
    with _LOCK:
        current = load_history(work_dir)
        kept = [run for run in current if run["id"] not in wanted]
        removed = len(current) - len(kept)
        if removed:
            _save(work_dir, kept)
    return {"removed": removed, "runs": kept}


def compare_runs(work_dir, left_id, right_id):
    runs = {run["id"]: run for run in load_history(work_dir)}
    left = runs.get(str(left_id))
    right = runs.get(str(right_id))
    if not left or not right:
        raise ValueError("Both evaluation run IDs must exist")
    metrics = ("precision", "recall", "tableAccuracy", "passed", "failed", "errors")
    delta = {metric: round(float(right["summary"].get(metric, 0)) - float(left["summary"].get(metric, 0)), 4) for metric in metrics}
    languages = set(left["summary"].get("languageBreakdown", {})) | set(right["summary"].get("languageBreakdown", {}))
    language_delta = {}
    for language in sorted(languages):
        before = left["summary"].get("languageBreakdown", {}).get(language, {})
        after = right["summary"].get("languageBreakdown", {}).get(language, {})
        language_delta[language] = {
            "cases": int(after.get("cases", 0)) - int(before.get("cases", 0)),
            "passed": int(after.get("passed", 0)) - int(before.get("passed", 0)),
            "failed": int(after.get("failed", 0)) - int(before.get("failed", 0)),
            "precision": round(float(after.get("precision", 0)) - float(before.get("precision", 0)), 4),
            "recall": round(float(after.get("recall", 0)) - float(before.get("recall", 0)), 4),
        }
    return {"left": left, "right": right, "delta": delta, "languageDelta": language_delta}


def analytics(work_dir, metric="precision"):
    """Return aggregate trend data and one allowlisted visualization series."""
    metric = str(metric or "precision").strip()
    if metric not in ANALYTICS_METRICS:
        raise ValueError("metric must be one of: " + ", ".join(ANALYTICS_METRICS))
    runs = load_history(work_dir)
    trend = [{"id": run["id"], "name": run["name"], "createdAt": run["createdAt"], "mode": run["mode"], "cases": run["summary"].get("cases", 0), "passed": run["summary"].get("passed", 0), "failed": run["summary"].get("failed", 0), "precision": run["summary"].get("precision", 0), "recall": run["summary"].get("recall", 0), "tableAccuracy": run["summary"].get("tableAccuracy", 0)} for run in runs]
    best = max(runs, key=lambda run: (float(run["summary"].get("precision", 0)), float(run["summary"].get("recall", 0))), default=None)
    series = [{"id": point["id"], "name": point["name"], "createdAt": point["createdAt"], "value": point.get(metric, 0)} for point in trend]
    return {"runs": len(runs), "latest": trend[-1] if trend else None, "best": {"id": best["id"], "name": best["name"], "precision": best["summary"].get("precision", 0), "recall": best["summary"].get("recall", 0)} if best else None, "trend": trend, "selectedMetric": metric, "series": series}
