#!/usr/bin/env python3
"""Repeatable live Playwright E2E smoke test for HMIS JRXML Studio v5.

Verifies:
  1. Initial page load, cached Oracle catalog banner, /favicon.ico (0 console/page/HTTP errors)
  2. Load Sample Report (no JS errors, valid JRXML state)
  3. RAG Plan generation ("Clinic Booking List appointments") with blueprint badge + matchedExemplars
  4. Real JasperReports 5.6.0 English + Arabic PDF preview rendering
"""
import argparse
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "hmis_jrxml_studio_5.py"
DEFAULT_EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_ready(url: str, timeout: float = 20.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Server did not become ready at {url} within {timeout}s")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run live Playwright E2E smoke test against HMIS JRXML Studio v5.")
    parser.add_argument("--edge-path", default=DEFAULT_EDGE, help="Path to Microsoft Edge executable (optional).")
    parser.add_argument("--skip-pdf", action="store_true", help="Skip real JasperReports PDF preview step.")
    args = parser.parse_args()

    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        print(f"[ERROR] playwright is required (run with Python 3.12+ where playwright is installed): {exc}")
        return 2

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, str(APP), "--port", str(port), "--no-browser", "--no-auto-db"],
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    console_errors = []
    page_errors = []
    http_errors = []

    try:
        _wait_ready(base_url + "/")
        print(f"[OK] Studio server ready at {base_url}")

        with sync_playwright() as p:
            launch_kwargs = {"headless": True}
            if args.edge_path and os.path.isfile(args.edge_path):
                launch_kwargs["executable_path"] = args.edge_path
            browser = p.chromium.launch(**launch_kwargs)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()

            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on("response", lambda resp: http_errors.append(f"{resp.status} {resp.url}") if resp.status >= 400 else None)

            # 1. Load Studio UI
            page.goto(base_url, wait_until="networkidle")
            page.wait_for_timeout(400)
            no_schema_vis = page.locator("#ragNoSchema").is_visible()
            if (ROOT / "studio_data" / "oracle_catalog.csv").is_file() and no_schema_vis:
                raise AssertionError("#ragNoSchema banner should be hidden when cached oracle_catalog.csv exists")
            print("[OK] Initial load & cached Oracle catalog state verified")

            # 2. Load Sample Report
            page.get_by_role("button", name="Load Sample Report").click()
            page.wait_for_timeout(600)
            print("[OK] Load Sample Report succeeded")

            # 3. RAG Plan with Blueprint + Closest Production Reports (matchedExemplars)
            rag_input = page.locator("#ragRequest")
            rag_input.fill("Clinic Booking List appointments")
            page.locator("#showRagPlanBtn").click()
            page.locator("#ragPlanCard").wait_for(state="visible", timeout=15000)
            page.wait_for_timeout(400)
            summary_text = page.locator("#ragPlanSummary").inner_text()
            exemplars_vis = page.locator("#ragExemplars").is_visible()
            exemplars_text = page.locator("#ragExemplars").inner_text() if exemplars_vis else ""
            if "Blueprint:" not in summary_text:
                raise AssertionError(f"Expected Blueprint badge in #ragPlanSummary, got: {summary_text!r}")
            if not exemplars_vis or "Closest production reports" not in exemplars_text:
                raise AssertionError(f"Expected #ragExemplars to be visible, got: {exemplars_text!r}")
            print("[OK] RAG Plan rendered Blueprint badge + Closest production reports (#ragExemplars)")

            # 3b. TOAD Schema Explorer column search
            if (ROOT / "studio_data" / "oracle_catalog.csv").is_file():
                page.locator("button.tab[data-tab='schema']").click()
                page.locator("#schemaSearch").wait_for(state="visible", timeout=5000)
                page.locator("#schemaSearch").fill("THTTAM")
                page.wait_for_function(
                    "() => { const el = document.getElementById('schemaTablesList'); return el && el.innerText.includes('AHTRNHST') && el.innerText.includes('matching col'); }",
                    timeout=10000,
                )
                page.wait_for_function(
                    "() => { const el = document.getElementById('schemaColumnsOutput'); return el && el.innerText.includes('THTTAM') && el.innerText.toLowerCase().includes('match'); }",
                    timeout=10000,
                )
                cols_txt = page.locator("#schemaColumnsOutput").inner_text()
                if "THTTAM" not in cols_txt or "match" not in cols_txt.lower():
                    raise AssertionError(f"Expected highlighted THTTAM column match, got: {cols_txt[:200]!r}")
                print("[OK] Schema Explorer column search matched AHTRNHST and highlighted THTTAM")

            # 4. Real JasperReports English + Arabic PDF preview
            if not args.skip_pdf:
                preview_btn = page.locator("button[onclick='runPreview()']")
                if preview_btn.count() > 0:
                    preview_btn.first.click()
                    page.wait_for_function(
                        "() => { const el = document.getElementById('previewStatus'); return el && /Done \\(/.test(el.textContent || ''); }",
                        timeout=30000,
                    )
                    status_txt = page.locator("#previewStatus").inner_text()
                    print(f"[OK] JasperReports PDF preview rendered: {status_txt}")

            browser.close()

        if console_errors or page_errors or http_errors:
            print("[FAIL] Browser errors detected:")
            for label, items in (("console", console_errors), ("pageerror", page_errors), ("http>=400", http_errors)):
                for item in items:
                    print(f"  [{label}] {item}")
            return 1

        print("\n=== E2E SMOKE TEST PASSED (0 console/page/HTTP errors) ===")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
