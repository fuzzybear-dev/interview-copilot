"""Decides whether the interviewer just asked something, and what kind of question it is."""

import logging
from dataclasses import dataclass

from .llm import LLM
from .prompts import CLASSIFIER_SYSTEM, NO_THINK

log = logging.getLogger(__name__)
CATEGORIES = {"behavioral", "coding", "system_design", "technical", "other"}


@dataclass
class Classification:
    is_question: bool
    category: str
    question: str


def quick_reject(text: str) -> bool:
    """Cheap filter so we don't spend an LLM call on "okay", "mm-hmm", "great"."""
    return len(text.split()) < 4


async def classify(llm: LLM, model: str, recent: list[str]) -> Classification:
    lines = "\n".join(f"{i + 1}. {u}" for i, u in enumerate(recent))
    try:
        data = await llm.json(
            model,
            [
                {"role": "system", "content": CLASSIFIER_SYSTEM},
                {"role": "user", "content": f"Interviewer utterances:\n{lines}{NO_THINK}"},
            ],
            max_tokens=200,
        )
    except Exception as e:  # never let a bad classifier reply kill the session
        log.warning("classifier failed: %s", e)
        return Classification(False, "other", recent[-1])

    category = str(data.get("category", "other")).lower().replace(" ", "_").replace("-", "_")
    if category not in CATEGORIES:
        category = "other"
    return Classification(
        is_question=bool(data.get("is_question")),
        category=category,
        question=str(data.get("question") or recent[-1]).strip(),
    )
