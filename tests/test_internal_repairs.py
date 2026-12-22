"""Internal regression tests: isolated state, real child process and SQLite."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch


class InternalStateTests(unittest.TestCase):
    def test_permissions_do_not_enable_from_string_and_reset_preserves_choice(self):
        from core import security_hub as sec
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "permissions.json"
            with patch.object(sec, "PERMS_FILE", p), patch.object(sec, "audit_event"):
                p.write_text('{"camera_enabled":"false"}')
                self.assertTrue(sec.is_emergency_stopped())
                self.assertFalse(sec.is_permitted("camera_enabled"))
                p.write_text('{"mic_enabled":false,"camera_enabled":false}')
                sec.set_permission("emergency_stop_active", True)
                self.assertTrue(sec.is_emergency_stopped())
                sec.set_permission("emergency_stop_active", False)
                self.assertFalse(sec.is_permitted("mic_enabled"))
                self.assertFalse(sec.is_permitted("camera_enabled"))
                with self.assertRaises(ValueError):
                    sec.set_permission("camera_enabled", "false")

    def test_concurrent_config_updates_keep_both_keys(self):
        from memory import config_manager as cm
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "api_keys.json"
            with patch.object(cm, "CONFIG_DIR", p.parent), patch.object(cm, "CONFIG_FILE", p):
                threads = [threading.Thread(target=cm.update_config_values, args=({str(i): i},)) for i in range(20)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
                self.assertEqual(cm.load_api_keys(), {str(i): i for i in range(20)})

    def test_legacy_migration_preserves_existing_and_committed_wal(self):
        from core.paths import migrate_legacy_runtime
        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder)/"old", Path(folder)/"new"
            (src/"config").mkdir(parents=True)
            (dst/"config").mkdir(parents=True)
            (src/"config/permissions.json").write_text('{"camera_enabled":true}')
            (dst/"config/permissions.json").write_text('{"camera_enabled":false}')
            (src/"config/ayat_personality.json").write_text('{"mode":"caring"}')
            (src/"memory").mkdir()
            with closing(sqlite3.connect(src/"memory/life_context.db")) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("CREATE TABLE events (value TEXT)")
                conn.execute("INSERT INTO events VALUES ('test')")
                conn.commit()
                migrated = migrate_legacy_runtime(src, dst)
                self.assertIn("memory/life_context.db", migrated)
                with closing(sqlite3.connect(dst/"memory/life_context.db")) as out:
                    self.assertEqual(out.execute("SELECT value FROM events").fetchone(), ("test",))
            self.assertEqual(json.loads((dst/"config/permissions.json").read_text()), {"camera_enabled": False})
            self.assertEqual(migrate_legacy_runtime(src, dst), [])

    def test_confirmation_cannot_replace_pending_action_or_run_after_stop(self):
        from core import confirm
        from unittest.mock import Mock
        first, second, cancel = Mock(), Mock(), Mock()
        with patch.object(confirm, "_pending", None), patch.object(confirm, "_show_cb", Mock()), \
             patch.object(confirm, "_hide_cb", Mock()), patch.object(confirm, "_log_cb", None):
            with patch("core.security_hub.is_emergency_stopped", return_value=False):
                self.assertIn("CONFIRMATION_PENDING", confirm.request("one", "First", "one", first, on_cancel=cancel))
                self.assertIn("pending", confirm.request("two", "Second", "two", second))
            with patch("core.security_hub.is_emergency_stopped", return_value=True):
                confirm.resolve(True)
                deadline = time.monotonic() + 1
                while not cancel.called and time.monotonic() < deadline:
                    time.sleep(0.01)
                cancel.assert_called_once()
                first.assert_not_called()
                second.assert_not_called()

    def test_camera_screen_permission_before_device_access(self):
        from actions import screen_processor
        with patch("core.security_hub.is_permitted", return_value=False):
            with self.assertRaises(PermissionError):
                screen_processor._capture_camera()
            with self.assertRaises(PermissionError):
                screen_processor._capture_screen()


class MCPProcessTests(unittest.TestCase):
    def _run(self, source, timeout=1.5):
        from core.mcp_registry import _stdio_rpc_session
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"server.py"
            p.write_text(source, encoding="utf-8")
            with patch("core.security_hub.is_emergency_stopped", return_value=False):
                return _stdio_rpc_session(f'"{sys.executable}" "{p}"', [
                    {"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}], timeout)
    def test_real_persistent_server_reply_does_not_require_eof(self):
        r = self._run(
            "import json,sys\n"
            "for line in sys.stdin:\n"
            " m=json.loads(line)\n"
            " if 'id' in m:\n"
            "  print(json.dumps({'jsonrpc':'2.0','id':m['id'],'result':{'tools':[]}}),flush=True)\n"
        )
        self.assertTrue(r["ok"], r)
        self.assertEqual([m["id"] for m in r["responses"]], [1, 2])

    def test_hung_initialize_has_real_deadline(self):
        start = time.monotonic()
        r = self._run("import time\ntime.sleep(60)\n", timeout=0.25)
        self.assertFalse(r["ok"])
        self.assertIn("timed out", r["error"])
        self.assertLess(time.monotonic()-start, 4.0)


class BackupTests(unittest.TestCase):
    def test_unmanifested_and_code_injection_rejected(self):
        from core import backup_manager as bm
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"bad.zip"
            for entries in ({"manifest.json": '{"files":{}}', "main.py":"bad"},
                            {"manifest.json": json.dumps({"files":{"main.py":hashlib.sha256(b"bad").hexdigest()}}), "main.py":"bad"}):
                with zipfile.ZipFile(p,"w") as z:
                    for name, value in entries.items():
                        z.writestr(name,value)
                self.assertFalse(bm.validate_backup(p)["ok"])

    def test_backup_names_unique_and_db_snapshot_verified(self):
        from core import backup_manager as bm
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); (root/"memory").mkdir()
            with patch.object(bm,"BASE_DIR",root), patch.object(bm,"BACKUP_DIR",root/"backups"), patch.object(bm,"audit_event"):
                conn=sqlite3.connect(root/"memory/knowledge_index.db")
                try:
                    conn.execute("PRAGMA journal_mode=WAL")
                    conn.execute("CREATE TABLE x(v INTEGER)")
                    conn.execute("INSERT INTO x VALUES(7)")
                    conn.commit()
                    a,b=bm.create_backup(),bm.create_backup()
                    self.assertTrue(a["ok"],a); self.assertTrue(b["ok"],b)
                    self.assertNotEqual(a["path"],b["path"])
                    self.assertTrue(bm.validate_backup(a["path"])["ok"])
                    conn.execute("UPDATE x SET v=8");conn.commit()
                    r=bm.restore_backup(a["path"]);self.assertTrue(r["ok"],r)
                    self.assertEqual(conn.execute("SELECT v FROM x").fetchone(),(7,))
                finally:
                    conn.close()


if __name__ == "__main__":
    unittest.main()
