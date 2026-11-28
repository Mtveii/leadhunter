from abc import ABC, abstractmethod
from typing import Any

import httpx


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

    async def _get(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        headers = {"User-Agent": self.user_agent, "Accept": "*/*"}
        if extra_headers:
            headers.update(extra_headers)
        if self._client is not None:
            response = await self._client.get(url, params=params, headers=headers)
        else:
            async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True, headers=headers) as client:
                response = await client.get(url, params=params)
        response.raise_for_status()
        return response

    async def _get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        return (await self._get(url, params)).json()

    async def _get_text(self, url: str, params: dict[str, Any] | None = None) -> str:
        return (await self._get(url, params)).text
