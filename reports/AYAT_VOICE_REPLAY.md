# AYAT voice measurements

**Windows hardware acceptance is pending.** This host ran Linux with zero sounddevice inputs or outputs. No Windows PC, headset, running AYAT.exe or authenticated voice session was connected. The [Windows procedure](../docs/AYAT_VOICE_CHECK.md) measures the real installation. No application feature, language model or production dependency was added.

## Interruption handling

The production desktop microphone callback was fed 16 kHz mono speech in 1,024-frame blocks shaped like sounddevice input. A 24 kHz count supplied the playback reference. Each case started with a new EchoGuard. Each of two phrases was replayed at four offsets, once without echo and once with 15% synchronous playback mixed into the microphone. Eight additional traces had no user voice.

| Case | 6ba49ca | Updated candidate |
|---|---:|---:|
| Speech started at 0 or 640 ms | 0/8 triggered | 0/8 triggered |
| Speech started at 1,280 or 1,920 ms | 0/8 triggered | 7/8 triggered |
| No user voice | 0/8 false triggers | 0/8 false triggers |
| First follow-up audio reached the playback queue after cancellation | No | Yes |
| Follow-up without interruption | Yes | Yes |

Across all 16 voiced cases the result was 7/16. For the seven detected interruptions the median was **205 ms** from the first signal above 2% amplitude to the triggering block boundary, range 141–436 ms. All seven drained the queued audio. This measures the detector in audio time. It excludes thread scheduling and physical speaker drain. The follow-up used a controlled streaming voice, real cancellation and a known next audio packet. Repeating the updated replay produced identical results.

A mono column multiplied by a flat analysis window produced a large matrix and failed during spectral analysis. The exception was suppressed as a non-trigger. The patch flattens mono input before computing energy. A cancelled pipeline task also left the playback receiver waiting for the interrupted turn to end. The patch queues that boundary on the generation loop. Native Gemini Live cancellation is unchanged.

**Remaining issue**. The guard learns from the first 16 blocks of history, about 1.02 s in this test. Speaking during calibration can contaminate the baseline. One short “Stop” with echo at 1.28 s was missed too. Keep the false-trigger protections until real headset and speaker trials are available.

## Response timing and local command matching

Synthetic speech came from eSpeak NG 1.52 via AYAT SystemTTS. AYAT's pipeline performed voice activity detection, CPU INT8 transcription, whole-command matching and system speech synthesis for clock and calendar answers. Each configuration saw five English, five Hindi and five Urdu commands plus three separate negations. No applications were opened, settings changed or cloud fallbacks attempted. No human speech, Gemini Live or Kokoro was tested.

| Recognition setup | Exact positive intent and value | Negations triggering shortcuts | Estimated first response audio for time / date |
|---|---:|---:|---:|
| Whisper Tiny, automatic language | 2/15 | 0/3 | 2.49 s / 2.03 s |
| Whisper Base, automatic language | 4/15 | 0/3 | 3.74 s / 4.22 s |
| Whisper Tiny, correct language supplied | 2/15 | 0/3 | 1.69 s / 1.44 s |

Only English positives matched. No incorrect positive action was selected. Unmatched speech was counted as a miss. Successful rejection alone cannot establish comprehension of negation. Speech recognition errors and strict phrase matching both affect the score. These synthetic voices are a stress test and the result cannot estimate a particular person's accuracy. No change to the default model is justified by this sample.

Timing uses the audio duration between the last above-threshold input block and turn detection, plus elapsed processing time from the final block to the first non-silent generated PCM chunk. The median endpoint interval was 704 ms. Each row has only two correctly matched spoken time/date trials. Samples exclude model loading, device buffers and playback. CPU quota was two cores and host load varied. Some later runs overlapped. These are observations, not a controlled speed ranking.

## Reproduction

Use a Linux test environment with AYAT dependencies, eSpeak NG, [faster-whisper](https://github.com/SYSTRAN/faster-whisper) 1.2.1, tokenizers 0.22.2 and local [Tiny](https://huggingface.co/Systran/faster-whisper-tiny) and [Base](https://huggingface.co/Systran/faster-whisper-base) model directories. No additional package is needed in the Windows checker. The Windows checker uses [IAudioMeterInformation](https://learn.microsoft.com/en-us/windows/win32/api/endpointvolume/nn-endpointvolume-iaudiometerinformation). Its scripted 16-trial flow was tested with simulated levels. Windows Core Audio itself remains untested here.

```sh
python tools/voice_replay.py /path/to/tiny tiny.json
python tools/voice_replay.py /path/to/base base.json
python tools/voice_replay.py /path/to/tiny hint.json --known-language
python tools/voice_interrupt_replay.py candidate.json
```

For the baseline, copy both replay scripts into the tools directory of a clean 6ba49ca checkout and rerun the interruption script there. Use isolated test settings and keep audio devices disconnected during synthetic replay. Results from real Windows runs belong in a separate report.
