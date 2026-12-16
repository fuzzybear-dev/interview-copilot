"use client";

import { useEffect, useRef, useState } from "react";
import { AnswerCard } from "@/components/AnswerCard";
import { useCopilot } from "@/lib/useCopilot";

const ENROLL_SCRIPT =
  "Read this aloud at your normal pace: I enjoy building systems that are simple to operate. " +
  "Last year I led a migration to an event-driven design, and the biggest lesson was to ship in small, " +
  "reversible steps. I like mentoring engineers and I care about clear trade-offs.";

export default function Home() {
  const c = useCopilot();
  const [mockCategory, setMockCategory] = useState("behavioral");
  const transcriptEnd = useRef<HTMLDivElement>(null);

  useEffect(() => {
    transcriptEnd.current?.scrollIntoView({ behavior: "smooth" });
  }, [c.lines]);

  return (
    <main>
      <header className="topbar">
        <h1>Interview Copilot</h1>
        <div className="badges">
          <span className={`badge ${c.connected ? "ok" : "bad"}`}>{c.connected ? "backend" : "offline"}</span>
          <span className={`badge ${c.profileLoaded ? "ok" : "warn"}`}>{c.profileLoaded ? "profile" : "no profile"}</span>
          <span className={`badge ${c.enrolled ? "ok" : ""}`}>{c.enrolled ? "voice enrolled" : "no voice id"}</span>
        </div>
        <div className="controls">
          <div className="seg">
            <button className={c.mode === "copilot" ? "on" : ""} onClick={() => c.setMode("copilot")}>Copilot</button>
            <button className={c.mode === "mock" ? "on" : ""} onClick={() => c.setMode("mock")}>Mock interview</button>
          </div>
          {c.listening ? (
            <button className="danger" onClick={c.stopMic}>■ Stop mic</button>
          ) : (
            <button className="primary" onClick={() => c.startMic().catch((e) => c.setNotice(String(e)))}>● Start mic</button>
          )}
          <button onClick={c.reset}>Clear</button>
        </div>
      </header>

      {c.notice && (
        <div className="notice" onClick={() => c.setNotice(null)}>{c.notice} <span className="muted">(tap to dismiss)</span></div>
      )}

      {c.enrolling && <div className="notice enroll">🎙 Recording 20 s of your voice. {ENROLL_SCRIPT}</div>}

      <div className="grid">
        <section className="panel side">
          <h2>Live transcript</h2>
          <div className="transcript">
            {c.lines.length === 0 && (
              <p className="muted">
                {c.mode === "copilot"
                  ? "Start the mic and place the device near the speaker. Interviewer questions will appear here."
                  : "Pick a category and tap “Ask me”. Answer out loud, then tap “Done”."}
              </p>
            )}
            {c.lines.map((l) => (
              <p key={l.id} className={`line ${l.speaker}`}>
                <b>{l.speaker === "me" ? "You" : "Interviewer"}</b> {l.text}
              </p>
            ))}
            <div ref={transcriptEnd} />
          </div>

          {c.detection && c.mode === "copilot" && (
            <div className={`detect ${c.detection.isQuestion ? "yes" : "no"}`}>
              {c.detection.isQuestion ? "Question detected" : "Not a question"} · {c.detection.category} ·{" "}
              {c.detection.classifyMs} ms
            </div>
          )}

          {c.mode === "mock" && (
            <div className="mock">
              <select value={mockCategory} onChange={(e) => setMockCategory(e.target.value)}>
                <option value="behavioral">Behavioral</option>
                <option value="technical">Technical</option>
                <option value="system_design">System design</option>
                <option value="coding">Coding (talk through it)</option>
              </select>
              <button className="primary" onClick={() => { c.startMic(); c.askMock(mockCategory); }}>Ask me</button>
              <button onClick={c.submitMock} disabled={!c.mockQuestion}>Done → feedback</button>
              {c.mockQuestion && (
                <p className="mockq" onClick={() => c.mockQuestion && c.speak(c.mockQuestion)}>
                  “{c.mockQuestion}” <span className="muted">(tap to repeat)</span>
                </p>
              )}
            </div>
          )}

          <div className="enroll-row">
            <button onClick={() => c.enroll(20)} disabled={c.enrolling}>Enroll my voice</button>
            {c.enrolled && <button onClick={c.clearEnroll}>Forget voice</button>}
          </div>
        </section>

        <section className="panel answers">
          {c.cards.length === 0 ? (
            <div className="empty">
              <p>Answer cues stream here.</p>
              <p className="muted">Behavioral → your best STAR story · Coding → approach + code · System design → checklist</p>
            </div>
          ) : (
            c.cards.map((card, i) => <AnswerCard key={card.id} card={card} latest={i === 0} />)
          )}
        </section>
      </div>
    </main>
  );
}
