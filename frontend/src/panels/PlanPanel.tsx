import { Check, Clock3, GitBranch } from "lucide-react";

import type { AgentResponse } from "../api/types";

export function PlanPanel({ response }: { response: AgentResponse }) {
  const plan = response.plan;
  return (
    <div className="panel-stack">
      <section className="panel-section">
        <span className="section-label">Objective</span>
        <p className="objective">{plan.objective}</p>
      </section>
      <section className="panel-section">
        <h3><GitBranch size={15} /> Execution path</h3>
        <ol className="plan-steps">
          {plan.steps.map((step) => (
            <li key={step.id}>
              <span><Check size={13} /></span>
              <div>
                <strong>{step.action.replaceAll("_", " ")}</strong>
                {step.depends_on.length > 0 && <small>After {step.depends_on.join(", ")}</small>}
              </div>
            </li>
          ))}
        </ol>
      </section>
      <section className="plan-facts">
        <div><Clock3 size={15} /><span>Query timeout</span><strong>{plan.execution_timeout_ms / 1000}s</strong></div>
        <div><span>Diagnostic</span><strong>{plan.diagnostic_type ?? "Standard analysis"}</strong></div>
      </section>
      {Object.keys(plan.execution_hints).length > 0 && (
        <section className="panel-section">
          <h3>Physical execution hints</h3>
          {Object.entries(plan.execution_hints).map(([table, hints]) => (
            <div className="hint-row" key={table}>
              <strong>{table}</strong>
              <span>{String(hints.estimated_rows ?? "Unknown")} estimated rows</span>
              <small>Authority: {String(hints.authority ?? "catalog")}</small>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
