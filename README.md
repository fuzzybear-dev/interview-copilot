# Interview Copilot

A real-time interview copilot and mock-interview trainer. It detects when a question has been asked and streams answer cues grounded in **your** resume and the job description:

- **Behavioral**: your best-matching STAR story, an opener line, and how it ties to the role
- **Coding**: clarifying questions, approach, complexity, edge cases, then code
- **System design**: clarify → requirements → estimates → components → deep dive → trade-offs
- **Mock mode**: the app asks you a question out loud, you answer, and it scores your answer and suggests a stronger version

![Interview Copilot: live transcript on the left, a streamed answer card for a technical question on the right](docs/screenshot.png)

```mermaid
flowchart LR
  Mic[Browser mic<br/>AudioWorklet 16 kHz PCM] -- WebSocket binary --> VAD[Silero VAD<br/>utterance segmentation]
  VAD --> STT[faster-whisper]
  STT --> SPK{Speaker filter<br/>voice enrollment}
  SPK -- me --> T[(transcript)]
  SPK -- interviewer --> CLS[Classifier LLM<br/>question? category?]
  CLS -- yes --> RAG[Retrieve STAR stories<br/>+ JD mapping]
  RAG --> LLM[Answer LLM<br/>per-category prompt]
  LLM -- streamed tokens --> UI[Next.js app<br/>answer cards + latency]
  Prep[scripts/build_profile.py<br/>resume + JD] --> Profile[(profile.json)] --> RAG
```

## Quick start

### 1. Python 3.10+ and Ollama

macOS ships Python 3.9, which is too old, and has no `python` command. Install a newer Python and Ollama with Homebrew:

```bash
brew install python@3.12 ollama
brew services start ollama          # runs the Ollama server in the background
ollama pull qwen3:8b && ollama pull qwen3:4b
```

The models run locally on your machine. The backend talks to Ollama at `http://localhost:11434/v1`, which accepts OpenAI-style requests, so no data leaves your computer.

### 2. Backend

```bash
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
pip install --no-deps resemblyzer   # voice enrollment; see the note in requirements.txt
cp .env.example .env

# Try the demo profile first (fictional candidate)
cp data/profile.sample.json data/profile.json

uvicorn app.main:app --port 8000
```

On first start, the Whisper, Silero and embedding models download automatically. Check it's up with `curl localhost:8000/api/health`.

