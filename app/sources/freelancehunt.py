from typing import Any

from app.core.config import settings
from app.core.utils import clean_text, format_budget, make_lead_id, matches_query, normalize_url
from app.sources.base import HttpSourceAdapter


class FreelancehuntSource(HttpSourceAdapter):
    name = "freelancehunt"
    api_url = "https://api.freelancehunt.com/v2/projects"

    @property
    def configured(self) -> bool:
        return bool(settings.freelancehunt_api_key)

    async def _projects(self) -> list[dict[str, Any]]:
        if not self.configured:
            return []
        response = await self._get(
            self.api_url,
            params={"limit": 30},
            extra_headers={"Authorization": f"Bearer {settings.freelancehunt_api_key}"},
        )
        payload = response.json()
        data = payload.get("data", []) if isinstance(payload, dict) else []
        return [item.get("attributes", item) for item in data if isinstance(item, dict)]

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        results: list[dict[str, Any]] = []
        for item in await self._projects():
            title = clean_text(item.get("name") or item.get("title"), 200)
            description = clean_text(item.get("description"), 1500)
            if not matches_query(query, f"{title} {description}"):
                continue
            url = normalize_url(item.get("url") or (item.get("self") or {}).get("web"))
            if not url:
                continue
            budget = item.get("budget") or {}
            amount = budget.get("amount") if isinstance(budget, dict) else budget
            results.append({
                "lead_id": make_lead_id(self.name, url),
                "title": title,
                "company": None,
                "url": url,
                "description": description,
                "date": clean_text(item.get("created_at"), 40) or None,
                "verified_url": False,
                "budget": format_budget(amount),
                "competition": item.get("offers_count"),
                "contact_type": "platform",
                "contact_value": url,
                "category": None,
                "location": region,
            })
            if len(results) >= limit:
                break
        return results

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return []
