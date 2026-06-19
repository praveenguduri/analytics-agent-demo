import type {
  AgentResponse,
  ApiError,
  AuditRecord,
  HealthResponse,
  OntologySummary,
  RuntimeEntity,
  RuntimeMetric,
  SafetyView,
  SessionContext,
} from "./types";

const API_ROOT = import.meta.env.VITE_API_ROOT ?? "/api/v1";

export class ApiRequestError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
    readonly traceId?: string | null,
    readonly retryable = false,
  ) {
    super(message);
    this.name = "ApiRequestError";
  }
}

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
    let code = "request_failed";
    let traceId: string | null | undefined;
    let retryable = response.status >= 500;
    try {
      const body = (await response.json()) as ApiError;
      if (body.error?.message) {
        message = body.error.message;
        code = body.error.code;
        traceId = body.error.trace_id;
        retryable = body.error.retryable;
      } else if (body.detail) {
        message = body.detail;
      }
    } catch {
      // Keep the status-based fallback for non-JSON errors.
    }
    throw new ApiRequestError(
      message,
      code,
      response.status,
      traceId,
      retryable,
    );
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
  metrics(): Promise<RuntimeMetric[]>;
  entities(): Promise<RuntimeEntity[]>;
  ontology(): Promise<OntologySummary>;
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
    metrics: () => request<RuntimeMetric[]>("/semantic/metrics"),
    entities: () => request<RuntimeEntity[]>("/semantic/entities"),
    ontology: () => request<OntologySummary>("/semantic/ontology"),
  };
}
