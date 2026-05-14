"""
scripts/ui_audit.py
Walk the Next.js app with Playwright, screenshot each surface, and surface
visual issues like overflow, missing fonts, or console errors.

Usage (with the dev servers already running on :3001 and API on :8001):
    python scripts/ui_audit.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright, ConsoleMessage, Page

BASE = "http://localhost:3001"
OUT_DIR = Path(__file__).resolve().parent.parent / "ui_audit"
OUT_DIR.mkdir(exist_ok=True, parents=True)


PAGES = [
    # Mode chooser (clear localStorage first)
    {"name": "00_chooser", "path": "/", "mode": None},
    # PYQ mode (JSON)
    {"name": "10_pyq_home", "path": "/", "mode": "pyq"},
    {"name": "11_pyq_practice", "path": "/practice", "mode": "pyq"},
    {"name": "12_pyq_adaptive", "path": "/adaptive", "mode": "pyq"},
    {"name": "13_pyq_daily", "path": "/daily", "mode": "pyq"},
    {"name": "14_pyq_flagged", "path": "/flagged", "mode": "pyq"},
    {"name": "15_pyq_analytics", "path": "/analytics", "mode": "pyq"},
    {"name": "16_pyq_search", "path": "/search", "mode": "pyq"},
    {"name": "17_pyq_dbviz", "path": "/dbviz", "mode": "pyq"},
    # PYQ Trial
    {"name": "20_trial_home", "path": "/", "mode": "pyq_pg"},
    {"name": "21_trial_practice", "path": "/practice", "mode": "pyq_pg"},
    {"name": "22_trial_analytics", "path": "/analytics", "mode": "pyq_pg"},
    {"name": "23_trial_dbviz", "path": "/dbviz", "mode": "pyq_pg"},
    # Allen
    {"name": "30_allen_home", "path": "/", "mode": "allen"},
    {"name": "31_allen_practice", "path": "/practice", "mode": "allen"},
    {"name": "32_allen_analytics", "path": "/analytics", "mode": "allen"},
    {"name": "33_allen_dbviz", "path": "/dbviz", "mode": "allen"},
]


def run() -> int:
    findings: list[dict] = []
    console_errors_by_page: dict[str, list[str]] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})

        for entry in PAGES:
            page = context.new_page()
            errors: list[str] = []

            def on_console(msg: ConsoleMessage):
                if msg.type in ("error", "warning"):
                    errors.append(f"[{msg.type}] {msg.text}")

            page.on("console", on_console)
            page.on("pageerror", lambda exc: errors.append(f"[pageerror] {exc}"))

            # Set the mode in localStorage before page load
            try:
                page.goto(BASE + "/", wait_until="domcontentloaded")
                if entry["mode"] is None:
                    page.evaluate("localStorage.removeItem('jee-pyq:app-mode')")
                else:
                    page.evaluate(
                        "(m) => localStorage.setItem('jee-pyq:app-mode', m)",
                        entry["mode"],
                    )

                page.goto(BASE + entry["path"], wait_until="networkidle", timeout=15000)
                page.wait_for_timeout(800)
            except Exception as exc:
                errors.append(f"[goto] {exc}")

            # Screenshot
            try:
                shot = OUT_DIR / f"{entry['name']}.png"
                page.screenshot(path=str(shot), full_page=True)
            except Exception as exc:
                errors.append(f"[screenshot] {exc}")

            # Layout audit: collect overflow + tiny-text + truncated text issues
            try:
                audit = page.evaluate(
                    """() => {
                      const issues = [];
                      const docW = document.documentElement.scrollWidth;
                      const winW = window.innerWidth;
                      if (docW > winW + 4) {
                        issues.push({kind: 'horizontal-overflow', detail: `docW=${docW} winW=${winW}`});
                      }
                      const all = Array.from(document.querySelectorAll('body *'));
                      let overflowing = 0;
                      let tinyText = 0;
                      let cutoff = 0;
                      for (const el of all) {
                        const cs = getComputedStyle(el);
                        if (el.scrollWidth - el.clientWidth > 8 && cs.overflow !== 'auto' && cs.overflow !== 'scroll' && cs.overflowX !== 'auto' && cs.overflowX !== 'scroll') {
                          overflowing++;
                        }
                        if (el.textContent && el.textContent.trim().length > 0) {
                          const fs = parseFloat(cs.fontSize);
                          if (fs && fs < 10) tinyText++;
                        }
                        if (cs.textOverflow === 'ellipsis' && el.scrollWidth > el.clientWidth + 1) {
                          cutoff++;
                        }
                      }
                      return {issues, overflowing, tinyText, cutoff, docW, winW};
                    }"""
                )
            except Exception as exc:
                audit = {"error": str(exc)}

            findings.append(
                {
                    "page": entry["name"],
                    "path": entry["path"],
                    "mode": entry["mode"],
                    "audit": audit,
                    "console": errors[:25],
                }
            )
            if errors:
                console_errors_by_page[entry["name"]] = errors[:25]
            page.close()

        browser.close()

    out = OUT_DIR / "report.json"
    out.write_text(json.dumps(findings, indent=2, default=str))
    print(f"Wrote {out}")
    print(f"Wrote {len(PAGES)} screenshots to {OUT_DIR}")

    # Quick CLI summary
    print("\n=== Summary ===")
    for f in findings:
        a = f["audit"]
        flags = []
        if isinstance(a, dict):
            if a.get("issues"):
                flags.append("overflow:H")
            if a.get("overflowing", 0) > 0:
                flags.append(f"overflow-x:{a['overflowing']}")
            if a.get("tinyText", 0) > 0:
                flags.append(f"tiny:{a['tinyText']}")
            if a.get("cutoff", 0) > 0:
                flags.append(f"cutoff:{a['cutoff']}")
        if f["console"]:
            flags.append(f"console:{len(f['console'])}")
        print(f"  {f['page']:30s} {f['path']:30s} {' '.join(flags) or 'ok'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
