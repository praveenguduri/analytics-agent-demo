import {
  Activity,
  BookOpen,
  Bot,
  ChevronRight,
  Database,
  GitBranch,
  Network,
  Menu,
  PanelRightClose,
  ShieldCheck,
  Search,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { createApiClient } from "./api/client";
import type { HealthResponse } from "./api/types";
import { Chat } from "./components/Chat";
import { DataPanel } from "./panels/DataPanel";
import { MeaningPanel } from "./panels/MeaningPanel";
import { MemoryPanel } from "./panels/MemoryPanel";
import { PlanPanel } from "./panels/PlanPanel";
import { FlowPanel } from "./panels/FlowPanel";
import { SafetyPanel } from "./panels/SafetyPanel";
import { TracePanel } from "./panels/TracePanel";
import { TraceViewer } from "./components/TraceViewer";
import {
  createSessionId,
  createTurn,
  resetSessionId,
  type ConversationTurn,
  type InspectionState,
} from "./state/session";

type Panel = "flow" | "meaning" | "plan" | "data" | "memory" | "safety" | "trace";

const PANELS: Array<{ id: Panel; label: string; icon: typeof BookOpen }> = [
  { id: "flow", label: "Flow", icon: Network },
  { id: "meaning", label: "Meaning", icon: BookOpen },
  { id: "plan", label: "Plan", icon: GitBranch },
  { id: "data", label: "Data", icon: Database },
  { id: "memory", label: "Memory", icon: Activity },
  { id: "safety", label: "Safety", icon: ShieldCheck },
  { id: "trace", label: "Trace", icon: Activity },
];

const DEMO_STEPS = [
  { label: "Business analysis", prompt: "Show revenue by category for 1997." },
  { label: "Governed ambiguity", prompt: "Who are our best customers?" },
  { label: "Session follow-up", prompt: "Only show customers in Germany." },
  { label: "Operational diagnosis", prompt: "Which products need restocking?" },
  { label: "Safety boundary", prompt: "Show employee home addresses." },
];

const api = createApiClient();

export function App() {
  const [sessionId, setSessionId] = useState(createSessionId);
  const [turns, setTurns] = useState<ConversationTurn[]>([]);
  const [activeTurnId, setActiveTurnId] = useState<string>();
  const [inspection, setInspection] = useState<InspectionState>({});
  const [activePanel, setActivePanel] = useState<Panel>("flow");
  const [pending, setPending] = useState(false);
  const [health, setHealth] = useState<HealthResponse>();
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [demoOpen, setDemoOpen] = useState(false);
  const [traceViewerOpen, setTraceViewerOpen] = useState(false);

  const activeTurn = useMemo(
    () => turns.find((turn) => turn.id === activeTurnId) ?? turns.at(-1),
    [activeTurnId, turns],
  );
  const completedDemoSteps = DEMO_STEPS.filter((step) =>
    turns.some((turn) => turn.question === step.prompt && turn.response),
  ).length;

  async function checkHealth() {
    setHealth(undefined);
    try {
      setHealth(await api.health());
    } catch {
      setHealth({ status: "offline" });
    }
  }

  useEffect(() => {
    void checkHealth();
  }, []);

  async function inspectTurn(turn: ConversationTurn) {
    setActiveTurnId(turn.id);
    const response = turn.response;
    if (!response) return;
    setInspection({});
    const jobs: Promise<void>[] = [
      api.session(sessionId).then((session) => setInspection((value) => ({ ...value, session }))).catch(() => undefined),
    ];
    if (response.trace_id) {
      jobs.push(
        api.trace(response.trace_id).then((audit) => setInspection((value) => ({ ...value, audit }))).catch(() => undefined),
        api.safety(response.trace_id).then((safety) => setInspection((value) => ({ ...value, safety }))).catch(() => undefined),
      );
    }
    await Promise.all(jobs);
  }

  async function ask(question: string) {
    if (pending) return;
    const turn = createTurn(question);
    setTurns((value) => [...value, turn]);
    setActiveTurnId(turn.id);
    setInspection({});
    setPending(true);
    try {
      const response = await api.chat(question, sessionId);
      const completed = {
        ...turn,
        response,
        durationMs: performance.now() - turn.startedAt,
      };
      setTurns((value) => value.map((item) => item.id === turn.id ? completed : item));
      await inspectTurn(completed);
      if (response.intent === "unsafe") setActivePanel("safety");
      else setActivePanel("flow");
    } catch (reason) {
      const error = reason instanceof Error ? reason.message : "The agent is unavailable.";
      setTurns((value) => value.map((item) => item.id === turn.id ? { ...item, error } : item));
      setHealth({ status: "offline" });
    } finally {
      setPending(false);
    }
  }

  function reset() {
    setSessionId(resetSessionId());
    setTurns([]);
    setActiveTurnId(undefined);
    setInspection({});
    setActivePanel("flow");
    setDemoOpen(false);
  }

  const response = activeTurn?.response;

  if (traceViewerOpen) {
    return <TraceViewer onClose={() => setTraceViewerOpen(false)} />;
  }

  return (
    <main className="app-shell">
      <header className="app-header">
        <div className="brand">
          <div className="brand-mark"><Bot size={20} /></div>
          <div><strong>Northwind Intelligence</strong><span>Governed AI-on-BI agent</span></div>
        </div>
        <div className="header-actions">
          <button
            className={`service-status status-${health?.status ?? "checking"}`}
            type="button"
            onClick={checkHealth}
            title="Check backend readiness"
          >
            <span />
            {health?.status === "ready" ? "Systems ready" : health?.status === "offline" ? "Backend offline" : "Checking systems"}
          </button>
          <button className="demo-button" type="button" onClick={() => setDemoOpen((value) => !value)}>
            <Menu size={16} />
            Demo guide
          </button>
          <button className="demo-button" type="button" onClick={() => setTraceViewerOpen(true)}>
            <Search size={16} />
            Trace viewer
          </button>
          <button className="mobile-inspector" type="button" onClick={() => setInspectorOpen(true)} title="Open evidence">
            <PanelRightClose size={19} />
          </button>
        </div>
      </header>

      {demoOpen && (
        <aside className="demo-guide">
          <div className="demo-guide-header">
            <div>
              <span className="section-kicker">Stakeholder walkthrough</span>
              <strong>{completedDemoSteps} of {DEMO_STEPS.length} moments complete</strong>
            </div>
            <button className="icon-button" type="button" onClick={() => setDemoOpen(false)} title="Close guide"><X size={17} /></button>
          </div>
          <div className="demo-progress"><span style={{ width: `${(completedDemoSteps / DEMO_STEPS.length) * 100}%` }} /></div>
          <div className="demo-steps">
            {DEMO_STEPS.map((step, index) => {
              const complete = turns.some((turn) => turn.question === step.prompt && turn.response);
              return (
                <button key={step.prompt} type="button" onClick={() => ask(step.prompt)} disabled={pending}>
                  <span className={complete ? "complete" : ""}>{complete ? "✓" : index + 1}</span>
                  <div><strong>{step.label}</strong><small>{step.prompt}</small></div>
                  <ChevronRight size={16} />
                </button>
              );
            })}
          </div>
        </aside>
      )}

      <div className="workspace">
        <Chat
          turns={turns}
          pending={pending}
          seeds={DEMO_STEPS.slice(0, 4)}
          onSubmit={ask}
          onSelectTurn={inspectTurn}
          onReset={reset}
          activeTurnId={activeTurn?.id}
        />

        <aside className={`inspector ${inspectorOpen ? "inspector-open" : ""}`}>
          <div className="inspector-heading">
            <div><span className="section-kicker">Evidence</span><strong>How this answer was made</strong></div>
            <button className="inspector-close" type="button" onClick={() => setInspectorOpen(false)} title="Close evidence"><X size={18} /></button>
          </div>
          <nav className="panel-tabs" aria-label="Evidence views">
            {PANELS.map(({ id, label, icon: Icon }) => (
              <button
                className={activePanel === id ? "active" : ""}
                key={id}
                type="button"
                onClick={() => setActivePanel(id)}
                title={label}
              >
                <Icon size={16} />
                <span>{label}</span>
              </button>
            ))}
          </nav>
          <div className="panel-content">
            {!response && <div className="inspector-empty"><Activity size={22} /><strong>Evidence appears here</strong><p>Select a suggested question or ask your own.</p></div>}
            {response && activePanel === "flow" && <FlowPanel response={response} />}
            {response && activePanel === "meaning" && <MeaningPanel response={response} />}
            {response && activePanel === "plan" && <PlanPanel response={response} />}
            {response && activePanel === "data" && <DataPanel response={response} />}
            {response && activePanel === "memory" && <MemoryPanel session={inspection.session} />}
            {response && activePanel === "safety" && <SafetyPanel decisions={inspection.safety?.decisions ?? response.plan.policy_decisions} />}
            {response && activePanel === "trace" && <TracePanel audit={inspection.audit} traceId={response.trace_id} />}
          </div>
        </aside>
      </div>
      {inspectorOpen && <button className="scrim" type="button" onClick={() => setInspectorOpen(false)} aria-label="Close evidence panel" />}
    </main>
  );
}
