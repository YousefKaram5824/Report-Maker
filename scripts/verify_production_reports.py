#!/usr/bin/env python3
"""Batch-verify all production JRXML reports against the local Oracle DB and JasperReports 5.6.0.

Usage:
  py -3.12 scripts/verify_production_reports.py
  py -3.12 scripts/verify_production_reports.py --limit 10
  py -3.12 scripts/verify_production_reports.py --filter fin_
"""
import argparse
import json
import os
import shutil
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hmis_jrxml_studio_5 as studio


def classify_error(err: str, ora_code=None) -> str:
    s = str(err or "")
    low = s.lower()
    if not s:
        return "ok"
    if "$p!" in low:
        return "dynamic_sql_param_$P!"
    if "no <querystring>" in low:
        return "no_query"
    if "subreport" in low or ".jasper" in low or "resource not found" in low:
        return "missing_subreport_or_resource"
    if "image" in low or "qrlogo" in low:
        return "missing_image_resource"
    if "unknown column name" in low:
        return "unknown_column_name"
    if "timed out" in low:
        return "timeout"
    if ora_code is not None or "ora-" in low:
        return f"ora_{ora_code}" if ora_code else "ora_error"
    if "compile" in low or "jrvalidation" in low or "saxparse" in low:
        return "compile_error"
    return "preview_error"


def verify_one(jrxml_path: Path, creds: dict, row_limit: int, jasper_home: str) -> dict:
    started = time.time()
    rel = str(jrxml_path.relative_to(ROOT))
    try:
        xml_text = jrxml_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"file": rel, "status": "FAIL", "category": "read_error", "ms": 0, "error": str(exc)}

    sql_text, declared_params = studio._extract_jrxml_query_and_params(xml_text)
    if not sql_text.strip():
        return {
            "file": rel,
            "status": "SKIP",
            "category": "no_query",
            "ms": int((time.time() - started) * 1000),
            "error": "No <queryString> SQL in JRXML",
        }

    binds, relax = studio._build_preview_test_binds(
        sql_text, declared_params, user_params={}, lang="L", return_relax=True
    )
    exec_sql = studio._relax_unspecified_preview_sql(sql_text, relax) if relax else sql_text

    res = studio.preview_report_jdbc(
        xml_text,
        creds["jdbcUrl"],
        creds["username"],
        creds["password"],
        exec_sql,
        binds,
        params={"SUBREPORT_DIR": str(jrxml_path.parent) + os.sep},
        lang="L",
        row_limit=row_limit,
        driver_jar=creds.get("driverJar", ""),
        driver_class=creds.get("driverClass", ""),
        jasper_home=jasper_home,
        allow_external_driver_jar=True,
    )
    fill_mode = "jdbc"
    if not res.get("ok") and "Unknown column name" in str(res.get("error") or ""):
        db_res = studio.query_database(
            "sample-rows",
            creds["jdbcUrl"],
            creds["username"],
            creds["password"],
            exec_sql,
            row_limit,
            creds.get("driverJar", ""),
            creds.get("driverClass", ""),
            jasper_home,
            binds,
            allow_external_driver_jar=True,
        )
        if db_res.get("ok"):
            rows = studio._normalize_preview_rows(db_res.get("rows") or [], xml_text)
            res = studio.preview_report(xml_text, rows, {}, "L", jasper_home)
            fill_mode = "sample-rows"

    elapsed = int((time.time() - started) * 1000)
    if res.get("ok"):
        out_l = (res.get("outputs") or {}).get("L") or {}
        return {
            "file": rel,
            "status": "PASS",
            "fillMode": fill_mode,
            "pages": out_l.get("pageCount", 0),
            "ms": elapsed,
            "category": "ok",
            "error": "",
        }
    err = str(res.get("error") or "Unknown preview failure")
    ora_code = res.get("oraCode")
    return {
        "file": rel,
        "status": "FAIL",
        "fillMode": fill_mode,
        "pages": 0,
        "ms": elapsed,
        "oraCode": ora_code,
        "category": classify_error(err, ora_code),
        "error": err[:300],
    }


