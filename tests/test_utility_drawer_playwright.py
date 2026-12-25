#!/usr/bin/env python3
"""Browser-level checks for the HMIS JRXML Studio utility drawer.

Start the Studio locally first, for example:
  python hmis_jrxml_studio_5.py --host 127.0.0.1 --port 8765 --no-browser --read-only --no-audit-log

Then run:
  python tests/test_utility_drawer_playwright.py --base-url http://127.0.0.1:8765 --cpu-throttle 4

Requires Playwright for Python and Chromium (``pip install playwright`` and
``playwright install chromium``). The script never submits database requests.
"""
from __future__ import annotations

import argparse
import json
import shutil
import statistics
import sys
import time
from pathlib import Path

_PLAYWRIGHT_IMPORT_ERROR: ImportError | None = None
try:
    from playwright.sync_api import sync_playwright
except ImportError as exc:  # pragma: no cover - environment/dependency message
    sync_playwright = None
    _PLAYWRIGHT_IMPORT_ERROR = exc


INIT_PERF = """() => {
  const panel = document.querySelector('#utilityPanel');
  window.__drawerPerf = { starts: [], durationsMs: [], frameGapsMs: [], sampling: false, lastFrame: 0 };
  panel.addEventListener('transitionrun', event => {
    if (event.target === panel && event.propertyName === 'transform') {
      window.__drawerPerf.starts.push(performance.now());
      window.__drawerPerf.sampling = true;
      window.__drawerPerf.lastFrame = 0;
      const sample = now => {
        if (!window.__drawerPerf.sampling) return;
        if (window.__drawerPerf.lastFrame) window.__drawerPerf.frameGapsMs.push(now - window.__drawerPerf.lastFrame);
        window.__drawerPerf.lastFrame = now;
        requestAnimationFrame(sample);
      };
      requestAnimationFrame(sample);
    }
  });
  panel.addEventListener('transitionend', event => {
    if (event.target === panel && event.propertyName === 'transform') {
      const start = window.__drawerPerf.starts.at(-1);
      if (start !== undefined) window.__drawerPerf.durationsMs.push(performance.now() - start);
      window.__drawerPerf.sampling = false;
    }
  });
}"""


def check(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def panel_state(page):
    return page.locator("#utilityPanel").evaluate(
        "el => ({open: el.classList.contains('open'), hidden: el.getAttribute('aria-hidden'), "
        "inert: el.inert, width: el.getBoundingClientRect().width, "
        "translateX: new DOMMatrixReadOnly(getComputedStyle(el).transform).m41})"
    )


def wait_until(predicate, message: str, timeout_s: float = 3.0) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.025)
    raise AssertionError(message)


def open_drawer(page, view: str) -> None:
    page.locator("#utilityPanelButton").click()
    wait_until(lambda: panel_state(page)["open"], "Drawer did not open")
    wait_until(lambda: abs(panel_state(page)["translateX"]) < 1, "Drawer did not slide fully into view")
    if view == "db":
        page.locator("#utilityDbTab").click()
        check(page.locator("#utilityDbSection").is_visible(), "Oracle section did not become visible")
    else:
        check(page.locator("#utilityPdfSection").is_visible(), "PDF section did not become visible")


