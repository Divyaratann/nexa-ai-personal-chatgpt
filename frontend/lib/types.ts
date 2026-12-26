export type AgentMode = "assistant" | "research" | "coder" | "analyst" | "supervisor";

export type WorkspaceTab =
  | "chat"
  | "dashboard"
  | "knowledge"
  | "studios"
  | "sandbox"
  | "search"
  | "memory"
  | "developer"
  | "admin";

export interface User {
  id: string;
  email: string;
  username: string;
  role: "user" | "admin";
  is_active: boolean;
  preferred_language: string;
  custom_instructions: string;
  ai_personality: string;
  response_style: string;
  default_model: string;
  created_at: string;
}

export interface ModelInfo {
  id: string;
  name: string;
  provider: string;
  supports_vision: boolean;
  is_local: boolean;
  context_window: number;
  description: string;
  configured: boolean;
  enabled: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  model_id: string;
  agent_mode: AgentMode;
  summary: string;
  is_pinned: boolean;
  language: string;
  created_at: string;
  updated_at: string;
  message_count?: number;
}

export interface AgentStep {
  agent: string;
  status: string;
  detail: string;
}

export interface Citation {
  filename: string;
  section: string;
  score: number;
  document_id: string;
}

export interface WebResult {
  title: string;
  url: string;
  snippet: string;
}

export interface MessageMetadata {
  citations?: Citation[];
  web_results?: WebResult[];
  agent_steps?: AgentStep[];
  document_ids?: string[];
  image_artifact_ids?: string[];
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  model_used?: string;
  agent_used?: string;
  tokens_used?: number;
  metadata?: MessageMetadata;
  created_at: string;
}

export interface DocumentItem {
  id: string;
  filename: string;
  file_type: string;
  file_size: number;
  chunk_count: number;
  page_count: number;
  preview_text: string;
  conversation_id?: string | null;
  created_at: string;
}

export interface ArtifactItem {
  id: string;
  artifact_type: string;
  title: string;
  prompt: string;
  mime_type: string;
  metadata: Record<string, unknown>;
  download_url: string;
  created_at: string;
}

export interface MemoryItem {
  id: string;
  category: string;
  content: string;
  importance: number;
  source_conversation_id?: string | null;
  created_at: string;
}

export interface ApiKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  scopes: string;
  is_active: boolean;
  last_used_at?: string | null;
  created_at: string;
}

export interface DashboardStats {
  counts: {
    conversations: number;
    messages: number;
    documents: number;
    memories: number;
    artifacts: number;
    total_tokens: number;
  };
  usage_by_model: { model: string; tokens: number }[];
  daily_activity: { date: string; requests: number }[];
  recent_conversations: {
    id: string;
    title: string;
    model_id: string;
    agent_mode: string;
    updated_at: string;
  }[];
}
