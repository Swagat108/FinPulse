import { useEffect, useState } from "react";
import { AlertTriangle, Bot, CheckCircle2, Loader2, Send, ShieldCheck, ShieldAlert } from "lucide-react";
import { api } from "../api/client";
import type { AssistantAskResponse, AssistantStatusResponse } from "../api/types";

interface ChatTurn {
  question: string;
  response: AssistantAskResponse;
}

const SUGGESTIONS = [
  "Can I afford a new EMI?",
  "Can I afford a new EMI of ₹3,000 on day 15?",
  "What is my 30-day cash-flow forecast?",
  "Why did I get a low-balance alert?",
  "What is my savings rate and EMI-to-income ratio?",
  "Show my recurring payments.",
];

export function AssistantPage() {
  const [status, setStatus] = useState<AssistantStatusResponse | null>(null);
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .assistantStatus()
      .then(setStatus)
      .catch(() => {
        setStatus({
          available: false,
          ollama_url: "http://127.0.0.1:11434",
          configured_model: null,
          installed_models: [],
          approved_tools: [],
          message: "Could not reach assistant status endpoint.",
        });
      });
  }, []);

  const submitQuestion = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setSending(true);
    setError(null);
    try {
      const res = await api.assistantAsk(trimmed);
      setTurns((prev) => [...prev, { question: trimmed, response: res }]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assistant request failed.");
    } finally {
      setSending(false);
    }
  };

  const verificationBadge = (vs: string) => {
    if (vs === "verified") {
      return (
        <span className="badge badge-teal">
          <CheckCircle2 size={13} style={{ marginRight: "0.25rem" }} />
          Verified against Python output
        </span>
      );
    }
    if (vs === "fallback_blocked_unverified_number") {
      return (
        <span className="badge badge-amber">
          <ShieldAlert size={13} style={{ marginRight: "0.25rem" }} />
          Unverified number blocked — template used
        </span>
      );
    }
    if (vs === "clarification_requested") {
      return <span className="badge">Clarification requested</span>;
    }
    if (vs === "ollama_unavailable") {
      return <span className="badge badge-amber">Ollama unavailable</span>;
    }
    return <span className="badge">{vs}</span>;
  };

  return (
    <div>
      <section className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Bot size={20} />
              Local Natural-Language Assistant
            </h2>
            <p className="card-subtitle">
              The local LLM never calculates numbers — it only chooses an approved Python function. Every number in the reply is verified against Python output before display.
            </p>
          </div>
          <span className={`badge ${status?.available ? "badge-teal" : "badge-amber"}`}>
            {status?.available ? `Ollama connected (${status.configured_model})` : "Ollama offline / unavailable"}
          </span>
        </div>

        {status && !status.available && (
          <div className="alert alert-warning" role="status">
            <AlertTriangle size={18} />
            <div>
              <strong>{status.message}</strong>
              <div className="field-hint" style={{ marginTop: "0.2rem" }}>
                FinPulse never downloads models automatically and never uses cloud LLMs. All dashboard, CSV, forecasting, and what-if features work 100% without Ollama.
              </div>
            </div>
          </div>
        )}

        {status && status.approved_tools.length > 0 && (
          <div style={{ marginBottom: "1rem" }}>
            <div className="field-hint" style={{ marginBottom: "0.35rem" }}>
              <ShieldCheck size={14} style={{ verticalAlign: "middle", marginRight: "0.25rem" }} />
              Approved Python functions (Pydantic-validated allowlist):
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
              {status.approved_tools.map((t) => (
                <span key={t} className="badge mono">
                  {t}
                </span>
              ))}
            </div>
          </div>
        )}

        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginBottom: "1rem" }}>
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              className="btn btn-outline"
              style={{ fontSize: "0.84rem", padding: "0.38rem 0.72rem" }}
              disabled={sending}
              onClick={() => void submitQuestion(s)}
            >
              {s}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void submitQuestion(question);
          }}
          style={{ display: "flex", gap: "0.6rem" }}
        >
          <input
            type="text"
            placeholder='Ask e.g. "Can I afford a new EMI?" or "What is my savings rate?"'
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={sending}
            style={{
              flex: 1,
              padding: "0.65rem 0.85rem",
              borderRadius: "var(--radius-sm)",
              border: "1px solid var(--border-strong)",
            }}
          />
          <button type="submit" className="btn btn-primary" disabled={sending || !question.trim()}>
            {sending ? <Loader2 size={16} className="spin" /> : <Send size={16} />}
            Ask
          </button>
        </form>

        {error && (
          <div className="alert alert-danger" style={{ marginTop: "0.9rem" }} role="alert">
            <AlertTriangle size={18} />
            <span>{error}</span>
          </div>
        )}
      </section>

      {turns.length === 0 ? (
        <div className="empty-state">
          Ask a question above to see how FinPulse routes intent to verified Python calculations and checks every number.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          {[...turns].reverse().map((turn, idx) => (
            <section key={idx} className="card" style={{ marginBottom: 0 }}>
              <div style={{ fontWeight: 700, color: "var(--navy)", marginBottom: "0.5rem" }}>
                You: {turn.question}
              </div>
              <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap", marginBottom: "0.6rem" }}>
                {verificationBadge(turn.response.verification_status)}
                {turn.response.tool_used && (
                  <span className="badge mono">tool: {turn.response.tool_used}</span>
                )}
                {turn.response.blocked_numbers.length > 0 && (
                  <span className="badge badge-amber mono">
                    blocked: {turn.response.blocked_numbers.join(", ")}
                  </span>
                )}
              </div>
              <p style={{ margin: "0 0 0.5rem", fontSize: "1rem", lineHeight: 1.55 }}>
                {turn.response.reply}
              </p>
              {turn.response.tool_result && (
                <details style={{ marginTop: "0.5rem" }}>
                  <summary style={{ cursor: "pointer", fontSize: "0.85rem", color: "var(--blue)", fontWeight: 600 }}>
                    Inspect verified Python tool result
                  </summary>
                  <pre
                    className="mono"
                    style={{
                      background: "var(--surface)",
                      border: "1px solid var(--border)",
                      borderRadius: "var(--radius-sm)",
                      padding: "0.75rem",
                      overflowX: "auto",
                      marginTop: "0.4rem",
                      fontSize: "0.8rem",
                    }}
                  >
                    {JSON.stringify(turn.response.tool_result, null, 2)}
                  </pre>
                </details>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
