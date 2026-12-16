"""Optional 'is this me talking?' filter based on voice enrollment.

One mic hears both the interviewer (through the laptop speaker) and you.
Enroll ~20 s of your voice; segments similar to it are labelled "me".
Without enrollment everything is treated as the interviewer and the
question classifier does the filtering.
"""

import logging

import numpy as np

log = logging.getLogger(__name__)
MIN_SECONDS = 1.0  # embeddings of very short clips are unreliable


class SpeakerFilter:
    def __init__(self, threshold: float):
        self.threshold = threshold
        self._encoder = None
        self._ref: np.ndarray | None = None
        self.available = True
        try:
            import resemblyzer  # noqa: F401
        except ImportError:
            self.available = False
            log.warning("resemblyzer not installed: voice enrollment disabled")

    @property
    def enrolled(self) -> bool:
        return self._ref is not None

    def _embed(self, audio: np.ndarray) -> np.ndarray:
        from resemblyzer import VoiceEncoder, preprocess_wav

        if self._encoder is None:
            self._encoder = VoiceEncoder(verbose=False)
        wav = preprocess_wav(audio.astype(np.float32), source_sr=16_000)
        return self._encoder.embed_utterance(wav)  # L2-normalised

    def enroll(self, audio: np.ndarray) -> float:
        """Store a reference embedding. Returns seconds of audio used."""
        if not self.available:
            raise RuntimeError("Install resemblyzer to use voice enrollment")
        seconds = len(audio) / 16_000
        if seconds < 5:
            raise ValueError(f"Need at least 5 s of speech, got {seconds:.1f} s")
        self._ref = self._embed(audio)
        return seconds

    def clear(self) -> None:
        self._ref = None

    def score(self, audio: np.ndarray) -> float | None:
        if self._ref is None or len(audio) < MIN_SECONDS * 16_000:
            return None
        return float(np.dot(self._embed(audio), self._ref))

    def is_me(self, audio: np.ndarray) -> tuple[bool, float | None]:
        s = self.score(audio)
        return (s is not None and s >= self.threshold), s
