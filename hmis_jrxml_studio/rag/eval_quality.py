"""Aggregate-only quality gates and reproducibility helpers for RAG evaluation."""
import hashlib
import math
from pathlib import Path

from .eval_history import load_history

RATIO_METRICS = ("precision", "recall", "tableAccuracy")
COUNT_METRICS = ("passed", "cases")
ALLOWED_METRICS = RATIO_METRICS + COUNT_METRICS
_MAX_THRESHOLD = 100000


def _number(value, metric):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError("threshold for %s must be numeric" % metric)
    if not math.isfinite(result):
        raise ValueError("threshold for %s must be finite" % metric)
    maximum = 1.0 if metric in RATIO_METRICS else _MAX_THRESHOLD
    if result < 0 or result > maximum:
        raise ValueError("threshold for %s must be between 0 and %s" % (metric, maximum))
    return result


def parse_threshold_specs(values):
    """Parse deterministic metric=value CLI specifications."""
    result = {}
    for raw in values or []:
        text = str(raw)
        if "=" not in text:
            raise ValueError("quality threshold must use metric=value")
        metric, value = text.split("=", 1)
        metric = metric.strip()
        if metric in result:
            raise ValueError("quality threshold repeated: %s" % metric)
        if metric not in ALLOWED_METRICS:
            raise ValueError("metric is not allowlisted: %s" % metric)
        result[metric] = _number(value.strip(), metric)
    return {metric: result[metric] for metric in sorted(result)}


def aggregate_summary(summary):
    """Keep only bounded summary fields suitable for CI artifacts."""
    if not isinstance(summary, dict):
        return {}
    allowed = ("cases", "passed", "failed", "errors", "precision", "recall", "tableAccuracy", "languageBreakdown")
    return {key: summary[key] for key in allowed if key in summary}


def provenance(path, case_count, thresholds):
    """Return deterministic, basename-only provenance for an evaluation input."""
    source = Path(path)
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    return {
        "contractVersion": 1,
        "corpusFile": source.name,
        "corpusSha256": digest,
        "caseCount": int(case_count),
        "thresholds": {key: thresholds[key] for key in sorted(thresholds)},
    }


