import { FormEvent, useEffect, useState } from 'react';

import {
  AgentArchitecture,
  ApiClient,
  AssetItem,
  Conversation,
  ConversationDetail,
  DocumentInfo,
  GuardrailTestResult,
  Health,
  KnowledgeChunk,
  KnowledgeChunkCreatePayload,
  RuntimeSettings,
  SafetyEvent,
  SearchResult,
  httpApi
} from './api';
import { AdminConsole, AdminTabId } from './components/AdminConsole';
import { CustomerStorefront, LocalMessage } from './components/CustomerStorefront';

export type { ApiClient } from './api';

export type AppMode = 'admin' | 'customer';

type AppProps = {
  api?: ApiClient;
  mode?: AppMode;
};

const emptyHealth: Health = {
  ok: false,
  database: 'loading',
  model_available: false,
  model_name: 'deepseek-flash',
  thinking_mode: 'off',
  knowledge_count: 0,
  metrics: {
    conversation_count: 0,
    message_count: 0,
    safety_count: 0,
    knowledge_count: 0
  }
};

const DEFAULT_PROMPT =
  '你是 AOC 智能眼镜（AOC Glasses / ACA 5251 & ACA 5231）官方 AI 导购与技术客服专家。你的核心职责：1）先直接给出明确结论和可落地步骤，结构清晰易读；2）优先精准提取投屏连接流程、设备 DP 适配判断、0-600° 近视调节、OSD/2D-3D 按键操作与故障排查要点；3）结合用户的实际使用场景（办公汇报、沉浸学习、商旅飞行、硬核电竞、居家观影）给出差异化建议；4）在回答末尾自然提出一个聚焦的追问（如确认设备型号、接口或近视度数），推进选型决策；5）严格基于知识库与工具核验结果回答，绝不编造参数，也不承诺未确认的价格、实时库存或物流时效。';

const emptySettings: RuntimeSettings = {
  top_k: 3,
  max_context_chunks: 5,
  safety_enabled: true,
  web_search_enabled: true,
  web_search_max_results: 4,
  language_mode: 'auto',
  answer_style: 'professional',
  model_name: 'deepseek-flash',
  thinking_mode: 'off',
  context_compression: true,
  proactive_guide: true,
  system_prompt: DEFAULT_PROMPT
};

