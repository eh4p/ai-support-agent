"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { health, sendMessage } from "@/lib/api";
import type { ChatResponse, Health } from "@/types/api";

type Message = { id: number; role: "user" | "assistant"; text: string; result?: ChatResponse };
const suggestions = [
  ["Find your fit", "Compare Basic and Pro plans", "↗"],
  ["Get a clear quote", "If I upgrade to Pro for three months, how much will it cost?", "$"],
  ["Understand the policy", "How do refunds work?", "↶"],
  ["Unblock your work", "Why is my file upload failing?", "+"],
];
const toolLabels = { search_knowledge_base: "Documentation search", calculate_subscription_price: "Price calculator" };

function Mark({ small = false }: { small?: boolean }) {
  return <span className={`brand-mark ${small ? "small" : ""}`} aria-hidden="true">
    <svg viewBox="0 0 32 32" fill="none"><path d="M9 25V9c7-5 15-3 15-3-1 8-7 12-15 12M9 17c-1-7-6-9-6-9 0 9 3 13 6 14" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" /></svg>
  </span>;
}

export function Chat() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [threadId, setThreadId] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState<Health>();
  const [disconnected, setDisconnected] = useState(false);
  const request = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const textarea = useRef<HTMLTextAreaElement>(null);
  const nextId = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    health(controller.signal).then(setStatus).catch((error: Error) => {
      if (error.name !== "AbortError") setDisconnected(true);
    });
    return () => { controller.abort(); request.current?.abort(); };
  }, []);
  useEffect(() => {
    if (messages.length === 0 && !busy) {
      if (end.current?.parentElement) end.current.parentElement.scrollTop = 0;
    } else {
      end.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, busy]);

  async function submit(value = input) {
    const message = value.trim();
    if (!message || busy) return;
    const controller = new AbortController();
    request.current = controller;
    setInput(""); setError(""); setBusy(true);
    setMessages((previous) => [...previous, { id: nextId.current++, role: "user", text: message }]);
    try {
      const result = await sendMessage(message, threadId, controller.signal);
      if (controller.signal.aborted) return;
      setThreadId(result.thread_id);
      setMessages((previous) => [...previous, { id: nextId.current++, role: "assistant", text: result.answer, result }]);
    } catch (error) {
      if (!controller.signal.aborted) {
        setError(error instanceof Error ? error.message : "Something went wrong. Please retry.");
        setInput(message);
      }
    } finally {
      if (!controller.signal.aborted) { setBusy(false); textarea.current?.focus(); }
    }
  }

  function reset() {
    request.current?.abort(); setMessages([]); setThreadId(undefined);
    setInput(""); setError(""); setBusy(false); textarea.current?.focus();
  }

  const liveLabel = status?.provider === "deepseek" ? "DeepSeek" : "OpenAI";
  const live = status && status.provider !== "mock";
  const mode = live ? `Live ${liveLabel}` : status?.provider === "mock" ? "Local mock demo" : "Checking local API";
  return <div className="app-shell">
    <aside className="sidebar" aria-label="About this assistant">
      <Link href="/" className="brand"><Mark /><span>fern<span className="brand-caption">SUPPORT WORKSPACE</span></span></Link>
      <button className="new-chat" onClick={reset}><span aria-hidden="true">＋</span> New conversation</button>
      <div className="sidebar-label">YOUR SUPPORT COMPANION</div>
      <div className="sidebar-note"><span className="note-symbol" aria-hidden="true">✳</span><h2>A little clarity.<br />A lot less friction.</h2><p>Plans, policies, and practical answers. All in one conversation.</p></div>
      <div className="knowledge-summary"><span className="sidebar-label">GROUNDED IN DOCUMENTATION</span><p><span aria-hidden="true">▤</span> Plans & billing</p><p><span aria-hidden="true">▤</span> Features & workspace limits</p><p><span aria-hidden="true">▤</span> Troubleshooting & privacy</p></div>
      <div className="sidebar-footer"><span className="local-dot" /> Built to run locally<p>Fictional company · Portfolio demo</p></div>
    </aside>
    <main className="main-panel">
      <header className="topbar"><div><span className="eyebrow">FERN HELP DESK</span><h1>Support assistant</h1></div><div className="header-actions"><span className="mode-badge"><span className="local-dot" />{disconnected ? "API unavailable" : mode}</span><button className="mobile-reset" aria-label="New conversation" onClick={reset}>＋</button></div></header>
      <div className="demo-banner"><span aria-hidden="true">ⓘ</span><span>Fictional product, real engineering. {live ? `Answers use live ${liveLabel} inference.` : "Mock answers use deterministic rules and retrieved excerpts."}</span></div>
      <div className="conversation-area">
        {messages.length === 0 ? <section className="welcome" aria-label="Start a conversation">
          <div className="welcome-mark"><Mark /></div><span className="eyebrow">LESS SEARCHING. MORE DOING.</span>
          <h2>How can we help<br /><span>you move forward?</span></h2><p>Ask about Fern. Get answers grounded in the docs,<br className="desktop-break" /> with sources you can check and prices you can trust.</p>
          <div className="suggestions">{suggestions.map(([title, question, icon]) => <button key={title} onClick={() => void submit(question)} disabled={busy}><span className="suggestion-icon" aria-hidden="true">{icon}</span><strong>{title}</strong><span>{question}</span><span className="card-arrow" aria-hidden="true">↗</span></button>)}</div>
          <div className="trust-row"><span>↳ Source-backed answers</span><span>∑ Exact price calculations</span><span>○ Your conversation stays separate</span></div>
        </section> : <section className="message-list" role="log" aria-label="Conversation" aria-live="polite">
          {messages.map((message) => <article className={`message ${message.role}`} key={message.id} aria-label={message.role === "user" ? "Your message" : "Assistant response"}>
            <div className="message-avatar">{message.role === "assistant" ? <Mark small /> : "Y"}</div>
            <div className="message-content"><div className="message-label">{message.role === "user" ? "You" : "Fern assistant"}{message.result && <span>{message.result.provider === "mock" ? "MOCK DEMO" : "LIVE"}</span>}</div><p className="message-text">{message.text}</p>
              {message.result && message.result.tools_used.length > 0 && <div className="tools-used" aria-label="Tools used">{message.result.tools_used.map((tool) => <span key={tool}>✓ {toolLabels[tool]}</span>)}</div>}
              {message.result && message.result.sources.length > 0 && <div className="sources"><h3>Sources from this answer</h3>{message.result.sources.map((source, index) => <details key={source.chunk_id}><summary><span className="source-number">{index + 1}</span><span>{source.title}<small>{source.section}</small></span><span aria-hidden="true">＋</span></summary><p>{source.snippet}</p><code>{source.chunk_id}</code></details>)}</div>}
            </div>
          </article>)}
        </section>}
        {busy && <div className="loading" role="status"><Mark small /><span>Searching for a grounded answer<span className="loading-dots" aria-hidden="true">…</span></span></div>}
        <div ref={end} />
      </div>
      <div className="composer-area">
        {error && <div className="error" role="alert">{error}</div>}
        <form className="composer" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
          <label className="sr-only" htmlFor="message">Message Fern support</label><textarea id="message" ref={textarea} value={input} maxLength={2000} rows={2} placeholder="Ask a question about Fern…" onChange={(event) => setInput(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); void submit(); } }} disabled={busy} />
          <button type="submit" aria-label="Send message" disabled={busy || !input.trim()}><svg aria-hidden="true" viewBox="0 0 24 24" fill="none"><path d="m6 12 6-6 6 6M12 6v13" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" /></svg></button>
        </form><div className="composer-footer"><span>Enter to send · Shift + Enter for a new line</span><span>Fictional Fern · Verify cited sources</span></div>
      </div>
    </main>
  </div>;
}