The backend doesn't reload on code or `.env` changes: press Ctrl+C and run uvicorn again.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev          # open http://localhost:3000
```

### 4. Your own profile

```bash
cd backend
python -m scripts.build_profile --resume path/to/resume.pdf --jd path/to/jd.txt
curl -X POST localhost:8000/api/profile/reload
```

Open `data/profile.json` and edit it by hand. The stories in it are the only facts the copilot will use. The script also lists **gaps**: JD requirements your resume doesn't cover. Those are the questions to prepare for.

## Using it

1. Open http://localhost:3000 and click **Start mic**. The mic has to hear the interviewer, so use your computer's speakers rather than headphones, at a moderate volume in a quiet room.
2. Click **Enroll my voice** and read the on-screen script for 20 seconds (at least 5 s of speech is needed). Your own speech is then labelled "You" and never triggers answers. Enrollment is kept in memory only, so redo it after restarting the backend.
3. **Mock interview** mode: pick a category, click **Ask me**, answer out loud, then click **Done → feedback**.

## Latency budget

Each answer card shows `STT · Classify · LLM TTFT · Speech end → first token`. Target: **under 1.5 s** to the first bullet.

| Knob | Where | Effect |
|---|---|---|
| `MIN_SILENCE_MS` (700) | `.env` | Lower = snappier, but long questions may split in two |
| `WHISPER_MODEL` | `.env` | `base` ≈ 2–3× faster than `small`; `small` handles accents better |
| `CLASSIFIER_MODEL` | `.env` | Use the smallest model that classifies reliably (it returns about 30 tokens) |
| `ANSWER_MODEL` | `.env` | MoE models (e.g. Qwen 30B/35B-A3B) give big-model quality at small-model speed |
| `SPEAKER_THRESHOLD` (0.75) | `.env` | Lower it if your speech shows as "Interviewer"; raise it if the interviewer shows as "You" |
| GPU | `WHISPER_DEVICE=cuda` | Speech-to-text drops from ~400 ms to ~60 ms |

The first answer after a pause is slower because Ollama unloads idle models after about 5 minutes and has to load them again.

Qwen3 "thinking" is switched off with `LLM_REASONING_EFFORT=none` (recent Ollama versions ignore the `/no_think` tag). Any `<think>` blocks that still appear are stripped from the stream.

### Using a cloud model instead

Any OpenAI-compatible endpoint works. Set these in `backend/.env` and restart the backend:

```
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
ANSWER_MODEL=gpt-4.1-mini
CLASSIFIER_MODEL=gpt-4.1-nano
LLM_REASONING_EFFORT=          # empty: most non-reasoning models reject this parameter
```

Cloud models are usually faster and better at coding and system-design answers, but your profile and the transcript are sent to that provider.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `zsh: command not found: python` | Use `python3.12` to create the venv (see step 1); inside the activated venv, `python` works. |
| `could not connect to ollama server` | The Ollama server isn't running: `brew services start ollama`. |
| Transcript appears but no answers | The classifier got an empty reply because the model was "thinking". Make sure `LLM_REASONING_EFFORT=none` is in `.env`, then restart the backend. |
| Answers invent stories | No profile is loaded (`"profile_loaded": false` in `/api/health`). Create `data/profile.json` and call `/api/profile/reload`. |
| **Enroll my voice** does nothing / `"speaker_filter": false` | `resemblyzer` failed to import, usually `No module named 'pkg_resources'`: the original `webrtcvad` got installed. In the venv run `pip uninstall -y webrtcvad && pip install --force-reinstall webrtcvad-wheels`, then restart the backend. |

## Project layout

```
backend/
  app/
    main.py            FastAPI app, /ws endpoint, /api/health, /api/profile/reload
    session.py         per-connection orchestrator (queue → STT → speaker → classify → answer)
    audio/vad.py       Silero VAD → utterances (with pre-roll so first words aren't clipped)
    audio/stt.py       faster-whisper + hallucination filter
    audio/speaker.py   voice enrollment ("is this me?") via resemblyzer
    classifier.py      question detection + category
    retrieval.py       embeds profile, top-k stories/projects/JD evidence per question
    prompts.py         every prompt in one file — tune here
    llm.py             OpenAI-compatible client, streaming, <think> filter, robust JSON parsing
  scripts/build_profile.py   resume + JD → profile.json
  data/                      sample resume, JD, and prebuilt sample profile
frontend/
  public/pcm-worklet.js      mic → 16 kHz PCM16 frames (audio thread)
  lib/useCopilot.ts          WebSocket + mic + state
  app/page.tsx               UI: transcript, detection, answer cards, mock mode
```

## WebSocket protocol

Client → server: binary PCM16 frames, plus JSON control messages:
`mode`, `pause`, `resume`, `reset`, `enroll_start`, `enroll_stop`, `enroll_clear`, `mock_next {category}`, `mock_submit`.

Server → client: `status`, `transcript {speaker,text,stt_ms}`, `classification`, `answer_start/delta/done {metrics}`, `enrolled`, `mock_question`, `error`.

## Ideas for next steps

- Streaming STT (Nemotron Speech Streaming / Parakeet) to start classifying before the interviewer finishes
- Session history and a post-session report (questions asked, answer quality over time)
- Diarization with pyannote on a GPU box for multi-interviewer panels
- Hindi / Hinglish support: set `WHISPER_LANGUAGE=` (auto) and use a multilingual answer model

## License

[MIT](LICENSE)
