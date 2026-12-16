"""Speech-to-text with faster-whisper."""

import re

import numpy as np
from faster_whisper import WhisperModel

# Whisper likes to "hear" these in noise or silence.
_HALLUCINATIONS = re.compile(
    r"^(thank you\.?|thanks for watching!?|you|bye\.?|\.+|subtitles by.*)$", re.I
)


class STT:
    def __init__(self, model: str, device: str, compute_type: str, language: str | None):
        self.model = WhisperModel(model, device=device, compute_type=compute_type)
        self.language = language or None

    def transcribe(self, audio: np.ndarray) -> str:
        if len(audio) < 16_000 * 0.3:  # <300 ms: almost always a click or breath
            return ""
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=1,  # greedy decoding: much faster, tiny accuracy cost
            vad_filter=False,  # we already segmented with Silero
            condition_on_previous_text=False,
            no_speech_threshold=0.6,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        if _HALLUCINATIONS.match(text):
            return ""
        return text