def close_with_escape(page) -> None:
    page.keyboard.press("Escape")
    wait_until(lambda: not panel_state(page)["open"], "Escape did not close the drawer")
    wait_until(lambda: abs(panel_state(page)["translateX"]) > 1, "Drawer did not slide out")
    state = panel_state(page)
    check(state["hidden"] == "true" and state["inert"], "Closed drawer must be hidden from assistive tech and inert")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8765", help="Running local Studio origin")
    parser.add_argument("--cpu-throttle", type=float, default=4.0, help="Chromium CPU slowdown multiplier; use 1 to disable")
    parser.add_argument("--screenshot-dir", default="artifacts/drawer-preview", help="Directory for desktop/mobile preview images")
    parser.add_argument("--chromium-executable", default=shutil.which("chromium") or shutil.which("chrome"), help="Optional path to a system Chromium binary")
    args = parser.parse_args()

    if sync_playwright is None:
        raise SystemExit(
            "Playwright is required. Install with: pip install playwright && playwright install chromium"
        ) from _PLAYWRIGHT_IMPORT_ERROR

    screenshot_dir = Path(args.screenshot_dir)
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []
    results: dict[str, object] = {"baseUrl": args.base_url, "cpuThrottle": args.cpu_throttle}

    with sync_playwright() as playwright:
        launch_options = {"headless": True, "args": ["--disable-dev-shm-usage"]}
        if args.chromium_executable:
            launch_options["executable_path"] = args.chromium_executable
        browser = playwright.chromium.launch(**launch_options)
        context = browser.new_context(viewport={"width": 1365, "height": 900}, reduced_motion="no-preference")
        page = context.new_page()
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        response = page.goto(args.base_url, wait_until="domcontentloaded", timeout=30000)
        check(response is not None and response.ok, f"Studio page did not load successfully: {response.status if response else 'no response'}")
        page.wait_for_selector("#utilityPanelButton", state="visible")
        recovery = page.locator("#recoveryBanner")
        if recovery.is_visible():
            recovery.evaluate("el => { el.style.display = 'none'; }")
        check(page.evaluate("typeof openUtilityPanel === 'function' && typeof switchUtilityView === 'function'"), "Drawer functions were not initialized")
        page.locator("#utilityPanel").evaluate(INIT_PERF)

        cdp = context.new_cdp_session(page)
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": max(1.0, args.cpu_throttle)})

        # Desktop: open and inspect PDF view, switch tabs, and close with Escape.
        open_drawer(page, "pdf")
        desktop = panel_state(page)
        check(desktop["hidden"] == "false" and not desktop["inert"], "Open drawer must be visible and interactive")
        check(desktop["width"] <= 500, f"Unexpected desktop drawer width: {desktop['width']}")
        page.screenshot(path=str(screenshot_dir / "desktop-drawer-pdf.png"), full_page=False)
        page.locator("#utilityDbTab").click()
        check(page.locator("#utilityDbSection").is_visible(), "Oracle tab did not become visible")
        check(page.locator("#utilityDbTab").get_attribute("aria-selected") == "true", "Oracle tab selection state was not updated")
        check(page.locator("#utilityPdfSection").is_hidden(), "PDF panel should be hidden after switching to Oracle")
        page.locator("#utilityPdfTab").click()
        check(page.locator("#utilityPdfSection").is_visible(), "PDF tab did not return")
        close_with_escape(page)
        wait_until(lambda: not page.locator("#utilityPanel").evaluate("el => el.classList.contains('is-animating')"), "Close animation did not clean up")

        # Reopen on Oracle and close by clicking the backdrop.
        page.locator("#utilityPanelButton").click()
        wait_until(lambda: panel_state(page)["open"], "Drawer did not reopen")
        page.locator("#utilityDbTab").click()
        page.locator("#utilityBackdrop").click(position={"x": 8, "y": 300})
        wait_until(lambda: not panel_state(page)["open"], "Backdrop click did not close the drawer")
        wait_until(lambda: not page.locator("#utilityPanel").evaluate("el => el.classList.contains('is-animating')"), "Backdrop close animation did not clean up")

        # Narrow viewport: ensure the drawer fits and the same interactions still work.
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(100)
        page.locator("#mobilePreviewBtn").click()
        wait_until(lambda: page.locator("body").evaluate("el => el.classList.contains('mobile-preview')"), "Mobile preview mode did not activate")
        open_drawer(page, "db")
        mobile = panel_state(page)
        check(mobile["width"] <= 390, f"Mobile drawer overflows viewport: {mobile['width']}px")
        page.screenshot(path=str(screenshot_dir / "mobile-drawer-oracle.png"), full_page=False)
        close_with_escape(page)
        wait_until(lambda: not page.locator("#utilityPanel").evaluate("el => el.classList.contains('is-animating')"), "Final close animation did not clean up")

        perf = page.evaluate("window.__drawerPerf")
        durations = perf["durationsMs"]
        frame_gaps = perf["frameGapsMs"]
        check(len(durations) >= 4, f"Expected at least four drawer transitions; observed {len(durations)}")
        check(not page_errors, "Browser JavaScript errors: " + "; ".join(page_errors))
        results.update({
            "desktopDrawerWidthPx": round(desktop["width"], 1),
            "mobileDrawerWidthPx": round(mobile["width"], 1),
            "drawerTransitionsObserved": len(durations),
            "transitionDurationsMs": [round(value, 1) for value in durations],
            "maxObservedFrameGapMs": round(max(frame_gaps), 1) if frame_gaps else None,
            "p95ObservedFrameGapMs": round(statistics.quantiles(frame_gaps, n=20)[18], 1) if len(frame_gaps) >= 20 else None,
            "pageErrors": page_errors,
            "screenshots": [str(screenshot_dir / "desktop-drawer-pdf.png"), str(screenshot_dir / "mobile-drawer-oracle.png")],
            "status": "PASS",
        })
        browser.close()

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise
