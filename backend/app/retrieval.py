"""Embeds the candidate profile once, then retrieves the most relevant stories/projects per question."""

import json
from pathlib import Path

import numpy as np


class ProfileIndex:
    def __init__(self, profile: dict, embed_model: str):
        from sentence_transformers import SentenceTransformer

        self.profile = profile
        self.items: list[tuple[str, str]] = []  # (kind, rendered text)

        for s in profile.get("stories", []):
            self.items.append(
                (
                    "story",
                    f"STORY: {s.get('title', '')} [{', '.join(s.get('competencies', []))}]\n"
                    f"S: {s.get('situation', '')}\nT: {s.get('task', '')}\n"
                    f"A: {s.get('action', '')}\nR: {s.get('result', '')} "
                    f"Metrics: {', '.join(map(str, s.get('metrics', [])))}",
                )
            )
        for p in profile.get("projects", []):
            self.items.append(
                (
                    "project",
                    f"PROJECT: {p.get('name', '')} ({p.get('role', '')}) "
                    f"stack: {', '.join(p.get('stack', []))}. Impact: {p.get('impact', '')}",
                )
            )
        for r in profile.get("requirement_map", []):
            gap = " (GAP: no direct evidence)" if r.get("gap") else ""
            self.items.append(
                ("requirement", f"JD NEEDS: {r.get('requirement', '')} -> EVIDENCE: {r.get('evidence', '')}{gap}")
            )

        self.model = SentenceTransformer(embed_model)
        texts = [t for _, t in self.items] or [""]
        self.emb = self.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)

    @classmethod
    def load(cls, path: str, embed_model: str) -> "ProfileIndex | None":
        p = Path(path)
        if not p.exists():
            return None
        return cls(json.loads(p.read_text()), embed_model)

    def search(self, query: str, k: int = 4) -> list[str]:
        if not self.items:
            return []
        q = self.model.encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]
        scores = self.emb @ q
        return [self.items[i][1] for i in np.argsort(-scores)[:k]]

    # ---- fixed context that goes into every prompt ----
    @property
    def header(self) -> str:
        c = self.profile.get("candidate", {})
        return (
            f"{c.get('name', 'Candidate')} — {c.get('headline', '')} "
            f"({c.get('years_experience', '?')} yrs). Skills: {', '.join(c.get('core_skills', []))}\n"
            f"{self.profile.get('summary', '')}"
        )

    @property
    def role(self) -> str:
        jd = self.profile.get("jd", {})
        return f"{jd.get('title', '')} at {jd.get('company', '')}. Must-haves: {', '.join(jd.get('must_haves', []))}"

    @property
    def language(self) -> str:
        return self.profile.get("preferred_language", "python")

    def context_for(self, query: str, k: int = 4) -> str:
        return self.header + "\n\nRELEVANT:\n" + "\n\n".join(self.search(query, k))
