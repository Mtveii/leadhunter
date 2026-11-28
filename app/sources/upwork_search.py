from typing import Any

from app.sources.base import SourceAdapter


class UpworkSearchAdapter(SourceAdapter):
    name = "upwork"

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return []

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return []
