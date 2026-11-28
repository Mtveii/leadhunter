import re
import xml.etree.ElementTree as ET
from typing import Any

from app.core.utils import clean_text, domain_from_url, make_lead_id, matches_query, normalize_url
from app.sources.base import HttpSourceAdapter


class BingRSSSource(HttpSourceAdapter):
    name = "bing_rss"
    api_url = "https://www.bing.com/search"
    hiring_re = re.compile(
        r"\b(job|jobs|hiring|hire|vacancy|vacancies|freelance|contract|need|needed|looking for|"
        r"заказ|ваканс|нужен|ищем|проект)\b",
        re.IGNORECASE,
    )

    async def _search(self, query: str, limit: int, match_query: str | None = None) -> list[dict[str, Any]]:
        response = await self._get_text(self.api_url, params={"q": query, "format": "rss"})
        root = ET.fromstring(response)
        results: list[dict[str, Any]] = []
        for item in root.findall(".//item"):
            title = clean_text(item.findtext("title"), 200)
            url = normalize_url(item.findtext("link"))
            description = clean_text(item.findtext("description"), 800)
            if not url or not title:
                continue
            if domain_from_url(url) in ("bing.com", "www.bing.com", "duckduckgo.com"):
                continue
            if not matches_query(match_query or query, f"{title} {description}"):
                continue
            pub_date = clean_text(item.findtext("pubDate"), 40) or None
            results.append({"title": title, "url": url, "description": description, "date": pub_date})
            if len(results) >= limit:
                break
        return results

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        suffix = " job OR vacancy OR заказ OR вакансия"
        search_query = f"{query}{suffix}" + (f" {region}" if region else "")
        items = [item for item in await self._search(search_query, limit * 2, match_query=query)
                 if self.hiring_re.search(" ".join([item["title"], item["description"]]))][:limit]
        return [
            {
                "lead_id": make_lead_id(self.name, item["url"]),
                "title": item["title"],
                "company": domain_from_url(item["url"]),
                "url": item["url"],
                "description": item["description"],
                "date": item["date"],
                "verified_url": False,
                "budget": None,
                "competition": None,
                "contact_type": "unknown",
                "contact_value": "",
                "category": "search_result",
                "location": region,
            }
            for item in items
        ]

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        services = " ".join(profile.get("services") or [])
        query = f"{services} company needs {' '.join(profile.get('target_industries') or [])}".strip()
        query = (query or "company needs automation") + (f" {region}" if region else "")
        return [
            {
                "lead_id": make_lead_id(self.name + "-opp", item["url"]),
                "company": domain_from_url(item["url"]),
                "domain": domain_from_url(item["url"]),
                "url": item["url"],
                "observation": item["description"] or f"Публичная страница с упоминанием запроса: {item['title']}",
                "opportunity_description": item["description"],
                "country": region,
                "contact_type": "unknown",
                "contact": "",
            }
            for item in await self._search(query, limit)
        ]
