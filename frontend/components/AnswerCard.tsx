"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Card } from "@/lib/useCopilot";

const LABEL: Record<string, string> = {
  behavioral: "Behavioral",
  coding: "Coding",
  system_design: "System design",
  technical: "Technical",
  other: "General",
  feedback: "Mock feedback",
};

function fmt(v: number | null | undefined) {
  return v == null ? "–" : v >= 1000 ? `${(v / 1000).toFixed(2)}s` : `${v}ms`;
}

export function AnswerCard({ card, latest }: { card: Card; latest: boolean }) {
  const m = card.metrics;
  return (
    <article className={`card ${latest ? "latest" : ""} cat-${card.category}`}>
      <header>
        <span className="pill">{LABEL[card.category] ?? card.category}</span>
        {!card.done && <span className="live">● streaming</span>}
        {card.cancelled && <span className="muted">superseded</span>}
      </header>
      <h3>{card.question}</h3>
      <div className="md">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{card.text || "…"}</ReactMarkdown>
      </div>
      {m && card.category !== "feedback" && (
        <footer className="metrics">
          <span>STT {fmt(m.stt_ms)}</span>
          <span>Classify {fmt(m.classify_ms)}</span>
          <span>LLM TTFT {fmt(m.ttft_ms)}</span>
          <span className="strong">Speech end → first token {fmt(m.first_bullet_ms)}</span>
          <span>Total {fmt(m.total_ms)}</span>
        </footer>
      )}
    </article>
  );
}
