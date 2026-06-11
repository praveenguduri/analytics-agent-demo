import {
  Bot,
  BrainCircuit,
  Check,
  CircleDashed,
  Database,
  GitBranch,
  Network,
  Save,
  ShieldCheck,
  Wrench,
} from "lucide-react";

import type { AgentResponse, TechnicalFlowStage } from "../api/types";

const STAGE_ICONS: Record<string, typeof Bot> = {
  input: ShieldCheck,
  "memory-load": Database,
  intent: BrainCircuit,
  grounding: Network,
  planning: GitBranch,
  tool: Wrench,
  response: Bot,
  "memory-save": Save,
};

function Stage({ stage, index }: { stage: TechnicalFlowStage; index: number }) {
  const Icon = STAGE_ICONS[stage.id] ?? CircleDashed;
  return (
    <li className={`flow-stage flow-stage-${stage.status}`}>
      <div className="flow-rail">
        <span><Icon size={15} /></span>
      </div>
      <div className="flow-stage-body">
        <div className="flow-stage-heading">
          <div><small>0{index + 1}</small><strong>{stage.title}</strong></div>
          <span>{stage.component}</span>
        </div>
        <p>{stage.summary}</p>
        {stage.evidence.length > 0 && (
          <ul className="flow-evidence">
            {stage.evidence.map((item) => (
              <li key={item}><Check size={11} />{item}</li>
            ))}
          </ul>
        )}
      </div>
    </li>
  );
}

export function FlowPanel({ response }: { response: AgentResponse }) {
  const flow = response.technical_flow;
  if (!flow) {
    return (
      <div className="panel-empty">
        Technical-flow evidence is available after the backend is restarted.
      </div>
    );
  }

  return (
    <div className="panel-stack">
      <section className="flow-summary">
        <BrainCircuit size={18} />
        <div>
          <span>Execution architecture</span>
          <strong>{flow.stages.filter((stage) => stage.status === "completed").length} stages completed</strong>
        </div>
      </section>
      <ol className="flow-pipeline">
        {flow.stages.map((stage, index) => (
          <Stage stage={stage} index={index} key={stage.id} />
        ))}
      </ol>
      <details className="flow-context">
        <summary>Context supplied to planning</summary>
        <pre className="code-block">
          {JSON.stringify(flow.context_snapshot, null, 2)}
        </pre>
      </details>
    </div>
  );
}
