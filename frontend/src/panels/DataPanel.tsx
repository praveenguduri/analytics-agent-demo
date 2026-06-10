import { Braces, Copy, Database, Table2 } from "lucide-react";
import { useState } from "react";

import type { AgentResponse } from "../api/types";

export function DataPanel({ response }: { response: AgentResponse }) {
  const [copied, setCopied] = useState(false);

  async function copySql() {
    if (!response.sql) return;
    await navigator.clipboard.writeText(response.sql);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="panel-stack">
      <section className="data-stats">
        <div><Table2 size={16} /><strong>{response.rows.length}</strong><span>Rows returned</span></div>
        <div><Database size={16} /><strong>{response.sql ? "SQL" : "None"}</strong><span>Execution</span></div>
      </section>
      {response.plan.semantic_query && (
        <section className="panel-section">
          <h3><Braces size={15} /> Semantic query</h3>
          <pre className="code-block">{JSON.stringify(response.plan.semantic_query, null, 2)}</pre>
        </section>
      )}
      {response.sql ? (
        <section className="panel-section">
          <div className="panel-title-row">
            <h3>Validated SQL</h3>
            <button type="button" className="small-icon" onClick={copySql} title="Copy SQL">
              <Copy size={14} />
            </button>
          </div>
          <pre className="code-block sql-block">{response.sql}</pre>
          {copied && <small className="copied">Copied to clipboard</small>}
        </section>
      ) : (
        <div className="panel-empty">This response did not execute SQL.</div>
      )}
    </div>
  );
}
