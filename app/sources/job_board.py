from typing import Any

from app.core.utils import domain_from_url, format_budget, is_public_http_url, make_lead_id, matches_query
from app.sources.base import HttpSourceAdapter


class JobBoardSource(HttpSourceAdapter):
    name = "job_board"

    def __init__(self, client=None, timeout: float = 20.0):
        super().__init__(client=client, timeout=timeout)
        self._current_query: str | None = None

    async def _fetch_items(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    def _normalize(self, item: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        self._current_query = query
        results: list[dict[str, Any]] = []
        for item in await self._fetch_items():
            if not isinstance(item, dict):
                continue
            job = self._normalize(item)
            url = job.get("url")
            if not job.get("title") or not is_public_http_url(url):
                continue
            haystack = " ".join(str(part) for part in (job.get("title"), job.get("description"), job.get("tags")) if part)
            if not matches_query(query, haystack):
                continue
            results.append({
                "lead_id": make_lead_id(self.name, url, job.get("title")),
                "title": job["title"],
                "company": job.get("company"),
                "url": url,
                "description": job.get("description") or "",
                "date": job.get("date"),
                "verified_url": False,
                "budget": format_budget(job.get("budget")) if job.get("budget") else None,
                "competition": None,
                "contact_type": "form" if job.get("apply_url") else "unknown",
                "contact_value": job.get("apply_url") or "",
                "category": job.get("category"),
                "location": job.get("location") or region,
            })
            if len(results) >= limit:
                break
        return results

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        services = " ".join(profile.get("services") or [])
        self._current_query = services
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in await self._fetch_items():
            if not isinstance(item, dict):
                continue
            job = self._normalize(item)
            company = job.get("company")
            url = job.get("url")
            if not company or not is_public_http_url(url):
                continue
            key = company.lower()
            if key in seen:
                continue
            haystack = " ".join(str(part) for part in (job.get("title"), job.get("description")) if part)
            if services and not matches_query(services, haystack):
                continue
            seen.add(key)
            results.append({
                "lead_id": make_lead_id(self.name + "-opp", url, company),
                "company": company,
                "domain": job.get("company_website") or domain_from_url(url),
                "url": url,
                "observation": f"Компания {company} опубликовала вакансию «{job.get('title')}» на {self.name}.",
                "opportunity_description": (job.get("description") or "")[:300],
                "country": region or job.get("location"),
                "contact_type": "unknown",
                "contact": "",
            })
            if len(results) >= limit:
                break
        return results
