# AYAT DeepEval Evaluation Suite

Isolated evaluation, benchmarking, and continuous quality system for **AYAT** (DeepEval `4.3.7`, Pytest, Ruff, Coverage, Pandas, Plotly).

## Commands
```powershell
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --quick
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --all
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --heldout
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --category intelligence
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --failed
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --compare
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --dashboard
evaluation\.venv\Scripts\python.exe evaluation/evaluate.py --report
```

## Local voice benchmark

Run from the project root. These tests do not execute commands or contact cloud models.

```sh
python evaluation/voice_benchmark.py --out evaluation/results/first.json
python evaluation/voice_benchmark.py --compare evaluation/results/first.json --out evaluation/results/next.json
python evaluation/voice_interruptions.py
```

The standard-library text check and the existing pytest CI suite cover 240 exact routes. Each of Hindi, Urdu, English and Hinglish has 40 requests including clarification and 20 inputs that must bypass shortcuts. A match includes the target application or volume. The text set was used during development. It cannot establish general speech accuracy.

The optional interruption run uses the installed AYAT dependencies and a simulated microphone. It tests 16 human voices saying Stop, with playback starting immediately or 1.28 seconds earlier. Each voice gets clean, echo, noise and combined trials. See datasets/voice_stop/README.md for attribution. The regression floors of 54/128 overall and 31/64 on the validation speakers preserve measured performance. They are not release targets.

### Optional recognition checks

Use a local faster-whisper model directory in an isolated test environment. The synthetic path uses AYAT SystemTTS. For reproducibility use Linux with eSpeak NG 1.52 and faster-whisper 1.2.1.

```sh
python evaluation/voice_benchmark.py --model /path/to/base --out evaluation/results/base.json
python evaluation/voice_benchmark.py --model /path/to/tiny --out evaluation/results/tiny.json --compare evaluation/results/base.json --max-slowdown-pct 15
python evaluation/voice_benchmark.py --model /path/to/base --recordings evaluation/recordings --out evaluation/results/personal.json
```

The default sample uses five phrases per language in clean and deterministic 12 dB noise. Add --all-audio for the entire corpus. For private testing, put consented mono 16 kHz, 16-bit PCM WAV files of at most 20 seconds in the ignored recordings folder. Name each file with the TSV row ID and language column, such as vol40-hi.wav. Only matching files are scored. Private results omit transcripts but include hashes and inferred routes. Keep these results private.

Compare runs with identical case IDs and clip hashes. The tool reports individual losses and optionally fails on a median slowdown. Audio scores count exact routes. A missing shortcut could still be handled by a configured cloud model. No live provider, hardware or end-to-end response timing is evaluated here.

### Public multilingual speech comparison

See [multilingual/README.md](multilingual/README.md) for the standalone, explicit live comparison of Groq and Sarvam. From the project root with optional faster-whisper installed, run `python evaluation/public_voice_local.py /path/to/base` for the same twelve public clips on the local provider. The report is updated after each clip in evaluation/multilingual/results/local.json. Compare only complete runs. The provider tests in CI use simulated HTTP responses.
