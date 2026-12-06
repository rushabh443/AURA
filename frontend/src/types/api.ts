export type StateField =
  | "answer_length"
  | "knowledge_level"
  | "example_style"
  | "language"
  | "urgency"
  | "current_goal";

export type Scope = "long_term" | "temporary";

export type StateSource = "explicit" | "inferred" | "feedback";

export type ToolName = "calculator" | "document_rag" | "direct_answer";

export interface ErrorResponse {
  error_code: string;
  detail: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  database_ok: boolean;
  ollama_host: string;
  default_model: string;
}

export interface UserResponse {
  user_id: string;
  display_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserListResponse {
  users: UserResponse[];
}

export interface ConversationResponse {
  id: string;
  user_id: string;
  title: string | null;
  created_at: string;
  updated_at: string;
}

export interface ConversationListResponse {
  conversations: ConversationResponse[];
}

export interface MessageMetadata {
  model_used?: string;
  selected_tool?: string;
  tool_status?: string;
  latency_seconds?: number;
  retrieved_memory?: Array<{
    field: StateField;
    value: string;
    scope: Scope;
  }>;
  [key: string]: unknown;
}

export interface MessageResponse {
  id: number;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  metadata: MessageMetadata;
  created_at: string;
}

export interface ConversationDetailResponse {
  conversation: ConversationResponse;
  messages: MessageResponse[];
}

export interface MemoryReference {
  id: number;
  field: StateField;
  value: string;
  scope: Scope;
  source: StateSource;
  priority: number;
  reason: string;
}

export interface PlanDecision {
  user_intent: string;
  requires_memory: boolean;
  requires_tool: boolean;
  selected_tool: ToolName;
  response_style: string;
  rationale: string;
}

export interface ToolResult {
  tool_name: string;
  success: boolean;
  output: string;
  data: Record<string, unknown>;
  error: string | null;
}

export interface ExecutionMetadata {
  model_used: string;
  selected_tool: string;
  tool_status: string;
  input_tokens: number;
  output_tokens: number;
  extraction_input_tokens: number;
  extraction_output_tokens: number;
  generation_input_tokens: number;
  generation_output_tokens: number;
  extraction_latency_seconds: number;
  generation_latency_seconds: number;
  latency_seconds: number;
  conflict_decisions: string[];
  errors: string[];
}

export interface ChatRequest {
  user_id: string;
  message: string;
  conversation_id?: string | null;
  model?: string | null;
}

export interface ChatResponse {
  conversation_id: string;
  user_id: string;
  message: string;
  response: string;
  retrieved_memory: MemoryReference[];
  plan: PlanDecision;
  tool_result: ToolResult;
  execution_metadata: ExecutionMetadata;
}

export interface SafeMemoryItem {
  id: number;
  field: StateField;
  value: string;
  confidence: number;
  source: StateSource;
  timestamp: string;
  scope: Scope;
  priority: number;
  active: boolean;
  expires_at: string | null;
  updated_at: string;
}

export interface SafeHistoryEntry {
  version: number;
  action: string;
  field: StateField | null;
  previous_value: string | null;
  new_value: string | null;
  changed_at: string;
}

export interface MemoryInspectionResponse {
  user_id: string;
  effective_state: SafeMemoryItem[];
  all_items: SafeMemoryItem[];
  history: SafeHistoryEntry[];
}
