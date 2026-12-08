import { Activity, ChevronDown, GitBranch, Maximize2, Minimize2, ShieldAlert, X } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';

import { AgentArchitecture, AgentTraceStep } from '../api';

type Props = {
  architecture: AgentArchitecture | null;
  trace: AgentTraceStep[] | null;
  loading: boolean;
  modelName: string;
  dock?: 'bottom-left' | 'bottom-right';
  expandedExternal?: boolean;
  onExpandedChange?: (expanded: boolean) => void;
};

type NodeVisualState = 'idle' | 'running' | 'completed' | 'skipped' | 'blocked' | 'fallback';

const DOMAIN_LANES = [
  { id: 'presales_feature', short: '售前·功能', subs: '光学参数 / 设备适配 / 场景 / 竞品' },
  { id: 'tech_usage', short: '使用·排障', subs: '投屏连线 / 黑屏排障 / OSD·3D' },
  { id: 'aftersales_return', short: '售后·退换', subs: '退货SOP / 一年质保 / 破损缺件' },
  { id: 'order_logistics', short: '订单·物流', subs: '物流查询 / 包装清单 / 定制' }
];

const NODE_META: Record<string, { short: string; label: string; en: string; desc: string }> = {
  input_guardrail: {
    short: '输入护栏',
    label: '输入安全护栏',
    en: 'Input Guardrail',
    desc: '前置拦截 Prompt 注入、越权指令、API Key 与内部物流底价探测'
  },
  primary_classifier: {
    short: '一级分类',
    label: '一级客户场景分类',
    en: 'L1 Domain Router',
    desc: '先识别客户大类场景（售前功能 / 使用排障 / 售后退换 / 订单物流），并结合 SQLite 6 轮历史补全指代'
  },
  sub_scenario_router: {
    short: '二级专家',
    label: '二级细分专家派发',
    en: 'L2 Specialist Dispatch',
    desc: '按一级场景进一步细分至 12 个专业子场景（如退货挽留 SOP、黑屏排障、设备 DP 核验、一年质保等）'
  },
  pdf_spec_rag: {
    short: 'PDF RAG',
    label: 'PDF 技术手册 RAG',
    en: 'PDF Spec RAG (FAISS)',
    desc: '当询问产品细节、光学参数、连线或排障时触发：从 PDF 技术手册按页语义召回参数并标注页码溯源'
  },
  specialist_tool: {
    short: '专家工具',
    label: '专家工具与知识库',
    en: 'Specialist Tools & KB',
    desc: '协同通用知识库并按需触发：设备 DP 适配核验工具 / 退换售后 SOP 工具 / 联网搜索'
  },
  llm_synthesis: {
    short: 'DeepSeek',
    label: 'DeepSeek 专家合成',
    en: 'DeepSeek Engine',
    desc: '注入二级专家 SOP 指令 + 上下文压缩省 Token + DeepSeek V4.1-Flash / V4-Pro 生成回答'
  },
  output_guardrail: {
    short: '输出复检',
    label: '输出复检与入库',
    en: 'Output & Trace',
    desc: '敏感脱敏复检、来源溯源绑定、情境追问生成与 SQLite 记忆持久化'
  }
};

const RUNNING_SEQUENCE = [
  'input_guardrail',
  'primary_classifier',
  'sub_scenario_router',
  'pdf_spec_rag',
  'specialist_tool',
  'llm_synthesis',
  'output_guardrail'
];

function statusLabel(status: NodeVisualState): string {
  switch (status) {
    case 'completed':
      return '已完成';
    case 'running':
      return '执行中';
    case 'blocked':
      return '已拦截';
    case 'fallback':
      return '本地兜底';
    case 'skipped':
      return '已跳过';
    default:
      return '待命';
  }
}

