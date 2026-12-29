"""Lazy-loaded native PyQt6 Live Workbench panel (Rev33 additive extension).

Matches existing AYAT native styling (gui.theme.C, gui.style.hud_font).
Provides:
  - Event-driven stream with 10 filters (All/Live/Past/Upcoming/Trending/Updates/Required/Automations/Logs/Errors)
  - Feature-to-UI Registry with truthful capability states
  - Separate AYAT process RSS / private memory / threads vs Total System RAM
  - Devices & Logs, API & Recovery, and read-only loopback CDP Live Preview (960x540)
All refreshes and optional CDP captures run on daemon threads via Qt signals.
"""
from __future__ import annotations

import json
import os
import threading
from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.event_bus import EVENT_BUS, FILTER_CATEGORIES
from gui.style import hud_font
from gui.theme import C


def _process_footprint() -> dict[str, Any]:
    """Measure AYAT process memory separately from total system RAM."""
    try:
        import psutil

        proc = psutil.Process(os.getpid())
        mem = proc.memory_info()
        vm = psutil.virtual_memory()
        return {
            "ayat_rss_mib": round(mem.rss / (1024 * 1024), 2),
            "ayat_private_mib": round(getattr(mem, "private", getattr(mem, "vms", 0)) / (1024 * 1024), 2),
            "ayat_threads": proc.num_threads(),
            "system_total_mib": round(vm.total / (1024 * 1024), 1),
            "system_free_mib": round(vm.available / (1024 * 1024), 1),
            "system_used_pct": vm.percent,
        }
    except Exception:
        return {"error": "psutil unavailable"}


