export type HealthMetrics = {
  conversation_count: number;
  message_count: number;
  safety_count: number;
  knowledge_count: number;
  pdf_chunk_count?: number;
  document_count?: number;
  avg_latency_ms?: number;
  total_tokens?: number;
  faq_resolution_rate?: number;
  feedback_count?: number;
  positive_feedback_rate?: number | null;
  intent_distribution?: Record<string, number>;
};

export type Health = {
  ok: boolean;
  database: string;
  llm_provider?: string;
  model_available: boolean;
  model_name?: string;
  thinking_mode?: string;
  available_models?: string[];
  web_search_available?: boolean;
  retrieval_engine?: string;
  knowledge_count: number;
  pdf_chunk_count?: number;
  document_count?: number;
  metrics: HealthMetrics;
};

export type AssetItem = {
  name: string;
  url: string;
};

export type KnowledgeChunk = {
  id: string;
  title: string;
  category: string;
  body: string;
  source: string;
  tags: string[];
  source_type?: string;
  doc_name?: string;
  page_num?: number;
};

export type DocumentInfo = {
  doc_name: string;
  source_type: string;
  page_count: number;
  chunk_count: number;
  url: string;
};

export type PdfCitation = {
  id: string;
  doc_name: string;
  page_num: number;
  title: string;
  snippet: string;
  score: number;
  url: string;
};

export type KnowledgeChunkCreatePayload = {
  title: string;
  category: string;
  body: string;
  source?: string;
  tags?: string[];
};

export type RuntimeSettings = {
  top_k: number;
  max_context_chunks: number;
  safety_enabled: boolean;
  web_search_enabled: boolean;
  web_search_max_results: number;
  language_mode: string;
  answer_style: string;
  model_name?: string;
  thinking_mode?: string;
  context_compression?: boolean;
  proactive_guide?: boolean;
  system_prompt: string;
};

export type Conversation = {
  id: string;
  title: string;
  status: string;
  created_at: number;
  updated_at: number;
  latest_message?: string;
  message_count?: number;
  latest_intent?: string;
};

export type AgentTraceStep = {
  id: string;
  label: string;
  status: 'completed' | 'skipped' | 'blocked' | 'fallback' | 'running' | 'idle';
  duration_ms: number;
  summary: string;
  detail?: Record<string, unknown>;
};

export type DeviceCheck = {
  device: string;
  status: 'direct_dp' | 'needs_adapter' | 'check_port';
  status_label: string;
  connection_method: string;
  notes: string;
};

export type ServiceSOPCard = {
  sop_type: string;
  title: string;
  badge: string;
  retention_tip: string;
  checklist: string[];
  channel_hint: string;
};

export type TokenUsage = {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  saved_pct: number;
};

export type SourceSnippet = {
  id: string;
  title: string;
  category: string;
  source: string;
  snippet: string;
  score: number;
  tags: string[];
  source_type?: string;
  doc_name?: string;
  page_num?: number;
  url?: string;
};

export type StoredMessage = {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant';
  content: string;
  blocked: boolean;
  safety_reason?: string | null;
  sources: SourceSnippet[];
  mode?: string;
  intent?: string;
  latency_ms?: number;
  tokens_used?: number;
  agent_trace?: AgentTraceStep[];
  created_at: number;
};

export type ConversationDetail = Conversation & {
  messages: StoredMessage[];
};

export type ChatResponse = {
  conversation_id: string;
  message_id: string;
  answer: string;
  blocked: boolean;
  safety_reason: string;
  sources: SourceSnippet[];
  pdf_citations?: PdfCitation[];
  mode: string;
  latency_ms: number;
  primary_domain?: string;
  primary_domain_label?: string;
  sub_scenario?: string;
  sub_scenario_label?: string;
  intent?: string;
  intent_label?: string;
  detected_devices?: string[];
  device_checks?: DeviceCheck[];
  sop_card?: ServiceSOPCard | null;
  suggested_followups?: string[];
  token_usage?: TokenUsage;
  agent_trace?: AgentTraceStep[];
};

export type SearchResult = {
  score: number;
  vector_score?: number;
  lexical_score?: number;
  boost_score?: number;
  chunk: KnowledgeChunk;
};

export type AgentArchitecture = {
  name: string;
  version: string;
  nodes: Array<{
    id: string;
    label: string;
    en_label: string;
    role: string;
    enabled: boolean;
    kind: string;
  }>;
  edges: Array<{
    from: string;
    to: string;
    label: string;
  }>;
};

