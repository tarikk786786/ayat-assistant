"""Offline Windows Qt acceptance evidence (no live account, mic or camera).

Run from a clean checkout: python tools/native_acceptance.py --out qa-native
Captures actual widget renders, measures process usage, and exercises layout.
Does not launch main.py, connect providers, or call external tools.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def run(out: Path) -> dict:
    os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
    from PyQt6.QtCore import QPoint
    from PyQt6.QtWidgets import QApplication, QPushButton, QComboBox, QLineEdit
    from PyQt6.QtGui import QFontMetrics, QFontInfo, QFontDatabase
    from gui.style import hud_font, mono_font
    from gui.window import MainWindow
    from gui.ayat_hub import AyatControlCenter
    from gui.workspaces import WORKSPACES

    out.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    proc = psutil.Process()
    result = {"scope": "native Qt offline display/layout only; no real microphone, camera, AI or TV",
              "platform": sys.platform, "layouts": [], "workspaces": [],
              "issues": [], "screenshots": []}
    # A geometry pass is meaningless if the font engine renders only missing
    # glyph boxes. Use the actual Windows QPA platform and inspect glyph coverage.
    result["font_families"] = len(QFontDatabase.families())
    result["font_roles"] = {}
    for role, face in (("display", hud_font(12)), ("mono", mono_font(12))):
        metrics = QFontMetrics(face)
        supported = all(metrics.inFontUcs4(ord(c)) for c in "AYAT abc123")
        result["font_roles"][role] = {"family": QFontInfo(face).family(), "ascii_supported": supported}
        if not supported:
            result["issues"].append(f"{role}: required ASCII glyphs unavailable")

    def capture(window, name):
        app.processEvents()
        path = out / f"{name}.png"
        if not window.grab().save(str(path)):
            raise RuntimeError(f"Could not save {path}")
        result["screenshots"].append(path.name)

    def contained(widget, ancestor, key):
        if not widget.isVisible():
            result["issues"].append(f"{key}: not visible")
            return
        position = widget.mapTo(ancestor, QPoint(0, 0))
        if (position.x() < -1 or position.y() < -1
                or position.x() + widget.width() > ancestor.width() + 1
                or position.y() + widget.height() > ancestor.height() + 1):
            result["issues"].append(f"{key}: outside {type(ancestor).__name__}")

    def pump(seconds=0.05):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)

    # Do not use credentials, boot workers, peripheral probes or remote requests.
    def report_panel_error(*args, **kwargs):
        result["issues"].append("Control Center logged a panel exception")

    with patch.object(MainWindow, "_check_config", return_value=True), \
         patch.object(MainWindow, "_warm_wake_state"), \
         patch.object(MainWindow, "_check_autostart", return_value=False), \
         patch.object(MainWindow, "_poll_apps"), \
         patch.object(MainWindow, "_start_boot"), \
         patch.object(AyatControlCenter, "_run_async"), \
         patch("gui.ayat_hub.log.exception", side_effect=report_panel_error), \
         patch("core.security_hub.get_permissions", return_value={"mic_enabled": True}):
        start = time.perf_counter()
        win = MainWindow("")
        win.show()
        pump()
        result["window_start_ms"] = round((time.perf_counter() - start) * 1000, 1)
        try:
            win._apply_state("LISTENING")
            for width, height in ((820, 580), (980, 700), (1280, 720), (1920, 1080)):
                win.resize(width, height)
                pump()
                widgets = win._workspace_bar.findChildren(QPushButton)
                label = f"{width}x{height}"
                for button in widgets:
                    if button is win._tv_channels_btn:
                        if button.isVisible():
                            result["issues"].append("Channels should appear only in TV mode")
                        continue
                    contained(button, win._workspace_bar, f"{label} {button.text()}")
                    if button.height() < 28:
                        result["issues"].append(f"{label} {button.text()}: click target too short")
                if win._tasks_empty.isVisible():
                    for button in win._suggestions:
                        contained(button, win._tasks_panel, f"{label} {button.text()}")
                for key in ("_input", "_mute_btn", "_interrupt_btn"):
                    contained(getattr(win, key), win.centralWidget(), f"{label} {key}")
                contained(win.hud, win.centralWidget(), f"{label} HUD")
                result["layouts"].append({"requested": [width, height],
                                          "actual": [win.width(), win.height()],
                                          "hud": [win.hud.width(), win.hud.height()]})
                actual = f"{win.width()}x{win.height()}"
                capture(win, f"dashboard-{label}" if label == actual else
                        f"dashboard-request-{label}-actual-{actual}")

            win.resize(1280, 720)
            for name, ids in WORKSPACES:
                win._open_workspace(name)
                pump()
                hub = win._ayat_hub_overlay
                contained(hub, win.centralWidget(), f"{name} Hub")
                visible = [i for i in range(18) if not hub._nav.item(i).isHidden()]
                if visible != list(ids):
                    result["issues"].append(f"{name}: wrong section mapping")
                result["workspaces"].append({"name": name, "sections": visible})
                capture(win, f"workspace-{name.lower()}")
            # Explicitly capture the account and tool screens, not merely the
            # first section in Connections. No provider requests are made.
            win._open_workspace("Connections")
            hub = win._ayat_hub_overlay
            hub._nav.setCurrentRow(3)
            pump()
            with patch("core.security_hub.set_permission") as change:
                toggle = next(b for b in hub.findChildren(QPushButton) if b.text() == "TOGGLE BROWSER")
                toggle.click()
                if change.called:
                    result["issues"].append("Missing permission allowed a toggle")
            hub._nav.setCurrentRow(10)
            pump()
            accounts = hub._stack.widget(10)
            picker = accounts.findChild(QComboBox)
            for pid in ("whatsapp_biz", "gmail"):
                idx = next((i for i in range(picker.count()) if picker.itemData(i)["id"] == pid), -1)
                if idx < 0:
                    result["issues"].append(f"Missing account {pid}")
                    continue
                picker.setCurrentIndex(idx)
                pump()
                capture(win, f"connection-{pid}-1280x720")
                token = next(x for x in accounts.findChildren(QLineEdit)
                             if x.placeholderText() == "Paste access token / API key")
                if token.echoMode() != QLineEdit.EchoMode.Password:
                    result["issues"].append(f"{pid}: credential not masked")
            hub._nav.setCurrentRow(13)
            pump()
            capture(win, "connection-mcp-1280x720")
            win.resize(820, 580)
            pump()
            capture(win, "connection-mcp-820x580")
            win.resize(1280, 720)
            pump()
            win._ayat_hub_overlay._close()
            win._tv_btn.click()
            pump()
            if not win._right_panel.isVisible() or win._left_panel.isVisible():
                result["issues"].append("TV mode did not retain commands or hide secondary panels")
            capture(win, "tv-focus")
            contained(win._tv_channels_btn, win._workspace_bar, "TV channels button")
            win._tv_channels_btn.click()
            pump()
            if hub._nav.currentRow() != 8 or not hub.isVisible():
                result["issues"].append("TV channels did not open the existing entertainment section")
            capture(win, "tv-channels")
            hub._close()
            win._tv_btn.click()
            pump()
            hub = win._ayat_hub_overlay
            hub.select_workspace(None)
            hub.show()
            pump()
            rss_before = proc.memory_info().rss
            start = time.perf_counter()
            for _ in range(10):
                for index in range(18):
                    hub._nav.setCurrentRow(index)
                    app.processEvents()
            result["soak"] = {"section_switches": 180,
                              "seconds": round(time.perf_counter() - start, 3),
                              "rss_before_mib": round(rss_before / 2**20, 2),
                              "rss_after_mib": round(proc.memory_info().rss / 2**20, 2)}
            result["issues"] += [f"Hub section {idx} failed" for idx in sorted(hub._failed_tabs)]
            hub._close()
            win.hud.hide()
            pump()
            if win.hud._tmr.isActive():
                result["issues"].append("Hidden HUD timer still active")
            win.hud.show()
            result["rss_mib"] = round(proc.memory_info().rss / 2**20, 2)
        finally:
            win.close()
            win.deleteLater()
            app.processEvents()
    result["ok"] = not result["issues"]
    (out / "native-acceptance.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "qa-native")
    args = parser.parse_args()
    raise SystemExit(0 if run(args.out)["ok"] else 1)
