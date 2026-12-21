"""
gui/ayat_hub.py — 18-section Native PyQt6 Control Center for AYAT.
Every section has real interactive controls wired directly to core/ backends,
lazy tab loading (<100 ms open), and thread-safe async workers so the UI never freezes.
"""
from __future__ import annotations

import json
import threading
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Callable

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
    _async_sig = pyqtSignal(object, str)
    _OW, _OH = 860, 600

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"AyatControlCenter {{ background: rgba(0, 6, 10, 248); border: 1px solid {C.BORDER_B}; }}")
        self._tab_loaders: dict[int, Callable[[], None]] = {}
        self._tab_builders: dict[int, Callable[[], QWidget]] = {}
        self._tab_built: set[int] = set()
        self._tab_loaded: set[int] = set()
        self._async_sig.connect(self._on_async_done)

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

        self._register_tabs()
        for _ in SECTIONS:
            self._stack.addWidget(QWidget())
        self._ensure_tab_built(0)
        self._nav.currentRowChanged.connect(self._on_tab_changed)
        self._nav.setCurrentRow(0)

    def _on_async_done(self, target: object, text: str) -> None:
        try:
            if isinstance(target, QTextEdit):
                target.setPlainText(text)
        except RuntimeError:
            pass

    def _format_memory_human(self, mem: dict) -> str:
        """Render AYAT long-term memory as clean grouped sections without raw JSON."""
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
        """Render dicts/lists as readable Label: Value lines instead of raw JSON."""
        if getattr(self, "_dev_mode", False):
            return val if isinstance(val, str) else json.dumps(val, indent=2, default=str, ensure_ascii=False)
        if isinstance(val, str):
            return val
        pad = "  " * indent
        if isinstance(val, dict):
            lines: list[str] = []
            for k, v in val.items():
                label = str(k).replace("_", " ").title()
                if isinstance(v, (dict, list)):
                    nested = self._format_human(v, indent + 1)
                    lines.append(f"{pad}{label}:\n{nested}")
                elif isinstance(v, bool):
                    lines.append(f"{pad}{label}: {'Yes' if v else 'No'}")
                else:
                    lines.append(f"{pad}{label}: {v}")
            return "\n".join(lines) or f"{pad}(empty)"
        if isinstance(val, list):
            if not val:
                return f"{pad}(none)"
            return "\n".join(f"{pad}- {self._format_human(x, indent + 1).lstrip()}" for x in val[:30])
        return f"{pad}{val}"

    def _run_async(self, out: QTextEdit, fn: Callable[[], object], loading_msg: str = "Loading...", key: str = "") -> None:
        from concurrent.futures import ThreadPoolExecutor
        if not hasattr(self, "_pool"):
            self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="AyatHubPool")
            self._inflight: set[int | str] = set()
        dedup = key or id(out)
        if dedup in self._inflight:
            out.setPlainText("Already running — please wait...")
            return
        self._inflight.add(dedup)
        out.setPlainText(loading_msg)

        def _work():
            try:
                res = fn()
                txt = self._format_human(res)
            except Exception as exc:
                txt = f"Error: {type(exc).__name__}: {exc}"
            finally:
                self._inflight.discard(dedup)
            try:
                self._async_sig.emit(out, txt)
            except RuntimeError:
                pass

        self._pool.submit(_work)

    def _ensure_tab_built(self, idx: int) -> None:
        if idx in self._tab_built or idx not in self._tab_builders:
            return
        self._tab_built.add(idx)
        page = self._tab_builders[idx]()
        old = self._stack.widget(idx)
        self._stack.removeWidget(old)
        self._stack.insertWidget(idx, page)
        if old is not None:
            old.deleteLater()

    def _on_tab_changed(self, idx: int) -> None:
        self._ensure_tab_built(idx)
        self._stack.setCurrentIndex(idx)
        if idx not in self._tab_loaded and idx in self._tab_loaders:
            self._tab_loaded.add(idx)
            try:
                self._tab_loaders[idx]()
            except Exception:
                pass

    def _close(self):
        self.closed.emit()
        self.hide()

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
            isl = QCheckBox("Islamic Greetings & Duas"); isl.setChecked(bool(cfg.get("islamic_greetings", True)))
            pro = QCheckBox("Proactive Check-ins"); pro.setChecked(bool(cfg.get("proactive_checkins", True)))
            brf = QCheckBox("Daily Local Briefing"); brf.setChecked(bool(cfg.get("daily_briefing_enabled", True)))
            o1 = self._out(120); o1.setPlainText(self._format_human(cfg))
            l.addLayout(self._row(QLabel("Mood:"), mood, QLabel("Language:"), lang))
            l.addLayout(self._row(QLabel("Length:"), rlen, QLabel("Reasoning:"), rdep))
            l.addLayout(self._row(QLabel("Resource Mode:"), rmode))
            l.addLayout(self._row(isl, pro, brf))
            l.addWidget(self._btn("SAVE COMPANION SETTINGS", lambda: o1.setPlainText(self._format_human(update_personality_config(
                mode=mood.currentData(), language_style=lang.currentData(),
                response_length=rlen.currentText(), reasoning_depth=rdep.currentText(),
                resource_mode=rmode.currentData(),
                islamic_greetings=isl.isChecked(), proactive_checkins=pro.isChecked(),
                daily_briefing_enabled=brf.isChecked())))))
            l.addWidget(o1, 1)


            return p

        def _t1():
            # 2. Voice & Communication
            p, l = self._page("Voice & Communication (Gemini Live + Kokoro hf_alpha/hf_beta)")
            from core.tts import KOKORO_INDIAN_VOICES, normalize_hinglish_urdu
            from core.voice_guard import get_personality_config, update_personality_config
            cfg = get_personality_config()
            wake_in = self._inp("Wake phrase (e.g. Hey AYAT)"); wake_in.setText(cfg.get("wake_phrase", "Hey AYAT"))
            k_voice = QComboBox(); k_voice.addItems(list(KOKORO_INDIAN_VOICES))
            if cfg.get("kokoro_voice") in KOKORO_INDIAN_VOICES:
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
                    return {"voice": get_voice_status(), "kokoro_default": sel_voice, "speed": sel_speed, "audio": audio_devices_summary()}
                self._run_async(o2, _work, "Checking audio devices & voice status...")

            def _v_save():
                try:
                    spd = max(0.7, min(1.5, float(k_spd.text().strip() or 0.98)))
                except ValueError:
                    spd = 0.98
                k_spd.setText(str(spd))
                update_personality_config(
                    wake_phrase=wake_in.text().strip() or "Hey AYAT",
                    kokoro_voice=k_voice.currentText(),
                    tts_speed=spd,
                )
                _v_ref()

            def _v_mute():
                from core.voice_guard import emergency_mute_mic
                emergency_mute_mic(); _v_ref()

            def _v_enroll():
                def _work():
                    from core.wake_word import record_and_enroll_hey_ayat
                    return record_and_enroll_hey_ayat(2.5)
                self._run_async(o2, _work, "Listening for 'Hey AYAT' (2.5 seconds)... Speak now!")

            def _v_preview():
                def _work():
                    sample = normalize_hinglish_urdu("Assalamu Alaikum Tarik Jaan! Suniye, main Ayat bol rahi hoon, InshaAllah sab achha hoga.")
                    v_name = k_voice.currentText()
                    try:
                        spd = max(0.7, min(1.5, float(k_spd.text() or 0.98)))
                    except ValueError:
                        spd = 0.98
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

            l.addLayout(self._row(wake_in, self._btn("SAVE VOICE SETTINGS", _v_save)))
            l.addLayout(self._row(QLabel("Kokoro:"), k_voice, QLabel("Speed:"), k_spd, self._btn("PREVIEW VOICE", _v_preview)))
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
                o4.setPlainText(self._format_human({k: pm[k] for k in ("browser_control_enabled", "screen_capture_enabled", "file_write_enabled", "camera_enabled", "emergency_stop_active")}))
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
                if k:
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
                self._btn("GITHUB REPOS", lambda: self._run_async(o8, lambda: __import__("core.discovery_engine", fromlist=["x"]).search_github_repos(res_in.text().strip()), "Searching GitHub repositories...")),
                self._btn("WEB SEARCH", lambda: self._run_async(o8, lambda: __import__("core.discovery_engine", fromlist=["x"]).search_web_ddg(res_in.text().strip()), "Searching DuckDuckGo...")),
                self._btn("FETCH RSS", lambda: self._run_async(o8, lambda: __import__("core.discovery_engine", fromlist=["x"]).fetch_rss_feed(res_in.text().strip()), "Fetching RSS feed...")),
            ))
            l.addWidget(o8, 1)

            return p

        def _t8():
            # 9. Movies & Entertainment
            p, l = self._page("Movies & Entertainment")
            mov_in = self._inp("Movie title...")
            o9 = self._out()
            l.addLayout(self._row(
                mov_in,
                self._btn("SEARCH MOVIES", lambda: self._run_async(o9, lambda: __import__("core.media_concierge", fromlist=["x"]).search_movies(mov_in.text().strip()), "Searching movies...")),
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
                o10.setPlainText(self._format_human(list_drafts()))
            l.addLayout(self._row(soc_tag, soc_body))
            l.addLayout(self._row(self._btn("MONITOR HASHTAG", _s_mon), self._btn("SAVE DRAFT", _s_draft), self._btn("LIST DRAFTS", lambda: o10.setPlainText(self._format_human(__import__("core.social_intelligence", fromlist=["x"]).list_drafts())))))
            l.addWidget(o10, 1); self._tab_loaders[9] = lambda: o10.setPlainText(self._format_human(__import__("core.social_intelligence", fromlist=["x"]).list_drafts()))

            return p

        def _t10():
            # 11. Connected Accounts
            p, l = self._page("Connected Accounts (Token Management)")
            from core.accounts_hub import PROVIDERS, get_account_statuses, revoke_account_token, set_account_token
            prov_box = QComboBox(); prov_box.addItems([x["key"] for x in PROVIDERS])
            tok_in = self._inp("Paste token/API key (stored locally, never shown)..."); tok_in.setEchoMode(QLineEdit.EchoMode.Password)
            o11 = self._out()
            def _a_ref(): o11.setPlainText(self._format_human(get_account_statuses()))
            def _a_save(): set_account_token(prov_box.currentText(), tok_in.text()); tok_in.clear(); _a_ref()
            def _a_rev(): revoke_account_token(prov_box.currentText()); _a_ref()
            def _a_verify():
                key = prov_box.currentText()
                pid = next((x["id"] for x in PROVIDERS if x["key"] == key), "")
                self._run_async(o11, lambda: __import__("core.accounts_hub", fromlist=["x"]).verify_account_connection(pid), f"Verifying live auth for {pid}...")
            l.addLayout(self._row(prov_box, tok_in))
            l.addLayout(self._row(self._btn("SAVE TOKEN", _a_save), self._btn("REVOKE TOKEN", _a_rev), self._btn("VERIFY LIVE AUTH", _a_verify), self._btn("REFRESH", _a_ref)))
            l.addWidget(o11, 1); self._tab_loaders[10] = _a_ref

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
                o12.setPlainText(self._format_human(payload))
            def _c_act(fn): _c_ref(fn())
            def _start_inapp_call():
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
                    res["note"] = f"Open {auto_url} on your phone/browser to answer automatically."
                    return res
                self._run_async(o12, _work, "Initiating AYAT In-App Call & generating pairing key...")
            def _dial_tel():
                import re as _re
                raw = phone_in.text().strip()
                clean = _re.sub(r"[^\d+]", "", raw)
                if len(clean) < 7:
                    o12.setPlainText("Enter a valid phone number (with country code, e.g. +91XXXXXXXXXX).")
                    return
                save_call_policy({"default_phone": clean})
                try:
                    webbrowser.open(f"tel:{clean}")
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
                        return f"Opened {url}" + (f" (Auto-paired PIN: {pin})" if pin else "")
                    return f"Port {p_num} is not listening yet. Wait 5s after startup or click SETUP -> REMOTE CONTROL."
                self._run_async(o12, _work, "Opening AYAT Web Call UI with auto-login...")

            l.addLayout(self._row(
                self._btn("CALL HISTORY", lambda: o12.setPlainText(self._format_human(list_history()))),
                self._btn("CLEAR HISTORY", lambda: (clear_history(), _c_ref("cleared"))),
                self._btn("OPEN WEB CALL UI", _open_web_call),
                self._btn("ICE / WEBRTC", lambda: o12.setPlainText(self._format_human(__import__("core.telecom_adapters", fromlist=["x"]).get_ice_config()))),
                self._btn("REFRESH", lambda: _c_ref()),
            ))
            def _setup_asterisk():
                def _work():
                    from core.asterisk_bridge import setup_asterisk_config, ARI_CLIENT
                    res = setup_asterisk_config(enable=True)
                    res["status"] = ARI_CLIENT.get_status()
                    res["wsl_install_cmd"] = "wsl -d Ubuntu -- bash /mnt/c/Users/tarik/.gemini/antigravity/scratch/ayat-assistant/config/asterisk/install_asterisk_wsl.sh"
                    return res
                self._run_async(o12, _work, "Generating Asterisk PBX + Linphone SIP configs...")
            def _test_ntfy():
                def _work():
                    from core.ntfy_notifier import send_ntfy
                    return send_ntfy("AYAT Test Alert", "Assalamu Alaikum Tarik! ntfy fallback is active.", priority="high")
                self._run_async(o12, _work, "Sending ntfy push notification test...")
            l.addLayout(self._row(
                self._btn("SETUP ASTERISK + LINPHONE", _setup_asterisk),
                self._btn("ASTERISK STATUS", lambda: self._run_async(o12, lambda: __import__("core.asterisk_bridge", fromlist=["x"]).ARI_CLIENT.get_status(), "Checking Asterisk ARI & Linphone 1002...")),
                self._btn("CALL ME NOW", lambda: self._run_async(o12, lambda: __import__("core.call_manager", fromlist=["x"]).notify_by_call("verified_alerts", "Manual call from AYAT Hub", force=True), "Calling Tarik via LiveKit/Asterisk/Web/ntfy...")),
                self._btn("LIVEKIT STATUS", lambda: self._run_async(o12, lambda: __import__("core.livekit_calling", fromlist=["x"]).get_livekit_status(), "Checking LiveKit status...")),
                self._btn("PAIR MOBILE", lambda: self._run_async(o12, lambda: __import__("core.livekit_calling", fromlist=["x"]).pair_mobile_device("Tarik Mobile", "android"), "Generating LiveKit mobile pairing token...")),
                self._btn("TEST NTFY FALLBACK", _test_ntfy),
            ))
            l.addWidget(o12, 1); self._tab_loaders[11] = _c_ref

            return p

        def _t12():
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
                        txt = res.get("digest") or self._format_human(res)
                    except Exception as exc:
                        txt = f"Failed to load nearby news & alerts for {c}: {exc}"
                    try:
                        self._nearby_sig.emit(c, txt, bool(push_hud))
                    except RuntimeError:
                        pass
                threading.Thread(target=_work, daemon=True, name="AyatNearbyWorker").start()
            l.addLayout(self._row(s_w, s_n, s_y, s_i))
            l.addLayout(self._row(city_in, self._btn("FETCH NEARBY", lambda: _nb_go(False)), self._btn("SHOW IN HUD NEWS", lambda: _nb_go(True))))
            l.addLayout(self._row(
                self._btn("START MONITOR", lambda: o13.setPlainText(self._format_human(__import__("core.nearby_alerts", fromlist=["x"]).AWARENESS_MONITOR.start()))),
                self._btn("PAUSE MONITOR", lambda: o13.setPlainText(self._format_human(__import__("core.nearby_alerts", fromlist=["x"]).AWARENESS_MONITOR.pause()))),
                self._btn("SYNC NOW", lambda: self._run_async(o13, lambda: __import__("core.nearby_alerts", fromlist=["x"]).AWARENESS_MONITOR.sync_now(), "Syncing hyperlocal awareness & alerts...")),
                self._btn("UNREAD FEED", lambda: o13.setPlainText(self._format_human(__import__("core.nearby_alerts", fromlist=["x"]).list_awareness_items(unread_only=True)))),
                self._btn("MONITOR STATUS", lambda: o13.setPlainText(self._format_human(__import__("core.nearby_alerts", fromlist=["x"]).AWARENESS_MONITOR.status()))),
                self._btn("MARK ALL READ", lambda: o13.setPlainText(self._format_human(__import__("core.nearby_alerts", fromlist=["x"]).mark_all_awareness_read()))),
            ))
            l.addWidget(o13, 1); self._tab_loaders[12] = lambda: _nb_go(False)

            return p

        def _t13():
            # 14. Tools, MCP & Worldwide API Hub
            p, l = self._page("Tools, MCP & Worldwide API Hub")
            m_name = self._inp("MCP Name or API search query..."); m_ep = self._inp("MCP Command/URL (e.g. npx -y @modelcontextprotocol/server-github)")
            o14 = self._out()
            def _m_ref2():
                q = m_name.text().strip()
                self._run_async(o14, lambda: {"sdk_installed": __import__("core.mcp_registry", fromlist=["x"]).sdk_available(), "mcp_servers": __import__("core.mcp_registry", fromlist=["x"]).list_servers(), "top_apis": __import__("core.api_hub", fromlist=["x"]).search_apis(q, limit=8)}, "Querying API Hub & MCP registry...")
            def _m_add2():
                from core.mcp_registry import register_server
                register_server(m_name.text().strip(), "stdio", m_ep.text().strip(), approved=True); _m_ref2()
            def _m_hc():
                nm = m_name.text().strip()
                self._run_async(o14, lambda: __import__("core.mcp_registry", fromlist=["x"]).health_check_server(nm), f"Checking MCP server '{nm}'...")
            def _m_del():
                from core.mcp_registry import remove_server
                remove_server(m_name.text().strip()); _m_ref2()
            def _api_sync():
                self._run_async(o14, lambda: __import__("core.api_hub", fromlist=["x"]).sync_worldwide_apis(force=True), "Syncing worldwide public API catalog...")
            l.addLayout(self._row(m_name, m_ep))
            l.addLayout(self._row(
                self._btn("REGISTER MCP", _m_add2),
                self._btn("HEALTH CHECK", _m_hc),
                self._btn("MCP TOOLS", lambda: self._run_async(o14, lambda: __import__("core.mcp_registry", fromlist=["x"]).list_server_tools(m_name.text().strip() or "activepieces"), "Discovering MCP tools...")),
                self._btn("REMOVE MCP", _m_del),
                self._btn("ACTIVEPIECES", lambda: self._run_async(o14, lambda: __import__("core.activepieces_gateway", fromlist=["x"]).get_gateway_status(), "Checking Activepieces CE Gateway...")),
                self._btn("DISCOVER AP", lambda: self._run_async(o14, lambda: __import__("core.activepieces_gateway", fromlist=["x"]).discover_activepieces_tools(), "Discovering Activepieces MCP tools...")),
                self._btn("AP COMPOSE", lambda: o14.setPlainText(self._format_human(__import__("core.activepieces_gateway", fromlist=["x"]).generate_activepieces_docker_compose()))),
                self._btn("SYNC WORLD APIS", _api_sync),
                self._btn("MY GITHUB", lambda: self._run_async(o14, lambda: __import__("core.dev_integrations", fromlist=["x"]).github_user_repos(), "Fetching GitHub repositories...")),
                self._btn("MY VERCEL", lambda: self._run_async(o14, lambda: __import__("core.dev_integrations", fromlist=["x"]).vercel_list_projects(), "Fetching Vercel projects...")),
                self._btn("SEARCH", _m_ref2),
            ))
            l.addWidget(o14, 1); self._tab_loaders[13] = _m_ref2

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
                self._btn("TEST PROVIDER", lambda: self._run_async(o15, lambda: __import__("core.multi_brain", fromlist=["x"]).discover_provider_models(mb_box.currentText()), f"Testing & discovering {mb_box.currentText()} models...")),
                self._btn("DISCOVER UPGRADES", lambda: self._run_async(o15, lambda: __import__("core.continuous_discovery", fromlist=["x"]).run_discovery_sweep(True), "Running open-source & model discovery sweep...")),
                self._btn("RUN OODA", lambda: self._run_async(o15, lambda: __import__("core.ooda_improver", fromlist=["x"]).run_ooda_cycle(True), "Running OODA self-improvement evaluation...")),
            ))
            l.addLayout(self._row(
                self._btn("SCORECARD & STATUS", lambda: self._run_async(o15, lambda: __import__("core.improvement_controller", fromlist=["x"]).IMPROVEMENT_CONTROLLER.status(), "Computing evidence-based Quality Scorecard...")),
                self._btn("START MONITOR", lambda: o15.setPlainText(self._format_human(__import__("core.improvement_controller", fromlist=["x"]).IMPROVEMENT_CONTROLLER.start()))),
                self._btn("PAUSE MONITOR", lambda: o15.setPlainText(self._format_human(__import__("core.improvement_controller", fromlist=["x"]).IMPROVEMENT_CONTROLLER.pause()))),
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
                self._run_async(o17, lambda: __import__("core.system_diagnostics", fromlist=["x"]).full_diagnostics(), "Measuring CPU, RAM, storage, audio & dependencies...")
            l.addLayout(self._row(
                self._btn("MEASURE DIAGNOSTICS", _d_ref),
                self._btn("RUN SYSTEM DOCTOR", lambda: self._run_async(o17, lambda: __import__("core.system_diagnostics", fromlist=["x"]).run_system_doctor(), "Running integrated System Doctor (SQLite, ports, ARI, brain)...")),
                self._btn("PRUNE OLD BACKUPS", lambda: self._run_async(o17, lambda: __import__("core.system_diagnostics", fromlist=["x"]).prune_storage(), "Pruning old backups...")),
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
