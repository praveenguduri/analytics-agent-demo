import { CalendarClock, History, TimerReset } from "lucide-react";

import type { SessionContext } from "../api/types";

function dateTime(value: string): string {
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

export function MemoryPanel({ session }: { session?: SessionContext }) {
  if (!session) return <div className="panel-empty">Session context appears after the first completed question.</div>;
  return (
    <div className="panel-stack">
      <section className="memory-objective">
        <History size={17} />
        <div><span>Current context</span><strong>{session.last_objective}</strong></div>
      </section>
      <section className="plan-facts">
        <div><span>Diagnostic</span><strong>{session.last_diagnostic_type ?? "None"}</strong></div>
        <div><CalendarClock size={15} /><span>Updated</span><strong>{dateTime(session.updated_at)}</strong></div>
        <div><TimerReset size={15} /><span>Expires</span><strong>{dateTime(session.expires_at)}</strong></div>
      </section>
      {session.last_semantic_query && (
        <section className="panel-section">
          <h3>Remembered semantic query</h3>
          <pre className="code-block">{JSON.stringify(session.last_semantic_query, null, 2)}</pre>
        </section>
      )}
      <section className="panel-section">
        <span className="section-label">Session ID</span>
        <code className="trace-code">{session.session_id}</code>
      </section>
    </div>
  );
}
