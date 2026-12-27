"""Public playlist parsing and actual native selector interactions (no remote stream)."""
import os
import time
import unittest
from unittest.mock import patch

from core import live_tv

PLAYLIST = '''#EXTM3U
#EXTINF:-1 group-title="News, India",Odisha News
https://media.example.com/odisha.m3u8
#EXTINF:-1 group-title="Entertainment",Hindi TV
https://media.example.com/hindi.m3u8
#EXTINF:-1 group-title="Duplicate",Duplicate
https://media.example.com/odisha.m3u8
#EXTINF:-1 group-title="Adult",Adult channel
https://media.example.com/adult.m3u8
#EXTINF:-1,Private
http://127.0.0.1/playlist.m3u8
#EXTINF:-1,File
file:///home/user/test
#EXTINF:-1,Credentials
https://user:pass@media.example.com/stream
'''


class TestPublicTV(unittest.TestCase):
    def test_parsing_filtering_and_deduplication(self):
        rows = live_tv.parse_playlist(PLAYLIST)
        self.assertEqual([r["title"] for r in rows], ["Odisha News", "Hindi TV"])
        self.assertEqual(rows[0]["group"], "News, India")
        self.assertEqual(live_tv.filtered_channels(rows, "odisha news"), rows[:1])

    def test_emergency_stop_does_not_fetch(self):
        with patch("core.security_hub.is_emergency_stopped", return_value=True), patch("urllib.request.urlopen") as fetch:
            self.assertFalse(live_tv.load_catalog("india")["ok"])
            fetch.assert_not_called()

    def test_source_fetch_and_nonplaylist_errors(self):
        with patch("core.security_hub.is_emergency_stopped", return_value=False), patch("urllib.request.urlopen") as fetch:
            fetch.return_value.__enter__.return_value.read.return_value = PLAYLIST.encode()
            self.assertEqual(len(live_tv.load_catalog("india")["channels"]), 2)
            self.assertEqual(fetch.call_args.args[0].full_url, live_tv.SOURCES["india"][1])
            fetch.return_value.__enter__.return_value.read.return_value = b"<html>error</html>"
            self.assertFalse(live_tv.load_catalog("free")["ok"])
            self.assertFalse(live_tv.load_catalog("wrong")["ok"])

    def test_native_load_search_play(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        try:
            from PyQt6.QtWidgets import QApplication, QComboBox, QLineEdit, QPushButton
            from PyQt6.QtTest import QTest
            from PyQt6.QtCore import Qt
        except ImportError:
            self.skipTest("PyQt6 not installed")
        from gui.ayat_hub import AyatControlCenter
        app = QApplication.instance() or QApplication([])
        hub = AyatControlCenter()
        hub._ensure_tab_built(8)
        hub._nav.setCurrentRow(8)
        hub.show()
        app.processEvents()
        played = []
        hub.live_tv_requested.connect(lambda url, title: played.append((url, title)))
        buttons = {btn.text(): btn for btn in hub.findChildren(QPushButton)}
        channels = hub.findChild(QComboBox, "live_tv_channels")
        query = hub.findChild(QLineEdit, "live_tv_search")
        try:
            with patch("core.live_tv.load_catalog", return_value={"ok": True, "channels": live_tv.parse_playlist(PLAYLIST)}):
                QTest.mouseClick(buttons["LOAD CHANNELS"], Qt.MouseButton.LeftButton)
                deadline = time.monotonic() + 2
                while channels.count() != 2 and time.monotonic() < deadline:
                    QTest.qWait(10)
                self.assertEqual(channels.count(), 2)
                QTest.keyClicks(query, "Odisha")
                self.assertEqual(channels.count(), 1)
                QTest.mouseClick(buttons["PLAY CHANNEL"], Qt.MouseButton.LeftButton)
                self.assertEqual(played, [("https://media.example.com/odisha.m3u8", "Odisha News")])
        finally:
            hub.close()
