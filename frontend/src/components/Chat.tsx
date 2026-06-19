import {
  ArrowUp,
  CircleHelp,
  LoaderCircle,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import { FormEvent, useState } from "react";

import type { ConversationTurn } from "../state/session";
import { Answer } from "./Answer";

interface SeedQuestion {
  label: string;
  prompt: string;
}

interface ChatProps {
  turns: ConversationTurn[];
  pending: boolean;
  seeds: SeedQuestion[];
  onSubmit: (question: string) => void;
  onSelectTurn: (turn: ConversationTurn) => void;
  onReset: () => void;
  activeTurnId?: string;
}

export function Chat({
  turns,
  pending,
  seeds,
  onSubmit,
  onSelectTurn,
  onReset,
  activeTurnId,
}: ChatProps) {
  const [message, setMessage] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    const question = message.trim();
    if (!question || pending) return;
    setMessage("");
    onSubmit(question);
  }

  return (
    <section className="conversation" aria-label="Agent conversation">
      <div className="conversation-toolbar">
        <div>
          <span className="section-kicker">Analysis session</span>
          <h1>Ask Northwind</h1>
        </div>
        <button className="icon-button" type="button" onClick={onReset} title="Start new session">
          <RotateCcw size={18} />
        </button>
      </div>

      <div className="conversation-stream">
        {turns.length === 0 && (
          <div className="empty-state">
            <div className="empty-icon"><Sparkles size={22} /></div>
            <h2>Start with a business question</h2>
            <p>The agent resolves governed meaning, plans the query, and shows its evidence.</p>
            <div className="seed-list">
              {seeds.map((seed) => (
                <button key={seed.prompt} type="button" onClick={() => onSubmit(seed.prompt)}>
                  <span>{seed.label}</span>
                  <ArrowUp size={15} />
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((turn) => (
          <div
            className={`turn ${activeTurnId === turn.id ? "turn-active" : ""}`}
            key={turn.id}
            onClick={() => turn.response && onSelectTurn(turn)}
          >
            <div className="question">
              <span>You</span>
              <p>{turn.question}</p>
            </div>
            {turn.response && <Answer response={turn.response} durationMs={turn.durationMs} />}
            {turn.clarification && (
              <div className="turn-clarification">
                <CircleHelp size={18} />
                <div>
                  <strong>I need one detail</strong>
                  <p>{turn.clarification}</p>
                  {turn.traceId && <small>Trace: {turn.traceId}</small>}
                </div>
              </div>
            )}
            {turn.error && (
              <div className="turn-error">
                <strong>Analysis could not complete</strong>
                <span>{turn.error}</span>
                <button type="button" onClick={() => onSubmit(turn.question)}>Try again</button>
              </div>
            )}
          </div>
        ))}

        {pending && (
          <div className="working-state">
            <LoaderCircle size={18} className="spin" />
            <div>
              <strong>Working through the question</strong>
              <span>Resolving meaning, validating the plan, and querying Northwind</span>
            </div>
          </div>
        )}
      </div>

      <form className="composer" onSubmit={submit}>
        <textarea
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) submit(event);
          }}
          placeholder="Ask a question about Northwind…"
          rows={2}
          disabled={pending}
          aria-label="Business question"
        />
        <button type="submit" disabled={pending || !message.trim()} title="Send question">
          <ArrowUp size={19} />
        </button>
      </form>
    </section>
  );
}
