from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import create_router
from app.config import (
    AppConfig,
    load_api_key,
    load_default_model,
    load_minimax_api_key,
    load_minimax_model,
)
from app.database import Database
from app.seed_data import seed_knowledge_chunks
from app.services.chat import ChatService
from app.services.document_ingest import DocumentIngestionService
from app.services.guardrails import GuardrailService
from app.services.llm import LLMService
from app.services.retriever import KnowledgeRetriever
from app.services.web_search import WebSearchService


class NoCacheStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope) -> FileResponse:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response


def no_cache_file(path: Path) -> FileResponse:
    response = FileResponse(path)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def create_app(
    db_path: str | Path | None = None,
    api_key: str | None = None,
    frontend_dist: str | Path | None = None,
) -> FastAPI:
    default_db_path = Path(__file__).resolve().parents[1] / "data" / "kefu.sqlite3"
    resolved_db_path = Path(db_path) if db_path is not None else default_db_path
    upload_dir = resolved_db_path.parent / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    config = AppConfig(
        api_key=load_api_key() if api_key is None else api_key,
        llm_provider=os.getenv("LLM_PROVIDER", "deepseek").strip().lower() or "deepseek",
        model=load_default_model(),
        minimax_api_key=load_minimax_api_key(),
        minimax_model=load_minimax_model(),
        database_path=resolved_db_path,
    )
    app = FastAPI(title="AOC Customer Agent Platform", version="2.2.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    db = Database(config.database_path)
    db.initialize()
    db.seed_knowledge(seed_knowledge_chunks())

    doc_ingest = DocumentIngestionService()
    for folder in (config.asset_dir, upload_dir):
        if folder.exists():
            for pdf_file in sorted(folder.glob("*.pdf")):
                try:
                    report = doc_ingest.ingest_file(pdf_file)
                    if report.chunks:
                        db.upsert_document_chunks(report.doc_name, report.chunks)
                except Exception:
                    continue

    chunks = db.get_knowledge_chunks()
    retriever = KnowledgeRetriever(chunks)
    guardrails = GuardrailService()
    llm = LLMService(
        api_key=config.api_key,
        base_url=config.base_url,
        model=config.model,
        provider=config.llm_provider,
        minimax_api_key=config.minimax_api_key,
        minimax_base_url=config.minimax_base_url,
        minimax_model=config.minimax_model,
    )
    web_search = WebSearchService()

    app.state.config = config
    app.state.db = db
    app.state.upload_dir = upload_dir
    app.state.doc_ingest = doc_ingest
    app.state.retriever = retriever
    app.state.guardrails = guardrails
    app.state.llm = llm
    app.state.web_search = web_search
    app.state.chat_service = ChatService(db, guardrails, retriever, llm, web_search)

    if config.asset_dir.exists():
        app.mount("/assets", StaticFiles(directory=config.asset_dir), name="assets")

    @app.get("/documents/{doc_name}", include_in_schema=False)
    def serve_document(doc_name: str) -> FileResponse:
        safe_name = Path(doc_name).name
        for candidate_dir in (upload_dir, config.asset_dir):
            candidate = candidate_dir / safe_name
            if candidate.exists() and candidate.is_file():
                media_type = "application/pdf" if candidate.suffix.lower() == ".pdf" else "text/plain; charset=utf-8"
                return FileResponse(candidate, media_type=media_type)
        raise HTTPException(status_code=404, detail="Document not found")

    frontend_dist_path = (
        Path(frontend_dist)
        if frontend_dist is not None
        else Path(__file__).resolve().parents[2] / "frontend" / "dist"
    )
    if frontend_dist_path.exists():
        app.mount("/web", NoCacheStaticFiles(directory=frontend_dist_path, html=True), name="web")

        @app.get("/", include_in_schema=False)
        def frontend_index() -> RedirectResponse:
            return RedirectResponse("/admin")

        @app.get("/admin", include_in_schema=False)
        def frontend_admin() -> FileResponse:
            return no_cache_file(frontend_dist_path / "admin.html")

        @app.get("/customer", include_in_schema=False)
        def frontend_customer() -> FileResponse:
            return no_cache_file(frontend_dist_path / "customer.html")
    else:
        @app.get("/", include_in_schema=False)
        def frontend_missing() -> RedirectResponse:
            return RedirectResponse("/api/health")

    app.include_router(create_router())
    return app


app = create_app()
