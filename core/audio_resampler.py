"""
core/audio_resampler.py — Continuous fractional audio resampler, exact 20 ms
(320-sample @ 16 kHz = 640-byte) packetizer, jitter buffer, and lightweight VAD
with zero cumulative timing drift.
"""
from __future__ import annotations

from collections import deque
import numpy as np


class StreamResampler:
    """Stateful continuous linear resampler + exact fixed-frame packetizer.

    Maintains fractional sample phase across arbitrary chunk boundaries
    (e.g., 128-sample WebAudio AudioWorklet frames at 44.1 kHz or 48 kHz)
    and emits exact 20 ms (320-sample) int16 PCM packets at 16 kHz with
    zero cumulative timing drift.
    """

    def __init__(
        self,
        in_rate: int = 48000,
        out_rate: int = 16000,
        frame_samples: int = 320,  # 20 ms at 16 kHz
    ) -> None:
        self.in_rate = int(in_rate)
        self.out_rate = int(out_rate)
        self.frame_samples = int(frame_samples)
        self._step = self.in_rate / self.out_rate
        self._phase = 0.0
        self._prev_tail: np.ndarray = np.zeros(0, dtype=np.float32)
        self._out_buf: list[np.ndarray] = []
        self._out_len: int = 0

    def push(self, samples_f32: np.ndarray) -> list[bytes]:
        """Feed float32 mono samples in [-1, 1]; return list of 20 ms int16 PCM bytes."""
        chunk = np.asarray(samples_f32, dtype=np.float32).flatten()
        if chunk.size == 0:
            return []

        if self._prev_tail.size > 0:
            buf = np.concatenate([self._prev_tail, chunk])
        else:
            buf = chunk

        n = buf.size
        if n < 2:
            self._prev_tail = buf
            return []

        # Generate output sample positions within [0, n - 1)
        # Number of output samples: floor((n - 1 - phase) / step) + 1
        max_pos = n - 1.0 - 1e-9
        if self._phase > max_pos:
            self._prev_tail = buf[-1:].copy()
            self._phase -= (n - 1)
            return []

        count = int(np.floor((max_pos - self._phase) / self._step)) + 1
        positions = self._phase + np.arange(count, dtype=np.float64) * self._step
        idx0 = np.floor(positions).astype(np.int64)
        frac = (positions - idx0).astype(np.float32)
        interp = buf[idx0] * (1.0 - frac) + buf[idx0 + 1] * frac

        # Advance phase relative to consumed tail
        next_pos = self._phase + count * self._step
        consumed = n - 1
        self._phase = next_pos - consumed
        self._prev_tail = buf[-1:].copy()

        # Clip and convert to int16
        pcm = np.clip(interp * 32767.0, -32768.0, 32767.0).astype(np.int16)
        self._out_buf.append(pcm)
        self._out_len += pcm.size

        packets: list[bytes] = []
        if self._out_len >= self.frame_samples:
            merged = np.concatenate(self._out_buf)
            full = (merged.size // self.frame_samples) * self.frame_samples
            for off in range(0, full, self.frame_samples):
                packets.append(merged[off : off + self.frame_samples].tobytes())
            rem = merged[full:]
            if rem.size > 0:
                self._out_buf = [rem]
                self._out_len = rem.size
            else:
                self._out_buf = []
                self._out_len = 0
        return packets


class BoundedJitterBuffer:
    """Bounded FIFO jitter buffer for 20 ms PCM packets (prevents unbounded lag)."""

    def __init__(self, max_packets: int = 25) -> None:
        self._q: deque[bytes] = deque(maxlen=max(2, max_packets))
        self.dropped = 0

    def push(self, pkt: bytes) -> None:
        if len(self._q) == self._q.maxlen:
            self.dropped += 1
        self._q.append(pkt)

    def pop(self) -> bytes | None:
        return self._q.popleft() if self._q else None

    def clear(self) -> None:
        self._q.clear()

    def __len__(self) -> int:
        return len(self._q)


def is_speech_frame(pcm_bytes: bytes, rms_threshold: float = 180.0) -> bool:
    """Lightweight energy VAD on a 16-bit PCM frame."""
    if not pcm_bytes:
        return False
    arr = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    if arr.size == 0:
        return False
    rms = float(np.sqrt(np.mean(arr * arr)))
    return rms >= rms_threshold
