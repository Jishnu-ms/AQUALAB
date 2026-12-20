import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowUp, RotateCcw, Waves, X } from "lucide-react";
import { request } from "./api";
import "./aqua-ai.css";

const starters = [
  "Summarize this survey",
  "Which hotspots should I recheck?",
  "What waste was detected?",
  "What can cause high turbidity?",
];
const labels = {
  report: "Report data",
  gemini: "Gemini explanation",
  scope: "AQUA AI",
  local: "Availability",
  error: "Connection",
};

export default function AquaAI({ report }) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const input = useRef(null);
  const close = useRef(null);
  const launcher = useRef(null);
  const feed = useRef(null);

  useEffect(() => {
    if (open) (input.current || close.current)?.focus();
  }, [open]);
  useEffect(() => {
    const el = feed.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [open, messages, pending]);

  function dismiss() {
    setOpen(false);
    requestAnimationFrame(() => launcher.current?.focus());
  }

  async function send(value) {
    const question = value.trim();
    if (!question || pending || !report) return;
    const previous = messages.at(-1)?.context;
    setMessages((items) => [...items.slice(-38), { question }]);
    setDraft("");
    setPending(true);
    input.current?.focus();
    try {
      const reply = await request(
        "reports/" + encodeURIComponent(report.survey_id) + "/assistant",
        { question, assistant_id: report.assistant_id, previous },
      );
      setMessages((items) => [...items, reply]);
    } catch (err) {
      const answer = err.message.startsWith("HTTP ") || err.message.includes("Station access")
        ? err.message
        : "I couldn't connect. Check your connection and try again.";
      setMessages((items) => [...items, { source: "error", answer }]);
    } finally {
      setPending(false);
    }
  }

  const simulated = report?.sources?.simulator || 0;
  return createPortal(
    <div className="aqua-chat">
      {!open ? (
        <button className="aqua-launch" onClick={() => setOpen(true)}
          aria-label="Open AQUA AI" aria-expanded="false">
          <Waves size={23} aria-hidden /> AQUA AI
        </button>
      ) : (
        <div className="aqua-panel" role="dialog" aria-label="AQUA AI"
          onKeyDown={(event) => { if (event.key === "Escape") dismiss(); }}>
          <div className="aqua-top">
            <span className="aqua-mark"><Waves size={24} aria-hidden /></span>
            <div>
              <strong>AQUA AI</strong>
              <div>Water quality assistant</div>
            </div>
            {messages.length > 0 && (
              <button aria-label="Clear chat" title="Clear chat" disabled={pending}
                onClick={() => { setMessages([]); setDraft(""); input.current?.focus(); }}>
                <RotateCcw size={17} />
              </button>
            )}
            <button aria-label="Close AQUA AI" ref={close} onClick={dismiss}>
              <X size={20} />
            </button>
          </div>
          {report && (
            <div className="aqua-context">
              <b>{report.name}</b>
              <div>Report at {new Date(report.generated).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                {" · "}{report.samples} sample{report.samples === 1 ? "" : "s"}
                {simulated > 0 && <strong> · {simulated} simulated</strong>}
              </div>
            </div>
          )}
          <div ref={feed} className="aqua-feed" role="log" aria-live="polite" aria-label="Conversation">
            {!messages.length && (
              <div className="aqua-welcome">
                <strong>{report ? "What would you like to explore?" : "Start with a report"}</strong>
                <div>{report
                  ? "Ask about water pollution or the readings in this report."
                  : "Generate the current survey report to ask about its readings and water pollution."}</div>
                {report && starters.map((s) => (
                  <button key={s} onClick={() => send(s)}>{s}</button>
                ))}
              </div>
            )}
            {messages.map((m, i) => m.question ? (
              <div key={i} className="aqua-question">{m.question}</div>
            ) : (
              <div key={i} className="aqua-answer">
                <b>{labels[m.source]}</b>{m.answer}
              </div>
            ))}
            {pending && <div role="status">Checking your question…</div>}
          </div>
          {report && (
            <div className="aqua-bottom">
              <form onSubmit={(e) => { e.preventDefault(); send(draft); }}>
                <input aria-label="Ask AQUA AI" autoComplete="off" ref={input}
                  placeholder="Ask AQUA AI…" maxLength={400} value={draft}
                  onChange={(e) => setDraft(e.target.value)} />
                <button type="submit" aria-label="Send question" disabled={pending || !draft.trim()}>
                  <ArrowUp size={20} />
                </button>
              </form>
              <div>Explanations may use Gemini. Omit private details.</div>
            </div>
          )}
        </div>
      )}
    </div>,
    document.body,
  );
}
