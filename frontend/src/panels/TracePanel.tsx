import { Activity, CheckCircle2, Clock3, Rows3 } from "lucide-react";

import type { AuditRecord } from "../api/types";

export function TracePanel({ audit, traceId }: { audit?: AuditRecord; traceId?: string | null }) {
  if (!traceId) return <div className="panel-empty">A trace is created for every agent request.</div>;
  return (
    <div className="panel-stack">
      <section className="trace-status">
        <CheckCircle2 size={18} />
        <div><strong>{audit?.status ?? "Recorded"}</strong><span>Durable audit event</span></div>
      </section>
      <section className="data-stats">
        <div><Clock3 size={16} /><strong>{audit ? `${audit.duration_ms.toFixed(0)}ms` : "—"}</strong><span>Duration</span></div>
        <div><Rows3 size={16} /><strong>{audit?.row_count ?? "—"}</strong><span>Rows</span></div>
      </section>
      <section className="panel-section">
        <span className="section-label">Trace ID</span>
        <code className="trace-code">{traceId}</code>
      </section>
      {audit && (
        <section className="panel-section">
          <h3><Activity size={15} /> Request audit</h3>
          <dl className="audit-list">
            <div><dt>Intent</dt><dd>{audit.intent ?? "—"}</dd></div>
            <div><dt>Created</dt><dd>{audit.created_at ? new Date(audit.created_at).toLocaleString() : "—"}</dd></div>
            <div><dt>Session</dt><dd>{audit.session_id ?? "—"}</dd></div>
          </dl>
        </section>
      )}
    </div>
  );
}
