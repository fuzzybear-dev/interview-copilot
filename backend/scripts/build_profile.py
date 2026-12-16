"""One-time prep: resume + job description -> data/profile.json

    python -m scripts.build_profile --resume data/sample_resume.md --jd data/sample_jd.md

Use your strongest model here (PROFILE_MODEL or --model); it only runs once.
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.llm import LLM  # noqa: E402
from app.prompts import NO_THINK, PROFILE_SYSTEM, PROFILE_USER  # noqa: E402


def read_text(path: str) -> str:
    p = Path(path)
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(p).pages)
    return p.read_text(encoding="utf-8")


def validate(profile: dict) -> list[str]:
    problems = []
    if len(profile.get("stories", [])) < 5:
        problems.append("fewer than 5 STAR stories — add more detail to the resume")
    for key in ("candidate", "jd", "requirement_map"):
        if not profile.get(key):
            problems.append(f"missing '{key}'")
    return problems


async def main() -> None:
    s = get_settings()
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", required=True, help=".pdf, .md or .txt")
    ap.add_argument("--jd", required=True, help=".pdf, .md or .txt")
    ap.add_argument("--out", default=s.profile_path)
    ap.add_argument("--model", default=s.profile_model)
    args = ap.parse_args()

    resume, jd = read_text(args.resume), read_text(args.jd)
    llm = LLM(s.llm_base_url, s.llm_api_key, s.llm_reasoning_effort)
    print(f"Building profile with {args.model} ...")
    profile = await llm.json(
        args.model,
        [
            {"role": "system", "content": PROFILE_SYSTEM},
            {"role": "user", "content": PROFILE_USER.format(resume=resume, jd=jd) + NO_THINK},
        ],
        max_tokens=6000,
        temperature=0.2,
    )

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(profile, indent=2, ensure_ascii=False))
    print(f"Saved {out}: {len(profile.get('stories', []))} stories, "
          f"{len(profile.get('projects', []))} projects, "
          f"{len(profile.get('requirement_map', []))} JD requirements mapped")
    for p in validate(profile):
        print("  ⚠", p)
    gaps = [r["requirement"] for r in profile.get("requirement_map", []) if r.get("gap")]
    if gaps:
        print("  Gaps to prepare for:", "; ".join(gaps))
    print("Review/edit the JSON by hand — it's the single source of truth for answers.")


if __name__ == "__main__":
    asyncio.run(main())
