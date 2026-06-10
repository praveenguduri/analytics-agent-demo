import type {
  AgentResponse,
  ApiError,
  AuditRecord,
  HealthResponse,
  SafetyView,
  SessionContext,
} from "./types";

const API_ROOT = import.meta.env.VITE_API_ROOT ?? "/api/v1";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_ROOT}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const body = (await response.json()) as ApiError;
      if (body.error?.message) {
        message = body.error.trace_id
          ? `${body.error.message} Trace: ${body.error.trace_id}`
          : body.error.message;
      } else if (body.detail) {
        message = body.detail;
      }
    } catch {
      // Keep the status-based fallback for non-JSON errors.
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export interface ApiClient {
  chat(message: string, sessionId: string): Promise<AgentResponse>;
  health(): Promise<HealthResponse>;
  trace(traceId: string): Promise<AuditRecord>;
  traces(limit?: number): Promise<AuditRecord[]>;
  session(sessionId: string): Promise<SessionContext>;
  safety(traceId: string): Promise<SafetyView>;
}

export function createApiClient(): ApiClient {
  return {
    chat: (message, sessionId) =>
      request<AgentResponse>("/chat", {
        method: "POST",
        body: JSON.stringify({ message, session_id: sessionId }),
      }),
    health: () => request<HealthResponse>("/health/ready"),
    trace: (traceId) => request<AuditRecord>(`/traces/${traceId}`),
    traces: (limit = 50) =>
      request<AuditRecord[]>(`/traces?limit=${limit}`),
    session: (sessionId) =>
      request<SessionContext>(`/sessions/${sessionId}`),
    safety: (traceId) =>
      request<SafetyView>(`/traces/${traceId}/policies`),
  };
}
