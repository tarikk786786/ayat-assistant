"""Tests for ayat.device.v1 Ed25519 status protocol, safe_calc, and cdp_preview."""
from __future__ import annotations

import base64
import importlib.util
import json
import struct
import subprocess
import sys
import unittest
from pathlib import Path

_HAS_CRYPTO = importlib.util.find_spec("cryptography") is not None

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.cdp_preview import browser_config, decode_screenshot, screenshot_clip  # noqa: E402
from core.device_status_v1 import DEVICE_PROTOCOL, DeviceStatusHub, status_message  # noqa: E402
from core.safe_calc import calculate, parse_local_command  # noqa: E402


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _minimal_jpeg(width: int = 320, height: int = 240) -> bytes:
    # Minimal valid SOI + SOF0 + EOI byte stream for jpeg_dimensions testing.
    sof0_payload = struct.pack(">BHHB", 8, height, width, 1) + b"\x01\x11\x00"
    sof0 = b"\xff\xc0" + struct.pack(">H", len(sof0_payload) + 2) + sof0_payload
    return b"\xff\xd8" + sof0 + b"\x00\x00\xff\xd9"


class TestRev30DeviceAndTools(unittest.TestCase):
    @unittest.skipUnless(_HAS_CRYPTO, "cryptography package not installed in this environment")
    def test_device_v1_pair_sign_replay_monotonic_expiry_revoke(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

        clock = {"wall": 1_700_000_000.0, "mono": 100.0}
        hub = DeviceStatusHub(wall_fn=lambda: clock["wall"], mono_fn=lambda: clock["mono"])
        sk = Ed25519PrivateKey.generate()
        spki = sk.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
        pub_b64 = _b64u(spki)

        pair = hub.pair("Amazfit-Test", pub_b64, owner_tag="owner-A")
        self.assertTrue(pair["ok"], pair)
        self.assertEqual(pair["protocol"], DEVICE_PROTOCOL)
        dev_id = pair["id"]
        chal = pair["challenge"]

        sig1 = _b64u(sk.sign(status_message(dev_id, chal, 1)))
        ok1 = hub.check_status(dev_id, 1, sig1, ready=True)
        self.assertTrue(ok1["ok"], ok1)
        self.assertFalse(ok1["productionCertified"])

        # Replay counter rejected
        self.assertFalse(hub.check_status(dev_id, 1, sig1)["ok"])

        # Rate spacing (< 500 ms) rejected
        sig2 = _b64u(sk.sign(status_message(dev_id, chal, 2)))
        clock["mono"] += 0.1
        clock["wall"] += 0.1
        rl = hub.check_status(dev_id, 2, sig2)
        self.assertFalse(rl["ok"])
        self.assertEqual(rl["code"], 429)

        # Advance 1s: counter 2 succeeds
        clock["mono"] += 1.0
        clock["wall"] += 1.0
        ok2 = hub.check_status(dev_id, 2, sig2)
        self.assertTrue(ok2["ok"], ok2)

        # Wrong owner cannot revoke
        self.assertFalse(hub.revoke(dev_id, owner_tag="owner-B")["ok"])

        # Monotonic expiry catches wall-clock rollback
        clock["wall"] -= 10_000.0
        clock["mono"] += 1900.0
        sig3 = _b64u(sk.sign(status_message(dev_id, chal, 3)))
        self.assertFalse(hub.check_status(dev_id, 3, sig3)["ok"])

    def test_safe_calc_and_local_parser(self):
        self.assertEqual(calculate("(12 + 3) * 4 / 2"), 30)
        self.assertEqual(calculate("-5 + 5"), 0)
        self.assertAlmostEqual(calculate("10 % 3"), 1)
        for bad in ("__import__('os')", "1/0", "(" * 30 + "1" + ")" * 30, "1e99"):
            with self.assertRaises(ValueError):
                calculate(bad)

        self.assertEqual(parse_local_command("/calc 2+2"), {"action": "calc", "expression": "2+2"})
        self.assertEqual(parse_local_command("/remind 5 tea"), {"action": "remind", "minutes": 5, "text": "tea"})
        self.assertEqual(parse_local_command("/status"), {"action": "status"})
        with self.assertRaises(ValueError):
            parse_local_command("/unknown")

    def test_cdp_preview_validators(self):
        cfg = browser_config(9222, "TAB_123-abc")
        self.assertEqual(cfg.port, 9222)
        with self.assertRaises(ValueError):
            browser_config(80, "TAB_1")
        with self.assertRaises(ValueError):
            browser_config(9222, "../bad")

        clip = screenshot_clip({"cssVisualViewport": {"pageX": 0, "pageY": 10, "clientWidth": 1920, "clientHeight": 1080}})
        self.assertEqual(clip["width"], 960.0)
        self.assertEqual(clip["height"], 540.0)

        jpeg = _minimal_jpeg(640, 360)
        decoded = decode_screenshot(base64.b64encode(jpeg).decode("ascii"))
        self.assertEqual((decoded["width"], decoded["height"]), (640, 360))

    @unittest.skipUnless(_HAS_CRYPTO, "cryptography package not installed in this environment")
    def test_cross_language_node_device_v1_signature(self):
        node = Path(r"c:\Users\tarik\Downloads\Compressed\AYAT-Rev30-Windows-x64\runtime\node\node.exe")
        proto = Path(r"c:\Users\tarik\Downloads\Compressed\AYAT-Rev30-Windows-x64\app\virtual\device-protocol.mjs")
        if not node.is_file() or not proto.is_file():
            self.skipTest("Rev30 Node 24 runtime not available for cross-language device test")
        script = (
            f"import {{generateKeyPairSync, sign}} from 'node:crypto';"
            f"import {{statusMessage}} from {json.dumps(proto.as_uri())};"
            "const {publicKey, privateKey} = generateKeyPairSync('ed25519');"
            "const spki = publicKey.export({type:'spki', format:'der'}).toString('base64url');"
            "console.log(JSON.stringify({spki, pkcs8: privateKey.export({type:'pkcs8', format:'der'}).toString('base64url')}));"
        )
        gen = subprocess.run([str(node), "--input-type=module", "-e", script], capture_output=True, text=True, timeout=15, check=False)
        self.assertEqual(gen.returncode, 0, gen.stderr)
        keys = json.loads(gen.stdout)

        hub = DeviceStatusHub()
        pair = hub.pair("Node-Adapter", keys["spki"], owner_tag="owner-node")
        self.assertTrue(pair["ok"], pair)

        sign_script = (
            f"import {{createPrivateKey, sign}} from 'node:crypto';"
            f"import {{statusMessage}} from {json.dumps(proto.as_uri())};"
            "const inp = JSON.parse(process.argv[1]);"
            "const key = createPrivateKey({key: Buffer.from(inp.pkcs8, 'base64url'), format: 'der', type: 'pkcs8'});"
            "const sig = sign(null, statusMessage(inp.id, inp.challenge, 1), key).toString('base64url');"
            "console.log(sig);"
        )
        sg = subprocess.run(
            [str(node), "--input-type=module", "-e", sign_script, json.dumps({"pkcs8": keys["pkcs8"], "id": pair["id"], "challenge": pair["challenge"]})],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(sg.returncode, 0, sg.stderr)
        ver = hub.check_status(pair["id"], 1, sg.stdout.strip(), ready=True)
        self.assertTrue(ver["ok"], ver)
        self.assertEqual(ver["counter"], 1)


if __name__ == "__main__":
    unittest.main()
