import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.candidate_acceptance import inspect_candidate
from build_windows_exe import _pyinstaller_command


class CandidateInspectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.exe = self.root / "AYAT.exe"
        self.exe.write_bytes(b"MZtest fixture")
        payload = self.root / "_internal"
        paths = ("main.py", "core/gemini.py", "core/llm_client.py", "core/tasks/brain.py",
                 "core/tasks/engine.py", "providers/engine_pipeline.py")
        hashes = {}
        for rel in paths:
            p = payload / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"pass\r\n")
            hashes[rel] = hashlib.sha256(b"pass\n").hexdigest()
        manifest = payload / "config" / "brain_hashes.json"
        manifest.parent.mkdir()
        manifest.write_text(json.dumps({"hashes": hashes}), encoding="utf-8")

    def test_clean_candidate(self):
        result = inspect_candidate(self.exe)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["protected"]), 6)
        self.assertGreater(result["installed_bytes"], result["launcher_bytes"])

    def test_tampered_candidate_and_private_file(self):
        (self.root / "_internal" / "main.py").write_text("changed", encoding="utf-8")
        config = self.root / "config"
        config.mkdir()
        (config / "api_keys.json").write_text("{}", encoding="utf-8")
        result = inspect_candidate(self.exe)
        self.assertFalse(result["ok"])
        self.assertFalse(result["protected"]["main.py"])
        self.assertEqual(result["known_private_files"], [str(Path("config/api_keys.json"))])

    def test_pyinstaller_uses_invoking_python(self):
        with patch.dict("os.environ", {"AYAT_PYINSTALLER": ""}), patch("importlib.util.find_spec", return_value=True):
            import sys
            self.assertEqual(_pyinstaller_command(), [sys.executable, "-m", "PyInstaller"])


if __name__ == "__main__":
    unittest.main()