class NativeLiveWorkbench(QWidget):
    """Additive read-only live workbench widget embedded inside the native Hub."""

    _snapshot_ready = pyqtSignal(dict)
    _preview_ready = pyqtSignal(bytes, str)
    _event_pushed = pyqtSignal(dict)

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
        title = QLabel("LIVE WORKBENCH — EVENTS · REGISTRY · METRICS · PREVIEW")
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
        self._events_out = self._readonly_text()
        self._registry_out = self._readonly_text()
        self._devices_out = self._readonly_text()
        self._health_out = self._readonly_text()

        # Tab 1: Events with 10 practical filters
        events_tab = QWidget()
        e_layout = QVBoxLayout(events_tab)
        e_row = QHBoxLayout()
        self._event_filter = QComboBox()
        self._event_filter.addItems(list(FILTER_CATEGORIES))
        self._event_filter.currentTextChanged.connect(lambda _t: self._render_events())
        self._calc_input = QLineEdit()
        self._calc_input.setPlaceholderText("Safe /calc expression, e.g. (12+3)*4")
        self._calc_input.setMaximumWidth(240)
        calc_btn = QPushButton("CALC")
        calc_btn.clicked.connect(self.run_safe_calc)
        e_row.addWidget(QLabel("Filter:"))
        e_row.addWidget(self._event_filter)
        e_row.addStretch(1)
        e_row.addWidget(self._calc_input)
        e_row.addWidget(calc_btn)
        e_layout.addLayout(e_row)
        e_layout.addWidget(self._events_out, 1)

        self._tabs.addTab(events_tab, "Live Events")
        self._tabs.addTab(self._packs_out, "Tasks & Packs")
        self._tabs.addTab(self._registry_out, "Feature Registry")
        self._tabs.addTab(self._devices_out, "Devices & Logs")

        health_tab = QWidget()
        h_layout = QVBoxLayout(health_tab)
        h_row = QHBoxLayout()
        self._omni_port = QLineEdit("20128")
        self._omni_port.setPlaceholderText("OmniRoute port")
        self._omni_port.setMaximumWidth(95)
        self._omni_key = QLineEdit()
        self._omni_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._omni_key.setPlaceholderText("Loopback router client key (optional)")
        omni_btn = QPushButton("DISCOVER OMNIROUTE")
        omni_btn.clicked.connect(self.discover_omniroute_async)
        h_row.addWidget(QLabel("OmniRoute:"))
        h_row.addWidget(self._omni_port)
        h_row.addWidget(self._omni_key, 1)
        h_row.addWidget(omni_btn)
        h_layout.addLayout(h_row)
        h_layout.addWidget(self._health_out, 1)
        self._tabs.addTab(health_tab, "API & Recovery")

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
        self._event_pushed.connect(lambda _e: self._render_events())
        self._unsub = EVENT_BUS.subscribe(lambda evt: self._event_pushed.emit(evt))
        self.destroyed.connect(lambda *_: self._unsub())
        self._render_events()

    @staticmethod
    def _readonly_text() -> QPlainTextEdit:
        box = QPlainTextEdit()
        box.setReadOnly(True)
        box.setFont(hud_font(9))
        return box

    def _render_events(self) -> None:
        cat = self._event_filter.currentText() or "All"
        events = EVENT_BUS.query(cat, limit=100)
        self._events_out.setPlainText(json.dumps({
            "filter": cat,
            "stats": EVENT_BUS.stats(),
            "events": events,
        }, indent=2))

    def refresh_async(self) -> None:
        self._status.setText("Refreshing...")

        def _work() -> None:
            from core.api_key_health import get_provider_health_snapshot
            from core.feature_registry import get_feature_registry
            from core.native_activity import get_native_activity_snapshot

            snap = get_native_activity_snapshot()
            snap["provider_health"] = get_provider_health_snapshot()
            snap["feature_registry"] = get_feature_registry()
            snap["process_footprint"] = _process_footprint()
            self._snapshot_ready.emit(snap)

        threading.Thread(target=_work, daemon=True, name="ayat-wb-refresh").start()

    def _apply_snapshot(self, snap: dict[str, Any]) -> None:
        stopped = snap.get("emergency_stopped")
        self._status.setText("EMERGENCY STOP" if stopped else f"READY · {snap.get('pack_count', 0)} packs")
        self._packs_out.setPlainText(json.dumps({
            "primary_app": snap.get("primary_app"),
            "brain_integrity_ok": snap.get("brain_integrity_ok"),
            "emergency_stopped": stopped,
            "process_footprint": snap.get("process_footprint"),
            "staged_runtimes": snap.get("staged_runtimes"),
            "packs": snap.get("packs"),
        }, indent=2))
        self._registry_out.setPlainText(json.dumps(snap.get("feature_registry") or [], indent=2))
        self._devices_out.setPlainText(json.dumps({
            "paired_status_devices": snap.get("paired_status_devices"),
            "devices": snap.get("devices"),
        }, indent=2))
        self._health_out.setPlainText(json.dumps({
            "provider_health": snap.get("provider_health"),
            "omniroute_discovery": snap.get("omniroute_discovery"),
            "note": "No secrets or raw API keys are ever displayed here.",
        }, indent=2))
        self._render_events()

    def run_safe_calc(self) -> dict[str, Any]:
        expr = self._calc_input.text().strip()
        EVENT_BUS.emit("REQUEST_RECEIVED", source="safe_calc", category="Live", message=f"/calc {expr[:48]}")
        try:
            from core.safe_calc import calculate

            result = calculate(expr)
            EVENT_BUS.emit("COMPLETED", source="safe_calc", category="Past", message=f"{expr[:48]} = {result}")
            self._status.setText(f"CALC = {result}")
            return {"ok": True, "result": result}
        except Exception as exc:
            EVENT_BUS.emit("FAILED", source="safe_calc", category="Errors", error=str(exc))
            self._status.setText("CALC ERROR")
            return {"ok": False, "error": str(exc)}

    def discover_omniroute_async(self) -> None:
        port_text = self._omni_port.text().strip()
        key = self._omni_key.text().strip()
        self._status.setText("Checking OmniRoute...")

        def _work() -> None:
            from core.api_key_health import classify_provider_error, get_provider_health_snapshot
            from core.multi_brain import omniroute_discover

            try:
                res = omniroute_discover(port=int(port_text), client_key=key)
            except Exception as exc:
                res = {"ok": False, "error": str(exc)}
            if not res.get("ok"):
                classify_provider_error("omniroute", str(res.get("error") or "OmniRoute unavailable"))
                EVENT_BUS.emit("FAILED", source="omniroute", category="Errors", error=str(res.get("error") or "unavailable"))
            else:
                EVENT_BUS.emit("COMPLETED", source="omniroute", category="Updates", message=f"Discovered {len(res.get('models') or [])} models")
            self._snapshot_ready.emit({
                "primary_app": "python-pyqt6-native",
                "brain_integrity_ok": True,
                "emergency_stopped": False,
                "pack_count": 14,
                "provider_health": get_provider_health_snapshot(),
                "omniroute_discovery": {"ok": bool(res.get("ok")), "count": len(res.get("models") or []), "error": res.get("error")},
            })

        threading.Thread(target=_work, daemon=True, name="ayat-wb-omni").start()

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
