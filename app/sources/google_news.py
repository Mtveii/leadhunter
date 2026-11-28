import xml.etree.ElementTree as ET
from typing import Any

from app.core.utils import clean_text, domain_from_url, make_lead_id
from app.sources.base import HttpSourceAdapter


class GoogleNewsSource(HttpSourceAdapter):
    name = "google_news"
    api_url = "https://news.google.com/rss/search"

    async def _fetch(self, query: str, limit: int) -> list[dict[str, Any]]:
        params = {"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"}
        text = await self._get_text(self.api_url, params=params)
        root = ET.fromstring(text)
        results: list[dict[str, Any]] = []
        for node in root.findall(".//item"):
            title = clean_text(node.findtext("title"), 200)
            link = node.findtext("link")
            if not title or not link:
                continue
            snippet = clean_text(node.findtext("description"), 800)
            source_node = node.find("source")
            source_name = clean_text(source_node.text if source_node is not None else "", 100)
            results.append({
                "title": title,
                "url": link,
                "description": snippet,
                "date": clean_text(node.findtext("pubDate"), 60) or None,
                "source_name": source_name or "google_news",
            })
            if len(results) >= limit:
                break
        return results

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return []

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        services = " ".join(profile.get("services") or [])
        industries = " ".join(profile.get("target_industries") or [])
        query = f"{services} {industries} hiring OR funding OR expansion".strip()
        results: list[dict[str, Any]] = []
        for item in await self._fetch(query, limit):
            company = item["source_name"] or domain_from_url(item["url"])
            results.append({
                "lead_id": make_lead_id(self.name, item["url"], item["title"]),
                "company": company,
                "domain": None,
                "url": item["url"],
                "observation": item["title"],
                "opportunity_description": item["description"],
                "country": region,
                "contact_type": "unknown",
                "contact": "",
                "source_name": "google_news",
            })
        return results