const SPECIALIST_SHORT_NAMES: Record<string, string> = {
  画质与光学参数专家: '光学规格',
  设备适配核验专家: '设备适配',
  场景选型导购专家: '场景选型',
  竞品与品牌优势专家: '竞品对比',
  投屏连线与盒子专家: '投屏连线',
  '黑屏/模糊/无声排障专家': '故障排查',
  '灵动岛 OSD 与 2D/3D 专家': 'OSD·3D',
  '退货退款 SOP 与挽留专家': '退货退款',
  一年质保与维修换新专家: '一年质保',
  '破损/缺件应急处理专家': '破损缺件',
  订单与跨境物流专家: '跨境物流',
  包装清单与企业定制专家: '配件定制'
};

function compactSpecialistName(label?: string): string {
  if (!label) return '二级专家';
  return SPECIALIST_SHORT_NAMES[label] || label.replace(/专家$/, '').slice(0, 4);
}

export function AgentFlowchartCorner({
  architecture,
  trace,
  loading,
  modelName,
  dock = 'bottom-left',
  expandedExternal,
  onExpandedChange
}: Props) {
  const [collapsed, setCollapsed] = useState(false);
  const [internalExpanded, setInternalExpanded] = useState(false);
  const [selectedNodeId, setSelectedNodeId] = useState<string>('sub_scenario_router');
  const [runningTick, setRunningTick] = useState(0);

  const expanded = expandedExternal ?? internalExpanded;
  const setExpanded = (val: boolean) => {
    setInternalExpanded(val);
    onExpandedChange?.(val);
  };

  useEffect(() => {
    if (!expanded) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setExpanded(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [expanded]);

  useEffect(() => {
    if (!loading) {
      setRunningTick(0);
      return;
    }
    const timer = window.setInterval(() => {
      setRunningTick((prev) => (prev + 1) % RUNNING_SEQUENCE.length);
    }, 420);
    return () => window.clearInterval(timer);
  }, [loading]);

  const traceMap = useMemo(() => {
    const map: Record<string, AgentTraceStep> = {};
    for (const step of trace || []) {
      map[step.id] = step;
    }
    return map;
  }, [trace]);

  const activeDomain = useMemo(() => {
    const l1 = traceMap.primary_classifier?.detail as Record<string, unknown> | undefined;
    return typeof l1?.primary_domain === 'string' ? l1.primary_domain : null;
  }, [traceMap]);

  const activeSubLabel = useMemo(() => {
    const l2 = traceMap.sub_scenario_router?.detail as Record<string, unknown> | undefined;
    return typeof l2?.sub_scenario_label === 'string' ? l2.sub_scenario_label : undefined;
  }, [traceMap]);

  const pdfPagesBadge = useMemo(() => {
    const detail = traceMap.pdf_spec_rag?.detail as Record<string, unknown> | undefined;
    const pages = Array.isArray(detail?.pages_hit) ? (detail?.pages_hit as string[]) : [];
    return pages.slice(0, 2).join('/');
  }, [traceMap]);

  const nodeStates = useMemo(() => {
    const states: Record<string, NodeVisualState> = {};
    Object.keys(NODE_META).forEach((id) => {
      if (loading) {
        const myIdx = RUNNING_SEQUENCE.indexOf(id);
        if (myIdx === -1) {
          states[id] = 'idle';
        } else if (myIdx < runningTick) {
          states[id] = 'completed';
        } else if (myIdx === runningTick) {
          states[id] = 'running';
        } else {
          states[id] = 'idle';
        }
      } else if (traceMap[id]) {
        states[id] = traceMap[id].status as NodeVisualState;
      } else {
        states[id] = 'idle';
      }
    });
    return states;
  }, [loading, runningTick, traceMap]);

  const isBlocked = nodeStates.input_guardrail === 'blocked';
  const totalLatency = useMemo(() => {
    if (!trace || trace.length === 0) return 0;
    return trace.reduce((sum, step) => sum + (step.duration_ms || 0), 0);
  }, [trace]);

  const overallStatusText = loading
    ? `路由中 · ${NODE_META[RUNNING_SEQUENCE[runningTick]]?.short}`
    : isBlocked
      ? '安全护栏已拦截'
      : trace && trace.length > 0
        ? `${compactSpecialistName(activeSubLabel)} · ${totalLatency}ms`
        : '4 大类 → 12 细分专家';

  const selectedTrace = traceMap[selectedNodeId];
  const selectedMeta = NODE_META[selectedNodeId] || NODE_META.sub_scenario_router;
  const archNode = architecture?.nodes.find((n) => n.id === selectedNodeId);

  const openInspector = (nodeId: string) => {
    setSelectedNodeId(nodeId);
    setExpanded(true);
  };

  return (
    <>
      <aside className={`agent-corner-hud ${dock} ${collapsed ? 'is-collapsed' : ''}`} aria-label="Agent 架构流程图">
        {collapsed ? (
          <button
            className="agent-corner-pill"
            type="button"
            onClick={() => setCollapsed(false)}
            title="展开角落 Agent 流程图"
          >
            <span className={`flow-dot ${loading ? 'running' : isBlocked ? 'blocked' : trace ? 'completed' : 'idle'}`} />
            <GitBranch size={14} />
            <span>Agent 分层流程图</span>
            <span className="pill-meta">{overallStatusText}</span>
          </button>
        ) : (
          <div className="agent-corner-card">
            <div className="agent-corner-header">
              <div className="agent-corner-title">
                <span className={`flow-dot ${loading ? 'running' : isBlocked ? 'blocked' : trace ? 'completed' : 'idle'}`} />
                <strong>Agent 分层路由图</strong>
                <span className="corner-badge">{overallStatusText}</span>
              </div>
              <div className="agent-corner-actions">
                <button
                  type="button"
                  className="corner-icon-btn"
                  onClick={() => setExpanded(true)}
                  aria-label="放大查看完整交互式架构图"
                  title="放大查看完整交互式架构图"
                >
                  <Maximize2 size={13} />
                </button>
                <button
                  type="button"
                  className="corner-icon-btn"
                  onClick={() => setCollapsed(true)}
                  aria-label="收起为角标"
                  title="收起为角标"
                >
                  <ChevronDown size={14} />
                </button>
              </div>
            </div>

            <div className="corner-svg-stage">
              <svg
                viewBox="0 0 436 132"
                className="corner-flow-svg"
                role="img"
                aria-label="AOC 智能眼镜一级分类到二级专家分层路由流程图"
              >
                <defs>
                  <marker id="arrow-idle" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">
                    <path d="M 0 1 L 7 4 L 0 7 z" fill="#94a3b8" />
                  </marker>
                  <marker id="arrow-active" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">
                    <path d="M 0 1 L 7 4 L 0 7 z" fill="#1d5bff" />
                  </marker>
                  <marker id="arrow-blocked" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="5" markerHeight="5" orient="auto">
                    <path d="M 0 1 L 7 4 L 0 7 z" fill="#dc2626" />
                  </marker>
                </defs>

                {/* Guardrail -> L1 Classifier */}
                <MiniEdge
                  d="M 64 56 L 78 56"
                  active={!isBlocked && (nodeStates.primary_classifier === 'completed' || nodeStates.primary_classifier === 'running')}
                  running={loading && runningTick === 1}
                />

                {/* L1 Classifier -> 4 Primary Domain Lanes */}
                {DOMAIN_LANES.map((lane, idx) => {
                  const laneY = 17 + idx * 30;
                  const isHit = activeDomain === lane.id;
                  const laneDim = Boolean(activeDomain && !isHit) || isBlocked;
                  const dIn = `M 140 56 C 150 56, 148 ${laneY}, 158 ${laneY}`;
                  const dOut = `M 222 ${laneY} C 232 ${laneY}, 230 56, 240 56`;
                  return (
                    <g key={lane.id}>
                      <MiniEdge d={dIn} active={isHit} running={loading && runningTick === 2 && idx === 0} />
                      <MiniEdge d={dOut} active={isHit} running={false} />
                      <g
                        className={`mini-lane-pill ${isHit ? 'is-hit' : ''} ${laneDim ? 'is-dim' : ''}`}
                        onClick={() => openInspector('primary_classifier')}
                        role="button"
                        tabIndex={0}
                      >
                        <rect x="160" y={laneY - 11} width="62" height="22" rx="6" />
                        <text x="191" y={laneY + 3.5} textAnchor="middle">
                          {lane.short}
                        </text>
                      </g>
                    </g>
                  );
                })}

                {/* L2 Specialist -> Parallel PDF RAG (top) & Specialist Tools (bottom) -> DeepSeek */}
                <MiniEdge
                  d="M 294 50 C 304 50, 303 28, 313 28"
                  active={nodeStates.pdf_spec_rag === 'completed' || nodeStates.pdf_spec_rag === 'running'}
                  running={loading && runningTick === 3}
                />
                <MiniEdge
                  d="M 294 62 C 304 62, 303 84, 313 84"
                  active={nodeStates.specialist_tool === 'completed' || nodeStates.specialist_tool === 'running'}
                  running={loading && runningTick === 4}
                />
                <MiniEdge
                  d="M 374 28 C 382 28, 382 50, 389 50"
                  active={nodeStates.pdf_spec_rag === 'completed' && (nodeStates.llm_synthesis === 'completed' || nodeStates.llm_synthesis === 'fallback' || nodeStates.llm_synthesis === 'running')}
                  running={loading && runningTick >= 5}
                />
                <MiniEdge
                  d="M 374 84 C 382 84, 382 62, 389 62"
                  active={nodeStates.specialist_tool === 'completed' && (nodeStates.llm_synthesis === 'completed' || nodeStates.llm_synthesis === 'fallback' || nodeStates.llm_synthesis === 'running')}
                  running={loading && runningTick >= 5}
                />

                {/* Guardrail reject branch */}
                <path
                  d="M 35 74 L 35 100"
                  className={`flow-edge ${isBlocked ? 'blocked' : 'muted'}`}
                  markerEnd={isBlocked ? 'url(#arrow-blocked)' : 'url(#arrow-idle)'}
                />
                <g className={`mini-reject-pill ${isBlocked ? 'active' : ''}`}>
                  <rect x="6" y="102" width="58" height="20" rx="5" />
                  <text x="35" y="115" textAnchor="middle">
                    拦截拒答
                  </text>
                </g>

                {/* Main Mini Nodes */}
                <MiniNode
                  id="input_guardrail"
                  x={6}
                  y={38}
                  w={58}
                  h={36}
                  label="输入护栏"
                  state={nodeStates.input_guardrail}
                  ms={traceMap.input_guardrail?.duration_ms}
                  onClick={openInspector}
                />
                <MiniNode
                  id="primary_classifier"
                  x={80}
                  y={38}
                  w={60}
                  h={36}
                  label="一级分类"
                  state={nodeStates.primary_classifier}
                  ms={traceMap.primary_classifier?.duration_ms}
                  onClick={openInspector}
                />
                <MiniNode
                  id="sub_scenario_router"
                  x={240}
                  y={38}
                  w={54}
                  h={36}
                  label={compactSpecialistName(activeSubLabel)}
                  state={nodeStates.sub_scenario_router}
                  ms={traceMap.sub_scenario_router?.duration_ms}
                  onClick={openInspector}
                />
                <MiniNode
                  id="pdf_spec_rag"
                  x={315}
                  y={11}
                  w={59}
                  h={34}
                  label="PDF RAG"
                  subOverride={pdfPagesBadge || undefined}
                  state={nodeStates.pdf_spec_rag}
                  ms={traceMap.pdf_spec_rag?.duration_ms}
                  onClick={openInspector}
                />
                <MiniNode
                  id="specialist_tool"
                  x={315}
                  y={67}
                  w={59}
                  h={34}
                  label="工具/SOP"
                  state={nodeStates.specialist_tool}
                  ms={traceMap.specialist_tool?.duration_ms}
                  onClick={openInspector}
                />
                <MiniNode
                  id="llm_synthesis"
                  x={391}
                  y={38}
                  w={41}
                  h={36}
                  label="合成"
                  state={nodeStates.llm_synthesis}
                  ms={traceMap.llm_synthesis?.duration_ms}
                  onClick={openInspector}
                />
              </svg>
            </div>

            <div className="agent-corner-footer">
              <span className="corner-hint">一级分场景 → 二级细分专家 · 点击节点查详情</span>
              <button type="button" className="corner-link-btn" onClick={() => setExpanded(true)}>
                展开架构图
              </button>
            </div>
          </div>
        )}
      </aside>

      {expanded && (
        <div
          className="flow-modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-label="AOC 智能眼镜 Agent 完整架构流程图"
          onClick={() => setExpanded(false)}
        >
          <div className="flow-modal-card" onClick={(event) => event.stopPropagation()}>
            <div className="flow-modal-header">
              <div>
                <div className="flow-modal-eyebrow">HIERARCHICAL AGENT ARCHITECTURE · L1 DOMAIN → L2 SPECIALIST</div>
                <h3>AOC 智能眼镜分层多场景客服 Agent 架构图</h3>
              </div>
              <div className="flow-modal-tools">
                <span className={`flow-status-chip ${loading ? 'running' : isBlocked ? 'blocked' : trace ? 'completed' : 'idle'}`}>
                  <Activity size={13} />
                  <span>{overallStatusText}</span>
                </span>
                <button
                  type="button"
                  className="corner-icon-btn large"
                  onClick={() => setExpanded(false)}
                  aria-label="关闭架构图"
                >
                  <X size={16} />
                </button>
              </div>
            </div>

            <div className="flow-modal-canvas">
              <svg viewBox="0 0 980 300" className="full-flow-svg">
                <defs>
                  <pattern id="blue-arch-grid" width="24" height="24" patternUnits="userSpaceOnUse">
                    <path d="M 24 0 L 0 0 0 24" fill="none" stroke="rgba(29, 91, 255, 0.07)" strokeWidth="1" />
                  </pattern>
                  <marker id="full-arrow-idle" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
                    <path d="M 0 1 L 7 4 L 0 7 z" fill="#94a3b8" />
                  </marker>
                  <marker id="full-arrow-active" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
                    <path d="M 0 1 L 7 4 L 0 7 z" fill="#1d5bff" />
                  </marker>
                  <marker id="full-arrow-blocked" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
                    <path d="M 0 1 L 7 4 L 0 7 z" fill="#dc2626" />
                  </marker>
                </defs>

                <rect x="0" y="0" width="980" height="300" fill="url(#blue-arch-grid)" rx="10" />

                {/* Memory feedback arc */}
                <path
                  d="M 918 166 L 918 278 L 210 278 L 210 168"
                  fill="none"
                  stroke="rgba(29, 91, 255, 0.42)"
                  strokeWidth="1.5"
                  strokeDasharray="5 4"
                  markerEnd="url(#full-arrow-active)"
                />
                <rect x="466" y="266" width="194" height="22" rx="11" fill="#ffffff" stroke="#bfd6fa" />
                <text x="563" y="280" textAnchor="middle" fill="#1d5bff" fontSize="10.5" fontFamily="JetBrains Mono, monospace">
                  SQLite 6 轮多轮上下文记忆回环
                </text>

                {/* Guardrail reject branch */}
                <path
                  d="M 74 166 L 74 206"
                  fill="none"
                  stroke={isBlocked ? '#dc2626' : '#94a3b8'}
                  strokeWidth={isBlocked ? '2.2' : '1.4'}
                  markerEnd={isBlocked ? 'url(#full-arrow-blocked)' : 'url(#full-arrow-idle)'}
                />
                <g className={`full-reject-box ${isBlocked ? 'active' : ''}`}>
                  <rect x="16" y="208" width="116" height="36" rx="8" />
                  <text x="74" y="224" textAnchor="middle" className="full-node-title">
                    安全拒答出口
                  </text>
                  <text x="74" y="238" textAnchor="middle" className="full-node-sub">
                    写入 safety_events
                  </text>
                </g>

                {/* Guardrail -> L1 */}
                <FullEdge
                  d="M 132 134 L 154 134"
                  label=""
                  lx={0}
                  ly={0}
                  lw={0}
                  active={!isBlocked && (nodeStates.primary_classifier === 'completed' || nodeStates.primary_classifier === 'running')}
                />

                {/* L1 -> 4 Primary Domain Cards -> L2 Specialist */}
                {DOMAIN_LANES.map((lane, idx) => {
                  const y = 16 + idx * 60;
                  const cy = y + 24;
                  const isHit = activeDomain === lane.id;
                  const isDim = Boolean(activeDomain && !isHit) || isBlocked;
                  return (
                    <g key={lane.id}>
                      <path
                        d={`M 264 134 C 286 134, 286 ${cy}, 310 ${cy}`}
                        fill="none"
                        stroke={isHit ? '#1d5bff' : '#cbd5e1'}
                        strokeWidth={isHit ? '2.3' : '1.3'}
                        markerEnd={isHit ? 'url(#full-arrow-active)' : 'url(#full-arrow-idle)'}
                      />
                      <path
                        d={`M 476 ${cy} C 500 ${cy}, 500 134, 520 134`}
                        fill="none"
                        stroke={isHit ? '#1d5bff' : '#cbd5e1'}
                        strokeWidth={isHit ? '2.3' : '1.3'}
                        markerEnd={isHit ? 'url(#full-arrow-active)' : 'url(#full-arrow-idle)'}
                      />
                      <g
                        className={`domain-lane-card ${isHit ? 'is-hit' : ''} ${isDim ? 'is-dim' : ''}`}
                        onClick={() => setSelectedNodeId('sub_scenario_router')}
                        role="button"
                        tabIndex={0}
                      >
                        <rect x="312" y={y} width="164" height="48" rx="9" />
                        <text x="324" y={y + 20} className="domain-card-title">
                          {lane.short}
                        </text>
                        <text x="324" y={y + 37} className="domain-card-sub">
                          {lane.subs}
                        </text>
                      </g>
                    </g>
                  );
                })}

                {/* L2 Specialist -> Parallel PDF Spec RAG & Specialist Tools -> DeepSeek -> Output */}
                <FullEdge
                  d="M 632 124 C 646 124, 646 72, 662 72"
                  label="产品细节"
                  lx={624}
                  ly={68}
                  lw={48}
                  active={nodeStates.pdf_spec_rag === 'completed' || nodeStates.pdf_spec_rag === 'running'}
                />
                <FullEdge
                  d="M 632 144 C 646 144, 646 196, 662 196"
                  label="工具/SOP"
                  lx={624}
                  ly={202}
                  lw={50}
                  active={nodeStates.specialist_tool === 'completed' || nodeStates.specialist_tool === 'running'}
                />
                <FullEdge
                  d="M 762 72 C 776 72, 776 124, 790 124"
                  label=""
                  lx={0}
                  ly={0}
                  lw={0}
                  active={nodeStates.pdf_spec_rag === 'completed' && nodeStates.llm_synthesis !== 'idle' && nodeStates.llm_synthesis !== 'skipped'}
                />
                <FullEdge
                  d="M 762 196 C 776 196, 776 144, 790 144"
                  label=""
                  lx={0}
                  ly={0}
                  lw={0}
                  active={nodeStates.specialist_tool === 'completed'}
                />
                <FullEdge
                  d="M 874 134 L 888 134"
                  label=""
                  lx={0}
                  ly={0}
                  lw={0}
                  active={nodeStates.output_guardrail === 'completed' || nodeStates.output_guardrail === 'running'}
                />

                {/* Core Interactive Nodes */}
                <FullNode
                  id="input_guardrail"
                  x={16}
                  y={102}
                  w={116}
                  h={64}
                  title="输入安全护栏"
                  sub="注入 · 密钥拦截"
                  state={nodeStates.input_guardrail}
                  ms={traceMap.input_guardrail?.duration_ms}
                  selected={selectedNodeId === 'input_guardrail'}
                  onSelect={setSelectedNodeId}
                />
                <FullNode
                  id="primary_classifier"
                  x={156}
                  y={102}
                  w={108}
                  h={64}
                  title="一级场景分类"
                  sub="4 大类 + 记忆"
                  state={nodeStates.primary_classifier}
                  ms={traceMap.primary_classifier?.duration_ms}
                  selected={selectedNodeId === 'primary_classifier'}
                  onSelect={setSelectedNodeId}
                />
                <FullNode
                  id="sub_scenario_router"
                  x={522}
                  y={102}
                  w={110}
                  h={64}
                  title="二级专家细分"
                  sub={compactSpecialistName(activeSubLabel)}
                  state={nodeStates.sub_scenario_router}
                  ms={traceMap.sub_scenario_router?.duration_ms}
                  selected={selectedNodeId === 'sub_scenario_router'}
                  onSelect={setSelectedNodeId}
                />
                <FullNode
                  id="pdf_spec_rag"
                  x={664}
                  y={40}
                  w={98}
                  h={64}
                  title="PDF 手册 RAG"
                  sub={pdfPagesBadge ? `命中 ${pdfPagesBadge}` : 'FAISS · 页码溯源'}
                  state={nodeStates.pdf_spec_rag}
                  ms={traceMap.pdf_spec_rag?.duration_ms}
                  selected={selectedNodeId === 'pdf_spec_rag'}
                  onSelect={setSelectedNodeId}
                />
                <FullNode
                  id="specialist_tool"
                  x={664}
                  y={164}
                  w={98}
                  h={64}
                  title="工具 & 知识库"
                  sub="DP / SOP / 联网"
                  state={nodeStates.specialist_tool}
                  ms={traceMap.specialist_tool?.duration_ms}
                  selected={selectedNodeId === 'specialist_tool'}
                  onSelect={setSelectedNodeId}
                />
                <FullNode
                  id="llm_synthesis"
                  x={792}
                  y={102}
                  w={82}
                  h={64}
                  title="DeepSeek"
                  sub="压缩合成"
                  state={nodeStates.llm_synthesis}
                  ms={traceMap.llm_synthesis?.duration_ms}
                  selected={selectedNodeId === 'llm_synthesis'}
                  onSelect={setSelectedNodeId}
                />
                <FullNode
                  id="output_guardrail"
                  x={890}
                  y={102}
                  w={74}
                  h={64}
                  title="输出复检"
                  sub="溯源入库"
                  state={nodeStates.output_guardrail}
                  ms={traceMap.output_guardrail?.duration_ms}
                  selected={selectedNodeId === 'output_guardrail'}
                  onSelect={setSelectedNodeId}
                />
              </svg>
            </div>

            <div className="flow-inspector">
              <div className="flow-inspector-head">
                <div>
                  <span className="inspector-en">{selectedMeta.en}</span>
                  <h4>{selectedMeta.label}</h4>
                </div>
                <div className="inspector-badges">
                  <span className={`inspector-state ${nodeStates[selectedNodeId]}`}>
                    {nodeStates[selectedNodeId] === 'blocked' && <ShieldAlert size={13} />}
                    {statusLabel(nodeStates[selectedNodeId])}
                  </span>
                  {selectedTrace && <span className="inspector-ms">{selectedTrace.duration_ms} ms</span>}
                </div>
              </div>
              <p className="inspector-desc">{archNode?.role || selectedMeta.desc}</p>
              {selectedTrace ? (
                <div className="inspector-runtime">
                  <div className="inspector-summary">
                    <span>本次执行摘要</span>
                    <strong>{selectedTrace.summary}</strong>
                  </div>
                  {selectedTrace.detail && Object.keys(selectedTrace.detail).length > 0 && (
                    <pre className="inspector-json">{JSON.stringify(selectedTrace.detail, null, 2)}</pre>
                  )}
                </div>
              ) : (
                <div className="inspector-empty">
                  试着问一个“产品功能”、“投屏黑屏”、“申请退货”或“订单物流”问题，这里将实时高亮对应的一级大类与二级细分专家链路。
                </div>
              )}
            </div>

            <div className="flow-modal-footer">
              <div className="flow-legend">
                <span><i className="legend-dot completed" /> 已完成 / 命中分支</span>
                <span><i className="legend-dot running" /> 执行中</span>
                <span><i className="legend-dot blocked" /> 护栏拦截</span>
                <span><i className="legend-dot fallback" /> 本地兜底</span>
                <span><i className="legend-dot skipped" /> 未触发跳过</span>
              </div>
              <button type="button" className="flow-close-btn" onClick={() => setExpanded(false)}>
                <Minimize2 size={14} />
                <span>返回工作台</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

function MiniEdge({ d, active, running }: { d: string; active: boolean; running: boolean }) {
  return (
    <g>
      <path
        d={d}
        className={`flow-edge ${active ? 'active' : ''}`}
        markerEnd={active ? 'url(#arrow-active)' : 'url(#arrow-idle)'}
      />
      {running && (
        <circle r="2.6" fill="#1d5bff">
          <animateMotion dur="0.65s" repeatCount="indefinite" path={d} />
        </circle>
      )}
    </g>
  );
}

function MiniNode({
  id,
  x,
  y,
  w,
  h,
  label,
  subOverride,
  state,
  ms,
  onClick
}: {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  label: string;
  subOverride?: string;
  state: NodeVisualState;
  ms?: number;
  onClick(id: string): void;
}) {
  const subText =
    state === 'running'
      ? '运行中'
      : subOverride && state === 'completed'
        ? subOverride
        : ms !== undefined && state !== 'skipped'
          ? `${ms}ms`
          : statusLabel(state);
  return (
    <g className={`mini-node state-${state}`} onClick={() => onClick(id)} role="button" tabIndex={0}>
      <rect x={x} y={y} width={w} height={h} rx="7" />
      <text x={x + w / 2} y={y + 14} textAnchor="middle" className="mini-node-label">
        {label}
      </text>
      <text x={x + w / 2} y={y + 26} textAnchor="middle" className="mini-node-ms">
        {subText}
      </text>
    </g>
  );
}

function FullEdge({
  d,
  label,
  lx,
  ly,
  lw,
  active
}: {
  d: string;
  label: string;
  lx: number;
  ly: number;
  lw: number;
  active: boolean;
}) {
  return (
    <g>
      <path
        d={d}
        fill="none"
        stroke={active ? '#1d5bff' : '#cbd5e1'}
        strokeWidth={active ? '2.2' : '1.4'}
        markerEnd={active ? 'url(#full-arrow-active)' : 'url(#full-arrow-idle)'}
      />
      {label && lw > 0 && (
        <g>
          <rect
            x={lx - lw / 2}
            y={ly - 9}
            width={lw}
            height={17}
            rx={5}
            fill="#ffffff"
            stroke={active ? '#93c5fd' : '#e2e8f0'}
          />
          <text x={lx} y={ly + 3} textAnchor="middle" fill={active ? '#1d5bff' : '#64748b'} fontSize="9.5">
            {label}
          </text>
        </g>
      )}
    </g>
  );
}

function FullNode({
  id,
  x,
  y,
  w,
  h,
  title,
  sub,
  state,
  ms,
  selected,
  onSelect
}: {
  id: string;
  x: number;
  y: number;
  w: number;
  h: number;
  title: string;
  sub: string;
  state: NodeVisualState;
  ms?: number;
  selected: boolean;
  onSelect(id: string): void;
}) {
  return (
    <g
      className={`full-node state-${state} ${selected ? 'is-selected' : ''}`}
      onClick={() => onSelect(id)}
      role="button"
      tabIndex={0}
    >
      <rect x={x} y={y} width={w} height={h} rx="10" />
      <circle cx={x + 12} cy={y + 17} r="3.6" className="full-node-dot" />
      <text x={x + 21} y={y + 21} className="full-node-title">
        {title}
      </text>
      <text x={x + 11} y={y + 38} className="full-node-sub">
        {sub}
      </text>
      <text x={x + 11} y={y + 53} className="full-node-meta">
        {statusLabel(state)}
        {ms !== undefined && state !== 'skipped' ? ` · ${ms}ms` : ''}
      </text>
    </g>
  );
}
