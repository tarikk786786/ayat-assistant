# AYAT multilingual voice benchmark

Linux offline evaluation against source revision 1d1dc6b and the updated command and echo handling.

| Check | Previous | Updated |
|---|---:|---:|
| Written command targets matched | 90/160 | 160/160 |
| Negative cases triggering shortcuts | 0/80 | 0/80 |
| Human Stop detections | 31/128 | 54/128 |
| Validation speakers, included above | 17/64 | 31/64 |
| Early stop detections | 0/64 | 23/64 |
| No-speech false stops | 0/8 | 0/8 |

The written examples guided the parser changes. The stop cases use 16 public English recordings replayed under eight conditions each. Median detection time among successes was 305 ms. The two runs used the same saved playback reference. With 1.28 seconds of prior playback, combined noise and echo still caused all 16 attempts to be missed. Follow-up playback recovery passed. No physical device or human listener was tested.

## Speech recognition

Whisper Base and Tiny received the same 40 synthetic clips, including four negative requests per condition. Both matched 2/16 positive requests in clean audio and 1/16 with noise. No negative case triggered a shortcut. All matches were English. Tiny and Base matched different clean commands. Running the updated parser over all saved Base transcripts did not change its results.

| CPU INT8 recognition | Clean median | 12 dB noise median |
|---|---:|---:|
| Whisper Base | 3469 ms | 2943 ms |
| Whisper Tiny | 2347 ms | 2679 ms |

These timings exclude playback and model loading. Host load varied. Generated speech is a stress test and may sound unnatural, especially mixed-language text. No model default was changed. Prioritize consented human Hindi, Urdu and Hinglish requests and combined echo/noise testing before release.
