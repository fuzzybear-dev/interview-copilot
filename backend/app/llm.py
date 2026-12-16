"""Thin wrapper over any OpenAI-compatible endpoint (Ollama, vLLM, OpenAI, OpenRouter...)."""

import json
import re
from collections.abc import AsyncIterator

from openai import AsyncOpenAI


class ThinkFilter:
    """Removes <think>...</think> blocks from a token stream (Qwen3, DeepSeek-R1 style),
    even when the tags are split across chunks."""

    OPEN, CLOSE = "<think>", "</think>"

    def __init__(self) -> None:
        self.buf = ""
        self.in_think = False

    def feed(self, text: str) -> str:
        self.buf += text
        out = []
        while True:
            if self.in_think:
                i = self.buf.find(self.CLOSE)
                if i == -1:
                    # keep only a tail that might be the start of </think>
                    self.buf = self.buf[-(len(self.CLOSE) - 1):]
                    break
                self.buf = self.buf[i + len(self.CLOSE):]
                self.in_think = False
            else:
                i = self.buf.find(self.OPEN)
                if i == -1:
                    safe = len(self.buf) - (len(self.OPEN) - 1)
                    if safe > 0:
                        out.append(self.buf[:safe])
                        self.buf = self.buf[safe:]
                    break
                out.append(self.buf[:i])
                self.buf = self.buf[i + len(self.OPEN):]
                self.in_think = True
        return "".join(out)

    def flush(self) -> str:
        rest = "" if self.in_think else self.buf
        self.buf = ""
        return rest


def strip_think(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


def parse_json(text: str) -> dict:
    """Parse the first JSON object in a model reply (tolerates code fences / chatter)."""
    text = strip_think(text)
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


class LLM:
    def __init__(self, base_url: str, api_key: str, reasoning_effort: str = "none"):
        self.client = AsyncOpenAI(base_url=base_url, api_key=api_key)
        # "none" turns off Qwen3-style thinking on Ollama (the /no_think tag is ignored there).
        # Leave empty for models/servers that reject the parameter.
        self.extra = {"reasoning_effort": reasoning_effort} if reasoning_effort else {}

    async def stream(
        self, model: str, messages: list[dict], temperature: float = 0.3, max_tokens: int = 900
    ) -> AsyncIterator[str]:
        resp = await self.client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True,
            **self.extra,
        )
        f = ThinkFilter()
        async for chunk in resp:
            if not chunk.choices:
                continue
            out = f.feed(chunk.choices[0].delta.content or "")
            if out:
                yield out
        tail = f.flush()
        if tail:
            yield tail

    async def complete(
        self, model: str, messages: list[dict], temperature: float = 0.2, max_tokens: int = 800
    ) -> str:
        resp = await self.client.chat.completions.create(
            model=model, messages=messages, temperature=temperature, max_tokens=max_tokens, **self.extra
        )
        return strip_think(resp.choices[0].message.content or "")

    async def json(
        self, model: str, messages: list[dict], max_tokens: int = 400, temperature: float = 0.0
    ) -> dict:
        kwargs = dict(model=model, messages=messages, temperature=temperature, max_tokens=max_tokens, **self.extra)
        try:
            resp = await self.client.chat.completions.create(
                **kwargs, response_format={"type": "json_object"}
            )
        except Exception:  # some servers don't support response_format
            resp = await self.client.chat.completions.create(**kwargs)
        return parse_json(resp.choices[0].message.content or "")
