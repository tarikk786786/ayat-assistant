import json
from unittest.mock import Mock

from evaluation.multilingual import compare as c


def test_corpus_and_scoring():
    pairs = c.samples()
    assert len(pairs) == 12
    assert {r["language"] for r, _ in pairs} == {"hi", "ur", "mix", "en"}
    assert c.words("क्या, حال ہے؟ OK!") == ["क्या", "حال", "ہے", "ok"]
    assert c.edits(["a", "b"], ["a", "c", "d"]) == 2
    row = pairs[0][0]
    assert c.summarize([c.measure(row, "", 50)])["all"]["wer_pct"] == 100


def test_same_audio_no_secret_leak_and_stop_on_error():
    pairs = c.samples()[:2]
    clients = {host: Mock() for host, *_ in c.PROVIDERS.values()}
    groq, sarvam = clients.values()
    groq.getresponse.return_value.status = 200
    groq.getresponse.return_value.read.return_value = json.dumps(
        {"text": pairs[0][0]["reference"]}
    ).encode()
    sarvam.getresponse.return_value.status = 429
    keys = {"groq": "dummy-groq", "sarvam": "dummy-sarvam"}
    results = c.compare(pairs, keys, lambda host, timeout: clients[host])
    assert results["groq"]["cases"][0]["errors"] == 0
    assert results["sarvam"]["summary"]["all"]["wer_pct"] is None
    assert sarvam.request.call_count == 1
    assert "dummy" not in json.dumps(results)
    for p, client in zip(c.PROVIDERS, clients.values()):
        verb, path, body, headers = client.request.call_args_list[0].args
        assert verb == "POST" and path == c.PROVIDERS[p][1]
        assert pairs[0][1] in body and c.PROVIDERS[p][2].encode() in body
        assert keys[p] in str(headers)
        assert pairs[0][0]["reference"].encode() not in body
        client.close.assert_called_once()


def test_sarvam_transcript():
    client = Mock()
    client.getresponse.return_value.status = 200
    client.getresponse.return_value.read.return_value = b'{"transcript":"ok"}'
    assert c.transcribe(client, "sarvam", "fixture", b"audio")[0] == "ok"
    assert client.request.call_args.args[3]["api-subscription-key"] == "fixture"
