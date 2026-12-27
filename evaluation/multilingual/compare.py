"""Paired benchmark on pinned public speech clips. Offline unless --live is explicit."""

import argparse
import getpass
import hashlib
import http.client
import json
import os
import secrets
import statistics
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = "2a9f8a7dc7dd2acb59b26a192b22d8568741b139f800013aca1e6b04cd719434"
PROVIDERS = {
    "groq": (
        "api.groq.com",
        "/openai/v1/audio/transcriptions",
        "whisper-large-v3-turbo",
        "text",
    ),
    "sarvam": ("api.sarvam.ai", "/speech-to-text", "saaras:v4", "transcript"),
}


def samples():
    source = (HERE / "samples" / "manifest.json").read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source).hexdigest() != MANIFEST:
        raise ValueError("Public sample manifest changed")
    result = []
    for row in json.loads(source):
        audio = (HERE / "samples" / (row["id"] + ".wav")).read_bytes()
        if hashlib.sha256(audio).hexdigest() != row["sha256"]:
            raise ValueError("Unexpected audio content for " + row["id"])
        result.append((row, audio))
    return result


def words(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return "".join(
        ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in text
    ).split()


def edits(a, b):
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def measure(row, transcript, elapsed):
    reference = words(row["reference"])
    return {
        "id": row["id"],
        "language": row["language"],
        "words": len(reference),
        "errors": edits(reference, words(transcript)),
        "ms": elapsed,
        "text": transcript,
    }


def summarize(results):
    report = {}
    for lang in ("hi", "ur", "mix", "en", "all"):
        group = [x for x in results if lang == "all" or x["language"] == lang]
        valid = [x for x in group if "errors" in x]
        total = sum(x["words"] for x in valid)
        report[lang] = {
            "scored": len(valid),
            "expected": len(group),
            "wer_pct": round(100 * sum(x["errors"] for x in valid) / total, 2)
            if total
            else None,
            "median_ms": statistics.median(x["ms"] for x in valid) if valid else None,
        }
    return report


def transcribe(client, provider, key, audio):
    _, path, model, field = PROVIDERS[provider]
    data = {"model": model}
    if provider == "groq":
        headers = {"Authorization": "Bearer " + key}
        data.update(response_format="json", temperature="0")
    else:
        headers = {"api-subscription-key": key}
        data.update(mode="transcribe", language_code="unknown")
    boundary = secrets.token_hex(16)
    headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
    body = b"".join(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in data.items()
    )
    body += (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="clip.wav"\r\n'
            "Content-Type: audio/wav\r\n\r\n"
        ).encode()
        + audio
        + f"\r\n--{boundary}--\r\n".encode()
    )
    start = time.perf_counter()
    client.request("POST", path, body, headers)
    response = client.getresponse()
    raw = response.read()
    elapsed = round((time.perf_counter() - start) * 1000)
    if response.status != 200:
        return None, "HTTP " + str(response.status)
    payload = json.loads(raw)
    text = payload.get(field) if isinstance(payload, dict) else None
    if not isinstance(text, str):
        return None, "invalid response"
    return text, elapsed


def compare(pairs, keys, factory=http.client.HTTPSConnection):
    clients = {p: factory(PROVIDERS[p][0], timeout=35) for p in PROVIDERS}
    results = {p: [] for p in PROVIDERS}
    stopped = set()
    try:
        for i, (row, audio) in enumerate(pairs):
            for p in list(PROVIDERS)[:: 1 if i % 2 == 0 else -1]:
                if p in stopped:
                    text, ms = None, "skipped after provider failure"
                else:
                    try:
                        text, ms = transcribe(clients[p], p, keys[p], audio)
                    except (OSError, http.client.HTTPException, ValueError):
                        text, ms = None, "transport or response failure"
                if text is None:
                    stopped.add(p)
                    result = {
                        "id": row["id"],
                        "language": row["language"],
                        "failure": ms,
                    }
                else:
                    result = measure(row, text, ms)
                results[p].append(result)
    finally:
        for c in clients.values():
            c.close()
    return {
        p: {"model": PROVIDERS[p][2], "summary": summarize(rows), "cases": rows}
        for p, rows in results.items()
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--live",
        action="store_true",
        help="Send 12 public clips to each provider. Quotas or charges may apply.",
    )
    ap.add_argument(
        "--prompt", action="store_true", help="Prompt privately for missing keys"
    )
    args = ap.parse_args()
    pairs = samples()
    keys = {p: os.getenv(p.upper() + "_API_KEY", "").strip() for p in PROVIDERS}
    print("Verified", len(pairs), "public clips. No private files will be uploaded.")
    if args.live and args.prompt and sys.stdin.isatty():
        for p, value in keys.items():
            if not value:
                keys[p] = getpass.getpass(p + " API key (hidden): ").strip()
    missing = [p for p in keys if not keys[p]]
    if missing:
        print("Missing credentials for", ", ".join(missing))
    if not args.live or missing:
        print("No API requests made.")
        return 2 if args.live else 0
    results = compare(pairs, keys)
    path = HERE / "results" / time.strftime("speech-%Y%m%d-%H%M%S.json")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    for p, report in results.items():
        print(p, report["summary"]["all"])
    print("Saved", path)
    return int(
        any(
            report["summary"]["all"]["scored"] != len(pairs)
            for report in results.values()
        )
    )


if __name__ == "__main__":
    sys.exit(main())
