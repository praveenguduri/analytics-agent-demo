import { AlertTriangle, CheckCircle2, ShieldCheck } from "lucide-react";

import type { PolicyDecision } from "../api/types";

export function SafetyPanel({ decisions }: { decisions: PolicyDecision[] }) {
  if (!decisions.length) return <div className="panel-empty">No policy decisions are available for this trace.</div>;
  return (
    <div className="panel-stack">
      <section className="safety-summary">
        <ShieldCheck size={18} />
        <div>
          <strong>{decisions.some((item) => item.outcome === "block") ? "Policy enforcement active" : "All checks passed"}</strong>
          <span>{decisions.length} recorded decisions</span>
        </div>
      </section>
      <div className="policy-list">
        {decisions.map((decision, index) => (
          <div className={`policy policy-${decision.outcome}`} key={`${decision.policy_id}-${index}`}>
            {decision.outcome === "block" ? <AlertTriangle size={16} /> : <CheckCircle2 size={16} />}
            <div>
              <div><strong>{decision.policy_id}</strong><span>{decision.stage}</span></div>
              <p>{decision.reason}</p>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
