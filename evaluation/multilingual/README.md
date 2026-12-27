# AYAT cloud speech comparison

This independent tool checks transcription on 12 human speech clips. It never changes AYAT's settings or executes recognized commands. Python 3.10 or later suffices. No additional packages are needed.

## Running on Windows

Extract the folder, open AYAT-Compare.cmd and read the upload notice. The live option sends 12 short public WAV files to each provider. It can consume quotas or incur charges. Enter new keys privately when prompted, or use GROQ_API_KEY and SARVAM_API_KEY in your local environment. The script does not save keys. Never paste them in a chat or commit them to a repository.

From a terminal, use `python compare.py` for a local check or `python compare.py --live --prompt` to compare. A live run requires both keys. JSON files go in the results folder. A failed provider stops receiving requests. A partial run exits with a nonzero status. Compare scores only if both providers scored all 12 clips.

## Interpretation

[Groq Whisper Large V3 Turbo](https://console.groq.com/docs/speech-to-text) and [Sarvam Saaras v4](https://docs.sarvam.ai/api-reference/speech-to-text/transcribe) use automatic language detection and transcription. The runner alternates request order and sends identical audio. The reference text is never included in requests. Time includes network overhead. No retries, translation, domain hints or re-ranking are used.

Lower word error rate is better. It is the sum of substitutions, insertions and deletions divided by reference words. Unicode normalization, case folding and punctuation splitting are applied. Spelling and script differences count as errors. Read the transcripts too. Three samples per language are a smoke test. These are read speech and technical tutorials, not a measure of command execution or a representative population. No live microphone is accessed.

## Attribution

The corpus includes three clips each of Hindi, Urdu and English from [Google FLEURS](https://huggingface.co/datasets/google/fleurs), validation rows hi_in 0,1,3 / ur_pk 0,3,4 / en_us 0,3,4, and three Hindi-English clips from [MUCS-Hinglish](https://huggingface.co/datasets/dianavdavidson/MUCS-Hinglish), test rows 4,7,8. Attribution to the FLEURS authors, Google, and the MUCS contributors and dianavdavidson. Both datasets list [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Audio was converted with FFmpeg to mono 16 kHz PCM16 WAV. The original reference transcriptions, source revisions and converted file hashes are in samples/manifest.json. No endorsement is implied.

## Local baseline

local-baseline.json contains AYAT Whisper Base CPU INT8 results on these twelve human recordings. Language detection was automatic. The three English clips ran in a separate worker. Concurrent workloads and a shared Linux CPU affected latency. Timing is for transcription of complete clips, excluding model load. It cannot predict Windows or conversational response time. Word error rate can exceed 100% when the recognizer inserts extra words. Some Hindi samples were transcribed in another script. No live Groq or Sarvam results were available.
