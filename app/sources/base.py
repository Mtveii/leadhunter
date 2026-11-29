import asyncio
import time
from abc import ABC, abstractmethod
from typing import Any
from urllib.parse import urlparse

import httpx

from app.core.config import settings


class SourceAdapter(ABC):
    name: str = "base"

    @abstractmethod
    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        pass

    @abstractmethod
    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        pass


class HttpSourceAdapter(SourceAdapter):
    user_agent = "LeadHunter/1.0 (+lead generation from public sources)"

    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 20.0):
        self._client = client
        self._timeout = timeout
        self._cache: dict[tuple[str, tuple[tuple[str, str], ...]], tuple[float, int, str]] = {}
        self._last_request: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _cache_key(url: str, params: dict[str, Any] | None) -> tuple[str, tuple[tuple[str, str], ...]]:
        return url, tuple(sorted((str(key), str(value)) for key, value in (params or {}).items()))

    async def _get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        key = self._cache_key(url, params)
        now = time.monotonic()
        if settings.enable_http_cache and key in self._cache:
            expires, status, text = self._cache[key]
            if expires > now:
                request = httpx.Request("GET", url, params=params)
                return httpx.Response(status, text=text, request=request)
        if settings.enable_rate_limit:
            host = urlparse(url).hostname or url
            lock = self._locks.setdefault(host, asyncio.Lock())
            async with lock:
                elapsed = time.monotonic() - self._last_request.get(host, 0.0)
                delay = settings.rate_limit_interval - elapsed
                if delay > 0:
                    await asyncio.sleep(delay)
                self._last_request[host] = time.monotonic()
        headers = {"User-Agent": self.user_agent, "Accept": "*/*"}
        if extra_headers:
            headers.update(extra_headers)
        if self._client is not None:
            response = await self._client.get(url, params=params, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True, headers=headers) as client:
                response = await client.get(url, params=params)
        response.raise_for_status()
        if settings.enable_http_cache:
            self._cache[key] = (
                time.monotonic() + settings.http_cache_ttl,
                response.status_code,
                response.text,
            )
        return response

    async def _get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        return (await self._get(url, params)).json()

    async def _get_text(self, url: str, params: dict[str, Any] | None = None) -> str:
        return (await self._get(url, params)).text
