"""Cross-language tests for AYAT_ENCRYPTED_RECOVERY_1 (Python <-> Rev30 Node.js)."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

_HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.backup_manager import create_encrypted_recovery, open_encrypted_recovery  # noqa: E402
from core.recovery_crypto import SNAPSHOT_SCHEMA, decrypt_recovery, encrypt_recovery  # noqa: E402

_REV30_NODE = Path(r"c:\Users\tarik\Downloads\Compressed\AYAT-Rev30-Windows-x64\runtime\node\node.exe")
_REV30_CRYPTO = Path(r"c:\Users\tarik\Downloads\Compressed\AYAT-Rev30-Windows-x64\app\virtual\recovery-crypto.mjs")


class TestRev30RecoveryCrypto(unittest.TestCase):
    @unittest.skipUnless(_HAS_CRYPTO, "cryptography package not installed in this environment")
    def test_python_roundtrip_and_tamper_rejection(self):
        snap = {
            "schema": SNAPSHOT_SCHEMA,
            "records": [{"id": "n1", "type": "note", "text": "Assalamu alaikum — नमस्ते — اسلام علیکم"}],
        }
        pw = "TarikStrongPass!2026"
        env = encrypt_recovery(snap, pw)
        self.assertEqual(env["format"], "AYAT_ENCRYPTED_RECOVERY_1")
        self.assertEqual(env["iterations"], 600_000)

        out = decrypt_recovery(env, pw)
        self.assertEqual(out, snap)

        with self.assertRaises(ValueError):
            decrypt_recovery(env, "WrongPassphrase12345")

        bad = dict(env)
        bad["iterations"] = 1000
        with self.assertRaises(ValueError):
            decrypt_recovery(bad, pw)

        tampered = dict(env)
        ch = tampered["ciphertext"]
        tampered["ciphertext"] = ("A" if ch[0] != "A" else "B") + ch[1:]
        with self.assertRaises(ValueError):
            decrypt_recovery(tampered, pw)

    @unittest.skipUnless(_HAS_CRYPTO, "cryptography package not installed in this environment")
    def test_backup_manager_encrypted_helpers(self):
        pw = "UniqueBackupPass!2026"
        created = create_encrypted_recovery([{"id": "g1", "text": "Test goal"}], pw, label="unit-test")
        self.assertTrue(created["ok"], created)
        try:
            opened = open_encrypted_recovery(created["path"], pw)
            self.assertTrue(opened["ok"], opened)
            self.assertEqual(opened["snapshot"]["records"][0]["id"], "g1")
        finally:
            Path(created["path"]).unlink(missing_ok=True)

    @unittest.skipUnless(_HAS_CRYPTO, "cryptography package not installed in this environment")
    def test_cross_language_node_roundtrip(self):
        if not _REV30_NODE.is_file() or not _REV30_CRYPTO.is_file():
            self.skipTest("Rev30 Node 24 runtime not available for cross-language test")
        snap = {
            "schema": SNAPSHOT_SCHEMA,
            "records": [{"id": "x1", "title": "Cross-lang", "text": "Urdu سلام Hindi नमस्ते"}],
        }
        pw = "CrossLangSecret#2026"
        py_env = encrypt_recovery(snap, pw)
        js_url = _REV30_CRYPTO.as_uri()
        script = (
            f"import {{encryptRecovery, decryptRecovery}} from {json.dumps(js_url)};"
            "const input = JSON.parse(process.argv[1]);"
            "const dec = await decryptRecovery(input.env, input.pw);"
            "const reenc = await encryptRecovery(dec, input.pw);"
            "console.log(JSON.stringify({dec, reenc}));"
        )
        proc = subprocess.run(
            [str(_REV30_NODE), "--input-type=module", "-e", script, json.dumps({"env": py_env, "pw": pw})],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["dec"], snap)
        roundtripped = decrypt_recovery(data["reenc"], pw)
        self.assertEqual(roundtripped, snap)


if __name__ == "__main__":
    unittest.main()
