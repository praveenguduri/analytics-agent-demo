import type { AgentResponse, AuditRecord, SafetyView, SessionContext } from "../api/types";

export interface ConversationTurn {
  id: string;
  question: string;
  response?: AgentResponse;
  clarification?: string;
  traceId?: string | null;
  error?: string;
  startedAt: number;
  durationMs?: number;
}

export interface InspectionState {
  audit?: AuditRecord;
  session?: SessionContext;
  safety?: SafetyView;
}

const SESSION_KEY = "northwind-agent-session";

function randomId(prefix: string): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

export function createSessionId(): string {
  const existing = sessionStorage.getItem(SESSION_KEY);
  if (existing) return existing;
  const sessionId = randomId("demo");
  sessionStorage.setItem(SESSION_KEY, sessionId);
  return sessionId;
}

export function resetSessionId(): string {
  const sessionId = randomId("demo");
  sessionStorage.setItem(SESSION_KEY, sessionId);
  return sessionId;
}

export function createTurn(question: string): ConversationTurn {
  return {
    id: randomId("turn"),
    question,
    startedAt: performance.now(),
  };
}