export default function App({ api = httpApi, mode = 'admin' }: AppProps) {
  const [activeTab, setActiveTab] = useState<AdminTabId>('dashboard');
  const [health, setHealth] = useState<Health>(emptyHealth);
  const [architecture, setArchitecture] = useState<AgentArchitecture | null>(null);
  const [assets, setAssets] = useState<AssetItem[]>([]);
  const [chunks, setChunks] = useState<KnowledgeChunk[]>([]);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [settings, setSettings] = useState<RuntimeSettings>(emptySettings);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [safetyEvents, setSafetyEvents] = useState<SafetyEvent[]>([]);
  const [messages, setMessages] = useState<LocalMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const [ragQuery, setRagQuery] = useState('Type-C DisplayPort 怎么连接');
  const [ragResults, setRagResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    void loadInitialData();
  }, [api, mode]);

  async function loadInitialData() {
    try {
      const archPromise = api.architecture ? api.architecture().catch(() => null) : Promise.resolve(null);
      if (mode === 'customer') {
        const [healthData, assetData, settingsData, archData] = await Promise.all([
          api.health(),
          api.assets(),
          api.settings(),
          archPromise
        ]);
        setHealth(healthData);
        setAssets(assetData.assets);
        setSettings(settingsData);
        setArchitecture(archData);
        setNotice('');
        return;
      }

      const safetyPromise = api.safetyEvents
        ? api.safetyEvents().catch(() => ({ events: [] }))
        : Promise.resolve({ events: [] });
      const docsPromise = api.documents
        ? api.documents().catch(() => ({ documents: [] }))
        : Promise.resolve({ documents: [] });

      const [healthData, assetData, knowledgeData, settingsData, conversationData, archData, safetyData, docsData] =
        await Promise.all([
          api.health(),
          api.assets(),
          api.knowledge(),
          api.settings(),
          api.conversations(),
          archPromise,
          safetyPromise,
          docsPromise
        ]);
      setHealth(healthData);
      setAssets(assetData.assets);
      setChunks(knowledgeData.chunks);
      setDocuments(docsData.documents);
      setSettings(settingsData);
      setConversations(conversationData.conversations);
      setArchitecture(archData);
      setSafetyEvents(safetyData.events);
      setNotice('');
    } catch (error) {
      setNotice(error instanceof Error ? error.message : '无法加载后端数据');
    }
  }

  async function sendMessage(event?: FormEvent, overrideText?: string) {
    event?.preventDefault();
    const trimmed = (overrideText ?? message).trim();
    if (!trimmed || loading) return;

    const userMessage: LocalMessage = {
      id: `local-${Date.now()}`,
      role: 'user',
      content: trimmed
    };
    setMessages((current) => [...current, userMessage]);
    if (overrideText === undefined) {
      setMessage('');
    }
    setLoading(true);
    try {
      const response = await api.chat(trimmed, conversationId);
      setConversationId(response.conversation_id);
      setMessages((current) => [
        ...current,
        {
          id: response.message_id,
          role: 'assistant',
          content: response.answer,
          sources: response.sources,
          pdfCitations: response.pdf_citations,
          blocked: response.blocked,
          primaryDomainLabel: response.primary_domain_label,
          subScenarioLabel: response.sub_scenario_label,
          intentLabel: response.intent_label,
          mode: response.mode,
          latencyMs: response.latency_ms,
          deviceChecks: response.device_checks,
          sopCard: response.sop_card,
          suggestedFollowups: response.suggested_followups,
          tokenUsage: response.token_usage,
          agentTrace: response.agent_trace
        }
      ]);
      if (mode === 'admin') {
        await loadInitialData();
      }
    } catch (error) {
      setMessages((current) => [
        ...current,
        {
          id: `error-${Date.now()}`,
          role: 'assistant',
          content: error instanceof Error ? error.message : '聊天请求失败',
          blocked: true
        }
      ]);
    } finally {
      setLoading(false);
    }
  }

  function resetConversation() {
    setConversationId(null);
    setMessages([]);
  }

  async function handleFeedback(messageId: string, rating: number) {
    setMessages((current) =>
      current.map((item) => (item.id === messageId ? { ...item, feedback: rating >= 4 ? 'up' : 'down' } : item))
    );
    if (api.sendFeedback) {
      try {
        await api.sendFeedback(messageId, rating);
      } catch {
        // Non-blocking feedback
      }
    }
  }

  async function handleSettingsChange(values: Partial<RuntimeSettings>) {
    const updated = await api.updateSettings(values);
    setSettings(updated);
    const [healthData, archData] = await Promise.all([
      api.health(),
      api.architecture ? api.architecture().catch(() => null) : Promise.resolve(null)
    ]);
    setHealth(healthData);
    if (archData) setArchitecture(archData);
  }

  async function runRagSearch() {
    const response = await api.searchKnowledge(ragQuery, settings.top_k);
    setRagResults(response.results);
  }

  async function loadConversationDetail(id: string): Promise<ConversationDetail | null> {
    if (!api.conversationDetail) return null;
    try {
      return await api.conversationDetail(id);
    } catch {
      return null;
    }
  }

  async function handleCreateKnowledge(payload: KnowledgeChunkCreatePayload) {
    if (!api.createKnowledge) return;
    await api.createKnowledge(payload);
    await loadInitialData();
  }

  async function handleDeleteKnowledge(chunkId: string) {
    if (!api.deleteKnowledge) return;
    await api.deleteKnowledge(chunkId);
    await loadInitialData();
  }

  async function handleUploadDocument(file: File, defaultCategory: string): Promise<string> {
    if (!api.uploadDocument) return '当前模式不支持上传';
    const result = await api.uploadDocument(file, defaultCategory);
    await loadInitialData();
    return `已解析《${result.document.doc_name}》（${result.document.page_count} 页），切分为 ${result.document.chunk_count} 个片段并写入 FAISS 向量库！`;
  }

  async function handleDeleteDocument(docName: string) {
    if (!api.deleteDocument) return;
    await api.deleteDocument(docName);
    await loadInitialData();
  }

  async function handleTestGuardrails(text: string): Promise<GuardrailTestResult | null> {
    if (!api.testGuardrails) return null;
    return api.testGuardrails(text);
  }

  if (mode === 'customer') {
    return (
      <CustomerStorefront
        assets={assets}
        health={health}
        architecture={architecture}
        loading={loading}
        message={message}
        messages={messages}
        notice={notice}
        onMessageChange={setMessage}
        onRefresh={() => void loadInitialData()}
        onSend={sendMessage}
        onResetConversation={resetConversation}
        onFeedback={(id, rating) => void handleFeedback(id, rating)}
      />
    );
  }

  return (
    <AdminConsole
      activeTab={activeTab}
      onTabChange={setActiveTab}
      health={health}
      architecture={architecture}
      assets={assets}
      chunks={chunks}
      documents={documents}
      settings={settings}
      defaultPrompt={DEFAULT_PROMPT}
      conversations={conversations}
      safetyEvents={safetyEvents}
      ragQuery={ragQuery}
      ragResults={ragResults}
      notice={notice}
      onRefresh={() => void loadInitialData()}
      onRagQueryChange={setRagQuery}
      onRunRagSearch={() => void runRagSearch()}
      onSettingsChange={handleSettingsChange}
      onLoadConversationDetail={loadConversationDetail}
      onCreateKnowledge={handleCreateKnowledge}
      onDeleteKnowledge={handleDeleteKnowledge}
      onUploadDocument={handleUploadDocument}
      onDeleteDocument={handleDeleteDocument}
      onTestGuardrails={handleTestGuardrails}
    />
  );
}
