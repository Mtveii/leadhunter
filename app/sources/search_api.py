from typing import Any

from app.core.config import settings
from app.core.utils import clean_text, domain_from_url, make_lead_id, normalize_url
from app.sources.base import HttpSourceAdapter


class ManualImportSource(HttpSourceAdapter):
    name = "manual_import"

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return []

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return []


class SearchAPIAdapter(HttpSourceAdapter):
    name = "search_api"
    api_url = "https://www.googleapis.com/customsearch/v1"

    @property
    def configured(self) -> bool:
        return bool(settings.search_api_key and settings.search_engine_id)

    async def _search(self, query: str, limit: int) -> list[dict[str, Any]]:
        if not self.configured:
            return []
        params = {
            "key": settings.search_api_key,
            "cx": settings.search_engine_id,
            "q": query,
            "num": min(max(limit, 1), 10),
        }
        payload = await self._get_json(self.api_url, params=params)
        results: list[dict[str, Any]] = []
        for item in payload.get("items", []):
            url = normalize_url(item.get("link"))
            if not url:
                continue
            results.append({
                "title": clean_text(item.get("title"), 200),
                "url": url,
                "description": clean_text(item.get("snippet"), 800),
            })
        return results

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        search_query = query + (f" {region}" if region else "") + " job OR заказ OR вакансия"
        return [
            {
                "lead_id": make_lead_id(self.name, item["url"]),
                "title": item["title"],
                "company": domain_from_url(item["url"]),
                "url": item["url"],
                "description": item["description"],
                "date": None,
                "verified_url": False,
                "budget": None,
                "competition": None,
                "contact_type": "unknown",
                "contact_value": "",
                "category": "search_result",
                "location": region,
            }
            for item in await self._search(search_query, limit)
        ]

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        services = " ".join(profile.get("services") or [])
        query = f"{services} company needs {' '.join(profile.get('target_industries') or [])}".strip() or "company needs"
        query += f" {region}" if region else ""
        return [
            {
                "lead_id": make_lead_id(self.name + "-opp", item["url"]),
                "company": domain_from_url(item["url"]),
                "domain": domain_from_url(item["url"]),
                "url": item["url"],
                "observation": item["description"] or item["title"],
                "opportunity_description": item["description"],
                "country": region,
                "contact_type": "unknown",
                "contact": "",
            }
            for item in await self._search(query, limit)
        ]
