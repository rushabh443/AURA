import type {
  ChatRequest,
  ChatResponse,
  ConversationDetailResponse,
  ConversationListResponse,
  ConversationResponse,
  ErrorResponse,
  HealthResponse,
  MemoryInspectionResponse,
  UserListResponse,
  UserResponse,
} from "../types/api";

const DEFAULT_BASE_URL = "http://127.0.0.1:8000";

export class AuraApiError extends Error {
  readonly status: number;
  readonly errorCode: string;

  constructor(status: number, errorCode: string, message: string) {
    super(message);
    this.name = "AuraApiError";
    this.status = status;
    this.errorCode = errorCode;
  }
}

export function resolveApiBaseUrl(): string {
  const configured = import.meta.env?.VITE_API_BASE_URL?.trim();
  return (configured || DEFAULT_BASE_URL).replace(/\/+$/, "");
}

async function requestJson<T>(baseUrl: string, path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
      ...init,
    });
  } catch (err) {
    const detail = err instanceof Error ? err.message : "Network request failed";
    throw new AuraApiError(0, "network_error", `Unable to reach AURA API: ${detail}`);
  }

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const errPayload = parsed as Partial<ErrorResponse> | null;
    const code = errPayload?.error_code || "http_error";
    const detail = errPayload?.detail || `Request failed with status ${response.status}`;
    throw new AuraApiError(response.status, code, detail);
  }

  return parsed as T;
}

export class AuraApiClient {
  private readonly baseUrl: string;

  constructor(baseUrl: string = resolveApiBaseUrl()) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
  }

  getHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>(this.baseUrl, "/health");
  }

  listUsers(): Promise<UserListResponse> {
    return requestJson<UserListResponse>(this.baseUrl, "/users");
  }

  upsertUser(userId: string, displayName?: string | null): Promise<UserResponse> {
    return requestJson<UserResponse>(this.baseUrl, "/users", {
      method: "POST",
      body: JSON.stringify({
        user_id: userId,
        display_name: displayName?.trim() || null,
      }),
    });
  }

  listConversations(userId: string): Promise<ConversationListResponse> {
    const encoded = encodeURIComponent(userId);
    return requestJson<ConversationListResponse>(this.baseUrl, `/conversations?user_id=${encoded}`);
  }

  createConversation(userId: string, title?: string | null): Promise<ConversationResponse> {
    return requestJson<ConversationResponse>(this.baseUrl, "/conversations", {
      method: "POST",
      body: JSON.stringify({
        user_id: userId,
        title: title?.trim() || null,
      }),
    });
  }

  getConversation(conversationId: string, userId?: string): Promise<ConversationDetailResponse> {
    const query = userId ? `?user_id=${encodeURIComponent(userId)}` : "";
    return requestJson<ConversationDetailResponse>(
      this.baseUrl,
      `/conversations/${encodeURIComponent(conversationId)}${query}`
    );
  }

  sendChat(payload: ChatRequest): Promise<ChatResponse> {
    return requestJson<ChatResponse>(this.baseUrl, "/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  inspectMemory(
    userId: string,
    options: { includeInactive?: boolean; includeHistory?: boolean } = {}
  ): Promise<MemoryInspectionResponse> {
    const params = new URLSearchParams();
    if (options.includeInactive) {
      params.set("include_inactive", "true");
    }
    if (options.includeHistory) {
      params.set("include_history", "true");
    }
    const qs = params.toString();
    return requestJson<MemoryInspectionResponse>(
      this.baseUrl,
      `/users/${encodeURIComponent(userId)}/memory${qs ? `?${qs}` : ""}`
    );
  }
}

export const apiClient = new AuraApiClient();
