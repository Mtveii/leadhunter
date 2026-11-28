from typing import Any

from app.core.utils import clean_text, make_lead_id, matches_query, normalize_url
from app.sources.base import HttpSourceAdapter


class WorkingNomadsSource(HttpSourceAdapter):
    name = "workingnomads"
    api_url = "https://www.workingnomads.com/api/exposed_jobs/"

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        payload = await self._get_json(self.api_url)
        if not isinstance(payload, list):
            return []
        results: list[dict[str, Any]] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            title = clean_text(item.get("title"), 200)
            description = clean_text(item.get("description"), 1500)
            category = clean_text(item.get("category_name"), 64)
            tags = item.get("tags") or []
            haystack = " ".join([title, description, category, " ".join(str(t) for t in tags)])
            if not matches_query(query, haystack):
                continue
            url = normalize_url(item.get("url"))
            if not url:
                continue
            results.append({
                "lead_id": make_lead_id(self.name, url),
                "title": title,
                "company": clean_text(item.get("company_name"), 200) or None,
                "url": url,
                "description": description,
                "date": clean_text(item.get("pub_date"), 40) or None,
                "verified_url": False,
                "budget": None,
                "competition": None,
                "contact_type": "form",
                "contact_value": url,
                "category": category or None,
                "location": clean_text(item.get("location"), 128) or None,
            })
            if len(results) >= limit:
                break
        return results

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        payload = await self._get_json(self.api_url)
        if not isinstance(payload, list):
            return []
        services = profile.get("services") or []
        query = " ".join(services)
        results: list[dict[str, Any]] = []
        seen = set()
        for item in payload:
            if not isinstance(item, dict):
                continue
            company = clean_text(item.get("company_name"), 200)
            if not company or company.lower() in seen:
                continue
            title = clean_text(item.get("title"), 200)
            if query and not matches_query(query, " ".join([title, clean_text(item.get("description"), 800)])):
                continue
            url = normalize_url(item.get("url"))
            if not url:
                continue
            seen.add(company.lower())
            results.append({
                "lead_id": make_lead_id(self.name + "-company", url, company),
                "company": company,
                "domain": None,
                "url": url,
                "observation": f"Компания {company} разместила вакансию «{title}» на Working Nomads.",
                "opportunity_description": clean_text(item.get("description"), 300),
                "country": region or clean_text(item.get("location"), 128) or None,
                "contact_type": "unknown",
                "contact": "",
            })
            if len(results) >= limit:
                break
        return results
