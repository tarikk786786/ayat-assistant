"""
gui/ayat_hub.py — 18-section Native PyQt6 Control Center for AYAT.
Every section has real interactive controls wired directly to core/ backends.
"""
from __future__ import annotations

import json
import webbrowser
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QPushButton, QStackedWidget, QTextEdit,
    QVBoxLayout, QWidget,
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
    _nearby_sig = pyqtSignal(str, str, bool)
    _OW, _OH = 860, 600

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"AyatControlCenter {{ background: rgba(0, 6, 10, 248); border: 1px solid {C.BORDER_B}; }}")
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        hdr = QHBoxLayout()
        title = QLabel("✦  AYAT CONTROL CENTER  ·  MADE BY TARIK")
        title.setFont(hud_font(12, QFont.Weight.Bold))
        title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        hdr.addWidget(title)
        hdr.addStretch()
        hdr.addWidget(self._btn("✕  CLOSE", self._close))
        root.addLayout(hdr)

        body = QHBoxLayout()
        body.setSpacing(10)
        self._nav = QListWidget()
        self._nav.setFixedWidth(215)
        self._nav.setFont(hud_font(9))
        self._nav.setStyleSheet(
            f"QListWidget {{ background: #000b10; color: {C.TEXT_MED}; border: 1px solid {C.BORDER}; outline: none; }}"
            f"QListWidget::item {{ padding: 6px 8px; }}"
            f"QListWidget::item:selected {{ background: {C.PRI_DIM}; color: {C.WHITE}; font-weight: bold; }}"
        )
        for s in SECTIONS:
            self._nav.addItem(s)
        body.addWidget(self._nav)

        self._stack = QStackedWidget()
        body.addWidget(self._stack, 1)
        root.addLayout(body, 1)

        self._build_pages()
        self._nav.currentRowChanged.connect(self._stack.setCurrentIndex)
        self._nav.setCurrentRow(0)

    def _close(self):
        self.closed.emit()
        self.hide()
        self.deleteLater()

    def _page(self, heading: str):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(4, 2, 4, 2)
        l.setSpacing(6)
        lbl = QLabel(heading)
        lbl.setFont(hud_font(11, QFont.Weight.Bold))
        lbl.setStyleSheet(f"color: {C.WHITE}; background: transparent;")
        l.addWidget(lbl)
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};")
        l.addWidget(sep)
        return w, l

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
        b.setFixedHeight(26)
        b.setStyleSheet(btn_css())
        b.clicked.connect(cb)
        return b

    def _row(self, *widgets) -> QHBoxLayout:
        r = QHBoxLayout()
        r.setSpacing(6)
        for w in widgets:
            r.addWidget(w)
        return r

    def _build_pages(self):
        # 1. Home & Companion
        p, l = self._page("Home & Companion — AYAT Personality")
        from core.voice_guard import LANGUAGE_STYLES, PERSONALITY_MODES, get_personality_config, update_personality_config
        cfg = get_personality_config()
        mood = QComboBox(); mood.addItems(list(PERSONALITY_MODES)); mood.setCurrentText(cfg.get("mode", "affectionate"))
        lang = QComboBox(); lang.addItems(list(LANGUAGE_STYLES)); lang.setCurrentText(cfg.get("language_style", "hinglish_indian"))
        rlen = QComboBox(); rlen.addItems(["concise", "balanced", "detailed"]); rlen.setCurrentText(cfg.get("response_length", "balanced"))
        rdep = QComboBox(); rdep.addItems(["fast", "smart"]); rdep.setCurrentText(cfg.get("reasoning_depth", "smart"))
        isl = QCheckBox("Islamic Greetings & Duas"); isl.setChecked(bool(cfg.get("islamic_greetings", True)))
        pro = QCheckBox("Proactive Check-ins & Daily Briefing"); pro.setChecked(bool(cfg.get("proactive_checkins", True)))
        o1 = self._out(120); o1.setPlainText(json.dumps(cfg, indent=2))
        l.addLayout(self._row(QLabel("Mood:"), mood, QLabel("Language:"), lang))
        l.addLayout(self._row(QLabel("Length:"), rlen, QLabel("Reasoning:"), rdep))
        l.addLayout(self._row(isl, pro))
        l.addWidget(self._btn("SAVE COMPANION SETTINGS", lambda: o1.setPlainText(json.dumps(update_personality_config(
            mode=mood.currentText(), language_style=lang.currentText(),
            response_length=rlen.currentText(), reasoning_depth=rdep.currentText(),
            islamic_greetings=isl.isChecked(), proactive_checkins=pro.isChecked()), indent=2))))
        l.addWidget(o1, 1)
        self._stack.addWidget(p)

        # 2. Voice & Communication
        p, l = self._page("Voice & Communication (Gemini Live + Kokoro hf_alpha/hf_beta)")
        from core.tts import KOKORO_INDIAN_VOICES, normalize_hinglish_urdu
        wake_in = self._inp("Wake phrase (e.g. Hey AYAT)"); wake_in.setText(cfg.get("wake_phrase", "Hey AYAT"))
        k_voice = QComboBox(); k_voice.addItems(list(KOKORO_INDIAN_VOICES))
        k_spd = self._inp("Speed (e.g. 0.98)"); k_spd.setText("0.98")
        o2 = self._out()
        def _v_ref():
            from core.system_diagnostics import audio_devices_summary
            from core.voice_guard import get_voice_status
            o2.setPlainText(json.dumps({"voice": get_voice_status(), "kokoro_default": "hf_alpha", "audio": audio_devices_summary()}, indent=2))
        def _v_save():
            update_personality_config(wake_phrase=wake_in.text().strip() or "Hey AYAT")
            _v_ref()
        def _v_mute():
            from core.voice_guard import emergency_mute_mic
            emergency_mute_mic(); _v_ref()
        def _v_enroll():
            from core.wake_word import record_and_enroll_hey_ayat
            o2.setPlainText("Listening for 'Hey AYAT' (2.5 seconds)... Speak now!")
            res = record_and_enroll_hey_ayat(2.5)
            o2.setPlainText(json.dumps(res, indent=2))
        def _v_preview():
            sample = normalize_hinglish_urdu("Assalamu Alaikum Tarik Jaan! Suniye, main Ayat bol rahi hoon, InshaAllah sab achha hoga.")
            try:
                from core.tts import KokoroTTSEngine
                eng = KokoroTTSEngine(voice=k_voice.currentText(), speed=float(k_spd.text() or 0.98))
                eng.speak(sample)
                o2.setPlainText(f"Played Kokoro ({k_voice.currentText()}): {sample}")
            except Exception as e:
                o2.setPlainText(f"Normalized preview text:\n{sample}\n\nNote: {e}")
        l.addLayout(self._row(wake_in, self._btn("SAVE WAKE PHRASE", _v_save)))
        l.addLayout(self._row(QLabel("Kokoro:"), k_voice, QLabel("Speed:"), k_spd, self._btn("PREVIEW KOKORO", _v_preview)))
        l.addLayout(self._row(self._btn("ENROLL 'HEY AYAT' (2.5s MIC)", _v_enroll), self._btn("REFRESH AUDIO", _v_ref), self._btn("EMERGENCY MUTE MIC", _v_mute)))
        l.addWidget(o2, 1); _v_ref(); self._stack.addWidget(p)

        # 3. Mission Control
        p, l = self._page("Mission Control — Live Audit & Tasks")
        o3 = self._out()
        def _mc_ref():
            from core.security_hub import read_recent_audit
            o3.setPlainText(json.dumps(read_recent_audit(25), indent=2))
        l.addWidget(self._btn("REFRESH AUDIT & ACTIVITY", _mc_ref))
        l.addWidget(o3, 1); _mc_ref(); self._stack.addWidget(p)

        # 4. Computer & Browser
        p, l = self._page("Computer & Browser Permissions")
        o4 = self._out()
        def _cb_ref():
            from core.security_hub import get_permissions
            pm = get_permissions()
            o4.setPlainText(json.dumps({k: pm[k] for k in ("browser_control_enabled", "screen_capture_enabled", "file_write_enabled", "camera_enabled", "emergency_stop_active")}, indent=2))
        def _cb_tog(k):
            from core.security_hub import get_permissions, set_permission
            set_permission(k, not get_permissions().get(k, False)); _cb_ref()
        def _cb_stop():
            from core.security_hub import trigger_emergency_stop
            trigger_emergency_stop("Control Center"); _cb_ref()
        l.addLayout(self._row(
            self._btn("TOGGLE BROWSER", lambda: _cb_tog("browser_control_enabled")),
            self._btn("TOGGLE SCREEN", lambda: _cb_tog("screen_capture_enabled")),
            self._btn("TOGGLE CAMERA", lambda: _cb_tog("camera_enabled")),
            self._btn("EMERGENCY STOP", _cb_stop),
        ))
        l.addWidget(o4, 1); _cb_ref(); self._stack.addWidget(p)

        # 5. Knowledge & Books
        p, l = self._page("Knowledge & Books (SQLite FTS5 + OpenLibrary/Gutenberg)")
        kb_in = self._inp("Search query, book title, or doc ID for Obsidian export...")
        o5 = self._out()
        def _kb_imp():
            fp, _ = QFileDialog.getOpenFileName(self, "Import Document", "", "Docs (*.pdf *.epub *.docx *.txt *.md *.csv *.json)")
            if fp:
                from core.knowledge_library import import_document
                o5.setPlainText(json.dumps(import_document(fp), indent=2))
        def _kb_loc():
            from core.knowledge_library import list_documents, search_library
            q = kb_in.text().strip()
            o5.setPlainText(json.dumps(search_library(q) if q else list_documents(), indent=2))
        def _kb_web():
            from core.knowledge_library import discover_books
            o5.setPlainText(json.dumps(discover_books(kb_in.text().strip()), indent=2))
        def _kb_exp():
            from core.knowledge_library import export_to_obsidian, list_documents
            docs = list_documents()
            did = int(kb_in.text()) if kb_in.text().strip().isdigit() else (docs[0]["id"] if docs else 0)
            o5.setPlainText(json.dumps(export_to_obsidian(did) if did else {"error": "No documents imported"}, indent=2))
        l.addWidget(kb_in)
        l.addLayout(self._row(self._btn("IMPORT", _kb_imp), self._btn("SEARCH/LIST", _kb_loc), self._btn("BOOKS", _kb_web), self._btn("OBSIDIAN", _kb_exp)))
        l.addWidget(o5, 1); _kb_loc(); self._stack.addWidget(p)

        # 6. Memory & Preferences
        p, l = self._page("Memory & Preferences")
        mem_k = self._inp("Memory key (e.g. favorite_food)"); mem_v = self._inp("Value (e.g. Biryani)")
        o6 = self._out()
        def _m_ref():
            mp = Path(__file__).resolve().parent.parent / "memory" / "memory.json"
            o6.setPlainText(mp.read_text(encoding="utf-8") if mp.exists() else "{}")
        def _m_add():
            from memory.memory_manager import update_memory
            if mem_k.text().strip():
                update_memory({"preferences": {mem_k.text().strip(): {"value": mem_v.text().strip()}}})
                _m_ref()
        def _m_forget():
            from memory.memory_manager import load_memory, save_memory
            k = mem_k.text().strip()
            if k:
                mem = load_memory()
                for cat in list(mem.keys()):
                    if isinstance(mem[cat], dict):
                        mem[cat].pop(k, None)
                save_memory(mem); _m_ref()
        l.addLayout(self._row(mem_k, mem_v, self._btn("SAVE FACT", _m_add), self._btn("FORGET KEY", _m_forget), self._btn("REFRESH", _m_ref)))
        l.addWidget(o6, 1); _m_ref(); self._stack.addWidget(p)

        # 7. Calendar, Goals & Reminders
        p, l = self._page("Calendar, Goals & Reminders")
        rem_in = self._inp("Topic to monitor or reminder note...")
        o7 = self._out()
        def _r_ref():
            from actions.background_monitor import list_monitors
            rp = Path(__file__).resolve().parent.parent / "memory" / "routines.json"
            o7.setPlainText(json.dumps({"monitors": list_monitors(), "routines_exists": rp.exists()}, indent=2))
        def _r_add():
            from actions.background_monitor import add_monitor
            if rem_in.text().strip():
                add_monitor(rem_in.text().strip()); _r_ref()
        l.addLayout(self._row(rem_in, self._btn("ADD MONITOR", _r_add), self._btn("REFRESH", _r_ref)))
        l.addWidget(o7, 1); _r_ref(); self._stack.addWidget(p)

        # 8. Research & Discovery
        p, l = self._page("Research & Discovery (GitHub REST + Web/RSS)")
        res_in = self._inp("Query or RSS URL...")
        o8 = self._out()
        l.addWidget(res_in)
        l.addLayout(self._row(
            self._btn("GITHUB REPOS", lambda: o8.setPlainText(json.dumps(__import__("core.discovery_engine", fromlist=["x"]).search_github_repos(res_in.text().strip()), indent=2))),
            self._btn("WEB SEARCH", lambda: o8.setPlainText(json.dumps(__import__("core.discovery_engine", fromlist=["x"]).search_web_ddg(res_in.text().strip()), indent=2))),
            self._btn("FETCH RSS", lambda: o8.setPlainText(json.dumps(__import__("core.discovery_engine", fromlist=["x"]).fetch_rss_feed(res_in.text().strip()), indent=2))),
        ))
        l.addWidget(o8, 1); self._stack.addWidget(p)

        # 9. Movies & Entertainment
        p, l = self._page("Movies & Entertainment")
        mov_in = self._inp("Movie title...")
        o9 = self._out()
        l.addLayout(self._row(
            mov_in,
            self._btn("SEARCH MOVIES", lambda: o9.setPlainText(json.dumps(__import__("core.media_concierge", fromlist=["x"]).search_movies(mov_in.text().strip()), indent=2))),
            self._btn("JUSTWATCH", lambda: webbrowser.open(f"https://www.justwatch.com/in/search?q={mov_in.text().strip()}")),
        ))
        l.addWidget(o9, 1); self._stack.addWidget(p)

        # 10. Social Media
        p, l = self._page("Social Media Intelligence")
        soc_tag = self._inp("Hashtag or topic (e.g. python)"); soc_body = self._inp("Draft post text...")
        o10 = self._out()
        def _s_mon():
            from core.social_intelligence import fetch_mastodon_tag
            o10.setPlainText(json.dumps(fetch_mastodon_tag(soc_tag.text().strip() or "ai"), indent=2))
        def _s_draft():
            from core.social_intelligence import add_draft, list_drafts
            if soc_body.text().strip():
                add_draft("social", soc_tag.text().strip() or "general", soc_body.text().strip())
            o10.setPlainText(json.dumps(list_drafts(), indent=2))
        l.addLayout(self._row(soc_tag, soc_body))
        l.addLayout(self._row(self._btn("MONITOR HASHTAG", _s_mon), self._btn("SAVE DRAFT", _s_draft), self._btn("LIST DRAFTS", lambda: o10.setPlainText(json.dumps(__import__("core.social_intelligence", fromlist=["x"]).list_drafts(), indent=2)))))
        l.addWidget(o10, 1); self._stack.addWidget(p)

        # 11. Connected Accounts
        p, l = self._page("Connected Accounts (Token Management)")
        from core.accounts_hub import PROVIDERS, get_account_statuses, revoke_account_token, set_account_token
        prov_box = QComboBox(); prov_box.addItems([x["key"] for x in PROVIDERS])
        tok_in = self._inp("Paste token/API key (stored locally, never shown)..."); tok_in.setEchoMode(QLineEdit.EchoMode.Password)
        o11 = self._out()
        def _a_ref(): o11.setPlainText(json.dumps(get_account_statuses(), indent=2))
        def _a_save(): set_account_token(prov_box.currentText(), tok_in.text()); tok_in.clear(); _a_ref()
        def _a_rev(): revoke_account_token(prov_box.currentText()); _a_ref()
        l.addLayout(self._row(prov_box, tok_in))
        l.addLayout(self._row(self._btn("SAVE TOKEN", _a_save), self._btn("REVOKE TOKEN", _a_rev), self._btn("REFRESH", _a_ref)))
        l.addWidget(o11, 1); _a_ref(); self._stack.addWidget(p)

        # 12. Calling & Mobile Access
        p, l = self._page("Calling & Mobile Access (Full-Duplex CallManager)")
        o12 = self._out()
        def _c_ref(extra=None):
            from core.call_manager import CALL_MANAGER, get_call_policy, list_history
            from core.telecom_adapters import get_telecom_adapters
            payload = {"call": CALL_MANAGER.snapshot(), "policy": get_call_policy(), "history_count": len(list_history()), "adapters": [a["label"] + (" [ON]" if a["enabled"] else " [OFF]") for a in get_telecom_adapters()]}
            if extra is not None:
                payload["action_result"] = extra
            o12.setPlainText(json.dumps(payload, indent=2))
        def _c_act(fn): _c_ref(fn())
        from core.call_manager import CALL_MANAGER, clear_history, list_history
        l.addLayout(self._row(
            self._btn("CALL PHONE", lambda: _c_act(lambda: CALL_MANAGER.start_call("outgoing", "Desktop initiated"))),
            self._btn("ACCEPT", lambda: _c_act(CALL_MANAGER.accept_call)),
            self._btn("MUTE", lambda: _c_act(CALL_MANAGER.mute)),
            self._btn("UNMUTE", lambda: _c_act(CALL_MANAGER.unmute)),
            self._btn("HOLD", lambda: _c_act(CALL_MANAGER.hold)),
            self._btn("HANG UP", lambda: _c_act(CALL_MANAGER.hang_up)),
        ))
        def _open_web_call():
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
            pin_msg = ""
            if not _is_up():
                win = self.window()
                cb = getattr(win, "on_remote_clicked", None) if win is not None else None
                if callable(cb):
                    res = cb()
                    if isinstance(res, tuple) and len(res) >= 2:
                        pin_msg = f" | Pairing PIN: {res[1]}"
                    for _ in range(10):
                        if _is_up():
                            break
                        _t.sleep(0.15)
            if _is_up():
                url = f"{proto}://localhost:{p_num}"
                webbrowser.open(url)
                _c_ref(f"Opened {url}{pin_msg}")
            else:
                _c_ref(f"Could not bind port {p_num}. Click CONTROLS -> REMOTE CONTROL.")

        l.addLayout(self._row(
            self._btn("CALL HISTORY", lambda: o12.setPlainText(json.dumps(list_history(), indent=2))),
            self._btn("CLEAR HISTORY", lambda: (clear_history(), _c_ref("cleared"))),
            self._btn("OPEN WEB CALL UI", _open_web_call),
            self._btn("ICE / WEBRTC", lambda: o12.setPlainText(json.dumps(__import__("core.telecom_adapters", fromlist=["x"]).get_ice_config(), indent=2))),
            self._btn("REFRESH", lambda: _c_ref()),
        ))
        l.addWidget(o12, 1); _c_ref(); self._stack.addWidget(p)

        # 13. Nearby Information & Alerts
        p, l = self._page("Nearby Info & Alerts (Weather + Google News + YouTube + Instagram)")
        from core.nearby_alerts import get_alerts_config
        city_in = self._inp("City (e.g. Kolkata, Delhi, Mumbai)...")
        city_in.setText(get_alerts_config().get("city", "Kolkata"))
        s_w = QCheckBox("Weather"); s_w.setChecked(True)
        s_n = QCheckBox("Google News"); s_n.setChecked(True)
        s_y = QCheckBox("YouTube"); s_y.setChecked(True)
        s_i = QCheckBox("Instagram"); s_i.setChecked(True)
        o13 = self._out()
        o13.setPlainText("Click FETCH or open this tab to load live nearby news, weather, YouTube & Instagram updates...")
        def _on_nearby_loaded(city_name: str, txt: str, push_hud: bool):
            try:
                o13.setPlainText(txt)
                if push_hud and self.window() is not None and hasattr(self.window(), "_content_sig"):
                    self.window()._content_sig.emit(f"NEWS — {city_name} Nearby & Alerts", txt)
            except RuntimeError:
                pass
        self._nearby_sig.connect(_on_nearby_loaded)

        def _nb_go(push_hud=False):
            import threading
            from core.nearby_alerts import fetch_nearby_news_and_alerts, save_alerts_config
            c = city_in.text().strip() or "Kolkata"
            selected = [
                name for name, cb in (
                    ("weather", s_w),
                    ("news", s_n),
                    ("youtube", s_y),
                    ("instagram", s_i),
                ) if cb.isChecked()
            ]
            if not selected:
                o13.setPlainText("Select at least one source (Weather, Google News, YouTube, Instagram).")
                return
            ac = get_alerts_config(); ac["city"] = c; save_alerts_config(ac)
            o13.setPlainText(f"Loading live nearby news & alerts for {c}...")
            def _work():
                try:
                    res = fetch_nearby_news_and_alerts(c, sources=selected)
                    txt = res.get("digest") or json.dumps(res, indent=2)
                except Exception as exc:
                    txt = f"Failed to load nearby news & alerts for {c}: {exc}"
                self._nearby_sig.emit(c, txt, bool(push_hud))
            threading.Thread(target=_work, daemon=True).start()
        l.addLayout(self._row(s_w, s_n, s_y, s_i))
        l.addLayout(self._row(city_in, self._btn("FETCH NEARBY", lambda: _nb_go(False)), self._btn("SHOW IN HUD NEWS", lambda: _nb_go(True))))
        l.addWidget(o13, 1); self._stack.addWidget(p)
        self._nav.currentRowChanged.connect(lambda idx: _nb_go(False) if idx == 12 and "Click FETCH" in o13.toPlainText() else None)

        # 14. Tools, MCP & Worldwide API Hub
        p, l = self._page("Tools, MCP & Worldwide API Hub")
        m_name = self._inp("MCP Name or API search query..."); m_ep = self._inp("MCP Command/URL (e.g. npx -y @modelcontextprotocol/server-github)")
        o14 = self._out()
        def _m_ref2():
            from core.api_hub import search_apis
            from core.mcp_registry import list_servers, sdk_available
            o14.setPlainText(json.dumps({"sdk_installed": sdk_available(), "mcp_servers": list_servers(), "top_apis": search_apis(m_name.text().strip(), limit=8)}, indent=2))
        def _m_add2():
            from core.mcp_registry import register_server
            register_server(m_name.text().strip(), "stdio", m_ep.text().strip(), approved=True); _m_ref2()
        def _m_hc():
            from core.mcp_registry import health_check_server
            o14.setPlainText(json.dumps(health_check_server(m_name.text().strip()), indent=2))
        def _m_del():
            from core.mcp_registry import remove_server
            remove_server(m_name.text().strip()); _m_ref2()
        def _api_sync():
            from core.api_hub import sync_worldwide_apis
            o14.setPlainText(json.dumps(sync_worldwide_apis(force=True), indent=2))
        l.addLayout(self._row(m_name, m_ep))
        l.addLayout(self._row(self._btn("REGISTER MCP", _m_add2), self._btn("HEALTH CHECK", _m_hc), self._btn("REMOVE MCP", _m_del), self._btn("SYNC WORLD APIS", _api_sync), self._btn("MY GITHUB", lambda: o14.setPlainText(json.dumps(__import__("core.dev_integrations", fromlist=["x"]).github_user_repos(), indent=2))), self._btn("MY VERCEL", lambda: o14.setPlainText(json.dumps(__import__("core.dev_integrations", fromlist=["x"]).vercel_list_projects(), indent=2))), self._btn("SEARCH", _m_ref2)))
        l.addWidget(o14, 1); _m_ref2(); self._stack.addWidget(p)

        # 15. AI Brain & Upgrade Center (Continuous Discovery + OODA)
        p, l = self._page("AI Brain & Continuous Upgrade Center")
        from core.multi_brain import PROVIDERS as _MB_PROVS, discover_provider_models, get_brain_dashboard
        mb_box = QComboBox(); mb_box.addItems(list(_MB_PROVS.keys()))
        o15 = self._out()
        l.addLayout(self._row(
            mb_box,
            self._btn("BRAIN STATUS", lambda: o15.setPlainText(json.dumps(get_brain_dashboard(), indent=2))),
            self._btn("TEST PROVIDER", lambda: o15.setPlainText(json.dumps(discover_provider_models(mb_box.currentText()), indent=2))),
            self._btn("DISCOVER UPGRADES", lambda: o15.setPlainText(json.dumps(__import__("core.continuous_discovery", fromlist=["x"]).run_discovery_sweep(True), indent=2))),
            self._btn("RUN OODA", lambda: o15.setPlainText(json.dumps(__import__("core.ooda_improver", fromlist=["x"]).run_ooda_cycle(True), indent=2))),
        ))
        l.addWidget(o15, 1); o15.setPlainText(json.dumps(get_brain_dashboard(), indent=2)); self._stack.addWidget(p)

        # 16. Security & Permissions
        p, l = self._page("Security, Permissions & Brain Integrity")
        from core.security_hub import DEFAULT_PERMISSIONS, get_permissions, reset_emergency_stop, set_permission, trigger_emergency_stop, verify_brain_integrity
        perm_box = QComboBox(); perm_box.addItems(list(DEFAULT_PERMISSIONS.keys()))
        o16 = self._out()
        def _s_ref(): o16.setPlainText(json.dumps({"permissions": get_permissions(), "brain": verify_brain_integrity()}, indent=2))
        l.addLayout(self._row(
            perm_box,
            self._btn("ENABLE", lambda: (set_permission(perm_box.currentText(), True), _s_ref())),
            self._btn("DISABLE", lambda: (set_permission(perm_box.currentText(), False), _s_ref())),
            self._btn("EMERGENCY STOP", lambda: (trigger_emergency_stop("UI"), _s_ref())),
            self._btn("RESET", lambda: (reset_emergency_stop(), _s_ref())),
        ))
        l.addWidget(o16, 1); _s_ref(); self._stack.addWidget(p)

        # 17. System Diagnostics
        p, l = self._page("System Diagnostics (Live RAM / CPU / Disk / Deps)")
        o17 = self._out()
        def _d_ref(): o17.setPlainText(json.dumps(__import__("core.system_diagnostics", fromlist=["x"]).full_diagnostics(), indent=2))
        l.addLayout(self._row(
            self._btn("MEASURE DIAGNOSTICS", _d_ref),
            self._btn("PRUNE OLD BACKUPS", lambda: o17.setPlainText(json.dumps(__import__("core.system_diagnostics", fromlist=["x"]).prune_storage(), indent=2))),
        ))
        l.addWidget(o17, 1); _d_ref(); self._stack.addWidget(p)

        # 18. Backup & Recovery
        p, l = self._page("Backup & Recovery")
        o18 = self._out()
        def _b_list(): o18.setPlainText(json.dumps(__import__("core.backup_manager", fromlist=["x"]).list_backups(), indent=2))
        def _b_val():
            bks = __import__("core.backup_manager", fromlist=["x"]).list_backups()
            o18.setPlainText(json.dumps(__import__("core.backup_manager", fromlist=["x"]).validate_backup(bks[0]["path"]) if bks else {"error": "No backups"}, indent=2))
        def _b_res():
            bks = __import__("core.backup_manager", fromlist=["x"]).list_backups()
            o18.setPlainText(json.dumps(__import__("core.backup_manager", fromlist=["x"]).restore_backup(bks[0]["path"]) if bks else {"error": "No backups"}, indent=2))
        l.addLayout(self._row(
            self._btn("CREATE BACKUP", lambda: o18.setPlainText(json.dumps(__import__("core.backup_manager", fromlist=["x"]).create_backup("hub"), indent=2))),
            self._btn("LIST", _b_list),
            self._btn("VALIDATE LATEST", _b_val),
            self._btn("RESTORE LATEST", _b_res),
        ))
        l.addWidget(o18, 1); _b_list(); self._stack.addWidget(p)
