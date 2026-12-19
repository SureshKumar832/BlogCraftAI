"""Optional configurable external web search provider preserving real source URLs."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SearchResult:
    """Single verified search result returned by an external search provider."""

    title: str
    url: str
    snippet: str
    provider: str


class WebSearchService:
    """Configurable search integration (Tavily or Serper). Never fabricates URLs."""

    def __init__(self, provider: str | None = None, api_key: str | None = None) -> None:
        settings = get_settings()
        self.provider = (provider if provider is not None else settings.search_provider).lower()
        self.api_key = api_key if api_key is not None else settings.search_api_key

    @property
    def is_enabled(self) -> bool:
        return self.provider in {"tavily", "serper"} and bool(self.api_key and self.api_key.strip())

    async def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        """Run web search when configured; return empty list otherwise."""
        if not self.is_enabled:
            return []

        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                if self.provider == "tavily":
                    resp = await client.post(
                        "https://api.tavily.com/search",
                        json={
                            "api_key": self.api_key,
                            "query": query,
                            "search_depth": "basic",
                            "max_results": max_results,
                            "include_answer": False,
                        },
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    return [
                        SearchResult(
                            title=item.get("title", "Untitled Source"),
                            url=item.get("url", ""),
                            snippet=(item.get("content") or "")[:1200],
                            provider="tavily",
                        )
                        for item in data.get("results", [])
                        if item.get("url")
                    ]

                if self.provider == "serper":
                    resp = await client.post(
                        "https://google.serper.dev/search",
                        headers={"X-API-KEY": self.api_key, "Content-Type": "application/json"},
                        json={"q": query, "num": max_results},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    return [
                        SearchResult(
                            title=item.get("title", "Untitled Source"),
                            url=item.get("link", ""),
                            snippet=(item.get("snippet") or "")[:1200],
                            provider="serper",
                        )
                        for item in data.get("organic", [])
                        if item.get("link")
                    ]
        except Exception as exc:
            logger.warning("External web search (%s) failed for '%s': %s", self.provider, query, exc)
            return []

        return []
