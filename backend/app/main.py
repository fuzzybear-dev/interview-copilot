import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .audio.speaker import SpeakerFilter
from .audio.stt import STT
from .config import get_settings
from .llm import LLM
from .retrieval import ProfileIndex
from .session import Deps, Session

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("copilot")

deps: Deps | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global deps
    s = get_settings()
    log.info("Loading Whisper '%s'...", s.whisper_model)
    stt = STT(s.whisper_model, s.whisper_device, s.whisper_compute_type, s.whisper_language)
    index = ProfileIndex.load(s.profile_path, s.embed_model)
    if index is None:
        log.warning("No profile at %s — run scripts/build_profile.py", s.profile_path)
    deps = Deps(
        settings=s,
        stt=stt,
        llm=LLM(s.llm_base_url, s.llm_api_key, s.llm_reasoning_effort),
        speaker=SpeakerFilter(s.speaker_threshold),
        index=index,
    )
    log.info("Ready. answer=%s classifier=%s", s.answer_model, s.classifier_model)
    yield


app = FastAPI(title="Interview Copilot", lifespan=lifespan)
ALLOWED_ORIGINS = [o.strip() for o in get_settings().allowed_origins.split(",") if o.strip()]
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_methods=["GET", "POST"], allow_headers=["*"])


@app.get("/api/health")
async def health():
    s = deps.settings
    return {
        "ok": True,
        "profile_loaded": deps.index is not None,
        "candidate": deps.index.profile.get("candidate", {}).get("name") if deps.index else None,
        "role": deps.index.role if deps.index else None,
        "answer_model": s.answer_model,
        "classifier_model": s.classifier_model,
        "whisper_model": s.whisper_model,
        "speaker_filter": deps.speaker.available,
        "enrolled": deps.speaker.enrolled,
    }


@app.post("/api/profile/reload")
async def reload_profile():
    deps.index = ProfileIndex.load(deps.settings.profile_path, deps.settings.embed_model)
    return {"profile_loaded": deps.index is not None}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    # Browsers don't apply CORS to WebSockets, so any page you visit could otherwise connect.
    origin = ws.headers.get("origin")
    if origin and origin not in ALLOWED_ORIGINS:
        log.warning("Rejected WebSocket from origin %s", origin)
        await ws.close(code=1008)
        return
    await ws.accept()
    session = Session(ws, deps)
    await session.send(type="status", connected=True, profile_loaded=deps.index is not None,
                       enrolled=deps.speaker.enrolled)
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("bytes"):
                await session.on_audio(msg["bytes"])
            elif msg.get("text"):
                await session.on_control(json.loads(msg["text"]))
    except WebSocketDisconnect:
        pass
    finally:
        await session.close()
