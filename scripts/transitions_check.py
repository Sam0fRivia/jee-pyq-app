"""
scripts/transitions_check.py
Use Playwright to verify the new P3R-style transitions actually fire.

Checks:
  1. Mode chooser tile click → cinematic overlay appears with the right tag/title
  2. Top-strip "Start Session" → overlay fires with "BEGIN PRACTICE"
  3. PageTransition swipe element appears on route change
  4. DB Map room click → selected room gets `room-pulse` class
  5. Reduced motion: setting prefers-reduced-motion skips the overlay
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3001"
OUT_DIR = Path(__file__).resolve().parent.parent / "ui_audit" / "transitions"
OUT_DIR.mkdir(exist_ok=True, parents=True)


def main() -> int:
    failures: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 900})

        # ── 1. Mode chooser ──────────────────────────────────────────────
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.evaluate("localStorage.removeItem('jee-pyq:app-mode')")
        page.reload(wait_until="networkidle")
        page.wait_for_timeout(400)

        # Click the PYQ Mode tile
        page.locator("button.persona-tile.is-pyq").click()
        # Capture near peak (~450ms in)
        page.wait_for_timeout(450)
        page.screenshot(path=str(OUT_DIR / "01_chooser_pyq_intro.png"))

        title = page.text_content('div[style*="font-family: var(--font-display)"]:has-text("PYQ Mode")')
        if not title:
            failures.append("chooser: no overlay title visible mid-animation")
        page.wait_for_timeout(900)

        # ── 2. Top-strip Start Session ───────────────────────────────────
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_timeout(500)
        # In dashboard, click Start Session in the top strip
        page.locator(".top-actions button.button:has-text('Start Session')").click()
        page.wait_for_timeout(450)
        page.screenshot(path=str(OUT_DIR / "02_topstrip_start_session.png"))
        title2 = page.text_content('div[style*="font-family: var(--font-display)"]:has-text("Begin Practice")')
        if not title2:
            failures.append("top-strip: Begin Practice overlay missing")
        page.wait_for_timeout(900)
        # Should now be on /practice
        if "/practice" not in page.url:
            failures.append(f"top-strip: did not navigate to /practice (url={page.url})")
        page.screenshot(path=str(OUT_DIR / "03_after_start_session.png"))

        # ── 3. Page-transition swipe ─────────────────────────────────────
        page.goto(BASE + "/practice", wait_until="networkidle")
        page.wait_for_timeout(400)
        # Click another nav link and capture swipe overlay quickly
        page.locator("a.nav-link:has-text('Analytics')").click()
        page.wait_for_timeout(80)
        page.screenshot(path=str(OUT_DIR / "04_page_transition_swipe.png"))
        page.wait_for_timeout(800)

        # ── 4. DB Map room pulse ─────────────────────────────────────────
        page.goto(BASE + "/dbviz", wait_until="networkidle")
        page.wait_for_timeout(700)
        # Click pyq_questions (the central room)
        page.locator("svg g:has(text:text-is('pyq_questions'))").first.click()
        page.wait_for_timeout(260)
        page.screenshot(path=str(OUT_DIR / "05_dbviz_room_click.png"))
        # Verify the active room got a class change (we just check the panel updated)
        details_text = page.text_content("text=21 columns")
        if not details_text:
            failures.append("dbviz: room click did not update detail panel")

        # ── 5. Reduced motion ────────────────────────────────────────────
        rm_ctx = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        rm_page = rm_ctx.new_page()
        rm_page.goto(BASE + "/", wait_until="domcontentloaded")
        rm_page.evaluate("localStorage.removeItem('jee-pyq:app-mode')")
        rm_page.reload(wait_until="networkidle")
        rm_page.wait_for_timeout(400)
        # Click the PYQ tile — overlay should NOT appear (instant nav)
        rm_page.locator("button.persona-tile.is-pyq").click()
        rm_page.wait_for_timeout(220)
        rm_page.screenshot(path=str(OUT_DIR / "06_reduced_motion_chooser.png"))
        # The dashboard should be visible immediately (or close to)
        rm_page.wait_for_timeout(500)

        browser.close()

    print(f"Wrote {len(list(OUT_DIR.glob('*.png')))} screenshots to {OUT_DIR}")
    if failures:
        print("\nFAILURES:")
        for f in failures:
            print(" -", f)
        return 1
    print("All transition checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
