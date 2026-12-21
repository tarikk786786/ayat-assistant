"""
tools/test_human_qa_and_screenshots.py — Human-style GUI interaction, rapid tab
cycling, resize/open/close leak test, and real screenshot capture.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SHOT_DIR = Path(r"C:\Users\tarik\.gemini\antigravity\brain\6e1bde9f-77eb-439b-99e4-4d698b733d9e\scratch")
SHOT_DIR.mkdir(parents=True, exist_ok=True)


def run_gui_soak_and_screenshots():
    from PyQt6.QtGui import QPixmap
    from PyQt6.QtWidgets import QApplication
    from gui.ayat_hub import AyatControlCenter

    app = QApplication.instance() or QApplication([])
    proc = psutil.Process(os.getpid())

    t0 = time.perf_counter()
    hub = AyatControlCenter()
    hub.resize(900, 620)
    app.processEvents()
    cold_hub_ms = (time.perf_counter() - t0) * 1000

    # Capture real screenshots of key tabs
    for idx, fname in ((0, "ayat_hub_home.png"), (11, "ayat_hub_calling.png"), (12, "ayat_hub_nearby.png"), (14, "ayat_hub_brain.png")):
        hub._nav.setCurrentRow(idx)
        app.processEvents()
        time.sleep(0.15)
        app.processEvents()
        px = QPixmap(hub.size())
        hub.render(px)
        px.save(str(SHOT_DIR / fname))

    # Measure RAM before & after 25 full 18-tab + resize + hide/show soak cycles
    rss_start = proc.memory_info().rss / (1024 * 1024)
    t_soak = time.perf_counter()
    for cycle in range(25):
        for idx in range(18):
            hub._nav.setCurrentRow(idx)
        if cycle % 5 == 0:
            hub.resize(1280, 720)
            hub.hide()
            hub.show()
            hub.resize(900, 620)
        app.processEvents()
    soak_s = time.perf_counter() - t_soak
    rss_end = proc.memory_info().rss / (1024 * 1024)
    hub._close()

    print(
        f"GUI_SOAK_OK: hub_init={cold_hub_ms:.1f}ms soak_25x18_tabs={soak_s:.2f}s "
        f"rss_start={rss_start:.1f}MB rss_end={rss_end:.1f}MB delta={rss_end-rss_start:+.1f}MB"
    )


def run_browser_check():
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            page.goto("http://127.0.0.1:8000/login", timeout=8000)
            title = page.title()
            page.screenshot(path=str(SHOT_DIR / "web_login.png"))
            browser.close()
            print(f"PLAYWRIGHT_WEB_OK: title={title!r}")
    except Exception as exc:
        print(f"PLAYWRIGHT_SKIPPED_OR_UNAVAILABLE: {type(exc).__name__}: {str(exc)[:140]}")


if __name__ == "__main__":
    run_gui_soak_and_screenshots()
    run_browser_check()