def verify_quality_artifact(artifact_path, corpus_path, expected_thresholds=None):
    """Verify a local aggregate quality artifact against local corpus bytes."""
    import json
    try:
        artifact = json.loads(Path(artifact_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError("could not read quality artifact: %s" % exc)
    if not isinstance(artifact, dict) or not isinstance(artifact.get("provenance"), dict):
        raise ValueError("quality artifact has no provenance object")
    recorded = artifact["provenance"]
    try:
        cases = json.loads(Path(corpus_path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError) as exc:
        raise ValueError("could not read evaluation corpus: %s" % exc)
    if not isinstance(cases, list):
        raise ValueError("evaluation corpus must be a JSON list")
    actual = provenance(corpus_path, len(cases), recorded.get("thresholds", {}))
    checks = [
        {"name": "contractVersion", "passed": recorded.get("contractVersion") == 1, "expected": 1, "observed": recorded.get("contractVersion")},
        {"name": "corpusFile", "passed": recorded.get("corpusFile") == actual["corpusFile"], "expected": actual["corpusFile"], "observed": recorded.get("corpusFile")},
        {"name": "corpusSha256", "passed": recorded.get("corpusSha256") == actual["corpusSha256"], "expected": actual["corpusSha256"], "observed": recorded.get("corpusSha256")},
        {"name": "caseCount", "passed": recorded.get("caseCount") == actual["caseCount"], "expected": actual["caseCount"], "observed": recorded.get("caseCount")},
    ]
    if expected_thresholds is not None:
        checks.append({"name": "thresholds", "passed": recorded.get("thresholds") == expected_thresholds, "expected": expected_thresholds, "observed": recorded.get("thresholds")})
    return {"valid": all(check["passed"] for check in checks), "artifactFile": Path(artifact_path).name, "corpusFile": actual["corpusFile"], "checks": checks}


def compare_quality_artifacts(left_path, right_path):
    """Compare two local aggregate quality artifacts without exposing case data."""
    import json
    artifacts = []
    for path in (left_path, right_path):
        try:
            value = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError) as exc:
            raise ValueError("could not read quality artifact: %s" % exc)
        if not isinstance(value, dict):
            raise ValueError("quality artifact must be a JSON object")
        artifacts.append(value)
    left, right = artifacts
    left_provenance = left.get("provenance", {})
    right_provenance = right.get("provenance", {})
    left_summary = ((left.get("evaluation") or {}).get("offline") or {})
    right_summary = ((right.get("evaluation") or {}).get("offline") or {})
    metrics = ("precision", "recall", "tableAccuracy", "passed", "failed", "errors")
    deltas = {metric: round(float(right_summary.get(metric, 0) or 0) - float(left_summary.get(metric, 0) or 0), 4) for metric in metrics}
    compatibility = {
        "contractVersion": left_provenance.get("contractVersion") == right_provenance.get("contractVersion"),
        "corpusSha256": left_provenance.get("corpusSha256") == right_provenance.get("corpusSha256"),
        "thresholds": left_provenance.get("thresholds", {}) == right_provenance.get("thresholds", {}),
    }
    regressed = any(deltas[metric] < 0 for metric in ("precision", "recall", "tableAccuracy", "passed"))
    return {
        "left": {"artifactFile": Path(left_path).name, "corpusFile": left_provenance.get("corpusFile", "")},
        "right": {"artifactFile": Path(right_path).name, "corpusFile": right_provenance.get("corpusFile", "")},
        "deltas": deltas,
        "compatibility": compatibility,
        "compatible": all(compatibility.values()),
        "regressed": regressed,
    }


def _summary_from_request(work_dir, run_id, summary):
    if run_id:
        runs = {run["id"]: run for run in load_history(work_dir)}
        run = runs.get(str(run_id))
        if not run:
            raise ValueError("Selected evaluation run does not exist")
        return run["id"], run["name"], run["summary"]
    if not isinstance(summary, dict):
        raise ValueError("A saved run ID or aggregate summary is required")
    return "current", "Current evaluation", summary


def evaluate_quality_gates(work_dir, run_id=None, summary=None, thresholds=None, baseline_id=None):
    """Evaluate allowlisted aggregate metrics without retaining or returning case data."""
    if not isinstance(thresholds, dict) or not thresholds:
        raise ValueError("thresholds must be a non-empty object")
    selected_id, selected_name, selected = _summary_from_request(work_dir, run_id, summary)
    baseline = None
    if baseline_id:
        _, _, baseline = _summary_from_request(work_dir, baseline_id, None)
    gates = []
    for metric, raw_threshold in thresholds.items():
        if metric not in ALLOWED_METRICS:
            raise ValueError("metric is not allowlisted: %s" % metric)
        threshold = _number(raw_threshold, metric)
        observed = float(selected.get(metric, 0) or 0)
        passed = observed >= threshold
        regression = False
        baseline_value = None
        if baseline is not None:
            baseline_value = float(baseline.get(metric, 0) or 0)
            regression = observed < baseline_value
        reason = "meets threshold" if passed else "below threshold"
        if regression:
            reason += "; below baseline"
        gates.append({"metric": metric, "observed": observed, "threshold": threshold, "passed": passed, "regression": regression, "baseline": baseline_value, "reason": reason})
    return {
        "run": {"id": selected_id, "name": selected_name},
        "baseline": {"id": str(baseline_id), "name": next((r["name"] for r in load_history(work_dir) if r["id"] == str(baseline_id)), "")} if baseline_id else None,
        "passed": all(gate["passed"] and not gate["regression"] for gate in gates),
        "gates": gates,
    }
