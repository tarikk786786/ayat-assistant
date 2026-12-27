# Measure AYAT on Windows

This check runs beside a running copy of AYAT. It does not install or change AYAT. Use Windows 10 or 11 with Python 3.10+ and a headset. There are no extra Python packages to install.

1. Extract the ZIP to a writable folder. Start the AYAT version you want to test. Write down which build, voice, model and audio devices you are using. Choose the same default multimedia input and output in Windows and AYAT. Disable push-to-talk for the test, wake AYAT and enable its microphone. Leave safety controls on.
2. Stop other audio, including music, calls and notifications. Use headphones to prevent AYAT from sounding like a second person on the microphone. Keep the volume and microphone distance fixed.
3. Double-click **Run-Voice-Check.cmd** or run `py -3 -I voice_windows.py` from that folder. Select the active route. Stay quiet during calibration. No administrator access is needed.
4. Wait until playback ends before starting each trial. Press Enter and read the displayed prompt once. Give a correct grade only if the spoken answer was correct. Mark a missing or wrong reply **n**, even if an answer appeared on screen. Mark **x** for an invalid trial such as another app making a sound or a disconnected headset. If the first trial has no microphone signal, stop and check devices.
5. For each interruption, ask AYAT to count. Wait until the cue, then say **Stop** over its voice. Mark **y** only if the count actually stopped and did not resume. Follow with the displayed question. Mark an ignored follow-up **n**.
6. Open the timestamped JSON file in **voice-results**. Results are saved after every grade. Repeat three times per route under similar conditions before comparing changes. Compare the first turn separately. P95 is the nearest-rank percentile and will usually be the maximum on short runs.

## What is measured

- **Response time** runs from the last detected microphone activity to the first sustained playback activity. Timeouts have no latency and still count against correctness if graded wrong.
- **Stop time** runs from interruption onset to the start of at least 900 ms of output silence. Confirm that a pause really was a stop. Only operator-confirmed successful stops are timed in the summary. The three cue delays are 0.2, 1.3 and 2 seconds after playback starts, subject to detecting continuous audio.
- **Command accuracy** is the fraction of valid spoken requests graded correct by you. The ten read-only questions cover time, date, weekday, arithmetic and unit conversion. Three follow-up grades and three interruption grades are reported separately. This is a narrow check of everyday commands.
- **Limits** include meter smoothing, Windows scheduling, headset buffering, room noise and competing audio. These are default endpoint estimates. They cannot determine the exact physical instant the sound reaches your ear. Missing timings, no overlap, sampling gaps and timeouts are flagged. A valid grade may still be possible without a timing.
- **Privacy**. The check polls Windows Core Audio peak levels, saves no audio or transcripts, and sends nothing over the network. AYAT still processes speech with the providers you configured. The JSON contains fixed trial IDs, route, gate thresholds, status, timings and grades.

The standalone check works with an older build for baseline measurement. The interruption changes require running the updated project source or a rebuilt application. Running the check alone does not upgrade an installed executable.

## Offline interruption regression

Run `python evaluation/voice_interruptions.py` from the project root with the desktop dependencies installed. The replay feeds 16 recorded examples of “stop” through the microphone callback under four conditions and two start times. It checks queue clearing and next-turn recovery. The reported trigger time measures the microphone blocks until detection. Speaker buffers and physical stop latency require the Windows check above.

The 50 negative controls include 42 simulations with 50 ms playback packets, 64 ms microphone blocks, seven delay settings, three speaker gains and two background noise levels. The replay fails on any false stop or broken recovery, fewer than 110 detections overall, or fewer than 55 detections in the validation split. These gates apply only to this fixed corpus.
