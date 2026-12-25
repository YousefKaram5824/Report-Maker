#!/usr/bin/env python3
"""Standard-library CI runner: unit tests + Phase 9-12 RAG quality gates.

Usage examples:
  python scripts/ci_rag_quality.py
  python scripts/ci_rag_quality.py --corpus examples/rag_eval_hmis_4modules.json \\
      --schema studio_data/oracle_catalog.csv \\
      --threshold tableAccuracy=0.80 --threshold recall=0.30
  python scripts/ci_rag_quality.py --baseline artifacts/rag_quality_baseline.json
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "hmis_jrxml_studio_5.py"


def run_step(label: str, cmd: list) -> int:
    print(f"\n=== CI STEP: {label} ===")
    print("+", " ".join(str(part) for part in cmd))
    proc = subprocess.run([str(part) for part in cmd], cwd=str(ROOT))
    print(f"-> exit code: {proc.returncode}")
    return proc.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="Run unit tests and Phase 9-12 RAG quality validation.")
    parser.add_argument("--skip-tests", action="store_true", help="Skip unittest discovery and run RAG quality gates only.")
    parser.add_argument("--corpus", default="examples/rag_eval_hmis_blueprints.json", help="RAG evaluation corpus JSON path.")
    parser.add_argument("--schema", default="", help="Optional schema CSV/XLSX path (defaults to studio_data/oracle_catalog.csv if present).")
    parser.add_argument("--artifact-out", default="studio_data/ci_rag_quality_artifact.json", help="Destination path for aggregate quality artifact JSON.")
    parser.add_argument("--threshold", action="append", default=[], help="Repeatable METRIC=VALUE threshold passed to --rag-quality-threshold.")
    parser.add_argument("--baseline", default="", help="Optional baseline quality artifact JSON for Phase 12 --rag-quality-compare.")
    parser.add_argument("--skip-production-eval", action="store_true", help="Skip the 43-case production benchmark gate.")
    args = parser.parse_args()

    py = sys.executable

    if not args.skip_tests:
        rc = run_step("Unit test suite", [py, "-m", "unittest", "discover", "-s", "tests", "-p", "test*.py"])
        if rc != 0:
            return rc

    schema_path = Path(args.schema) if args.schema else (ROOT / "studio_data" / "oracle_catalog.csv")
    corpus_path = Path(args.corpus)
    if not corpus_path.is_absolute():
        corpus_path = ROOT / corpus_path
    artifact_path = Path(args.artifact_out)
    if not artifact_path.is_absolute():
        artifact_path = ROOT / artifact_path
    artifact_path.parent.mkdir(parents=True, exist_ok=True)

    thresholds = list(args.threshold)
    if not thresholds:
        thresholds = ["tableAccuracy=0.80", "recall=0.30"] if schema_path.is_file() else ["cases=1"]

    eval_cmd = [py, str(APP), "--rag-eval", str(corpus_path), "--no-auto-db", "--rag-quality-json-out", str(artifact_path)]
    if schema_path.is_file():
        eval_cmd.extend(["--schema", str(schema_path)])
    for item in thresholds:
        eval_cmd.extend(["--rag-quality-threshold", item])

    rc = run_step("Phase 9-10 RAG evaluation & quality-gate artifact", eval_cmd)
    if rc != 0:
        return rc

    verify_cmd = [py, str(APP), "--rag-eval", str(corpus_path), "--rag-quality-verify", str(artifact_path), "--no-auto-db"]
    for item in thresholds:
        verify_cmd.extend(["--rag-quality-threshold", item])

    rc = run_step("Phase 11 Quality-artifact provenance & policy verification", verify_cmd)
    if rc != 0:
        return rc

    prod_corpus = ROOT / "examples" / "rag_eval_production.json"
    if not args.skip_production_eval and schema_path.is_file() and prod_corpus.is_file():
        prod_artifact = ROOT / "studio_data" / "ci_rag_production_artifact.json"
        prod_cmd = [
            py, str(APP),
            "--rag-eval", str(prod_corpus),
            "--no-auto-db",
            "--schema", str(schema_path),
            "--rag-quality-json-out", str(prod_artifact),
            "--rag-quality-threshold", "tableAccuracy=0.45",
        ]
        rc = run_step("Production 43-report RAG benchmark gate", prod_cmd)
        if rc != 0:
            return rc

    if args.baseline:
        baseline_path = Path(args.baseline)
        if not baseline_path.is_absolute():
            baseline_path = ROOT / baseline_path
        compare_cmd = [py, str(APP), "--rag-quality-compare", str(baseline_path), str(artifact_path), "--no-auto-db"]
        rc = run_step("Phase 12 Baseline artifact comparison", compare_cmd)
        if rc != 0:
            return rc

    print("\n=== CI VALIDATION PASSED ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
