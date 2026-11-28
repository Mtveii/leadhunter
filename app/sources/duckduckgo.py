from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup

from app.core.utils import clean_text, domain_from_url, make_lead_id, matches_query, normalize_url
from app.sources.base import HttpSourceAdapter


class DuckDuckGoSource(HttpSourceAdapter):
    name = "duckduckgo"
    api_url = "https://html.duckduckgo.com/html/"
    user_agent = "Mozilla/5.0 (compatible; LeadHunter/1.0)"

    async def _search(self, query: str, limit: int) -> list[dict[str, Any]]:
        response = await self._get_text(self.api_url, params={"q": query})
        soup = BeautifulSoup(response, "html.parser")
        results: list[dict[str, Any]] = []
        for node in soup.select("div.result")[: limit * 2]:
            anchor = node.select_one("a.result__a")
            if not anchor:
                continue
            href = anchor.get("href", "")
            if "uddg=" in href:
                href = parse_qs(urlparse(href).query).get("uddg", [""])[0]
            url = normalize_url(unquote(href))
            if not url or domain_from_url(url) in ("duckduckgo.com",):
                continue
            title = clean_text(anchor.get_text(" ", strip=True), 200)
            snippet_node = node.select_one("a.result__snippet") or node.select_one(".result__snippet")
            snippet = clean_text(snippet_node.get_text(" ", strip=True) if snippet_node else "", 800)
            if not matches_query(query, f"{title} {snippet}"):
                continue
            results.append({"title": title, "url": url, "description": snippet})
            if len(results) >= limit:
                break
        return results

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        search_query = query + (f" {region}" if region else "")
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
        query = f"{services} company {' '.join(profile.get('target_industries') or [])} needs".strip()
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
