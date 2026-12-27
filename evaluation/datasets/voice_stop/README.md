# Spoken interruption samples

Sixteen unmodified WAV files by different speaker IDs, taken from the stop folder of the [TensorFlow Speech Commands excerpt](https://storage.googleapis.com/download.tensorflow.org/data/mini_speech_commands.zip). Original filenames are retained. Attribution to Pete Warden and the Speech Commands contributors, Google, [Speech Commands](https://www.tensorflow.org/datasets/catalog/speech_commands), [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). No endorsement is implied.

Selection used the first sixteen distinct speaker IDs in the archive's stop directory, before testing. The benchmark mixes echo and deterministic noise in memory. The archive SHA-256 is 49650f2341b26d886b46b3f4fb8fed59e30300b17550f1ee4a768b3106cf93a0.

The first eight clips were used during development. The second eight speakers were held out for validation and are now fixed regression cases.

The separate voice_reference.wav file is synthetic eSpeak NG 1.52 output at 24 kHz using en-us+f3. The reference counts one through ten. It contains no human voice.
