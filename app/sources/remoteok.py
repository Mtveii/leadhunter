from typing import Any

from app.core.utils import clean_text, domain_from_url, format_budget, make_lead_id, matches_query, normalize_url
from app.sources.base import HttpSourceAdapter


class RemoteOKSource(HttpSourceAdapter):
    name = "remoteok"
    api_url = "https://remoteok.com/api"

    async def _fetch(self) -> list[dict[str, Any]]:
        payload = await self._get_json(self.api_url)
        if not isinstance(payload, list):
            return []
        return [item for item in payload if isinstance(item, dict) and item.get("id") and item.get("position")]

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        results: list[dict[str, Any]] = []
        for item in await self._fetch():
            title = clean_text(item.get("position"), 200)
            description = clean_text(item.get("description"), 1500)
            tags = item.get("tags") or []
            haystack = " ".join([title, description, " ".join(str(t) for t in tags)])
            if not matches_query(query, haystack):
                continue
            url = normalize_url(item.get("url")) or f"https://remoteok.com/remote-jobs/{item.get('id')}"
            salary_min, salary_max = item.get("salary_min"), item.get("salary_max")
            budget = None
            if salary_min or salary_max:
                budget = format_budget(salary_min) if salary_min and salary_max and salary_min == salary_max else (
                    f"{format_budget(salary_min) or '?'}–{format_budget(salary_max) or '?'} USD"
                )
            results.append({
                "lead_id": make_lead_id(self.name, url, str(item.get("id"))),
                "title": title,
                "company": clean_text(item.get("company"), 200) or None,
                "url": url,
                "description": description,
                "date": clean_text(item.get("date"), 40) or None,
                "verified_url": False,
                "budget": budget,
                "competition": None,
                "contact_type": "form" if item.get("apply_url") else "unknown",
                "contact_value": normalize_url(item.get("apply_url")),
                "category": clean_text(tags[0], 64) if tags else None,
                "location": clean_text(item.get("location"), 128) or None,
            })
            if len(results) >= limit:
                break
        return results

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        services = profile.get("services") or []
        haystack_query = " ".join(services)
        results: list[dict[str, Any]] = []
        seen_companies = set()
        for item in await self._fetch():
            company = clean_text(item.get("company"), 200)
            if not company or company.lower() in seen_companies:
                continue
            title = clean_text(item.get("position"), 200)
            description = clean_text(item.get("description"), 1000)
            if haystack_query and not matches_query(haystack_query, f"{title} {description}"):
                continue
            url = normalize_url(item.get("url")) or f"https://remoteok.com/remote-jobs/{item.get('id')}"
            seen_companies.add(company.lower())
            results.append({
                "lead_id": make_lead_id(self.name + "-company", url, company),
                "company": company,
                "domain": domain_from_url(item.get("company_website")),
                "url": url,
                "observation": f"Компания {company} опубликовала вакансию «{title}» — подтверждённый сигнал найма и развития.",
                "opportunity_description": description[:300],
                "country": region or clean_text(item.get("location"), 128) or None,
                "contact_type": "unknown",
                "contact": "",
            })
            if len(results) >= limit:
                break
        return results
