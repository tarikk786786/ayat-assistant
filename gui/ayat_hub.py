"""
gui/ayat_hub.py — 18-section Native PyQt6 Control Center for AYAT.
Every section has real interactive controls wired directly to core/ backends,
lazy section loading and bounded, thread-safe background workers.
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
import itertools
import logging
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QGridLayout, QLineEdit, QListWidget, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QSplitter, QStackedWidget, QTextEdit,
    QVBoxLayout, QWidget,
)

from gui.style import btn_css, hud_font, mono_font, scroll_css
from gui.theme import C
from gui.workspaces import WORKSPACES, section_matches

log = logging.getLogger(__name__)

SECTIONS = [
    "1. Home & Companion",
    "2. Voice & Communication",
    "3. Mission Control",
    "4. Computer & Browser",
    "5. Knowledge & Books",
    "6. Memory & Preferences",
    "7. Calendar & Reminders",
    "8. Research & Discovery",
    "9. Movies & Entertainment",
    "10. Social Media",
    "11. Connected Accounts",
    "12. Calling & Mobile Access",
    "13. Nearby Info & Alerts",
    "14. Tools & MCP",
    "15. Auto Improvements",
    "16. Security & Permissions",
    "17. System Diagnostics",
    "18. Backup & Recovery",
]


class AyatControlCenter(QWidget):
    closed = pyqtSignal()
    live_tv_requested = pyqtSignal(str, str)
    _async_sig = pyqtSignal(int, object, str)
    _OW, _OH = 1180, 780

    def __init__(self, parent=None, *, workspace=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFont(hud_font(9))
        self.setStyleSheet(f"""
            AyatControlCenter {{ background: {C.BG}; border: 1px solid {C.BORDER_B}; }}
            QWidget#HubPage, QScrollArea {{ background: {C.PANEL}; border: none; }}
            QLabel, QCheckBox {{ color: {C.TEXT}; background: transparent; }}
            QComboBox {{ background: {C.PANEL2}; color: {C.WHITE};
                border: 1px solid {C.BORDER_A}; padding: 5px 8px; min-height: 18px; }}
            QComboBox:hover {{ border-color: {C.PRI_DIM}; }}
            QComboBox QAbstractItemView {{ background: {C.PANEL2}; color: {C.WHITE};
                selection-background-color: {C.PRI_DIM}; selection-color: {C.WHITE}; }}
            QComboBox:disabled, QCheckBox:disabled {{ color: {C.TEXT_DIM}; }}
            QCheckBox::indicator {{ width: 14px; height: 14px; border: 1px solid {C.BORDER_B};
                background: {C.PANEL2}; }}
            QCheckBox::indicator:checked {{ background: {C.PRI_DIM}; border: 3px solid {C.PRI}; }}
        """ + scroll_css())
        self._tab_loaders: dict[int, Callable[[], None]] = {}
        self._tab_builders: dict[int, Callable[[], QWidget]] = {}
        self._tab_built: set[int] = set()
        self._tab_loaded: set[int] = set()
        self._failed_tabs: set[int] = set()
        self._dev_mode = False
        self._workspace = None
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="AyatHubPool")
        pool = self._pool
        self.destroyed.connect(lambda *_: pool.shutdown(wait=False, cancel_futures=True))
        self._jobs = {}
        self._inflight = {}
        self._job_ids = itertools.count(1)
        self._async_sig.connect(self._on_async_done)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        title = QLabel("AYAT CONTROL CENTER")
        title.setFont(hud_font(12, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        title.setWordWrap(True)
        hdr.addWidget(title, 1)
        self._developer_toggle = QCheckBox("Diagnostics format")
        self._developer_toggle.toggled.connect(self._set_developer_mode)
        hdr.addWidget(self._developer_toggle)
        hdr.addWidget(self._btn("✕  CLOSE", self._close))
        root.addLayout(hdr)

        body = QSplitter(Qt.Orientation.Horizontal)
        body.setChildrenCollapsible(False)
        nav_panel = QWidget()
        nav_layout = QVBoxLayout(nav_panel)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(6)
        self._section_search = self._inp("Find a section  (Ctrl+F)")
        self._section_search.setAccessibleName("Find a section")
        self._section_search.setClearButtonEnabled(True)
        self._section_search.setMinimumHeight(32)
        find = QShortcut(QKeySequence("Ctrl+F"), self)
        find.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        find.activated.connect(self._focus_search)
        self._workspace_select = QComboBox()
        self._workspace_select.addItem("All workspaces", None)
        for name, _ids in WORKSPACES:
            self._workspace_select.addItem(name, name)
        self._workspace_select.setStyleSheet(
            f"QComboBox {{ color: {C.WHITE}; background: #081922; padding: 6px; border: 1px solid {C.BORDER}; }}")
        nav_layout.addWidget(self._workspace_select)
        nav_layout.addWidget(self._section_search)
        self._section_count = QLabel()
        self._section_count.setStyleSheet(f"color: {C.PRI}; padding: 4px;")
        nav_layout.addWidget(self._section_count)
        self._nav = QListWidget()
        self._nav.setMinimumWidth(155)
        self._nav.setMaximumWidth(300)
        self._nav.setWordWrap(True)
        self._nav.setFont(hud_font(9))
        self._nav.setStyleSheet(
            f"QListWidget {{ background: #000b10; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; outline: none; }}"
            f"QListWidget::item {{ padding: 8px; }}"
            f"QListWidget::item:selected {{ background: {C.PRI_DIM}; color: {C.WHITE}; font-weight: bold; }}"
        )
        for s in SECTIONS:
            self._nav.addItem(s.split(". ", 1)[-1])
        nav_layout.addWidget(self._nav, 1)
        self._no_sections = QLabel("No matches here. Clear the search or choose All workspaces.")
        self._no_sections.setWordWrap(True)
        self._no_sections.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent;")
        self._no_sections.hide()
        nav_layout.addWidget(self._no_sections)
        body.addWidget(nav_panel)
        self._section_search.textChanged.connect(self._filter_sections)
        self._stack = QStackedWidget()
        self._stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        body.addWidget(self._stack)
        body.setStretchFactor(1, 1)
        body.setSizes([215, 700])
        root.addWidget(body, 1)

        self._register_tabs()
        for _ in SECTIONS:
            self._stack.addWidget(QWidget())
        self._nav.currentRowChanged.connect(self._on_tab_changed)
        self._workspace_select.currentIndexChanged.connect(self._workspace_changed)
        self.select_workspace(workspace)

    def _focus_search(self):
        self._section_search.setFocus()
        self._section_search.selectAll()

    def _set_developer_mode(self, enabled: bool) -> None:
        self._dev_mode = enabled

    def select_workspace(self, name: str | None) -> None:
        """Called by the main window; the same lazy Hub is reused."""
        index = self._workspace_select.findData(name)
        # Change both filters together so the old workspace cannot launch
        # an unrelated loader while the search field is being cleared.
        from PyQt6.QtCore import QSignalBlocker
        with QSignalBlocker(self._section_search), QSignalBlocker(self._workspace_select):
            self._section_search.clear()
            self._workspace_select.setCurrentIndex(max(0, index))
        self._workspace_changed()

    def _workspace_changed(self, _index=None) -> None:
        previous = self._workspace
        self._workspace = self._workspace_select.currentData()
        self._filter_sections(self._section_search.text())
        if self._workspace == "Connections" and previous != self._workspace and not self._nav.item(10).isHidden():
            self._nav.setCurrentRow(10)

    def _filter_sections(self, query: str) -> None:
        visible = []
        for index, title in enumerate(SECTIONS):
            match = section_matches(index, title, query, self._workspace)
            self._nav.item(index).setHidden(not match)
            if match:
                visible.append(index)
        count = len(visible)
        self._section_count.setText(f"{count} SECTION" if count == 1 else f"{count} SECTIONS")
        self._nav.setVisible(bool(visible))
        self._no_sections.setVisible(not visible)
        self._stack.setVisible(bool(visible))
        if visible and self._nav.currentRow() not in visible:
            self._nav.setCurrentRow(10 if self._workspace == "Connections" and 10 in visible else visible[0])

    def _on_async_done(self, job_id: int, value: object, error: str) -> None:
        job = self._jobs.pop(job_id, None)
        if job is None:
            return
        target, callback = job
        self._inflight.pop(id(target), None)
        try:
            if error:
                self._display(target, error)
            elif callback is not None:
                callback(value)
            else:
                target.setPlainText(self._format_human(value))
        except RuntimeError:
            log.debug("AYAT Hub result widget was closed", exc_info=True)
        except Exception:
            log.exception("AYAT Hub completion handler failed")
            target.setPlainText("The operation finished, but its result could not be displayed.")

    def _format_memory_human(self, mem: dict) -> str:
        """Render AYAT long-term memory as clean grouped sections without raw JSON."""
        from core.hub_support import redact_diagnostics
        mem = redact_diagnostics(mem)
        if getattr(self, "_dev_mode", False):
            return json.dumps(mem, indent=2, ensure_ascii=False)
        sections: list[str] = []
        order = ("identity", "preferences", "projects", "relationships", "wishes", "notes", "feedback", "sessions")
        keys = [k for k in order if k in mem] + [k for k in mem if k not in order]
        for cat in keys:
            data = mem.get(cat)
            if not data:
                continue
            lines = [cat.replace("_", " ").upper()]
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, dict):
                        val = str(v.get("value") or "").strip()
                        upd = str(v.get("updated") or v.get("ts") or "").strip()
                        suffix = f"  ({upd})" if upd else ""
                        if k.startswith("fb_"):
                            lines.append(f"  • {val}{suffix}")
                        else:
                            label = str(k).replace("_", " ").title()
                            lines.append(f"  • {label}: {val}{suffix}")
                    else:
                        label = str(k).replace("_", " ").title()
                        lines.append(f"  • {label}: {v}")
            elif isinstance(data, list):
                for item in data[-10:]:
                    if isinstance(item, dict):
                        dt = str(item.get("date") or item.get("ts") or "").strip()
                        sm = str(item.get("summary") or item.get("text") or item).strip()
                        lines.append(f"  • {sm}" + (f"  ({dt})" if dt else ""))
                    else:
                        lines.append(f"  • {item}")
            sections.append("\n".join(lines))
        return "\n\n".join(sections) if sections else "No memories saved yet. Add a preference above!"

    def _format_human(self, val: object, indent: int = 0) -> str:
        """Readable results; raw JSON is opt-in via diagnostics format."""
        if indent == 0:
            from core.hub_support import redact_diagnostics
            val = redact_diagnostics(val)
        if self._dev_mode and not isinstance(val, str):
            return json.dumps(val, indent=2, default=str, ensure_ascii=False)
        if isinstance(val, str):
            return val
        pad = "  " * indent
        if isinstance(val, dict):
            lines: list[str] = []
            for k, v in val.items():
                label = str(k).replace("_", " ").title()
                if isinstance(v, (dict, list)):
                    lines.append(f"{pad}{label}:\n{self._format_human(v, indent + 1)}")
                elif isinstance(v, bool):
                    lines.append(f"{pad}{label}: {'Yes' if v else 'No'}")
                else:
                    lines.append(f"{pad}{label}: {v}")
            return "\n".join(lines) or f"{pad}(empty)"
        if isinstance(val, list):
            return "\n".join(f"{pad}- {self._format_human(x, indent + 1).lstrip()}" for x in val[:100]) or f"{pad}(none)"
        return f"{pad}{val}"

    def _display(self, target: QTextEdit, value: object) -> None:
        target.setPlainText(self._format_human(value))

    def _run_async(self, out: QTextEdit, fn: Callable[[], object], loading_msg: str = "Loading...", *, on_result=None) -> None:
        # Only this Qt-thread method and the completion slot mutate job state.
        if id(out) in self._inflight:
            return
        if len(self._jobs) >= 8:
            out.setPlainText("AYAT Hub is busy. Wait for an existing operation to finish.")
            return
        job_id = next(self._job_ids)
        self._jobs[job_id] = (out, on_result)
        self._inflight[id(out)] = job_id
        out.setPlainText(loading_msg)
        # Worker executes only a backend function; it never reads a widget.
        def _work():
            try:
                value, error = fn(), ""
            except Exception as exc:
                value, error = None, f"Error: {type(exc).__name__}: {exc}"
                log.exception("AYAT Hub operation failed")
            try:
                self._async_sig.emit(job_id, value, error)
            except RuntimeError:
                pass
        try:
            self._pool.submit(_work)
        except RuntimeError:
            self._jobs.pop(job_id, None)
            self._inflight.pop(id(out), None)
            out.setPlainText("AYAT Hub is shutting down.")

    def _confirm(self, title: str, detail: str) -> bool:
        return QMessageBox.question(self, title, detail,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def _ensure_tab_built(self, idx: int) -> None:
        if idx in self._tab_built or idx not in self._tab_builders:
            return
        try:
            page = self._tab_builders[idx]()
            self._failed_tabs.discard(idx)
        except Exception as exc:
            self._failed_tabs.add(idx)
            self._tab_loaders.pop(idx, None)
            log.exception("AYAT Hub section %s failed to load", idx)
            page, layout = self._page(SECTIONS[idx])
            err = QLabel(f"This section could not be loaded: {type(exc).__name__}: {exc}")
            err.setWordWrap(True)
            layout.addWidget(err)
            layout.addWidget(self._btn("RETRY SECTION", lambda: self._retry_tab(idx)))
            layout.addStretch(1)
        self._tab_built.add(idx)
        old = self._stack.widget(idx)
        self._stack.removeWidget(old)
        self._stack.insertWidget(idx, page)
        if old is not None:
            old.deleteLater()

    def _retry_tab(self, idx: int) -> None:
        self._tab_loaders.pop(idx, None)
        self._tab_built.discard(idx)
        self._tab_loaded.discard(idx)
        self._on_tab_changed(idx)

    def _on_tab_changed(self, idx: int) -> None:
        if idx < 0 or idx >= len(SECTIONS):
            return
        self._ensure_tab_built(idx)
        self._stack.setCurrentIndex(idx)
        if idx not in self._tab_loaded and idx in self._tab_loaders:
            self._tab_loaded.add(idx)
            try:
                self._tab_loaders[idx]()
            except Exception:
                self._tab_loaded.discard(idx)
                log.exception("AYAT Hub section refresh failed")

    def _close(self):
        self.closed.emit()
        self.hide()

    def _page(self, heading: str):
        w = QWidget()
        w.setObjectName("HubPage")
        w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        scroll = QScrollArea()
        scroll.viewport().setStyleSheet(f"background: {C.PANEL};")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(w)
        l = QVBoxLayout(w)
        l.setContentsMargins(4, 2, 4, 2)
        l.setSpacing(6)
        lbl = QLabel(heading)
        lbl.setWordWrap(True)
        lbl.setFont(hud_font(11, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        l.addWidget(lbl)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};")
        l.addWidget(sep)
        return scroll, l

    def _out(self, h: int = 190) -> QTextEdit:
        o = QTextEdit()
        o.setReadOnly(True)
        o.setMinimumHeight(h)
        o.setFont(mono_font(9))
        o.setStyleSheet(f"QTextEdit {{ background: #00090e; color: {C.TEXT}; border: 1px solid {C.BORDER}; padding: 5px; }}" + scroll_css())
        return o

    def _inp(self, ph: str = "") -> QLineEdit:
        i = QLineEdit()
        i.setPlaceholderText(ph)
        i.setFont(hud_font(9))
        i.setFixedHeight(28)
        i.setStyleSheet(f"QLineEdit {{ background: #000d12; color: {C.TEXT}; border: 1px solid {C.BORDER}; padding: 3px 7px; }}")
        return i

    def _btn(self, txt: str, cb) -> QPushButton:
        b = QPushButton(txt)
        b.setMinimumHeight(30)
        b.setToolTip(txt)
        b.setStyleSheet(btn_css())
        def invoke(_checked=False):
            try:
                cb()
            except Exception as exc:
                log.exception("AYAT Hub control %s failed", txt)
                QMessageBox.warning(self, "AYAT Hub", f"{txt} failed: {type(exc).__name__}: {exc}")
        b.clicked.connect(invoke)
        return b

    def _row(self, *widgets) -> QGridLayout:
        """Compact form rows; wrap large action groups instead of clipping them."""
        layout = QGridLayout()
        layout.setSpacing(6)
        groups = []
        i = 0
        while i < len(widgets):
            widget = widgets[i]
            if isinstance(widget, QLabel) and i + 1 < len(widgets):
                group = QVBoxLayout()
                group.setSpacing(3)
                widget.setWordWrap(True)
                group.addWidget(widget)
                field = widgets[i + 1]
                if isinstance(field, QComboBox):
                    field.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                    field.setMinimumContentsLength(10)
                group.addWidget(field)
                groups.append(group)
                i += 2
            else:
                groups.append(widget)
                i += 1
        for j, group in enumerate(groups):
            row, col = divmod(j, 2)
            if isinstance(group, QVBoxLayout):
                layout.addLayout(group, row, col, 1, (2 if j == len(groups)-1 and col == 0 else 1))
            else:
                if isinstance(group, QComboBox):
                    group.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                    group.setMinimumContentsLength(10)
                layout.addWidget(group, row, col, 1, (2 if j == len(groups)-1 and col == 0 else 1))
        layout.setColumnStretch(0, 1)
        layout.setColumnStretch(1, 1)
        return layout

    def _register_tabs(self):
        def _t0():
            # 1. Home & Companion (loads fast directly)
            p, l = self._page("Home & Companion — AYAT Personality & Preferences")
            from core.settings_service import LANGUAGE_STYLE_LABELS, PERSONALITY_MODE_LABELS
            from core.voice_guard import LANGUAGE_STYLES, PERSONALITY_MODES, get_personality_config, update_personality_config
            cfg = get_personality_config()
            mood = QComboBox()
            for m in PERSONALITY_MODES:
                mood.addItem(PERSONALITY_MODE_LABELS.get(m, m.title()), m)
            mood.setCurrentIndex(max(0, mood.findData(cfg.get("mode", "affectionate"))))
            lang = QComboBox()
            for ls in LANGUAGE_STYLES:
                lang.addItem(LANGUAGE_STYLE_LABELS.get(ls, ls), ls)
            lang.setCurrentIndex(max(0, lang.findData(cfg.get("language_style", "hinglish_indian"))))
            rlen = QComboBox(); rlen.addItems(["concise", "balanced", "detailed"]); rlen.setCurrentText(cfg.get("response_length", "balanced"))
            rdep = QComboBox(); rdep.addItems(["fast", "smart"]); rdep.setCurrentText(cfg.get("reasoning_depth", "smart"))
            rmode = QComboBox()
            for rk, rlbl in (
                ("auto", "Auto (Adapt to Hardware)"),
                ("ultra_low_power", "Ultra Low Power"),
                ("lightweight", "Lightweight (8 GB i5)"),
                ("balanced", "Balanced"),
                ("performance", "Performance"),
            ):
                rmode.addItem(rlbl, rk)
            rmode.setCurrentIndex(max(0, rmode.findData(cfg.get("resource_mode", "auto"))))
            isl = QCheckBox("Islamic Greetings && Duas"); isl.setChecked(bool(cfg.get("islamic_greetings", True)))
            pro = QCheckBox("Proactive Check-ins"); pro.setChecked(bool(cfg.get("proactive_checkins", True)))
            from memory.config_manager import get_brief_enabled, save_brief_enabled
            brf = QCheckBox("Daily Local Briefing"); brf.setChecked(get_brief_enabled())
            o1 = self._out(120); o1.setPlainText(self._format_human(cfg))
            l.addLayout(self._row(QLabel("Mood:"), mood, QLabel("Language:"), lang))
            l.addLayout(self._row(QLabel("Length:"), rlen, QLabel("Reasoning:"), rdep))
            l.addLayout(self._row(QLabel("Resource Mode:"), rmode))
            l.addLayout(self._row(isl, pro, brf))
            def _save_companion():
                update_personality_config(
                    mode=mood.currentData(), language_style=lang.currentData(),
                    response_length=rlen.currentText(), reasoning_depth=rdep.currentText(),
                    resource_mode=rmode.currentData(),
                    islamic_greetings=isl.isChecked(), proactive_checkins=pro.isChecked(),
                )
                save_brief_enabled(brf.isChecked())
                from core.routines import desktop
                desktop.set_builtin_enabled("briefing", brf.isChecked())
                win = self.window()
                if hasattr(win, "_update_brief_btn"):
                    win._update_brief_btn(brf.isChecked())
                self._display(o1, {"saved": True, "settings": get_personality_config(),
                    "live_session": "Use Apply to live session to refresh voice instructions."})
            def _apply_live():
                cb = getattr(self.window(), "on_voice_change", None)
                if not callable(cb):
                    self._display(o1, "Saved settings will apply on the next live connection.")
                    return
                if self._confirm("Refresh live session", "Reconnect AYAT with saved settings? The current live conversation context may reset."):
                    cb()
                    self._display(o1, "Live session reconnect requested. Wait for the connection status.")
            l.addLayout(self._row(self._btn("SAVE COMPANION SETTINGS", _save_companion),
                self._btn("APPLY TO LIVE SESSION", _apply_live)))
            l.addWidget(o1, 1)

            life_title = QLabel("Life Intelligence — proactive, context-aware assistance")
            life_title.setWordWrap(True)
            l.addWidget(life_title)
            checks = {}
            for key, label in (("life_intelligence_enabled", "Context-aware check-ins"),
                               ("life_meal_checkins", "Meal assistance"),
                               ("life_rest_checkins", "Bedtime / rest assistance"),
                               ("life_context_checkins", "Situation-based offers")):
                cb = QCheckBox(label); cb.setChecked(bool(cfg[key])); checks[key] = cb
            l.addLayout(self._row(*checks.values()))
            fields = {}
            for key, label in (("life_breakfast_time", "Breakfast (HH:MM)"), ("life_lunch_time", "Lunch (HH:MM)"),
                               ("life_dinner_time", "Dinner (HH:MM)"), ("life_bedtime", "Bedtime (HH:MM)"),
                               ("life_quiet_start", "Quiet from (HH:MM)"), ("life_quiet_end", "Quiet until (HH:MM)"),
                               ("life_cooldown_minutes", "Minimum offer gap (minutes)")):
                field = self._inp(label); field.setText(str(cfg[key])); fields[key] = field
            for pair in (("life_breakfast_time", "life_lunch_time"), ("life_dinner_time", "life_bedtime"),
                         ("life_quiet_start", "life_quiet_end")):
                l.addLayout(self._row(QLabel(fields[pair[0]].placeholderText()), fields[pair[0]],
                                      QLabel(fields[pair[1]].placeholderText()), fields[pair[1]]))
            l.addLayout(self._row(QLabel("Minimum offer gap (minutes)"), fields["life_cooldown_minutes"]))
            life_out = self._out(120)
            life_out.setPlainText("Offers are speech-only. Food checkout is manual until authenticated transactional approval is implemented.")
            def _life_save():
                from core.settings_service import update_settings
                from core.voice_guard import PERSONALITY_FILE
                values = {key: cb.isChecked() for key, cb in checks.items()}
                values.update({key: field.text().strip() for key, field in fields.items()})
                saved = update_settings(values, path=PERSONALITY_FILE, strict=True)
                for key, field in fields.items():
                    field.setText(str(saved[key]))
                self._display(life_out, {"saved": True, **{key: saved[key] for key in values}})
            def _life_status():
                from core.life_intelligence import status
                from core.life_food import setup_status
                self._run_async(life_out, lambda: {"context": status(), "food": setup_status()}, "Reading local context and food setup…")
            event_box = QComboBox()
            from core.life_intelligence import EVENTS
            for event in EVENTS:
                event_box.addItem(event.replace("_", " ").title(), event)
            def _life_record():
                from core.life_intelligence import record_event, status
                event = event_box.currentData()
                def work():
                    record_event(event)
                    return status()
                self._run_async(life_out, work, "Saving explicit observation…")
            def _life_clear():
                from core.life_intelligence import forget_context, status
                if self._confirm("Forget life observations", "Clear the temporary self-reported observations? The short offer history remains to prevent repetition."):
                    def work():
                        forget_context()
                        return status()
                    self._run_async(life_out, work, "Clearing temporary observations…")
            def _food_setup():
                from core.life_food import stage_servers
                if self._confirm("Set up Swiggy", "Add official food, grocery and dining MCP entries as disabled and unapproved? This won't authenticate or place any order."):
                    self._run_async(life_out, stage_servers, "Staging official MCP endpoints…")
            l.addLayout(self._row(self._btn("SAVE LIFE SETTINGS", _life_save), self._btn("LIFE STATUS", _life_status)))
            l.addLayout(self._row(event_box, self._btn("RECORD MY OBSERVATION", _life_record), self._btn("FORGET OBSERVATIONS", _life_clear)))
            l.addLayout(self._row(self._btn("STAGE SWIGGY CONNECTORS", _food_setup),
                                  self._btn("OPEN FOOD WEBSITE", lambda: webbrowser.open("https://www.swiggy.com/")),
                                  self._btn("BUILDER ACCESS", lambda: webbrowser.open("https://mcp.swiggy.com/builders/"))))
            l.addWidget(life_out, 1)
            return p

        def _t1():
            # 2. Voice & Communication
            p, l = self._page("Voice & Communication (Gemini Live + Kokoro hf_alpha/hf_beta)")
            from core.tts import KOKORO_INDIAN_VOICES, normalize_hinglish_urdu
            from core.voice_guard import get_personality_config, update_personality_config
            from memory.config_manager import (AVAILABLE_VOICES, get_voice, save_voice,
                get_proactive_audio_enabled, save_proactive_audio_enabled)
            cfg = get_personality_config()
            live_voice = QComboBox(); live_voice.addItems(AVAILABLE_VOICES); live_voice.setCurrentText(get_voice())
            room_filter = QCheckBox("Ignore background conversations (may delay replies)")
            room_filter.setChecked(get_proactive_audio_enabled())
            room_filter.setToolTip("Leave off for direct conversation; turn on in a shared room. "
                                   "Microphone mute and wake-word controls still apply.")
            wake_in = QLabel("Wake phrase: Hey AYAT (fixed by installed wake model)")
            wake_in.setWordWrap(True)
            voice_options = (*KOKORO_INDIAN_VOICES, "hi-IN-SwaraNeural", "ur-IN-GulNeural", "en-IN-NeerjaNeural")
            k_voice = QComboBox(); k_voice.addItems(list(dict.fromkeys(voice_options)))
            if cfg.get("kokoro_voice") in voice_options:
                k_voice.setCurrentText(cfg.get("kokoro_voice"))
            k_spd = self._inp("Speed (0.7-1.5)"); k_spd.setText(str(cfg.get("tts_speed", "0.98")))
            o2 = self._out()

            def _v_ref():
                # Read Qt widget values on the GUI thread BEFORE entering worker pool
                sel_voice = k_voice.currentText()
                sel_speed = k_spd.text().strip() or "0.98"

                def _work():
                    from core.system_diagnostics import audio_devices_summary
                    from core.voice_guard import get_voice_status
                    return {"voice": get_voice_status(), "saved_live_voice": get_voice(), "selected_kokoro_voice": sel_voice, "preview_speed": sel_speed, "audio": audio_devices_summary()}
                self._run_async(o2, _work, "Checking audio devices & voice status...")

            def _v_save():
                try:
                    spd = max(0.7, min(1.5, float(k_spd.text().strip() or 0.98)))
                except ValueError:
                    spd = 0.98
                k_spd.setText(str(spd))
                previous = get_personality_config()
                update_personality_config(
                    wake_phrase="Hey AYAT",
                    kokoro_voice=k_voice.currentText(),
                    tts_speed=spd,
                )
                changed = (live_voice.currentText() != get_voice()
                           or previous["kokoro_voice"] != k_voice.currentText()
                           or previous["tts_speed"] != spd
                           or room_filter.isChecked() != get_proactive_audio_enabled())
                save_voice(live_voice.currentText())
                save_proactive_audio_enabled(room_filter.isChecked())
                if changed:
                    cb = getattr(self.window(), "on_voice_change", None)
                    if callable(cb):
                        cb()
                _v_ref()

            def _v_mute():
                from core.voice_guard import emergency_mute_mic
                emergency_mute_mic()
                win = self.window()
                if hasattr(win, "_set_muted"):
                    win._set_muted(True, "Muted from AYAT Hub security controls.")
                _v_ref()

            def _v_enroll():
                def _work():
                    from core.wake_word import record_and_enroll_hey_ayat
                    return record_and_enroll_hey_ayat(2.5)
                self._run_async(o2, _work, "Listening for 'Hey AYAT' (2.5 seconds)... Speak now!")

            def _v_preview():
                v_name = k_voice.currentText()
                try:
                    spd = max(0.7, min(1.5, float(k_spd.text() or 0.98)))
                except ValueError:
                    spd = 0.98
                def _work():
                    sample = normalize_hinglish_urdu("Assalamu Alaikum Tarik Jaan! Suniye, main Ayat bol rahi hoon, InshaAllah sab achha hoga.")
                    try:
                        from core.tts import KokoroTTSEngine
                        eng = KokoroTTSEngine(voice=v_name, speed=spd)
                        eng.speak(sample)
                        return f"Played Kokoro ({v_name} @ {spd}x): {sample}"
                    except Exception as k_err:
                        try:
                            from core.tts import EdgeTTSEngine
                            EdgeTTSEngine(voice="en-IN-NeerjaNeural").speak(sample)
                            return f"Played EdgeTTS fallback (en-IN-NeerjaNeural):\n{sample}\n\n(Kokoro offline note: {k_err})"
                        except Exception:
                            try:
                                from providers.tts_system import _make as _sys_tts
                                import asyncio, sounddevice as sd, numpy as np
                                tts = _sys_tts({})
                                async def _gather():
                                    out_b = bytearray()
                                    async for c in tts.speak(sample):
                                        out_b.extend(c)
                                    return bytes(out_b)
                                pcm = asyncio.run(_gather())
                                if pcm:
                                    sd.play(np.frombuffer(pcm, dtype=np.int16), 24000, blocking=True)
                                    return f"Played System SAPI fallback:\n{sample}\n\n(Install `kokoro>=0.9` for hf_alpha neural voice)"
                            except Exception as s_err:
                                return f"Normalized preview text:\n{sample}\n\nAudio fallback note: {k_err} | {s_err}"
                    return sample
                self._run_async(o2, _work, "Synthesizing AYAT voice preview...")

            l.addLayout(self._row(QLabel("Gemini Live voice:"), live_voice))
            l.addWidget(wake_in)
            l.addWidget(room_filter)
            l.addWidget(self._btn("SAVE VOICE SETTINGS", _v_save))
            l.addLayout(self._row(QLabel("Kokoro preview / fallback:"), k_voice, QLabel("Speed:"), k_spd, self._btn("PREVIEW VOICE", _v_preview)))
            l.addLayout(self._row(self._btn("ENROLL 'HEY AYAT' (2.5s MIC)", _v_enroll), self._btn("REFRESH AUDIO", _v_ref), self._btn("EMERGENCY MUTE MIC", _v_mute)))
            l.addWidget(o2, 1); self._tab_loaders[1] = _v_ref

            return p

        def _t2():
            # 3. Mission Control
            p, l = self._page("Mission Control — Live Audit & Tasks")
            o3 = self._out()
            def _mc_ref():
                self._run_async(o3, lambda: __import__("core.security_hub", fromlist=["x"]).read_recent_audit(25), "Loading recent audit events...")
            l.addWidget(self._btn("REFRESH AUDIT & ACTIVITY", _mc_ref))
            l.addWidget(o3, 1); self._tab_loaders[2] = _mc_ref

            return p

        def _t3():
            # 4. Computer & Browser
            p, l = self._page("Computer & Browser Permissions")
            o4 = self._out()
            def _cb_ref():
                from core.security_hub import get_permissions
                pm = get_permissions()
                self._display(o4, {k: pm.get(k, "Unknown") for k in ("browser_control_enabled", "screen_capture_enabled", "file_write_enabled", "camera_enabled", "emergency_stop_active")})
            def _cb_tog(k):
                from core.security_hub import get_permissions, set_permission
                current = get_permissions().get(k)
                if not isinstance(current, bool):
                    o4.setPlainText("Permission unavailable. No changes made. Refresh and try again.")
                    return
                set_permission(k, not current)
                _cb_ref()
            def _cb_stop():
                from core.security_hub import trigger_emergency_stop
                trigger_emergency_stop("Control Center"); _cb_ref()
            l.addLayout(self._row(
                self._btn("TOGGLE BROWSER", lambda: _cb_tog("browser_control_enabled")),
                self._btn("TOGGLE SCREEN", lambda: _cb_tog("screen_capture_enabled")),
                self._btn("TOGGLE CAMERA", lambda: _cb_tog("camera_enabled")),
                self._btn("EMERGENCY STOP", _cb_stop),
            ))
            l.addWidget(o4, 1); self._tab_loaders[3] = _cb_ref

            return p

        def _t4():
            # 5. Knowledge & Books
            p, l = self._page("Knowledge & Books (SQLite FTS5 + OpenLibrary/Gutenberg)")
            kb_in = self._inp("Search query, book title, or doc ID for Obsidian export...")
            o5 = self._out()
            def _kb_imp():
                fp, _ = QFileDialog.getOpenFileName(self, "Import Document", "", "Docs (*.pdf *.epub *.docx *.txt *.md *.csv *.json)")
                if fp:
                    self._run_async(o5, lambda: __import__("core.knowledge_library", fromlist=["x"]).import_document(fp), f"Importing {Path(fp).name}...")
            def _kb_loc():
                q = kb_in.text().strip()
                def _work():
                    from core.knowledge_library import list_documents, search_library
                    return search_library(q) if q else list_documents()
                self._run_async(o5, _work, "Searching local document library...")
            def _kb_web():
                q = kb_in.text().strip()
                self._run_async(o5, lambda: __import__("core.knowledge_library", fromlist=["x"]).discover_books(q), f"Searching OpenLibrary & Gutenberg for '{q}'...")
            def _kb_exp():
                txt_id = kb_in.text().strip()
                def _work():
                    from core.knowledge_library import export_to_obsidian, list_documents
                    docs = list_documents()
                    did = int(txt_id) if txt_id.isdigit() else (docs[0]["id"] if docs else 0)
                    return export_to_obsidian(did) if did else {"error": "No documents imported"}
                self._run_async(o5, _work, "Exporting document to Obsidian Markdown...")
            l.addWidget(kb_in)
            l.addLayout(self._row(self._btn("IMPORT", _kb_imp), self._btn("SEARCH/LIST", _kb_loc), self._btn("BOOKS", _kb_web), self._btn("OBSIDIAN", _kb_exp)))
            l.addWidget(o5, 1); self._tab_loaders[4] = _kb_loc

            return p

        def _t5():
            # 6. Memory & Preferences (reads actual memory/long_term.json!)
            p, l = self._page("Memory & Preferences")
            mem_k = self._inp("Memory key (e.g. favorite_food)"); mem_v = self._inp("Value (e.g. Biryani)")
            o6 = self._out()
            def _m_ref():
                from memory.memory_manager import load_memory
                o6.setPlainText(self._format_memory_human(load_memory()))
            def _m_add():
                from memory.memory_manager import remember
                if mem_k.text().strip():
                    msg = remember(mem_k.text().strip(), mem_v.text().strip(), "preferences")
                    mem_k.clear(); mem_v.clear()
                    _m_ref()
                    if msg.startswith("Refused"):
                        o6.setPlainText(msg + "\n\n" + o6.toPlainText())
            def _m_forget():
                from memory.memory_manager import load_memory, save_memory
                k = mem_k.text().strip()
                if k and self._confirm("Forget memory", f"Remove saved memory key {k!r}?"):
                    mem = load_memory()
                    for cat in list(mem.keys()):
                        if isinstance(mem[cat], dict):
                            mem[cat].pop(k, None)
                    save_memory(mem); _m_ref()
            def _m_dedup():
                from memory.memory_manager import deduplicate_memory
                res = deduplicate_memory()
                o6.setPlainText(self._format_human({"deduplication": res}) + "\n\n" + self._format_memory_human(__import__("memory.memory_manager", fromlist=["x"]).load_memory()))
            def _m_exp():
                from memory.memory_manager import export_memory
                o6.setPlainText(f"Exported long-term memory to:\n{export_memory()}")
            l.addLayout(self._row(mem_k, mem_v))
            l.addLayout(self._row(self._btn("SAVE FACT", _m_add), self._btn("FORGET KEY", _m_forget), self._btn("DEDUP", _m_dedup), self._btn("EXPORT", _m_exp), self._btn("REFRESH", _m_ref)))
            l.addWidget(o6, 1); self._tab_loaders[5] = _m_ref

            return p

        def _t6():
            # 7. Calendar, Goals & Reminders
            p, l = self._page("Calendar, Goals & Reminders")
            rem_in = self._inp("Topic to monitor or reminder note...")
            o7 = self._out()
            def _r_ref():
                def _work():
                    from actions.background_monitor import list_monitors
                    routines_list = []
                    try:
                        from core.routines import desktop
                        eng = desktop.engine()
                        if eng is not None:
                            routines_list = [{"id": r.get("id"), "name": r.get("name"), "enabled": r.get("enabled"), "when": eng.describe(r)} for r in eng.list_routines()]
                    except Exception:
                        pass
                    return {"monitors": list_monitors(), "routines": routines_list}
                self._run_async(o7, _work, "Loading reminders & routines...")
            def _r_add():
                q = rem_in.text().strip()
                if q:
                    from actions.background_monitor import add_monitor
                    add_monitor(q); rem_in.clear(); _r_ref()
            l.addLayout(self._row(rem_in, self._btn("ADD MONITOR", _r_add), self._btn("REFRESH", _r_ref)))
            l.addWidget(o7, 1); self._tab_loaders[6] = _r_ref

            return p

        def _t7():
            # 8. Research & Discovery
            p, l = self._page("Research & Discovery (GitHub REST + Web/RSS)")
            res_in = self._inp("Query or RSS URL...")
            o8 = self._out()
            l.addWidget(res_in)
            l.addLayout(self._row(
                self._btn("GITHUB REPOS", lambda: self._run_async(o8, lambda value=res_in.text().strip(): __import__("core.discovery_engine", fromlist=["x"]).search_github_repos(value), "Searching GitHub repositories...")),
                self._btn("WEB SEARCH", lambda: self._run_async(o8, lambda value=res_in.text().strip(): __import__("core.discovery_engine", fromlist=["x"]).search_web_ddg(value), "Searching DuckDuckGo...")),
                self._btn("FETCH RSS", lambda: self._run_async(o8, lambda value=res_in.text().strip(): __import__("core.discovery_engine", fromlist=["x"]).fetch_rss_feed(value), "Fetching RSS feed...")),
            ))
            l.addWidget(o8, 1)

            return p

        def _t8():
            # 9. Movies & Entertainment
            p, l = self._page("Movies & Entertainment")
            from core import live_tv
            source = QComboBox()
            for key, (label, _url) in live_tv.SOURCES.items():
                source.addItem(label, key)
            source.setObjectName("live_tv_source")
            query = self._inp("Search live channels (e.g. Odisha, news, Hindi)")
            query.setObjectName("live_tv_search")
            channels = QComboBox()
            channels.setObjectName("live_tv_channels")
            channels.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            channels.setMinimumContentsLength(12)
            channels.setEnabled(False)
            status = self._out(54)
            status.setMaximumHeight(83)
            status.setObjectName("live_tv_status")
            status.setPlainText("Choose a source and load channels. Playback depends on the broadcaster.")
            rows = []

            def filter_rows():
                channels.clear()
                matches = live_tv.filtered_channels(rows, query.text())
                for row in matches:
                    channels.addItem(row["title"] + (" · " + row["group"] if row["group"] else ""), row)
                channels.setEnabled(bool(matches))

            def change_source():
                rows.clear()
                filter_rows()
                status.setPlainText("Load this catalogue to choose a channel.")

            def load():
                if id(status) in self._inflight:
                    return
                selected = source.currentData()
                rows.clear()
                filter_rows()
                def done(result):
                    if selected != source.currentData():
                        status.setPlainText("Source changed; load the selected catalogue.")
                        return
                    if not result.get("ok"):
                        status.setPlainText(result.get("error", "Catalogue unavailable"))
                        return
                    rows.extend(result["channels"])
                    filter_rows()
                    status.setPlainText(f"{len(rows)} listed channels. Search to narrow the first 300 matches. Availability not verified.")
                self._run_async(status, lambda: live_tv.load_catalog(selected), "Loading catalogue...", on_result=done)

            def play():
                row = channels.currentData()
                if not row or not live_tv.public_stream_url(row["url"]):
                    status.setPlainText("Load a catalogue and choose a valid channel first.")
                    return
                status.setPlainText(f"Playback requested: {row['title']}")
                self.live_tv_requested.emit(row["url"], row["title"])

            source.currentIndexChanged.connect(change_source)
            query.textChanged.connect(filter_rows)
            l.addWidget(QLabel("Live TV · Public channels"))
            l.addLayout(self._row(source, self._btn("LOAD CHANNELS", load)))
            l.addWidget(query)
            l.addLayout(self._row(channels, self._btn("PLAY CHANNEL", play)))
            l.addWidget(status)
            l.addWidget(QLabel("Movie discovery"))
            mov_in = self._inp("Movie title...")
            o9 = self._out()
            l.addLayout(self._row(
                mov_in,
                self._btn("SEARCH MOVIES", lambda: self._run_async(o9, lambda value=mov_in.text().strip(): __import__("core.media_concierge", fromlist=["x"]).search_movies(value), "Searching movies...")),
                self._btn("JUSTWATCH", lambda: webbrowser.open(f"https://www.justwatch.com/in/search?q={urllib.parse.quote_plus(mov_in.text().strip())}")),
            ))
            l.addWidget(o9, 1)

            return p

        def _t9():
            # 10. Social Media
            p, l = self._page("Social Media Intelligence")
            soc_tag = self._inp("Hashtag or topic (e.g. python)"); soc_body = self._inp("Draft post text...")
            o10 = self._out()
            def _s_mon():
                tag = soc_tag.text().strip() or "ai"
                self._run_async(o10, lambda: __import__("core.social_intelligence", fromlist=["x"]).fetch_mastodon_tag(tag), f"Fetching #{tag} posts...")
            def _s_draft():
                from core.social_intelligence import add_draft, list_drafts
                if soc_body.text().strip():
                    add_draft("social", soc_tag.text().strip() or "general", soc_body.text().strip())
                    soc_body.clear()
                self._display(o10, list_drafts())
            l.addLayout(self._row(soc_tag, soc_body))
            l.addLayout(self._row(self._btn("MONITOR HASHTAG", _s_mon), self._btn("SAVE DRAFT", _s_draft), self._btn("LIST DRAFTS", lambda: self._display(o10, __import__("core.social_intelligence", fromlist=["x"]).list_drafts()))))
            l.addWidget(o10, 1); self._tab_loaders[9] = lambda: self._display(o10, __import__("core.social_intelligence", fromlist=["x"]).list_drafts())

            return p

        def _t10():
            from gui.connection_panels import build_accounts
            p, self._tab_loaders[10] = build_accounts(self)
            return p

        def _t11():
            # 12. Calling & Mobile Access
            p, l = self._page("Calling & Mobile Access (In-App Web Audio + Windows Phone Link tel:)")
            from core.call_manager import CALL_MANAGER, clear_history, get_call_policy, list_history, save_call_policy
            phone_in = self._inp("Phone number (e.g. +91XXXXXXXXXX for PC Phone Link tel:)...")
            phone_in.setText(str(get_call_policy().get("default_phone") or ""))
            o12 = self._out()
            def _c_ref(extra=None):
                from core.call_manager import get_call_policy as _gcp
                from core.telecom_adapters import get_telecom_adapters
                payload = {"call": CALL_MANAGER.snapshot(), "policy": _gcp(), "history_count": len(list_history()), "adapters": [a["label"] + (" [ON]" if a["enabled"] else " [OFF]") for a in get_telecom_adapters()]}
                if extra is not None:
                    payload["action_result"] = extra
                self._display(o12, payload)
            def _show_pairing(res):
                self._display(o12, res)
                if isinstance(res, dict):
                    values = [f"{key}: {res[key]}" for key in ("auto_login_url", "pairing_pin", "device_secret", "pairing_token") if res.get(key)]
                    if values:
                        QMessageBox.information(self, "Private pairing details — do not share", "\n".join(values))
            def _c_act(fn): _c_ref(fn())
            def _start_inapp_call():
                from core.security_hub import is_emergency_stopped
                if is_emergency_stopped():
                    self._display(o12, "Emergency stop active."); return
                win = self.window()
                cb = getattr(win, "on_remote_clicked", None) if win is not None else None
                key_info = cb() if callable(cb) else None
                def _work():
                    import socket
                    from dashboard.server import PORT, SECURE_PORT, DashboardServer
                    res = CALL_MANAGER.start_call("outgoing", "Desktop initiated")
                    p_num = SECURE_PORT if DashboardServer._ssl_enabled() else PORT
                    proto = "https" if DashboardServer._ssl_enabled() else "http"
                    try:
                        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                        s.connect(("8.8.8.8", 80))
                        lan_ip = s.getsockname()[0]
                        s.close()
                    except Exception:
                        lan_ip = "127.0.0.1"
                    pin = key_info[1] if isinstance(key_info, tuple) and len(key_info) >= 2 else ""
                    auto_url = key_info[2] if isinstance(key_info, tuple) and len(key_info) >= 3 else f"{proto}://{lan_ip}:{p_num}"
                    res["lan_call_url"] = f"{proto}://{lan_ip}:{p_num}"
                    if pin:
                        res["pairing_pin"] = pin
                        res["auto_login_url"] = auto_url
                    res["note"] = "Open the generated pairing URL on your phone/browser. This does not prove two-way media is connected."
                    return res
                self._run_async(o12, _work, "Initiating AYAT In-App Call & generating pairing key...", on_result=_show_pairing)
            def _dial_tel():
                from core.security_hub import is_emergency_stopped
                if is_emergency_stopped():
                    self._display(o12, "Emergency stop active."); return
                import re as _re
                raw = phone_in.text().strip()
                clean = _re.sub(r"[^\d+]", "", raw)
                if len(clean) < 7:
                    o12.setPlainText("Enter a valid phone number (with country code, e.g. +91XXXXXXXXXX).")
                    return
                save_call_policy({"default_phone": clean})
                try:
                    if not self._confirm("Open telephone dialer", f"Open the system dialer for {clean}? Carrier charges may apply."):
                        return
                    if not webbrowser.open(f"tel:{clean}"):
                        _c_ref("No telephone handler accepted this request."); return
                    _c_ref(f"Launched Windows tel:{clean} dialer (via Windows Phone Link / default carrier handler). For two-way AI voice directly in AYAT, use OPEN WEB CALL UI.")
                except Exception as exc:
                    _c_ref(f"Failed to launch tel:{clean}: {exc}")
            l.addLayout(self._row(phone_in, self._btn("DIAL TEL / PHONE LINK", _dial_tel)))
            l.addLayout(self._row(
                self._btn("CALL (IN-APP)", _start_inapp_call),
                self._btn("ACCEPT", lambda: _c_act(CALL_MANAGER.accept_call)),
                self._btn("MUTE", lambda: _c_act(CALL_MANAGER.mute)),
                self._btn("UNMUTE", lambda: _c_act(CALL_MANAGER.unmute)),
                self._btn("HOLD", lambda: _c_act(CALL_MANAGER.hold)),
                self._btn("HANG UP", lambda: _c_act(CALL_MANAGER.hang_up)),
            ))
            def _open_web_call():
                win = self.window()
                cb = getattr(win, "on_remote_clicked", None) if win is not None else None
                key_info = cb() if callable(cb) else None
                def _work():
                    import socket, time as _t
                    from dashboard.server import PORT, SECURE_PORT, DashboardServer
                    p_num = SECURE_PORT if DashboardServer._ssl_enabled() else PORT
                    proto = "https" if DashboardServer._ssl_enabled() else "http"
                    def _is_up():
                        try:
                            with socket.create_connection(("127.0.0.1", p_num), timeout=0.25):
                                return True
                        except OSError:
                            return False
                    for _ in range(10):
                        if _is_up():
                            break
                        _t.sleep(0.15)
                    if _is_up():
                        pin = key_info[1] if isinstance(key_info, tuple) and len(key_info) >= 2 else ""
                        url = f"{proto}://127.0.0.1:{p_num}/auto-login?key={pin}" if pin else f"{proto}://127.0.0.1:{p_num}"
                        webbrowser.open(url)
                        return "Opened local web call UI; wait for the connection status."
                    return f"Port {p_num} is not listening yet. Wait 5s after startup or click SETUP -> REMOTE CONTROL."
                self._run_async(o12, _work, "Opening AYAT Web Call UI with auto-login...")

            l.addLayout(self._row(
                self._btn("CALL HISTORY", lambda: self._display(o12, list_history())),
                self._btn("CLEAR HISTORY", lambda: (clear_history(), _c_ref("cleared")) if self._confirm("Clear history", "Permanently clear call history?") else None),
                self._btn("OPEN WEB CALL UI", _open_web_call),
                self._btn("ICE / WEBRTC", lambda: self._display(o12, __import__("core.telecom_adapters", fromlist=["x"]).get_ice_config())),
                self._btn("REFRESH", lambda: _c_ref()),
            ))
            def _setup_asterisk():
                def _work():
                    from core.asterisk_bridge import setup_asterisk_config, ARI_CLIENT
                    res = setup_asterisk_config(enable=True)
                    res["status"] = ARI_CLIENT.get_status()
                    res["wsl_install_script"] = str(Path(__file__).resolve().parent.parent / "config/asterisk/install_asterisk_wsl.sh")
                    return res
                self._run_async(o12, _work, "Generating Asterisk PBX + Linphone SIP configs...")
            def _test_ntfy():
                def _work():
                    from core.ntfy_notifier import send_ntfy
                    return send_ntfy("AYAT Test Alert", "Assalamu Alaikum Tarik! ntfy fallback is active.", priority="high")
                self._run_async(o12, _work, "Sending ntfy push notification test...")
            def _call_me():
                from core.security_hub import is_emergency_stopped
                if is_emergency_stopped():
                    self._display(o12, "Emergency stop active."); return
                if self._confirm("Call me now", "Trigger a configured call/notification adapter? Carrier/SIP charges may apply."):
                    self._run_async(o12, lambda: __import__("core.call_manager", fromlist=["x"]).notify_by_call("verified_alerts", "Manual call from AYAT Hub", force=True), "Requesting configured call adapter…")
            l.addLayout(self._row(
                self._btn("SETUP ASTERISK + LINPHONE", _setup_asterisk),
                self._btn("ASTERISK STATUS", lambda: self._run_async(o12, lambda: __import__("core.asterisk_bridge", fromlist=["x"]).ARI_CLIENT.get_status(), "Checking Asterisk ARI & Linphone 1002...")),
                self._btn("CALL ME NOW", _call_me),
                self._btn("LIVEKIT STATUS", lambda: self._run_async(o12, lambda: __import__("core.livekit_calling", fromlist=["x"]).get_livekit_status(), "Checking LiveKit status...")),
                self._btn("REGISTER MOBILE (SETUP)", lambda: self._run_async(o12, lambda: __import__("core.livekit_calling", fromlist=["x"]).pair_mobile_device("Tarik Mobile", "android"), "Registering mobile device…", on_result=_show_pairing) if self._confirm("Register mobile device", "Create local mobile pairing credentials? This is not proof that LiveKit calling is connected.") else None),
                self._btn("TEST NTFY FALLBACK", _test_ntfy),
            ))
            l.addWidget(o12, 1); self._tab_loaders[11] = _c_ref

            return p

        def _t12():
            # 13. Nearby Information & Alerts
            p, l = self._page("Nearby Info & Alerts")
            from core.nearby_alerts import AWARENESS_MONITOR, DEFAULT_SOURCES, get_alerts_config, update_alerts_selection
            from core.security_hub import is_emergency_stopped
            city_in = self._inp("City (e.g. Balasore, Bhubaneswar)")
            saved_alerts = get_alerts_config()
            city_in.setText(saved_alerts.get("city") or "Balasore")
            sources = {}
            for key, label in (("weather", "Weather"), ("news", "Google News"),
                               ("youtube", "YouTube"), ("instagram", "Instagram"),
                               ("facebook", "Facebook"), ("rsshub", "Configured RSSHub")):
                cb = QCheckBox(label); cb.setChecked(key in saved_alerts.get("sources", DEFAULT_SOURCES)); sources[key] = cb
            o13 = self._out()
            def _status():
                self._run_async(o13, AWARENESS_MONITOR.status, "Loading monitor status…")
            def _nb_go(push_hud=False):
                from core.nearby_alerts import fetch_nearby_news_and_alerts
                c = city_in.text().strip()
                selected = [key for key, cb in sources.items() if cb.isChecked()]
                if not c or not selected:
                    self._display(o13, "Enter a city and select at least one source.")
                    return
                if is_emergency_stopped():
                    self._display(o13, "Emergency stop active.")
                    return
                def _work():
                    update_alerts_selection(c, selected)
                    return fetch_nearby_news_and_alerts(c, sources=selected)
                def _done(res):
                    txt = res.get("digest") or f"No live results returned for {c}. Check sources, connectivity and provider status."
                    self._display(o13, txt)
                    if push_hud and hasattr(self.window(), "_content_sig"):
                        self.window()._content_sig.emit(f"NEWS — {c} Nearby & Alerts", txt)
                self._run_async(o13, _work, f"Fetching selected sources for {c}…", on_result=_done)
            def _start():
                if is_emergency_stopped():
                    self._display(o13, "Emergency stop active."); return
                c = city_in.text().strip()
                selected = [key for key, cb in sources.items() if cb.isChecked()]
                if not c or not selected:
                    self._display(o13, "Enter a city and select at least one source."); return
                from core.resource_governor import get_resource_policy
                from core.voice_guard import get_personality_config
                def _work():
                    update_alerts_selection(c, selected)
                    return AWARENESS_MONITOR.start(get_resource_policy(get_personality_config()["resource_mode"])["policy"]["awareness_interval_sec"])
                self._run_async(o13, _work, "Starting awareness monitor…")
            l.addLayout(self._row(*sources.values()))
            l.addLayout(self._row(city_in, self._btn("FETCH NEARBY", lambda: _nb_go(False)), self._btn("SHOW IN HUD NEWS", lambda: _nb_go(True))))
            l.addLayout(self._row(
                self._btn("START MONITOR", _start),
                self._btn("PAUSE MONITOR", lambda: self._display(o13, AWARENESS_MONITOR.pause())),
                self._btn("RESUME MONITOR", lambda: self._display(o13, AWARENESS_MONITOR.resume())),
                self._btn("STOP MONITOR", lambda: self._display(o13, AWARENESS_MONITOR.stop())),
                self._btn("SYNC NOW", lambda: self._run_async(o13, AWARENESS_MONITOR.sync_now, "Syncing selected-city awareness…")),
                self._btn("UNREAD FEED", lambda: self._run_async(o13, lambda: __import__("core.nearby_alerts", fromlist=["x"]).list_awareness_items(unread_only=True))),
                self._btn("MONITOR STATUS", _status),
                self._btn("MARK ALL READ", lambda: self._run_async(o13, lambda: __import__("core.nearby_alerts", fromlist=["x"]).mark_all_awareness_read())),
            ))
            l.addWidget(o13, 1); self._tab_loaders[12] = _status

            return p

        def _t13():
            from gui.connection_panels import build_tools
            p, self._tab_loaders[13] = build_tools(self)
            return p

        def _t14():
            # 15. AI Brain & Upgrade Center (Continuous Discovery + OODA)
            p, l = self._page("AI Brain & Continuous Upgrade Center")
            from core.multi_brain import PROVIDERS as _MB_PROVS
            mb_box = QComboBox(); mb_box.addItems(list(_MB_PROVS.keys()))
            o15 = self._out()
            def _b_dash():
                self._run_async(o15, lambda: __import__("core.multi_brain", fromlist=["x"]).get_brain_dashboard(), "Loading AI Brain dashboard...")
            l.addLayout(self._row(
                mb_box,
                self._btn("BRAIN STATUS", _b_dash),
                self._btn("TEST PROVIDER", lambda: self._run_async(o15, lambda value=mb_box.currentText(): __import__("core.multi_brain", fromlist=["x"]).discover_provider_models(value), f"Testing & discovering {mb_box.currentText()} models...")),
                self._btn("DISCOVER UPGRADES", lambda: self._run_async(o15, lambda: __import__("core.continuous_discovery", fromlist=["x"]).run_discovery_sweep(True), "Running open-source & model discovery sweep...")),
                self._btn("EVALUATE OODA (NO UPGRADE)", lambda: self._run_async(o15, lambda: __import__("core.ooda_improver", fromlist=["x"]).run_ooda_cycle(False), "Running OODA self-improvement evaluation...")),
            ))
            l.addLayout(self._row(
                self._btn("SCORECARD & STATUS", lambda: self._run_async(o15, lambda: __import__("core.improvement_controller", fromlist=["x"]).IMPROVEMENT_CONTROLLER.status(), "Computing evidence-based Quality Scorecard...")),
                self._btn("START MONITOR", lambda: self._display(o15, __import__("core.improvement_controller", fromlist=["x"]).IMPROVEMENT_CONTROLLER.start())),
                self._btn("PAUSE MONITOR", lambda: self._display(o15, __import__("core.improvement_controller", fromlist=["x"]).IMPROVEMENT_CONTROLLER.pause())),
                self._btn("HEALTH CHECK", lambda: self._run_async(o15, lambda: __import__("core.improvement_controller", fromlist=["x"]).IMPROVEMENT_CONTROLLER.run_health_check_now(), "Running resource-guarded health check...")),
            ))
            l.addWidget(o15, 1); self._tab_loaders[14] = _b_dash

            return p

        def _t15():
            # 16. Security & Permissions
            p, l = self._page("Security, Permissions & Brain Integrity")
            from core.security_hub import DEFAULT_PERMISSIONS, get_permissions, reset_emergency_stop, set_permission, trigger_emergency_stop
            perm_box = QComboBox(); perm_box.addItems(list(DEFAULT_PERMISSIONS.keys()))
            o16 = self._out()
            def _s_ref():
                self._run_async(o16, lambda: {"permissions": get_permissions(), "brain": __import__("core.security_hub", fromlist=["x"]).verify_brain_integrity()}, "Verifying permissions & brain SHA-256 hashes...")
            l.addLayout(self._row(
                perm_box,
                self._btn("ENABLE", lambda: (set_permission(perm_box.currentText(), True), _s_ref())),
                self._btn("DISABLE", lambda: (set_permission(perm_box.currentText(), False), _s_ref())),
                self._btn("EMERGENCY STOP", lambda: (trigger_emergency_stop("UI"), _s_ref())),
                self._btn("RESET", lambda: (reset_emergency_stop(), _s_ref())),
            ))
            l.addWidget(o16, 1); self._tab_loaders[15] = _s_ref

            return p

        def _t16():
            # 17. System Diagnostics
            p, l = self._page("System Diagnostics (Live RAM / CPU / Disk / Deps)")
            o17 = self._out()
            def _d_ref():
                def _measure():
                    from core.resource_governor import get_resource_policy
                    from core.voice_guard import get_personality_config
                    from core.system_diagnostics import full_diagnostics
                    return {"resources": get_resource_policy(get_personality_config()["resource_mode"]),
                            "diagnostics": full_diagnostics()}
                self._run_async(o17, _measure, "Measuring CPU, RAM, storage, audio & dependencies...")
            l.addLayout(self._row(
                self._btn("MEASURE DIAGNOSTICS", _d_ref),
                self._btn("RUN SYSTEM DOCTOR", lambda: self._run_async(o17, lambda: __import__("core.system_diagnostics", fromlist=["x"]).run_system_doctor(), "Running integrated System Doctor (SQLite, ports, ARI, brain)...")),
                self._btn("PRUNE OLD BACKUPS", lambda: self._run_async(o17, lambda: __import__("core.system_diagnostics", fromlist=["x"]).prune_storage(), "Pruning old backups...") if self._confirm("Prune backups", "Delete backups past retention limits?") else None),
            ))
            l.addWidget(o17, 1); self._tab_loaders[16] = _d_ref

            return p

        def _t17():
            # 18. Backup & Recovery
            p, l = self._page("Backup & Recovery")
            o18 = self._out()
            def _b_list():
                self._run_async(o18, lambda: __import__("core.backup_manager", fromlist=["x"]).list_backups(), "Listing backups...")
            def _b_val():
                def _work():
                    bm = __import__("core.backup_manager", fromlist=["x"])
                    bks = bm.list_backups()
                    return bm.validate_backup(bks[0]["path"]) if bks else {"error": "No backups"}
                self._run_async(o18, _work, "Validating latest backup archive...")
            def _b_res():
                if not self._confirm("Restore backup", "Restore the latest backup and overwrite current data?"):
                    return
                def _work():
                    bm = __import__("core.backup_manager", fromlist=["x"])
                    bks = bm.list_backups()
                    return bm.restore_backup(bks[0]["path"]) if bks else {"error": "No backups"}
                self._run_async(o18, _work, "Restoring latest backup...")
            l.addLayout(self._row(
                self._btn("CREATE BACKUP", lambda: self._run_async(o18, lambda: __import__("core.backup_manager", fromlist=["x"]).create_backup("hub"), "Creating verified backup...")),
                self._btn("LIST", _b_list),
                self._btn("VALIDATE LATEST", _b_val),
                self._btn("RESTORE LATEST", _b_res),
            ))
            l.addWidget(o18, 1); self._tab_loaders[17] = _b_list
            return p

        self._tab_builders = {0: _t0, 1: _t1, 2: _t2, 3: _t3, 4: _t4, 5: _t5, 6: _t6, 7: _t7, 8: _t8, 9: _t9, 10: _t10, 11: _t11, 12: _t12, 13: _t13, 14: _t14, 15: _t15, 16: _t16, 17: _t17}
