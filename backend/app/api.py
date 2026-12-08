from __future__ import annotations

import re
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.config import AVAILABLE_DEEPSEEK_MODELS
from app.models import KnowledgeChunk
from app.schemas import (
    ChatRequest,
    FeedbackRequest,
    GuardrailTestRequest,
    KnowledgeChunkCreate,
    KnowledgeSearchRequest,
    SettingsUpdate,
)
from app.services.agent_tools import build_architecture_blueprint
from app.services.chat import ChatService


SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9\u4e00-\u9fff._-]+")


def create_router() -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/health")
    def health(request: Request) -> dict[str, Any]:
        db = request.app.state.db
        metrics = db.metrics()
        settings = db.get_settings()
        return {
            "ok": True,
            "database": "ready",
            "llm_provider": request.app.state.llm.provider,
            "model_available": request.app.state.llm.available,
            "model_name": settings.model_name,
            "thinking_mode": settings.thinking_mode,
            "available_models": list(AVAILABLE_DEEPSEEK_MODELS),
            "web_search_available": request.app.state.web_search.available,
            "retrieval_engine": request.app.state.retriever.engine,
            "knowledge_count": metrics["knowledge_count"],
            "pdf_chunk_count": metrics["pdf_chunk_count"],
            "document_count": metrics["document_count"],
            "metrics": metrics,
        }

    @router.get("/agent/architecture")
    def architecture(request: Request) -> dict[str, Any]:
        settings = request.app.state.db.get_settings()
        return build_architecture_blueprint(
            model_name=settings.model_name,
            thinking_mode=settings.thinking_mode,
            retrieval_engine=request.app.state.retriever.engine,
            safety_enabled=settings.safety_enabled,
            web_search_enabled=settings.web_search_enabled,
            web_search_available=request.app.state.web_search.available,
            context_compression=settings.context_compression,
        )

    @router.get("/assets")
    def assets(request: Request) -> dict[str, Any]:
        asset_dir = request.app.state.config.asset_dir
        files = []
        if asset_dir.exists():
            files = [
                {"name": path.name, "url": f"/assets/{path.name}"}
                for path in sorted(asset_dir.glob("*"))
                if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
            ]
        return {"assets": files}

    @router.get("/documents")
    def documents(request: Request) -> dict[str, Any]:
        return {"documents": request.app.state.db.list_documents()}

    @router.post("/knowledge/upload")
    async def upload_document(
        request: Request,
        file: UploadFile = File(...),
        default_category: str = Form("spec"),
    ) -> dict[str, Any]:
        original_name = Path(file.filename or "manual.pdf").name
        suffix = Path(original_name).suffix.lower()
        if suffix not in {".pdf", ".txt", ".md"}:
            raise HTTPException(status_code=400, detail="仅支持上传 .pdf、.txt 或 .md 产品文档")

        safe_name = SAFE_FILENAME_RE.sub("_", original_name).strip("._") or f"doc-{uuid.uuid4().hex[:6]}{suffix}"
        if not safe_name.lower().endswith(suffix):
            safe_name = f"{safe_name}{suffix}"

        upload_dir: Path = request.app.state.upload_dir
        upload_dir.mkdir(parents=True, exist_ok=True)
        target_path = upload_dir / safe_name

        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="上传文件为空")
        if len(raw_bytes) > 25 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="文件过大（上限 25MB）")
        target_path.write_bytes(raw_bytes)

        try:
            report = request.app.state.doc_ingest.ingest_file(target_path, default_category=default_category)
        except Exception as exc:
            target_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=f"文档解析失败：{exc}") from exc

        if not report.chunks:
            target_path.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail="未从文档中提取到有效文本内容（如果是纯扫描图片 PDF，请先 OCR）")

        request.app.state.db.upsert_document_chunks(report.doc_name, report.chunks)
        request.app.state.retriever.rebuild(request.app.state.db.get_knowledge_chunks())
        return {
            "ok": True,
            "document": {
                **report.to_dict(),
                "url": f"/documents/{report.doc_name}",
            },
            "chunks": [chunk.__dict__ for chunk in report.chunks],
        }

    @router.delete("/documents/{doc_name}")
    def delete_document(doc_name: str, request: Request) -> dict[str, Any]:
        safe_name = Path(doc_name).name
        removed = request.app.state.db.delete_document(safe_name)
        if removed == 0:
            raise HTTPException(status_code=404, detail="Document not found")
        uploaded_file = request.app.state.upload_dir / safe_name
        if uploaded_file.exists():
            uploaded_file.unlink(missing_ok=True)
        request.app.state.retriever.rebuild(request.app.state.db.get_knowledge_chunks())
        return {"ok": True, "doc_name": safe_name, "removed_chunks": removed}

    @router.get("/knowledge")
    def knowledge(request: Request) -> dict[str, Any]:
        chunks = request.app.state.db.get_knowledge_chunks()
        return {"chunks": [chunk.__dict__ for chunk in chunks]}

    @router.post("/knowledge")
    def create_knowledge(request_body: KnowledgeChunkCreate, request: Request) -> dict[str, Any]:
        chunk = KnowledgeChunk(
            id=f"custom-{uuid.uuid4().hex[:8]}",
            title=request_body.title.strip(),
            category=request_body.category,
            body=request_body.body.strip(),
            source=request_body.source.strip() or "运营手工录入",
            tags=[tag.strip() for tag in request_body.tags if tag.strip()],
            source_type="custom",
        )
        request.app.state.db.add_knowledge_chunk(chunk)
        request.app.state.retriever.rebuild(request.app.state.db.get_knowledge_chunks())
        return {"chunk": chunk.__dict__}

    @router.delete("/knowledge/{chunk_id}")
    def delete_knowledge(chunk_id: str, request: Request) -> dict[str, Any]:
        deleted = request.app.state.db.delete_knowledge_chunk(chunk_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Knowledge chunk not found")
        request.app.state.retriever.rebuild(request.app.state.db.get_knowledge_chunks())
        return {"ok": True, "id": chunk_id}

    @router.post("/knowledge/search")
    def search(request_body: KnowledgeSearchRequest, request: Request) -> dict[str, Any]:
        results = request.app.state.retriever.search(request_body.query, request_body.top_k)
        return {
            "results": [
                {
                    "score": result.score,
                    "vector_score": result.vector_score,
                    "lexical_score": result.lexical_score,
                    "boost_score": result.boost_score,
                    "chunk": result.chunk.__dict__,
                }
                for result in results
            ]
        }

    @router.get("/settings")
    def get_settings(request: Request) -> dict[str, Any]:
        return request.app.state.db.get_settings().__dict__

    @router.patch("/settings")
    def patch_settings(request_body: SettingsUpdate, request: Request) -> dict[str, Any]:
        return request.app.state.db.update_settings(request_body.clean()).__dict__

    @router.post("/guardrails/test")
    def test_guardrails(request_body: GuardrailTestRequest, request: Request) -> dict[str, Any]:
        result = request.app.state.guardrails.analyze(request_body.message)
        return {
            "blocked": result.blocked,
            "reason": result.reason,
            "matched_rule": result.matched_rule,
            "message": result.message,
        }

    @router.get("/safety-events")
    def safety_events(request: Request) -> dict[str, Any]:
        return {"events": request.app.state.db.list_safety_events(limit=25)}

    @router.get("/conversations")
    def conversations(request: Request) -> dict[str, Any]:
        return {"conversations": request.app.state.db.list_conversations()}

    @router.get("/conversations/{conversation_id}")
    def conversation(conversation_id: str, request: Request) -> dict[str, Any]:
        found = request.app.state.db.get_conversation(conversation_id)
        if not found:
            raise HTTPException(status_code=404, detail="Conversation not found")
        return found

    @router.post("/chat")
    def chat(request_body: ChatRequest, request: Request) -> dict[str, Any]:
        service: ChatService = request.app.state.chat_service
        return service.handle(request_body.message, request_body.conversation_id)

    @router.post("/feedback")
    def feedback(request_body: FeedbackRequest, request: Request) -> dict[str, Any]:
        request.app.state.db.connection.execute(
            "INSERT INTO feedback (id, message_id, rating, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), request_body.message_id, request_body.rating, request_body.note, time.time()),
        )
        request.app.state.db.connection.commit()
        return {"ok": True}

    return router
