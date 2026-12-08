from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=3, ge=1, le=8)


class KnowledgeChunkCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    category: Literal[
        "product",
        "spec",
        "connection",
        "scenario",
        "troubleshooting",
        "safety",
        "after_sales",
        "order_logistics",
    ] = "product"
    body: str = Field(min_length=10, max_length=2000)
    source: str = Field(default="运营手工录入", max_length=200)
    tags: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    conversation_id: str | None = None


class GuardrailTestRequest(BaseModel):
    message: str = Field(min_length=1)


class SettingsUpdate(BaseModel):
    top_k: int | None = Field(default=None, ge=1, le=8)
    max_context_chunks: int | None = Field(default=None, ge=1, le=10)
    safety_enabled: bool | None = None
    web_search_enabled: bool | None = None
    web_search_max_results: int | None = Field(default=None, ge=1, le=8)
    language_mode: Literal["auto", "zh", "en"] | None = None
    answer_style: Literal["professional", "concise", "sales"] | None = None
    model_name: Literal["deepseek-flash", "deepseek-v4-pro"] | None = None
    thinking_mode: Literal["off", "low", "high"] | None = None
    context_compression: bool | None = None
    proactive_guide: bool | None = None
    system_prompt: str | None = Field(default=None, min_length=20, max_length=2000)

    def clean(self) -> dict[str, Any]:
        return self.model_dump(exclude_none=True)


class FeedbackRequest(BaseModel):
    message_id: str
    rating: int = Field(ge=1, le=5)
    note: str = ""
