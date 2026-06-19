import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Clock3,
  Code2,
  Database,
  RefreshCw,
  Search,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";

import { createApiClient } from "../api/client";
import type { AuditRecord, PlanStep, PolicyDecision } from "../api/types";

const api = createApiClient();

function formatTime(value?: string | null) {
  return value ? new Date(value).toLocaleString() : "Unknown";
}

function planSteps(audit: AuditRecord): PlanStep[] {
  return audit.plan?.steps ?? [];
}

function policies(audit: AuditRecord): PolicyDecision[] {
  return audit.plan?.policy_decisions ?? [];
}

export function TraceViewer({ onClose }: { onClose?: () => void }) {
  const [traces, setTraces] = useState<AuditRecord[]>([]);
  const [selected, setSelected] = useState<AuditRecord>();
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string>();

  async function loadRecent() {
    setLoading(true);
    setError(undefined);
    try {
      const records = await api.traces(100);
      setTraces(records);
      setSelected((current) =>
        current
          ? records.find((record) => record.trace_id === current.trace_id) ?? current
          : records[0],
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load traces.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadRecent();
  }, []);

  async function searchTrace(event: FormEvent) {
    event.preventDefault();
    const traceId = query.trim().replace(/^\[|\]$/g, "");
    if (!traceId) return;
    setLoading(true);
    setError(undefined);
    try {
      const record = await api.trace(traceId);
      setSelected(record);
      setTraces((current) => [
        record,
        ...current.filter((item) => item.trace_id !== record.trace_id),
      ]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Trace not found.");
    } finally {
      setLoading(false);
    }
  }

  const selectedSteps = useMemo(
    () => (selected ? planSteps(selected) : []),
    [selected],
  );
  const selectedPolicies = useMemo(
    () => (selected ? policies(selected) : []),
    [selected],
  );

  return (
    <section className="trace-viewer" aria-label="Trace viewer">
      <header className="trace-viewer-header">
        <div>
          {onClose && (
            <button className="icon-button" type="button" onClick={onClose} title="Back to analysis">
              <ArrowLeft size={18} />
            </button>
          )}
          <div><span className="section-kicker">Operations</span><h1>Trace viewer</h1></div>
        </div>
        <form className="trace-search" onSubmit={searchTrace}>
          <Search size={16} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Find by trace ID"
            aria-label="Find trace by ID"
          />
          <button type="submit" disabled={!query.trim() || loading}>Find</button>
        </form>
        <button className="icon-button" type="button" onClick={() => void loadRecent()} title="Refresh traces">
          <RefreshCw size={17} className={loading ? "spin" : ""} />
        </button>
      </header>

      {error && <div className="trace-viewer-error"><AlertTriangle size={16} />{error}</div>}

      <div className="trace-viewer-body">
        <aside className="trace-list">
          <div className="trace-list-heading">
            <strong>Recent requests</strong><span>{traces.length}</span>
          </div>
          {traces.map((trace) => (
            <button
              key={trace.trace_id}
              type="button"
              className={selected?.trace_id === trace.trace_id ? "active" : ""}
              onClick={() => setSelected(trace)}
            >
              {trace.status === "succeeded"
                ? <CheckCircle2 size={15} />
                : <XCircle size={15} />}
              <div>
                <strong>{trace.request_message}</strong>
                <span>{formatTime(trace.created_at)} · {trace.duration_ms.toFixed(0)}ms</span>
                <code>{trace.trace_id}</code>
              </div>
            </button>
          ))}
          {!loading && traces.length === 0 && <p>No traces recorded yet.</p>}
        </aside>

        <main className="trace-detail">
          {!selected && <div className="trace-detail-empty"><Activity size={24} />Select a trace to inspect.</div>}
          {selected && (
            <>
              <section className="trace-summary">
                <div className={`trace-outcome trace-outcome-${selected.status}`}>
                  {selected.status === "succeeded" ? <CheckCircle2 size={19} /> : <XCircle size={19} />}
                  <div><strong>{selected.status}</strong><span>{selected.intent ?? selected.error_type ?? "No intent"}</span></div>
                </div>
                <div><Clock3 size={17} /><strong>{selected.duration_ms.toFixed(0)}ms</strong><span>Duration</span></div>
                <div><Database size={17} /><strong>{selected.row_count ?? "—"}</strong><span>Rows</span></div>
                <div><ShieldCheck size={17} /><strong>{selectedPolicies.length}</strong><span>Policies</span></div>
              </section>

              <section className="trace-detail-section">
                <span className="section-label">Request</span>
                <h2>{selected.request_message}</h2>
                <dl className="trace-metadata">
                  <div><dt>Trace ID</dt><dd><code>{selected.trace_id}</code></dd></div>
                  <div><dt>Session</dt><dd>{selected.session_id ?? "None"}</dd></div>
                  <div><dt>Created</dt><dd>{formatTime(selected.created_at)}</dd></div>
                </dl>
              </section>

              {selected.error_message && (
                <section className="trace-failure">
                  <AlertTriangle size={18} />
                  <div><strong>{selected.error_type ?? "Request failed"}</strong><p>{selected.error_message}</p></div>
                </section>
              )}

              <div className="trace-detail-grid">
                <section className="trace-detail-section">
                  <h3><Activity size={15} /> Plan timeline</h3>
                  {selectedSteps.length > 0 ? (
                    <ol className="trace-plan-steps">
                      {selectedSteps.map((step, index) => (
                        <li key={step.id}>
                          <span>{index + 1}</span>
                          <div><strong>{step.action.replaceAll("_", " ")}</strong><small>{step.depends_on.length ? `After ${step.depends_on.join(", ")}` : "Entry step"}</small></div>
                        </li>
                      ))}
                    </ol>
                  ) : <p className="trace-muted">Planning did not complete.</p>}
                </section>

                <section className="trace-detail-section">
                  <h3><ShieldCheck size={15} /> Policy decisions</h3>
                  {selectedPolicies.length > 0 ? (
                    <div className="trace-policy-list">
                      {selectedPolicies.map((policy) => (
                        <div key={policy.policy_id}>
                          <span className={`policy-dot policy-dot-${policy.outcome}`} />
                          <div><strong>{policy.policy_id}</strong><p>{policy.reason}</p></div>
                        </div>
                      ))}
                    </div>
                  ) : <p className="trace-muted">No policy decisions were persisted.</p>}
                </section>
              </div>

              {selected.sql_statement && (
                <section className="trace-detail-section">
                  <h3><Database size={15} /> Executed SQL</h3>
                  <pre className="code-block sql-block">{selected.sql_statement}</pre>
                </section>
              )}

              {selected.plan && (
                <details className="trace-raw">
                  <summary><Code2 size={15} /> Raw plan</summary>
                  <pre className="code-block">{JSON.stringify(selected.plan, null, 2)}</pre>
                </details>
              )}
              {selected.technical_flow && (
                <details className="trace-raw">
                  <summary><Activity size={15} /> Technical flow</summary>
                  <pre className="code-block">{JSON.stringify(selected.technical_flow, null, 2)}</pre>
                </details>
              )}
            </>
          )}
        </main>
      </div>
    </section>
  );
}
