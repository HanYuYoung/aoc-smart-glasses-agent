from __future__ import annotations

import time
from typing import Any

from app.database import Database
from app.models import AgentTraceStep, RetrievalResult
from app.services.agent_tools import (
    AfterSalesSOPTool,
    ContextCompressor,
    DeviceCompatibilityTool,
    FollowupGenerator,
    IntentRouter,
)
from app.services.guardrails import GuardrailService
from app.services.llm import LLMService
from app.services.retriever import KnowledgeRetriever
from app.services.web_search import WebSearchResult, WebSearchService


PRODUCT_DETAIL_DOMAINS = {"presales_feature", "tech_usage"}


class ChatService:
    def __init__(
        self,
        db: Database,
        guardrails: GuardrailService,
        retriever: KnowledgeRetriever,
        llm: LLMService,
        web_search: WebSearchService | None = None,
    ) -> None:
        self.db = db
        self.guardrails = guardrails
        self.retriever = retriever
        self.llm = llm
        self.web_search = web_search or WebSearchService()
        self.intent_router = IntentRouter()
        self.device_tool = DeviceCompatibilityTool()
        self.sop_tool = AfterSalesSOPTool()
        self.compressor = ContextCompressor()
        self.followups = FollowupGenerator()

    def handle(self, message: str, conversation_id: str | None) -> dict[str, Any]:
        started = time.perf_counter()
        is_new_conversation = not conversation_id
        if conversation_id and not self.db.conversation_exists(conversation_id):
            is_new_conversation = True
            conversation_id = None

        conversation_id = conversation_id or self.db.create_conversation(message)
        history = [] if is_new_conversation else self.db.get_recent_history(conversation_id, limit=6)
        self.db.add_message(conversation_id, "user", message)

        settings = self.db.get_settings()
        trace: list[AgentTraceStep] = []

        # Stage 1: Input Guardrail
        t0 = time.perf_counter()
        if settings.safety_enabled:
            safety = self.guardrails.analyze(message)
            guard_ms = max(1, round((time.perf_counter() - t0) * 1000))
            if safety.blocked:
                trace.append(
                    AgentTraceStep(
                        id="input_guardrail",
                        label="输入安全护栏",
                        status="blocked",
                        duration_ms=guard_ms,
                        summary=f"拦截触发：{safety.reason}",
                        detail={"reason": safety.reason, "matched_rule": safety.matched_rule},
                    )
                )
                for skipped_id, skipped_label in (
                    ("primary_classifier", "一级场景分类"),
                    ("sub_scenario_router", "二级专家细分"),
                    ("pdf_spec_rag", "PDF 手册 RAG"),
                    ("specialist_tool", "专家工具与知识库"),
                    ("llm_synthesis", "DeepSeek 合成"),
                    ("output_guardrail", "输出复检与入库"),
                ):
                    trace.append(
                        AgentTraceStep(
                            id=skipped_id,
                            label=skipped_label,
                            status="skipped",
                            duration_ms=0,
                            summary="请求已被安全护栏前置拦截",
                        )
                    )
                total_ms = round((time.perf_counter() - started) * 1000)
                trace_dicts = [step.to_dict() for step in trace]
                self.db.record_safety_event(conversation_id, message, safety.reason)
                assistant_id = self.db.add_message(
                    conversation_id,
                    "assistant",
                    safety.message,
                    blocked=True,
                    safety_reason=safety.reason,
                    sources=[],
                    mode="guardrail",
                    intent="security_blocked",
                    latency_ms=total_ms,
                    tokens_used=0,
                    agent_trace=trace_dicts,
                )
                return {
                    "conversation_id": conversation_id,
                    "message_id": assistant_id,
                    "answer": safety.message,
                    "blocked": True,
                    "safety_reason": safety.reason,
                    "sources": [],
                    "pdf_citations": [],
                    "mode": "guardrail",
                    "primary_domain": "security_blocked",
                    "primary_domain_label": "安全合规拦截",
                    "sub_scenario": "guardrail_reject",
                    "sub_scenario_label": "输入护栏拒答",
                    "intent": "security_blocked",
                    "intent_label": "安全合规拦截",
                    "detected_devices": [],
                    "device_checks": [],
                    "sop_card": None,
                    "suggested_followups": [
                        "AOC 智能眼镜的 900 nits、FOV 和瞳距具体参数是多少？",
                        "刚买回来想退货或申请一年质保怎么办理？",
                        "我的 iPhone 15 和 Steam Deck 怎么连接？",
                    ],
                    "token_usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "saved_pct": 0},
                    "agent_trace": trace_dicts,
                    "latency_ms": total_ms,
                }
            trace.append(
                AgentTraceStep(
                    id="input_guardrail",
                    label="输入安全护栏",
                    status="completed",
                    duration_ms=guard_ms,
                    summary="通过 Prompt 注入与敏感信息检测",
                    detail={"safety_enabled": True, "reason": "allowed"},
                )
            )
        else:
            trace.append(
                AgentTraceStep(
                    id="input_guardrail",
                    label="输入安全护栏",
                    status="skipped",
                    duration_ms=0,
                    summary="安全开关已关闭（演示模式）",
                    detail={"safety_enabled": False},
                )
            )

        # Stage 2: Level-1 Primary Customer Domain Classification + Memory Context
        t1 = time.perf_counter()
        analysis = self.intent_router.analyze(message, history=history)
        l1_ms = max(1, round((time.perf_counter() - t1) * 1000))
        history_turns = len(history) // 2
        l1_summary = f"大类：{analysis.primary_domain_label} · {'中文' if analysis.language == 'zh' else 'EN'}"
        if history_turns:
            l1_summary += f" · 记忆 {history_turns} 轮"
        if analysis.used_history_rewrite:
            l1_summary += " · 已补全指代"
        trace.append(
            AgentTraceStep(
                id="primary_classifier",
                label="一级场景分类",
                status="completed",
                duration_ms=l1_ms,
                summary=l1_summary,
                detail={
                    "primary_domain": analysis.primary_domain,
                    "primary_domain_label": analysis.primary_domain_label,
                    "language": analysis.language,
                    "history_messages": len(history),
                    "used_history_rewrite": analysis.used_history_rewrite,
                    "rewritten_query": analysis.rewritten_query,
                },
            )
        )

        # Stage 3: Level-2 Sub-Scenario Specialist Dispatch
        t2 = time.perf_counter()
        l2_ms = max(1, round((time.perf_counter() - t2) * 1000))
        is_product_detail_query = analysis.primary_domain in PRODUCT_DETAIL_DOMAINS
        trace.append(
            AgentTraceStep(
                id="sub_scenario_router",
                label="二级专家细分",
                status="completed",
                duration_ms=l2_ms,
                summary=f"派发至：{analysis.sub_scenario_label}",
                detail={
                    "primary_domain": analysis.primary_domain,
                    "sub_scenario": analysis.sub_scenario,
                    "sub_scenario_label": analysis.sub_scenario_label,
                    "triggers_pdf_rag": is_product_detail_query,
                    "preferred_categories": sorted(analysis.preferred_categories),
                    "scenarios": analysis.scenarios,
                    "detected_devices": analysis.detected_devices,
                },
            )
        )

        # Stage 4: PDF Technical Manual RAG (Triggered specifically on Product Details / Tech Usage)
        t3 = time.perf_counter()
        pdf_results: list[RetrievalResult] = []
        if is_product_detail_query and self.retriever.has_pdf_chunks:
            pdf_results = self.retriever.search_pdf(
                analysis.rewritten_query,
                top_k=min(3, settings.top_k),
                preferred_categories=analysis.preferred_categories,
            )
            pdf_ms = max(1, round((time.perf_counter() - t3) * 1000))
            pages_hit = sorted({f"P.{item.chunk.page_num}" for item in pdf_results if item.chunk.page_num})
            doc_names = sorted({item.chunk.doc_name for item in pdf_results if item.chunk.doc_name})
            trace.append(
                AgentTraceStep(
                    id="pdf_spec_rag",
                    label="PDF 手册 RAG",
                    status="completed",
                    duration_ms=pdf_ms,
                    summary=f"检索 PDF 命中 {len(pdf_results)} 段 · {'/'.join(pages_hit) or '已匹配'}",
                    detail={
                        "engine": self.retriever.engine,
                        "documents": doc_names,
                        "pages_hit": pages_hit,
                        "hits": [
                            {
                                "id": item.chunk.id,
                                "doc_name": item.chunk.doc_name,
                                "page_num": item.chunk.page_num,
                                "title": item.chunk.title,
                                "score": item.score,
                                "vector_score": item.vector_score,
                                "lexical_score": item.lexical_score,
                                "boost_score": item.boost_score,
                            }
                            for item in pdf_results
                        ],
                    },
                )
            )
        else:
            skip_reason = (
                "未上传 PDF 文档，回退常规知识库"
                if is_product_detail_query
                else "非产品细节咨询，跳过 PDF 规格手册，直连售后/订单 SOP"
            )
            trace.append(
                AgentTraceStep(
                    id="pdf_spec_rag",
                    label="PDF 手册 RAG",
                    status="skipped",
                    duration_ms=0,
                    summary=skip_reason,
                    detail={
                        "is_product_detail_query": is_product_detail_query,
                        "has_pdf_chunks": self.retriever.has_pdf_chunks,
                    },
                )
            )

        # Stage 5: General Knowledge Fallback/Merge + Specialist Tools (Device Tool / AfterSales SOP / Web Search)
        t4 = time.perf_counter()
        general_results = self.retriever.search(
            analysis.rewritten_query,
            top_k=settings.top_k,
            preferred_categories=analysis.preferred_categories,
            source_types={"seed", "custom"} if pdf_results else None,
        )
        # Merge PDF hits first (prioritized for product details) + complementary general knowledge
        merged_results: list[RetrievalResult] = []
        seen_ids: set[str] = set()
        for item in [*pdf_results, *general_results]:
            if item.chunk.id not in seen_ids:
                seen_ids.add(item.chunk.id)
                merged_results.append(item)
        results = merged_results[: max(settings.top_k, len(pdf_results))]

        device_checks = self.device_tool.check(analysis.detected_devices)
        sop_card = self.sop_tool.build_sop(analysis, message)
        web_results: list[WebSearchResult] = []
        wants_web = (
            settings.web_search_enabled
            and (analysis.sub_scenario == "feature_competitor_compare" or self.web_search.should_search(message))
        )
        if wants_web and self.web_search.available:
            web_results = self.web_search.search(message, max_results=settings.web_search_max_results)

        tool_parts: list[str] = []
        if device_checks:
            tool_parts.append("设备核验：" + "/".join(f"{d.device}({d.status_label})" for d in device_checks))
        if sop_card:
            tool_parts.append(f"SOP工具：{sop_card.title}")
        if web_results:
            tool_parts.append(f"联网召回 {len(web_results)} 条")
        if not tool_parts and general_results:
            tool_parts.append(f"知识库补充召回 {len(general_results)} 条")

        tool_ms = max(1, round((time.perf_counter() - t4) * 1000))
        trace.append(
            AgentTraceStep(
                id="specialist_tool",
                label="专家工具与知识库",
                status="completed",
                duration_ms=tool_ms,
                summary=" · ".join(tool_parts)[:80],
                detail={
                    "general_hits": len(general_results),
                    "device_checks": [item.to_dict() for item in device_checks],
                    "sop_card": sop_card.to_dict() if sop_card else None,
                    "web_results_count": len(web_results),
                    "web_search_requested": wants_web,
                    "web_search_available": self.web_search.available,
                },
            )
        )

        # Stage 6: Context Compression & DeepSeek LLM Synthesis
        t5 = time.perf_counter()
        compression = self.compressor.compress(
            results,
            max_chunks=settings.max_context_chunks,
            enabled=settings.context_compression,
        )
        llm_resp = self.llm.generate(
            question=message,
            sources=results,
            history=history,
            settings=settings,
            web_results=web_results,
            compressed_context=compression.text,
            intent_analysis=analysis,
            device_checks=device_checks,
            sop_card=sop_card,
            pdf_sources=pdf_results,
        )
        llm_ms = max(1, round((time.perf_counter() - t5) * 1000))
        is_fallback = llm_resp.mode.startswith("fallback")
        llm_summary = (
            f"本地知识兜底 ({llm_resp.mode})"
            if is_fallback
            else f"{llm_resp.model_used} · {llm_resp.total_tokens} tok · 压缩省 {compression.saved_pct}%"
        )
        trace.append(
            AgentTraceStep(
                id="llm_synthesis",
                label="DeepSeek 合成",
                status="fallback" if is_fallback else "completed",
                duration_ms=llm_ms,
                summary=llm_summary,
                detail={
                    "model": llm_resp.model_used,
                    "mode": llm_resp.mode,
                    "thinking_mode": settings.thinking_mode,
                    "specialist_prompt_active": analysis.sub_scenario_label,
                    "pdf_grounded": bool(pdf_results),
                    "prompt_tokens": llm_resp.prompt_tokens,
                    "completion_tokens": llm_resp.completion_tokens,
                    "total_tokens": llm_resp.total_tokens,
                    "context_saved_pct": compression.saved_pct,
                    "reasoning_preview": llm_resp.reasoning_preview,
                    "error": llm_resp.error_message,
                },
            )
        )

        # Stage 7: Output Compliance Check, Source Attribution & Persistence
        t6 = time.perf_counter()
        clean_answer, redacted = self.guardrails.sanitize_output(llm_resp.content)
        sources = [self._source_payload(result) for result in results]
        sources.extend(self._web_source_payload(result, index) for index, result in enumerate(web_results, start=1))
        pdf_citations = [self._pdf_citation_payload(result) for result in pdf_results]
        suggested_followups = self.followups.suggest(analysis)
        final_mode = f"web_search_{llm_resp.mode}" if web_results else llm_resp.mode
        out_ms = max(1, round((time.perf_counter() - t6) * 1000))
        trace.append(
            AgentTraceStep(
                id="output_guardrail",
                label="输出复检与入库",
                status="completed",
                duration_ms=out_ms,
                summary=("触发脱敏修正 · " if redacted else "合规通过 · ")
                + (f"PDF 页码溯源 {len(pdf_citations)} 条" if pdf_citations else f"附带 {len(sources)} 条溯源"),
                detail={"redacted": redacted, "source_count": len(sources), "pdf_citation_count": len(pdf_citations)},
            )
        )

        total_ms = round((time.perf_counter() - started) * 1000)
        trace_dicts = [step.to_dict() for step in trace]
        assistant_id = self.db.add_message(
            conversation_id,
            "assistant",
            clean_answer,
            blocked=False,
            safety_reason="allowed",
            sources=sources,
            mode=final_mode,
            intent=analysis.primary_domain,
            latency_ms=total_ms,
            tokens_used=llm_resp.total_tokens,
            agent_trace=trace_dicts,
        )
        for result in results:
            self.db.add_retrieval_trace(assistant_id, result.chunk.id, result.score, result.chunk.source)

        return {
            "conversation_id": conversation_id,
            "message_id": assistant_id,
            "answer": clean_answer,
            "blocked": False,
            "safety_reason": "allowed",
            "sources": sources,
            "pdf_citations": pdf_citations,
            "mode": final_mode,
            "primary_domain": analysis.primary_domain,
            "primary_domain_label": analysis.primary_domain_label,
            "sub_scenario": analysis.sub_scenario,
            "sub_scenario_label": analysis.sub_scenario_label,
            "intent": analysis.primary_domain,
            "intent_label": analysis.intent_label,
            "detected_devices": analysis.detected_devices,
            "device_checks": [item.to_dict() for item in device_checks],
            "sop_card": sop_card.to_dict() if sop_card else None,
            "suggested_followups": suggested_followups,
            "token_usage": {
                "prompt_tokens": llm_resp.prompt_tokens,
                "completion_tokens": llm_resp.completion_tokens,
                "total_tokens": llm_resp.total_tokens,
                "saved_pct": compression.saved_pct,
            },
            "agent_trace": trace_dicts,
            "latency_ms": total_ms,
        }

    @staticmethod
    def _source_payload(result: RetrievalResult) -> dict[str, Any]:
        return {
            "id": result.chunk.id,
            "title": result.chunk.title,
            "category": result.chunk.category,
            "source": result.chunk.source,
            "snippet": result.chunk.body,
            "score": result.score,
            "tags": result.chunk.tags,
            "source_type": result.chunk.source_type,
            "doc_name": result.chunk.doc_name,
            "page_num": result.chunk.page_num,
            "url": (
                f"/documents/{result.chunk.doc_name}#page={result.chunk.page_num}"
                if result.chunk.doc_name and result.chunk.page_num
                else ""
            ),
        }

    @staticmethod
    def _pdf_citation_payload(result: RetrievalResult) -> dict[str, Any]:
        return {
            "id": result.chunk.id,
            "doc_name": result.chunk.doc_name,
            "page_num": result.chunk.page_num,
            "title": result.chunk.title,
            "snippet": result.chunk.body[:180],
            "score": result.score,
            "url": f"/documents/{result.chunk.doc_name}#page={result.chunk.page_num}",
        }

    @staticmethod
    def _web_source_payload(result: WebSearchResult, index: int) -> dict[str, Any]:
        return {
            "id": f"web-{index}",
            "title": result.title,
            "category": "web",
            "source": result.url,
            "snippet": result.snippet,
            "score": 0,
            "tags": [result.source, "联网搜索"],
            "source_type": "web",
            "doc_name": "",
            "page_num": 0,
            "url": result.url,
        }
