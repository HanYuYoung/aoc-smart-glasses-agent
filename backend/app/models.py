from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class KnowledgeChunk:
    id: str
    title: str
    category: str
    body: str
    source: str
    tags: list[str] = field(default_factory=list)
    source_type: str = "seed"  # seed | pdf | document | custom
    doc_name: str = ""
    page_num: int = 0


@dataclass(frozen=True)
class RetrievalResult:
    chunk: KnowledgeChunk
    score: float
    vector_score: float = 0.0
    lexical_score: float = 0.0
    boost_score: float = 0.0


@dataclass(frozen=True)
class GuardrailResult:
    blocked: bool
    reason: str
    message: str
    matched_rule: str = ""


@dataclass(frozen=True)
class AgentTraceStep:
    id: str
    label: str
    status: str  # completed | skipped | blocked | fallback
    duration_ms: int
    summary: str
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "status": self.status,
            "duration_ms": self.duration_ms,
            "summary": self.summary,
            "detail": self.detail,
        }


DEFAULT_SYSTEM_PROMPT = (
    "你是 AOC 智能眼镜（AOC Glasses / ACA 5251 & ACA 5231）官方 AI 导购与技术客服专家。"
    "你的核心职责：1）先直接给出明确结论和可落地步骤，结构清晰易读；"
    "2）优先精准提取投屏连接流程、设备 DP 适配判断、0-600° 近视调节、OSD/2D-3D 按键操作与故障排查要点；"
    "3）结合用户的实际使用场景（办公汇报、沉浸学习、商旅飞行、硬核电竞、居家观影）给出差异化建议；"
    "4）在回答末尾自然提出一个聚焦的追问（如确认设备型号、接口或近视度数），推进选型决策；"
    "5）严格基于知识库与工具核验结果回答，绝不编造参数，也不承诺未确认的价格、实时库存或物流时效。"
)


@dataclass
class RuntimeSettings:
    top_k: int = 3
    max_context_chunks: int = 5
    safety_enabled: bool = True
    web_search_enabled: bool = True
    web_search_max_results: int = 4
    language_mode: str = "auto"
    answer_style: str = "professional"
    model_name: str = "deepseek-flash"
    thinking_mode: str = "off"
    context_compression: bool = True
    proactive_guide: bool = True
    system_prompt: str = DEFAULT_SYSTEM_PROMPT
