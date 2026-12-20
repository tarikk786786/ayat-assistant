"""
gui/ayat_hub.py — 18-section Native PyQt6 Control Center for AYAT.
Every section connects directly to real backend modules in core/ and memory/.
"""
from __future__ import annotations

import json
import webbrowser
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QPushButton, QScrollArea, QStackedWidget,
    QTextEdit, QVBoxLayout, QWidget,
)

from gui.style import btn_css, hud_font, mono_font, scroll_css
from gui.theme import C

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
    _OW, _OH = 860, 600

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            AyatControlCenter {{
                background: rgba(0, 6, 10, 248);
                border: 1px solid {C.BORDER_B};
            }}
        """)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Header
        hdr = QHBoxLayout()
        title = QLabel("✦  AYAT CONTROL CENTER  ·  MADE BY TARIK")
        title.setFont(hud_font(12, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        close_btn = QPushButton("✕  CLOSE")
        close_btn.setFixedHeight(26)
        close_btn.setStyleSheet(btn_css())
        close_btn.clicked.connect(self._close)
        hdr.addWidget(close_btn)
        root.addLayout(hdr)

        # Body: sidebar + stacked pages
        body = QHBoxLayout()
        body.setSpacing(12)

        self._nav = QListWidget()
        self._nav.setFixedWidth(220)
        self._nav.setFont(hud_font(9))
        self._nav.setStyleSheet(f"""
            QListWidget {{
                background: #000b10; color: {C.TEXT_MED};
                border: 1px solid {C.BORDER}; outline: none;
            }}
            QListWidget::item {{ padding: 7px 10px; }}
            QListWidget::item:selected {{
                background: {C.PRI_DIM}; color: {C.WHITE}; font-weight: bold;
            }}
        """)
        for s in SECTIONS:
            self._nav.addItem(s)
        body.addWidget(self._nav)

        self._stack = QStackedWidget()
        body.addWidget(self._stack, 1)
        root.addLayout(body, 1)

        self._build_all_pages()
        self._nav.currentRowChanged.connect(self._stack.setCurrentIndex)
        self._nav.setCurrentRow(0)

    def _close(self):
        self.closed.emit()
        self.hide()
        self.deleteLater()

    def _mk_page(self, heading: str):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(8)
        lbl = QLabel(heading)
        lbl.setFont(hud_font(11, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        lay.addWidget(lbl)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};")
        lay.addWidget(sep)
        return page, lay

    def _mk_out(self, height: int = 240) -> QTextEdit:
        out = QTextEdit()
        out.setReadOnly(True)
        out.setMinimumHeight(height)
        out.setFont(mono_font(9))
        out.setStyleSheet(
            f"QTextEdit {{ background: #00090e; color: {C.TEXT}; border: 1px solid {C.BORDER}; padding: 6px; }}"
            + scroll_css()
        )
        return out

    def _mk_input(self, placeholder: str = "") -> QLineEdit:
        inp = QLineEdit()
        inp.setPlaceholderText(placeholder)
        inp.setFont(hud_font(9))
        inp.setFixedHeight(30)
        inp.setStyleSheet(
            f"QLineEdit {{ background: #000d12; color: {C.TEXT}; border: 1px solid {C.BORDER}; padding: 4px 8px; }}"
        )
        return inp

    def _mk_btn(self, text: str, cb) -> QPushButton:
        b = QPushButton(text)
        b.setFixedHeight(28)
        b.setStyleSheet(btn_css())
        b.clicked.connect(cb)
        return b

    def _build_all_pages(self):
        # 1. Home & Companion
        p, l = self._mk_page("Home & Companion — AYAT Personality")
        from core.voice_guard import LANGUAGE_STYLES, PERSONALITY_MODES, get_personality_config, update_personality_config
        cfg = get_personality_config()
        mood_box = QComboBox()
        mood_box.addItems(list(PERSONALITY_MODES))
        mood_box.setCurrentText(cfg.get("mode", "affectionate"))
        lang_box = QComboBox()
        lang_box.addItems(list(LANGUAGE_STYLES))
        lang_box.setCurrentText(cfg.get("language_style", "hinglish_indian"))
        isl_chk = QCheckBox("Islamic Greetings & Duas (Assalamu Alaikum, Alhamdulillah, InshaAllah)")
        isl_chk.setChecked(bool(cfg.get("islamic_greetings", True)))
        pro_chk = QCheckBox("Proactive Check-ins & Daily Briefing")
        pro_chk.setChecked(bool(cfg.get("proactive_checkins", True)))
        home_out = self._mk_out(160)
        home_out.setPlainText(json.dumps(cfg, indent=2))

        def _save_home():
            res = update_personality_config(
                mode=mood_box.currentText(),
                language_style=lang_box.currentText(),
                islamic_greetings=isl_chk.isChecked(),
                proactive_checkins=pro_chk.isChecked(),
            )
            home_out.setPlainText("Saved:\n" + json.dumps(res, indent=2))

        l.addWidget(QLabel("Personality Mood:"))
        l.addWidget(mood_box)
        l.addWidget(QLabel("Language & Grammar Style:"))
        l.addWidget(lang_box)
        l.addWidget(isl_chk)
        l.addWidget(pro_chk)
        l.addWidget(self._mk_btn("SAVE COMPANION SETTINGS", _save_home))
        l.addWidget(home_out, 1)
        self._stack.addWidget(p)

        # 2. Voice & Communication
        p, l = self._mk_page("Voice & Communication")
        v_out = self._mk_out(260)

        def _refresh_voice():
            from core.system_diagnostics import audio_devices_summary
            from core.voice_guard import get_voice_status
            v_out.setPlainText(json.dumps({"voice_status": get_voice_status(), "audio_devices": audio_devices_summary()}, indent=2))

        def _mute_mic():
            from core.voice_guard import emergency_mute_mic
            emergency_mute_mic()
            _refresh_voice()

        row = QHBoxLayout()
        row.addWidget(self._mk_btn("REFRESH AUDIO STATUS", _refresh_voice))
        row.addWidget(self._mk_btn("EMERGENCY MUTE MIC", _mute_mic))
        l.addLayout(row)
        l.addWidget(v_out, 1)
        _refresh_voice()
        self._stack.addWidget(p)

        # 3. Mission Control
        p, l = self._mk_page("Mission Control — Audit & Routines")
        mc_out = self._mk_out(280)

        def _refresh_mc():
            from core.security_hub import read_recent_audit
            mc_out.setPlainText(json.dumps(read_recent_audit(20), indent=2))

        l.addWidget(self._mk_btn("REFRESH ACTIVITY & AUDIT LOG", _refresh_mc))
        l.addWidget(mc_out, 1)
        _refresh_mc()
        self._stack.addWidget(p)

        # 4. Computer & Browser
        p, l = self._mk_page("Computer & Browser Control")
        cb_out = self._mk_out(260)

        def _refresh_cb():
            from core.security_hub import get_permissions
            perms = get_permissions()
            cb_out.setPlainText(json.dumps({
                "browser_control_enabled": perms.get("browser_control_enabled"),
                "screen_capture_enabled": perms.get("screen_capture_enabled"),
                "file_write_enabled": perms.get("file_write_enabled"),
                "emergency_stop_active": perms.get("emergency_stop_active"),
            }, indent=2))

        def _estop():
            from core.security_hub import trigger_emergency_stop
            trigger_emergency_stop("Control Center Emergency Stop")
            _refresh_cb()

        r4 = QHBoxLayout()
        r4.addWidget(self._mk_btn("REFRESH STATUS", _refresh_cb))
        r4.addWidget(self._mk_btn("EMERGENCY STOP ALL", _estop))
        l.addLayout(r4)
        l.addWidget(cb_out, 1)
        _refresh_cb()
        self._stack.addWidget(p)

        # 5. Knowledge & Books
        p, l = self._mk_page("Knowledge & Books (SQLite FTS5 + OpenLibrary/Gutenberg)")
        kb_q = self._mk_input("Search local library or discover books online...")
        kb_out = self._mk_out(220)

        def _import_doc():
            fp, _ = QFileDialog.getOpenFileName(self, "Import Document", "", "Documents (*.pdf *.epub *.docx *.txt *.md *.csv *.json)")
            if fp:
                from core.knowledge_library import import_document
                kb_out.setPlainText(json.dumps(import_document(fp), indent=2))

        def _search_local():
            from core.knowledge_library import list_documents, search_library
            q = kb_q.text().strip()
            res = search_library(q) if q else list_documents()
            kb_out.setPlainText(json.dumps(res, indent=2))

        def _search_books():
            from core.knowledge_library import discover_books
            kb_out.setPlainText(json.dumps(discover_books(kb_q.text().strip()), indent=2))

        r5 = QHBoxLayout()
        r5.addWidget(self._mk_btn("IMPORT FILE", _import_doc))
        r5.addWidget(self._mk_btn("SEARCH LOCAL", _search_local))
        r5.addWidget(self._mk_btn("DISCOVER BOOKS", _search_books))
        l.addWidget(kb_q)
        l.addLayout(r5)
        l.addWidget(kb_out, 1)
        self._stack.addWidget(p)

        # 6. Memory & Preferences
        p, l = self._mk_page("Memory & Preferences")
        mem_out = self._mk_out(280)

        def _load_mem():
            mp = Path(__file__).resolve().parent.parent / "memory" / "memory.json"
            mem_out.setPlainText(mp.read_text(encoding="utf-8") if mp.exists() else "No memory.json yet.")

        l.addWidget(self._mk_btn("LOAD MEMORY LEDGER", _load_mem))
        l.addWidget(mem_out, 1)
        _load_mem()
        self._stack.addWidget(p)

        # 7. Calendar, Goals & Reminders
        p, l = self._mk_page("Calendar, Goals & Reminders")
        cal_out = self._mk_out(280)

        def _load_routines():
            rp = Path(__file__).resolve().parent.parent / "memory" / "routines.json"
            cal_out.setPlainText(rp.read_text(encoding="utf-8") if rp.exists() else "No routines saved yet.")

        l.addWidget(self._mk_btn("REFRESH ROUTINES & REMINDERS", _load_routines))
        l.addWidget(cal_out, 1)
        _load_routines()
        self._stack.addWidget(p)

        # 8. Research & Discovery
        p, l = self._mk_page("Research & Discovery (GitHub REST + DuckDuckGo)")
        res_q = self._mk_input("Search GitHub repos or web...")
        res_out = self._mk_out(220)

        def _gh_search():
            from core.discovery_engine import search_github_repos
            res_out.setPlainText(json.dumps(search_github_repos(res_q.text().strip()), indent=2))

        def _ddg_search():
            from core.discovery_engine import search_web_ddg
            res_out.setPlainText(json.dumps(search_web_ddg(res_q.text().strip()), indent=2))

        r8 = QHBoxLayout()
        r8.addWidget(self._mk_btn("GITHUB REPOS", _gh_search))
        r8.addWidget(self._mk_btn("WEB SEARCH", _ddg_search))
        l.addWidget(res_q)
        l.addLayout(r8)
        l.addWidget(res_out, 1)
        self._stack.addWidget(p)

        # 9. Movies & Entertainment
        p, l = self._mk_page("Movies & Entertainment")
        mov_q = self._mk_input("Enter movie title...")
        mov_out = self._mk_out(220)

        def _mov_search():
            from core.media_concierge import search_movies
            mov_out.setPlainText(json.dumps(search_movies(mov_q.text().strip()), indent=2))

        l.addWidget(mov_q)
        l.addWidget(self._mk_btn("FIND MOVIE & STREAMING OPTIONS", _mov_search))
        l.addWidget(mov_out, 1)
        self._stack.addWidget(p)

        # 10. Social Media
        p, l = self._mk_page("Social Media Intelligence")
        soc_q = self._mk_input("Hashtag for Mastodon public monitor (e.g. python)...")
        soc_out = self._mk_out(220)

        def _soc_fetch():
            from core.social_intelligence import fetch_mastodon_tag
            soc_out.setPlainText(json.dumps(fetch_mastodon_tag(soc_q.text().strip() or "ai"), indent=2))

        l.addWidget(soc_q)
        l.addWidget(self._mk_btn("MONITOR PUBLIC HASHTAG", _soc_fetch))
        l.addWidget(soc_out, 1)
        self._stack.addWidget(p)

        # 11. Connected Accounts
        p, l = self._mk_page("Connected Accounts (Least-Privilege Status)")
        acc_out = self._mk_out(280)

        def _acc_refresh():
            from core.accounts_hub import get_account_statuses
            acc_out.setPlainText(json.dumps(get_account_statuses(), indent=2))

        l.addWidget(self._mk_btn("REFRESH ACCOUNT STATUS", _acc_refresh))
        l.addWidget(acc_out, 1)
        _acc_refresh()
        self._stack.addWidget(p)

        # 12. Calling & Mobile Access
        p, l = self._mk_page("Calling & Mobile Access")
        mob_out = self._mk_out(260)
        mob_out.setPlainText(
            "Mark-LVIII Remote Phone Dashboard is available via the Remote Control button in CONTROLS.\n"
            "Conventional PSTN / WhatsApp calling requires eligible official API infrastructure."
        )
        l.addWidget(self._mk_btn("OPEN LOCAL DASHBOARD IN BROWSER", lambda: webbrowser.open("http://localhost:8765")))
        l.addWidget(mob_out, 1)
        self._stack.addWidget(p)

        # 13. Nearby Information & Alerts
        p, l = self._mk_page("Nearby Information & Alerts (Open-Meteo + OSM)")
        city_q = self._mk_input("City name (e.g. Kolkata, Delhi, Mumbai)...")
        nb_out = self._mk_out(220)

        def _nb_check():
            from core.nearby_alerts import fetch_city_weather
            nb_out.setPlainText(json.dumps(fetch_city_weather(city_q.text().strip() or "Kolkata"), indent=2))

        l.addWidget(city_q)
        l.addWidget(self._mk_btn("FETCH LOCAL WEATHER & FORECAST", _nb_check))
        l.addWidget(nb_out, 1)
        self._stack.addWidget(p)

        # 14. Tools & MCP Management
        p, l = self._mk_page("Tools & MCP Server Registry")
        mcp_out = self._mk_out(280)

        def _mcp_refresh():
            from core.mcp_registry import list_servers, sdk_available
            mcp_out.setPlainText(json.dumps({"mcp_sdk_installed": sdk_available(), "servers": list_servers()}, indent=2))

        l.addWidget(self._mk_btn("REFRESH MCP REGISTRY", _mcp_refresh))
        l.addWidget(mcp_out, 1)
        _mcp_refresh()
        self._stack.addWidget(p)

        # 15. Automatic Improvements (OODA)
        p, l = self._mk_page("Automatic Improvements (OODA Loop + Upstream Sync)")
        ooda_out = self._mk_out(260)

        def _run_ooda():
            from core.ooda_improver import run_ooda_cycle
            ooda_out.setPlainText(json.dumps(run_ooda_cycle(apply_model_upgrade=True), indent=2))

        l.addWidget(self._mk_btn("RUN OODA CHECK & MODEL UPGRADE", _run_ooda))
        l.addWidget(ooda_out, 1)
        self._stack.addWidget(p)

        # 16. Security & Permissions
        p, l = self._mk_page("Security, Permissions & Brain Integrity")
        sec_out = self._mk_out(260)

        def _sec_refresh():
            from core.security_hub import get_permissions, verify_brain_integrity
            sec_out.setPlainText(json.dumps({"permissions": get_permissions(), "brain_integrity": verify_brain_integrity()}, indent=2))

        def _sec_reset():
            from core.security_hub import reset_emergency_stop
            reset_emergency_stop()
            _sec_refresh()

        r16 = QHBoxLayout()
        r16.addWidget(self._mk_btn("VERIFY BRAIN & PERMISSIONS", _sec_refresh))
        r16.addWidget(self._mk_btn("RESET EMERGENCY STOP", _sec_reset))
        l.addLayout(r16)
        l.addWidget(sec_out, 1)
        _sec_refresh()
        self._stack.addWidget(p)

        # 17. System Diagnostics
        p, l = self._mk_page("System Diagnostics (Live RAM / CPU / Disk / Deps)")
        diag_out = self._mk_out(280)

        def _diag_run():
            from core.system_diagnostics import full_diagnostics
            diag_out.setPlainText(json.dumps(full_diagnostics(), indent=2))

        l.addWidget(self._mk_btn("MEASURE SYSTEM & DIAGNOSTICS", _diag_run))
        l.addWidget(diag_out, 1)
        _diag_run()
        self._stack.addWidget(p)

        # 18. Backup & Recovery
        p, l = self._mk_page("Backup & Recovery")
        bk_out = self._mk_out(260)

        def _bk_list():
            from core.backup_manager import list_backups
            bk_out.setPlainText(json.dumps(list_backups(), indent=2))

        def _bk_create():
            from core.backup_manager import create_backup
            res = create_backup(label="hub")
            bk_out.setPlainText(json.dumps(res, indent=2))

        r18 = QHBoxLayout()
        r18.addWidget(self._mk_btn("CREATE VERIFIED BACKUP", _bk_create))
        r18.addWidget(self._mk_btn("LIST BACKUPS", _bk_list))
        l.addLayout(r18)
        l.addWidget(bk_out, 1)
        _bk_list()
        self._stack.addWidget(p)
