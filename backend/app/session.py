"""One WebSocket connection = one Session.

audio frames -> VAD segments -> (queue) -> STT -> speaker label -> classifier -> answer stream
"""

import asyncio
import json
import logging
import time
import uuid
from collections import deque
from dataclasses import dataclass

import numpy as np
from fastapi import WebSocket

from .audio.speaker import SpeakerFilter
from .audio.stt import STT
from .audio.vad import Segmenter
from .classifier import classify, quick_reject
from .config import Settings
from .llm import LLM
from .prompts import (
    ANSWER_SYSTEM,
    ANSWER_USER,
    MOCK_FEEDBACK_SYSTEM,
    MOCK_FEEDBACK_USER,
    MOCK_QUESTION_SYSTEM,
    MOCK_QUESTION_USER,
    NO_THINK,
)
from .retrieval import ProfileIndex

log = logging.getLogger(__name__)


@dataclass
class Deps:
    settings: Settings
    stt: STT
    llm: LLM
    speaker: SpeakerFilter
    index: ProfileIndex | None


def ms(t0: float, t1: float | None = None) -> int:
    return int(((t1 or time.perf_counter()) - t0) * 1000)


class Session:
    def __init__(self, ws: WebSocket, deps: Deps):
        self.ws = ws
        self.d = deps
        self.segmenter = Segmenter(min_silence_ms=deps.settings.min_silence_ms)
        self.queue: asyncio.Queue[tuple[np.ndarray, float]] = asyncio.Queue()
        self.send_lock = asyncio.Lock()

        self.mode = "copilot"  # or "mock"
        self.paused = False
        self.recent: deque[str] = deque(maxlen=4)  # recent interviewer utterances
        self.last_question: str | None = None
        self.answer_task: asyncio.Task | None = None

        self.enrolling = False
        self.enroll_buf: list[np.ndarray] = []

        self.mock_question: str | None = None
        self.mock_category = "behavioral"
        self.mock_answer: list[str] = []
        self.mock_asked: list[str] = []

        self.worker = asyncio.create_task(self._worker())

    # ------------------------------------------------------------------ io
    async def send(self, **msg) -> None:
        async with self.send_lock:
            await self.ws.send_text(json.dumps(msg))

    async def close(self) -> None:
        self.worker.cancel()
        if self.answer_task:
            self.answer_task.cancel()

    # --------------------------------------------------------------- input
    async def on_audio(self, data: bytes) -> None:
        if self.paused:
            return
        for seg in self.segmenter.feed(data):
            if self.enrolling:
                self.enroll_buf.append(seg)
            else:
                # timestamp = moment the speaker stopped talking (latency starts here)
                await self.queue.put((seg, time.perf_counter()))

    async def on_control(self, msg: dict) -> None:
        t = msg.get("type")
        if t == "mode":
            self.mode = msg.get("mode", "copilot")
            await self.send(type="status", mode=self.mode)
        elif t == "pause":
            self.paused = True
            self.segmenter.reset()
        elif t == "resume":
            self.paused = False
        elif t == "reset":
            self.recent.clear()
            self.last_question = None
        elif t == "enroll_start":
            self.enrolling, self.enroll_buf = True, []
            await self.send(type="status", enrolling=True)
        elif t == "enroll_stop":
            await self._finish_enroll()
        elif t == "enroll_clear":
            self.d.speaker.clear()
            await self.send(type="enrolled", ok=True, enrolled=False)
        elif t == "mock_next":
            await self._mock_next(msg.get("category", "behavioral"))
        elif t == "mock_submit":
            await self._mock_submit()

    # -------------------------------------------------------------- worker
    async def _worker(self) -> None:
        while True:
            seg, t_end = await self.queue.get()
            try:
                await self._process(seg, t_end)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.exception("segment failed")
                await self.send(type="error", message=str(e))

    async def _process(self, seg: np.ndarray, t_end: float) -> None:
        t0 = time.perf_counter()
        text = await asyncio.to_thread(self.d.stt.transcribe, seg)
        stt_ms = ms(t0)
        if not text:
            return

        speaker, score = "interviewer", None
        if self.mode == "mock":
            speaker = "me"
        elif self.d.speaker.enrolled:
            is_me, score = await asyncio.to_thread(self.d.speaker.is_me, seg)
            speaker = "me" if is_me else "interviewer"

        await self.send(
            type="transcript", speaker=speaker, text=text, stt_ms=stt_ms,
            similarity=None if score is None else round(score, 3),
        )

        if self.mode == "mock":
            self.mock_answer.append(text)
            return
        if speaker == "me":
            return

        self.recent.append(text)
        if quick_reject(text):
            return

        t1 = time.perf_counter()
        c = await classify(self.d.llm, self.d.settings.classifier_model, list(self.recent))
        cls_ms = ms(t1)
        await self.send(
            type="classification", is_question=c.is_question, category=c.category,
            question=c.question, classify_ms=cls_ms,
        )
        if not c.is_question:
            return

        # A new question supersedes any answer still streaming.
        if self.answer_task and not self.answer_task.done():
            self.answer_task.cancel()
        self.recent.clear()
        self.answer_task = asyncio.create_task(
            self._answer(c.category, c.question, t_end, {"stt_ms": stt_ms, "classify_ms": cls_ms})
        )

    # -------------------------------------------------------------- answer
    async def _stream_card(self, category: str, question: str, messages: list[dict],
                           t_start: float, metrics: dict, model: str) -> None:
        card_id = uuid.uuid4().hex[:8]
        await self.send(type="answer_start", id=card_id, category=category, question=question)
        t_llm = time.perf_counter()
        first = None
        try:
            async for delta in self.d.llm.stream(model, messages):
                if first is None:
                    first = time.perf_counter()
                await self.send(type="answer_delta", id=card_id, delta=delta)
        except asyncio.CancelledError:
            await self.send(type="answer_done", id=card_id, cancelled=True, metrics=metrics)
            raise
        metrics.update(
            ttft_ms=ms(t_llm, first) if first else None,
            first_bullet_ms=ms(t_start, first) if first else None,  # speech end -> first token
            total_ms=ms(t_start),
        )
        await self.send(type="answer_done", id=card_id, metrics=metrics)

    async def _answer(self, category: str, question: str, t_end: float, metrics: dict) -> None:
        idx = self.d.index
        if idx is None:
            context, role, language = "(no profile loaded — run scripts/build_profile.py)", "(unknown)", "python"
        else:
            context, role, language = idx.context_for(question), idx.role, idx.language

        followup = f'PREVIOUS QUESTION (may be a follow-up): "{self.last_question}"\n\n' if self.last_question else ""
        self.last_question = question

        messages = [
            {"role": "system", "content": ANSWER_SYSTEM.get(category, ANSWER_SYSTEM["other"])},
            {"role": "user", "content": ANSWER_USER.format(
                context=context, role=role, followup=followup, category=category,
                question=question, language=language) + NO_THINK},
        ]
        await self._stream_card(category, question, messages, t_end, metrics, self.d.settings.answer_model)

    # ---------------------------------------------------------- enrollment
    async def _finish_enroll(self) -> None:
        self.enrolling = False
        tail = self.segmenter.flush()
        if tail is not None:
            self.enroll_buf.append(tail)
        if not self.enroll_buf:
            await self.send(type="enrolled", ok=False, error="No speech captured")
            return
        audio = np.concatenate(self.enroll_buf)
        self.enroll_buf = []
        try:
            secs = await asyncio.to_thread(self.d.speaker.enroll, audio)
            await self.send(type="enrolled", ok=True, enrolled=True, seconds=round(secs, 1))
        except Exception as e:
            await self.send(type="enrolled", ok=False, error=str(e))

    # ---------------------------------------------------------------- mock
    async def _mock_next(self, category: str) -> None:
        idx = self.d.index
        role = idx.role if idx else "Software engineer"
        must = ", ".join(idx.profile.get("jd", {}).get("must_haves", [])) if idx else ""
        q = await self.d.llm.complete(
            self.d.settings.answer_model,
            [
                {"role": "system", "content": MOCK_QUESTION_SYSTEM.format(category=category.replace("_", " "))},
                {"role": "user", "content": MOCK_QUESTION_USER.format(
                    role=role, must_haves=must, asked=" | ".join(self.mock_asked[-8:]) or "none") + NO_THINK},
            ],
            temperature=0.8, max_tokens=150,
        )
        q = q.strip().strip('"')
        self.mock_question, self.mock_category, self.mock_answer = q, category, []
        self.mock_asked.append(q)
        await self.send(type="mock_question", category=category, question=q)

    async def _mock_submit(self) -> None:
        tail = self.segmenter.flush()  # include the last sentence even if no pause yet
        if tail is not None:
            text = await asyncio.to_thread(self.d.stt.transcribe, tail)
            if text:
                self.mock_answer.append(text)
                await self.send(type="transcript", speaker="me", text=text)

        if not self.mock_question:
            await self.send(type="error", message="Ask for a question first")
            return
        answer = " ".join(self.mock_answer).strip() or "(no answer captured)"
        idx = self.d.index
        context = idx.context_for(self.mock_question) if idx else "(no profile loaded)"
        messages = [
            {"role": "system", "content": MOCK_FEEDBACK_SYSTEM},
            {"role": "user", "content": MOCK_FEEDBACK_USER.format(
                context=context, category=self.mock_category, question=self.mock_question,
                answer=answer) + NO_THINK},
        ]
        if self.answer_task and not self.answer_task.done():
            self.answer_task.cancel()
        self.answer_task = asyncio.create_task(
            self._stream_card("feedback", self.mock_question, messages, time.perf_counter(), {},
                              self.d.settings.answer_model)
        )
