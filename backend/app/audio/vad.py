"""Turns a stream of 16 kHz PCM16 frames into complete utterances using Silero VAD."""

from collections import deque

import numpy as np
import torch
from silero_vad import VADIterator, load_silero_vad

SAMPLE_RATE = 16_000
CHUNK = 512  # Silero v5 expects 512-sample (32 ms) windows at 16 kHz
PRE_ROLL_CHUNKS = 10  # ~320 ms kept before speech start so first words aren't clipped
MAX_SEGMENT_S = 30  # force-flush very long monologues


class Segmenter:
    def __init__(self, min_silence_ms: int = 700, speech_pad_ms: int = 150):
        # Silero is stateful, so each connection gets its own (tiny) model instance.
        self._model = load_silero_vad()
        self._it = VADIterator(
            self._model,
            sampling_rate=SAMPLE_RATE,
            min_silence_duration_ms=min_silence_ms,
            speech_pad_ms=speech_pad_ms,
        )
        self._buf = np.zeros(0, dtype=np.float32)
        self._pre: deque[np.ndarray] = deque(maxlen=PRE_ROLL_CHUNKS)
        self._seg: list[np.ndarray] = []
        self.active = False

    def feed(self, pcm16: bytes) -> list[np.ndarray]:
        """Feed raw little-endian int16 mono audio. Returns any utterances that just ended."""
        x = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
        self._buf = np.concatenate([self._buf, x])
        done: list[np.ndarray] = []

        while len(self._buf) >= CHUNK:
            chunk, self._buf = self._buf[:CHUNK], self._buf[CHUNK:]
            event = self._it(torch.from_numpy(chunk))

            if event and "start" in event and not self.active:
                self.active = True
                self._seg = list(self._pre)
                self._pre.clear()

            if self.active:
                self._seg.append(chunk)
            else:
                self._pre.append(chunk)

            too_long = self.active and len(self._seg) * CHUNK > MAX_SEGMENT_S * SAMPLE_RATE
            if self.active and ((event and "end" in event) or too_long):
                done.append(np.concatenate(self._seg))
                self._seg = []
                self.active = False

        return done

    def flush(self) -> np.ndarray | None:
        """Return whatever is in progress (used when enrollment stops mid-speech)."""
        seg = np.concatenate(self._seg) if self._seg else None
        self.reset()
        return seg

    def reset(self) -> None:
        self._it.reset_states()
        self._buf = np.zeros(0, dtype=np.float32)
        self._pre.clear()
        self._seg = []
        self.active = False
