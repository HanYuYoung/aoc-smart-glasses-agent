from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class WebSearchResult:
    title: str
    url: str
    snippet: str
    source: str


class WebSearchService:
    def __init__(self) -> None:
        self.tavily_api_key = os.getenv("TAVILY_API_KEY", "").strip()
        self.serper_api_key = os.getenv("SERPER_API_KEY", "").strip()
        self.brave_api_key = os.getenv("BRAVE_SEARCH_API_KEY", "").strip()
        self.available = bool(self.tavily_api_key or self.serper_api_key or self.brave_api_key)

    def should_search(self, question: str) -> bool:
        text = question.lower()
        patterns = [
            "竞品",
            "对比",
            "比较",
            "友商",
            "同类",
            "竞争",
            "最新",
            "新闻",
            "价格",
            "多少钱",
            "发布",
            "参数",
            "测评",
            "评测",
            "雷鸟",
            "xreal",
            "rokid",
            "viture",
            "apple vision",
            "meta quest",
        ]
        return any(pattern in text for pattern in patterns)

    def search(self, query: str, max_results: int = 4) -> list[WebSearchResult]:
        if not self.available:
            return []
        max_results = max(1, min(max_results, 8))
        try:
            if self.tavily_api_key:
                return self._search_tavily(query, max_results)
            if self.serper_api_key:
                return self._search_serper(query, max_results)
            if self.brave_api_key:
                return self._search_brave(query, max_results)
        except httpx.HTTPError:
            return []
        return []

    def _search_tavily(self, query: str, max_results: int) -> list[WebSearchResult]:
        response = httpx.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {self.tavily_api_key}"},
            json={
                "query": query,
                "max_results": max_results,
                "search_depth": "basic",
                "include_answer": False,
            },
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        return [
            self._result(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("content", ""),
                source="Tavily",
            )
            for item in data.get("results", [])[:max_results]
            if item.get("url")
        ]

    def _search_serper(self, query: str, max_results: int) -> list[WebSearchResult]:
        response = httpx.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": self.serper_api_key},
            json={"q": query, "num": max_results},
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        return [
            self._result(
                title=item.get("title", ""),
                url=item.get("link", ""),
                snippet=item.get("snippet", ""),
                source="Serper",
            )
            for item in data.get("organic", [])[:max_results]
            if item.get("link")
        ]

    def _search_brave(self, query: str, max_results: int) -> list[WebSearchResult]:
        response = httpx.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": self.brave_api_key},
            params={"q": query, "count": max_results},
            timeout=10,
        )
        response.raise_for_status()
        data = response.json()
        return [
            self._result(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("description", ""),
                source="Brave",
            )
            for item in data.get("web", {}).get("results", [])[:max_results]
            if item.get("url")
        ]

    @staticmethod
    def _result(title: str, url: str, snippet: str, source: str) -> WebSearchResult:
        return WebSearchResult(
            title=clean_text(title)[:160] or url,
            url=url,
            snippet=clean_text(snippet)[:600],
            source=source,
        )


def clean_text(value: Any) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text
