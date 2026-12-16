"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export type Category = "behavioral" | "coding" | "system_design" | "technical" | "other" | "feedback";

export interface Line {
  id: number;
  speaker: "interviewer" | "me";
  text: string;
  sttMs?: number;
}

export interface Card {
  id: string;
  category: Category;
  question: string;
  text: string;
  done: boolean;
  cancelled?: boolean;
  metrics?: Record<string, number | null>;
}

export interface Detection {
  isQuestion: boolean;
  category: string;
  question: string;
  classifyMs: number;
}

function wsUrl(): string {
  if (process.env.NEXT_PUBLIC_BACKEND_WS) return process.env.NEXT_PUBLIC_BACKEND_WS;
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.hostname}:8000/ws`;
}

let lineId = 0;

export function useCopilot() {
  const wsRef = useRef<WebSocket | null>(null);
  const audioRef = useRef<{ ctx: AudioContext; stream: MediaStream } | null>(null);

  const [connected, setConnected] = useState(false);
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [enrolled, setEnrolled] = useState(false);
  const [listening, setListening] = useState(false);
  const [enrolling, setEnrolling] = useState(false);
  const [mode, setModeState] = useState<"copilot" | "mock">("copilot");
  const [lines, setLines] = useState<Line[]>([]);
  const [cards, setCards] = useState<Card[]>([]);
  const [detection, setDetection] = useState<Detection | null>(null);
  const [mockQuestion, setMockQuestion] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const send = useCallback((msg: object) => {
    const ws = wsRef.current;
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify(msg));
  }, []);

  // Speak with the browser's built-in TTS; pause the mic while speaking so we don't transcribe ourselves.
  const speak = useCallback(
    (text: string) => {
      if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
      const u = new SpeechSynthesisUtterance(text);
      u.rate = 1.02;
      u.onstart = () => send({ type: "pause" });
      u.onend = () => send({ type: "resume" });
      u.onerror = () => send({ type: "resume" });
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    },
    [send],
  );

  const onMessage = useCallback(
    (ev: MessageEvent) => {
      const m = JSON.parse(ev.data);
      switch (m.type) {
        case "status":
          if ("profile_loaded" in m) setProfileLoaded(m.profile_loaded);
          if ("enrolled" in m) setEnrolled(m.enrolled);
          break;
        case "transcript":
          setLines((l) => [...l.slice(-60), { id: ++lineId, speaker: m.speaker, text: m.text, sttMs: m.stt_ms }]);
          break;
        case "classification":
          setDetection({ isQuestion: m.is_question, category: m.category, question: m.question, classifyMs: m.classify_ms });
          break;
        case "answer_start":
          setCards((c) => [{ id: m.id, category: m.category, question: m.question, text: "", done: false }, ...c].slice(0, 20));
          break;
        case "answer_delta":
          setCards((c) => c.map((x) => (x.id === m.id ? { ...x, text: x.text + m.delta } : x)));
          break;
        case "answer_done":
          setCards((c) => c.map((x) => (x.id === m.id ? { ...x, done: true, cancelled: m.cancelled, metrics: m.metrics } : x)));
          break;
        case "enrolled":
          setEnrolling(false);
          if (m.ok) {
            setEnrolled(!!m.enrolled);
            setNotice(m.enrolled ? `Voice enrolled (${m.seconds}s). Your speech will be labelled "me".` : "Enrollment cleared.");
          } else setNotice(`Enrollment failed: ${m.error}`);
          break;
        case "mock_question":
          setMockQuestion(m.question);
          speak(m.question);
          break;
        case "error":
          setNotice(m.message);
          break;
      }
    },
    [speak],
  );

  // ---- WebSocket with auto-reconnect
  useEffect(() => {
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    const connect = () => {
      const ws = new WebSocket(wsUrl());
      ws.binaryType = "arraybuffer";
      ws.onopen = () => setConnected(true);
      ws.onmessage = onMessage;
      ws.onclose = () => {
        setConnected(false);
        if (!stop) timer = setTimeout(connect, 1500);
      };
      wsRef.current = ws;
    };
    connect();
    return () => {
      stop = true;
      clearTimeout(timer);
      wsRef.current?.close();
    };
  }, [onMessage]);

  // ---- Microphone
  const startMic = useCallback(async () => {
    if (audioRef.current) return;
    if (!navigator.mediaDevices?.getUserMedia) {
      setNotice("Mic needs HTTPS on a tablet. Run `npm run dev:https` or use a tunnel (see README).");
      return;
    }
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    let ctx: AudioContext;
    try {
      ctx = new AudioContext({ sampleRate: 16000 }); // browser does high-quality resampling
    } catch {
      ctx = new AudioContext(); // worklet resamples instead
    }
    await ctx.audioWorklet.addModule("/pcm-worklet.js");
    const src = ctx.createMediaStreamSource(stream);
    const node = new AudioWorkletNode(ctx, "pcm-worklet");
    node.port.onmessage = (e) => {
      const ws = wsRef.current;
      if (ws?.readyState === WebSocket.OPEN) ws.send(e.data as ArrayBuffer);
    };
    const mute = ctx.createGain();
    mute.gain.value = 0; // keep the graph pulled without playing the mic back
    src.connect(node).connect(mute).connect(ctx.destination);
    audioRef.current = { ctx, stream };
    setListening(true);
  }, []);

  const stopMic = useCallback(() => {
    const a = audioRef.current;
    if (!a) return;
    a.stream.getTracks().forEach((t) => t.stop());
    a.ctx.close();
    audioRef.current = null;
    setListening(false);
  }, []);

  useEffect(() => () => stopMic(), [stopMic]);

  // ---- Controls
  const setMode = useCallback(
    (m: "copilot" | "mock") => {
      setModeState(m);
      send({ type: "mode", mode: m });
    },
    [send],
  );

  const enroll = useCallback(
    async (seconds = 20) => {
      await startMic();
      setEnrolling(true);
      setNotice(null);
      send({ type: "enroll_start" });
      setTimeout(() => send({ type: "enroll_stop" }), seconds * 1000);
    },
    [send, startMic],
  );

  const clearEnroll = useCallback(() => send({ type: "enroll_clear" }), [send]);

  const askMock = useCallback(
    (category: string) => {
      // iOS only allows speech after a user gesture: "unlock" TTS synchronously in the click.
      if ("speechSynthesis" in window) window.speechSynthesis.speak(new SpeechSynthesisUtterance(""));
      setMockQuestion("…thinking of a question");
      send({ type: "mock_next", category });
    },
    [send],
  );

  const submitMock = useCallback(() => send({ type: "mock_submit" }), [send]);

  const reset = useCallback(() => {
    setLines([]);
    setCards([]);
    setDetection(null);
    send({ type: "reset" });
  }, [send]);

  return {
    connected, profileLoaded, enrolled, listening, enrolling, mode, lines, cards, detection, mockQuestion, notice,
    startMic, stopMic, setMode, enroll, clearEnroll, askMock, submitMock, reset, setNotice, speak,
  };
}