def write_markdown_report(out_md: Path, results: list, total_ms: int) -> None:
    passed = [r for r in results if r["status"] == "PASS"]
    failed = [r for r in results if r["status"] == "FAIL"]
    skipped = [r for r in results if r["status"] == "SKIP"]
    cats = Counter(r["category"] for r in failed)

    lines = [
        "# Production JRXML Live Oracle Verification Report",
        "",
        f"- **Total reports checked:** {len(results)}",
        f"- **Passed (live Oracle -> JasperReports 5.6.0 PDF):** {len(passed)}",
        f"- **Failed:** {len(failed)}",
        f"- **Skipped (no SQL query):** {len(skipped)}",
        f"- **Total elapsed:** {total_ms / 1000:.1f}s",
        "",
    ]
    if cats:
        lines.append("## Failure Categories")
        lines.append("")
        lines.append("| Category | Count |")
        lines.append("|---|---:|")
        for cat, cnt in cats.most_common():
            lines.append(f"| `{cat}` | {cnt} |")
        lines.append("")

    lines.append("## Per-Report Results")
    lines.append("")
    lines.append("| Report | Status | Mode | Pages | Time (ms) | Category / Error |")
    lines.append("|---|---|---|---:|---:|---|")
    for r in results:
        note = "OK" if r["status"] == "PASS" else f"`{r['category']}`: {r.get('error', '').replace('|', ' ')[:140]}"
        lines.append(
            f"| `{r['file']}` | **{r['status']}** | {r.get('fillMode', '-')} | {r.get('pages', 0)} | {r.get('ms', 0)} | {note} |"
        )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch-verify production JRXML reports against local Oracle.")
    parser.add_argument("--folder", default="reports new version", help="Folder containing production .jrxml files.")
    parser.add_argument("--row-limit", type=int, default=5, help="Max Oracle rows per report preview (default: 5).")
    parser.add_argument("--limit", type=int, default=0, help="Optional max number of reports to verify.")
    parser.add_argument("--filter", default="", help="Optional case-insensitive filename substring filter.")
    parser.add_argument("--jasper-home", default="", help="Path to iReport / JasperReports home directory.")
    parser.add_argument("--json-out", default="studio_data/production_verification_report.json")
    parser.add_argument("--md-out", default="studio_data/production_verification_report.md")
    args = parser.parse_args()

    if not shutil.which("javac"):
        for candidate in (r"C:\Program Files\Java\jdk1.7.0_80", r"C:\Program Files\Java\jdk-11"):
            if Path(candidate, "bin", "javac.exe").is_file():
                os.environ["JAVA_HOME"] = candidate
                os.environ["PATH"] = str(Path(candidate, "bin")) + os.pathsep + os.environ.get("PATH", "")
                break

    jasper_home = args.jasper_home
    if not jasper_home:
        for candidate in (r"C:\Program Files (x86)\Jaspersoft\iReport-5.6.0", r"C:\Program Files\Jaspersoft\iReport-5.6.0"):
            if Path(candidate).is_dir():
                jasper_home = candidate
                break

    folder = Path(args.folder)
    if not folder.is_absolute():
        folder = ROOT / folder
    if not folder.is_dir():
        print(f"[ERROR] Folder not found: {folder}")
        return 1

    work_dir = str((ROOT / "studio_data").resolve())
    studio.WORK_DIR_OVERRIDE = work_dir
    creds = studio._load_local_db_config(work_dir)
    if not creds.get("jdbcUrl") or not creds.get("username") or not creds.get("password"):
        print("[ERROR] Local Oracle credentials missing in studio_data/db_config.local.json")
        return 1

    files = sorted(folder.rglob("*.jrxml"))
    if args.filter:
        needle = args.filter.lower()
        files = [f for f in files if needle in f.name.lower()]
    if args.limit > 0:
        files = files[: args.limit]

    print(f"Verifying {len(files)} production JRXML report(s) against {creds['jdbcUrl']} (max {args.row_limit} rows each)...")
    t0 = time.time()
    results = []
    for idx, f in enumerate(files, 1):
        rec = verify_one(f, creds, args.row_limit, jasper_home)
        results.append(rec)
        tag = f"{rec['status']:4s}"
        extra = f"pages={rec.get('pages', 0)} ({rec.get('fillMode')})" if rec["status"] == "PASS" else f"{rec['category']}: {rec.get('error', '')[:85]}"
        print(f"  [{idx:02d}/{len(files):02d}] {tag} {f.name:36s} {rec['ms']:5d}ms | {extra}", flush=True)

    total_ms = int((time.time() - t0) * 1000)
    json_out = ROOT / args.json_out
    md_out = ROOT / args.md_out
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps({"totalMs": total_ms, "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
    write_markdown_report(md_out, results, total_ms)

    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    skipped = sum(1 for r in results if r["status"] == "SKIP")
    print(f"\n=== SUMMARY: {passed} PASS / {failed} FAIL / {skipped} SKIP in {total_ms / 1000:.1f}s ===")
    print(f"JSON: {json_out}")
    print(f"MD:   {md_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
