"""Lazy-loaded native PyQt6 Live Workbench panel (Rev32 additive extension).

Matches existing AYAT native styling (gui.theme.C, gui.style.hud_font).
All refreshes and optional loopback CDP captures run on daemon background threads
and deliver results through Qt signals — never blocking the Qt main thread.
"""
from __future__ import annotations

import json
import threading
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from gui.style import hud_font
from gui.theme import C


class NativeLiveWorkbench(QWidget):
    """Additive read-only live workbench widget embedded inside the native Hub."""

    _snapshot_ready = pyqtSignal(dict)
    _preview_ready = pyqtSignal(bytes, str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("nativeLiveWorkbench")
        self.setStyleSheet(
            f"QWidget#nativeLiveWorkbench {{ background: {C.PANEL}; color: {C.WHITE}; }}"
            f"QTabWidget::pane {{ border: 1px solid {C.BORDER}; }}"
            f"QPlainTextEdit {{ background: {C.BG}; color: {C.WHITE}; border: 1px solid {C.BORDER}; }}"
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("LIVE WORKBENCH — TASKS · PACKS · DEVICES · PREVIEW")
        title.setFont(hud_font(11))
        title.setStyleSheet(f"color: {C.PRI};")
        self._status = QLabel("IDLE (on-demand)")
        self._status.setStyleSheet(f"color: {C.PRI_DIM};")
        refresh_btn = QPushButton("REFRESH LIVE SNAPSHOT")
        refresh_btn.clicked.connect(self.refresh_async)
        header.addWidget(title, 1)
        header.addWidget(self._status)
        header.addWidget(refresh_btn)
        root.addLayout(header)

        self._tabs = QTabWidget()
        self._packs_out = self._readonly_text()
        self._devices_out = self._readonly_text()
        self._health_out = self._readonly_text()

        self._tabs.addTab(self._packs_out, "Tasks & Packs")
        self._tabs.addTab(self._devices_out, "Devices & Logs")
        self._tabs.addTab(self._health_out, "API & Recovery")

        preview_tab = QWidget()
        p_layout = QVBoxLayout(preview_tab)
        p_row = QHBoxLayout()
        self._cdp_port = QLineEdit("9222")
        self._cdp_port.setPlaceholderText("Loopback CDP port")
        self._cdp_port.setMaximumWidth(110)
        self._cdp_target = QLineEdit()
        self._cdp_target.setPlaceholderText("Explicit tab target ID (read-only 960x540)")
        cap_btn = QPushButton("CAPTURE FRAME")
        cap_btn.clicked.connect(self.capture_preview_async)
        p_row.addWidget(self._cdp_port)
        p_row.addWidget(self._cdp_target, 1)
        p_row.addWidget(cap_btn)
        p_layout.addLayout(p_row)
        self._preview_label = QLabel("Browser preview disabled until explicitly captured (read-only loopback CDP).")
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_label.setMinimumHeight(180)
        self._preview_label.setWordWrap(True)
        p_layout.addWidget(self._preview_label, 1)
        self._tabs.addTab(preview_tab, "Live Preview")

        root.addWidget(self._tabs, 1)

        self._snapshot_ready.connect(self._apply_snapshot)
        self._preview_ready.connect(self._apply_preview)

    @staticmethod
    def _readonly_text() -> QPlainTextEdit:
        box = QPlainTextEdit()
        box.setReadOnly(True)
        box.setFont(hud_font(9))
        return box

    def refresh_async(self) -> None:
        self._status.setText("Refreshing...")

        def _work() -> None:
            from core.api_key_health import get_provider_health_snapshot
            from core.native_activity import get_native_activity_snapshot

            snap = get_native_activity_snapshot()
            snap["provider_health"] = get_provider_health_snapshot()
            self._snapshot_ready.emit(snap)

        threading.Thread(target=_work, daemon=True, name="ayat-wb-refresh").start()

    def _apply_snapshot(self, snap: dict[str, Any]) -> None:
        stopped = snap.get("emergency_stopped")
        self._status.setText("EMERGENCY STOP" if stopped else f"READY · {snap.get('pack_count', 0)} packs")
        self._packs_out.setPlainText(json.dumps({
            "primary_app": snap.get("primary_app"),
            "brain_integrity_ok": snap.get("brain_integrity_ok"),
            "emergency_stopped": stopped,
            "staged_runtimes": snap.get("staged_runtimes"),
            "packs": snap.get("packs"),
        }, indent=2))
        self._devices_out.setPlainText(json.dumps({
            "paired_status_devices": snap.get("paired_status_devices"),
            "devices": snap.get("devices"),
        }, indent=2))
        self._health_out.setPlainText(json.dumps({
            "provider_health": snap.get("provider_health"),
            "note": "No secrets or raw API keys are ever displayed here.",
        }, indent=2))

    def capture_preview_async(self) -> None:
        port_text = self._cdp_port.text().strip()
        target = self._cdp_target.text().strip()
        self._preview_label.setText("Capturing read-only loopback frame...")

        def _work() -> None:
            try:
                from core.cdp_preview import browser_config, capture_browser_sync

                cfg = browser_config(int(port_text), target)
                frame = capture_browser_sync(cfg)
                self._preview_ready.emit(frame["bytes"], f"{frame['width']}x{frame['height']} JPEG")
            except Exception as exc:
                self._preview_ready.emit(b"", f"Preview blocked: {exc}")

        threading.Thread(target=_work, daemon=True, name="ayat-wb-cdp").start()

    def _apply_preview(self, jpeg_bytes: bytes, note: str) -> None:
        if not jpeg_bytes:
            self._preview_label.setPixmap(QPixmap())
            self._preview_label.setText(note)
            return
        pm = QPixmap()
        if pm.loadFromData(jpeg_bytes, "JPEG"):
            self._preview_label.setPixmap(pm.scaled(
                self._preview_label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
            self._preview_label.setToolTip(note)
        else:
            self._preview_label.setText("Invalid JPEG payload.")