export type SafetyEvent = {
  id: string;
  conversation_id: string;
  message: string;
  reason: string;
  created_at: number;
};

export type GuardrailTestResult = {
  blocked: boolean;
  reason: string;
  matched_rule: string;
  message: string;
};

export type ApiClient = {
  health(): Promise<Health>;
  assets(): Promise<{ assets: AssetItem[] }>;
  knowledge(): Promise<{ chunks: KnowledgeChunk[] }>;
  settings(): Promise<RuntimeSettings>;
  updateSettings(values: Partial<RuntimeSettings>): Promise<RuntimeSettings>;
  conversations(): Promise<{ conversations: Conversation[] }>;
  chat(message: string, conversationId: string | null): Promise<ChatResponse>;
  searchKnowledge(query: string, topK: number): Promise<{ results: SearchResult[] }>;
  architecture?(): Promise<AgentArchitecture>;
  conversationDetail?(conversationId: string): Promise<ConversationDetail>;
  createKnowledge?(payload: KnowledgeChunkCreatePayload): Promise<{ chunk: KnowledgeChunk }>;
  deleteKnowledge?(chunkId: string): Promise<{ ok: boolean; id: string }>;
  testGuardrails?(message: string): Promise<GuardrailTestResult>;
  safetyEvents?(): Promise<{ events: SafetyEvent[] }>;
  sendFeedback?(messageId: string, rating: number, note?: string): Promise<{ ok: boolean }>;
  documents?(): Promise<{ documents: DocumentInfo[] }>;
  uploadDocument?(file: File, defaultCategory?: string): Promise<{ ok: boolean; document: DocumentInfo; chunks: KnowledgeChunk[] }>;
  deleteDocument?(docName: string): Promise<{ ok: boolean; doc_name: string; removed_chunks: number }>;
};

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...init
  });
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`);
  }
  return response.json() as Promise<T>;
}

export const httpApi: ApiClient = {
  health: () => requestJson<Health>('/api/health'),
  assets: () => requestJson<{ assets: AssetItem[] }>('/api/assets'),
  knowledge: () => requestJson<{ chunks: KnowledgeChunk[] }>('/api/knowledge'),
  settings: () => requestJson<RuntimeSettings>('/api/settings'),
  updateSettings: (values) =>
    requestJson<RuntimeSettings>('/api/settings', {
      method: 'PATCH',
      body: JSON.stringify(values)
    }),
  conversations: () => requestJson<{ conversations: Conversation[] }>('/api/conversations'),
  conversationDetail: (conversationId) =>
    requestJson<ConversationDetail>(`/api/conversations/${encodeURIComponent(conversationId)}`),
  chat: (message, conversationId) =>
    requestJson<ChatResponse>('/api/chat', {
      method: 'POST',
      body: JSON.stringify({ message, conversation_id: conversationId })
    }),
  searchKnowledge: (query, topK) =>
    requestJson<{ results: SearchResult[] }>('/api/knowledge/search', {
      method: 'POST',
      body: JSON.stringify({ query, top_k: topK })
    }),
  architecture: () => requestJson<AgentArchitecture>('/api/agent/architecture'),
  createKnowledge: (payload) =>
    requestJson<{ chunk: KnowledgeChunk }>('/api/knowledge', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  deleteKnowledge: (chunkId) =>
    requestJson<{ ok: boolean; id: string }>(`/api/knowledge/${encodeURIComponent(chunkId)}`, {
      method: 'DELETE'
    }),
  testGuardrails: (message) =>
    requestJson<GuardrailTestResult>('/api/guardrails/test', {
      method: 'POST',
      body: JSON.stringify({ message })
    }),
  safetyEvents: () => requestJson<{ events: SafetyEvent[] }>('/api/safety-events'),
  sendFeedback: (messageId, rating, note = '') =>
    requestJson<{ ok: boolean }>('/api/feedback', {
      method: 'POST',
      body: JSON.stringify({ message_id: messageId, rating, note })
    }),
  documents: () => requestJson<{ documents: DocumentInfo[] }>('/api/documents'),
  uploadDocument: async (file, defaultCategory = 'spec') => {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('default_category', defaultCategory);
    const response = await fetch('/api/knowledge/upload', {
      method: 'POST',
      body: formData
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw new Error(detail.detail || `${response.status} ${response.statusText}`);
    }
    return response.json();
  },
  deleteDocument: (docName) =>
    requestJson<{ ok: boolean; doc_name: string; removed_chunks: number }>(
      `/api/documents/${encodeURIComponent(docName)}`,
      { method: 'DELETE' }
    )
};
