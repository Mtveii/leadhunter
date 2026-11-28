import re
from typing import Any

from app.core.utils import clean_text, make_lead_id, matches_query
from app.sources.base import HttpSourceAdapter


class HackerNewsSource(HttpSourceAdapter):
    name = "hackernews"
    api_url = "https://hn.algolia.com/api/v1/search_by_date"
    hiring_re = re.compile(
        r"\b(we(?:'re| are) hiring|hiring|looking for (?:a|an|someone)|need (?:a|an) |"
        r"seeking (?:a|an)|contractor|freelancer|freelance|join our team|open position|"
        r"who is hiring|need help with)\b",
        re.IGNORECASE,
    )

    async def _comments(self, query: str, limit: int) -> list[dict[str, Any]]:
        params = {"query": query, "tags": "comment", "hitsPerPage": min(max(limit * 3, 20), 100)}
        payload = await self._get_json(self.api_url, params=params)
        hits = payload.get("hits", []) if isinstance(payload, dict) else []
        results: list[dict[str, Any]] = []
        for hit in hits:
            if not isinstance(hit, dict):
                continue
            text = clean_text(hit.get("comment_text"), 1500)
            if len(text) < 60 or not self.hiring_re.search(text):
                continue
            if not matches_query(query, text):
                continue
            object_id = hit.get("objectID")
            if not object_id:
                continue
            results.append({
                "author": clean_text(hit.get("author"), 64),
                "text": text,
                "url": f"https://news.ycombinator.com/item?id={object_id}",
                "date": clean_text(hit.get("created_at"), 40) or None,
                "story_title": clean_text(hit.get("story_title"), 200) or None,
            })
            if len(results) >= limit:
                break
        return results

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        results: list[dict[str, Any]] = []
        for comment in await self._comments(query, limit):
            author = comment["author"]
            results.append({
                "lead_id": make_lead_id(self.name, comment["url"]),
                "title": clean_text(comment["text"], 110),
                "company": f"HN:{author}" if author else None,
                "url": comment["url"],
                "description": comment["text"],
                "date": comment["date"],
                "verified_url": False,
                "budget": None,
                "competition": None,
                "contact_type": "profile" if author else "unknown",
                "contact_value": f"https://news.ycombinator.com/user?id={author}" if author else "",
                "category": "hiring_signal",
                "location": None,
            })
        return results

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        services = profile.get("services") or []
        query = " ".join(services) or "startup"
        results: list[dict[str, Any]] = []
        for comment in await self._comments(query, limit):
            author = comment["author"]
            results.append({
                "lead_id": make_lead_id(self.name + "-opp", comment["url"], author),
                "company": f"HN:{author}" if author else None,
                "domain": None,
                "url": comment["url"],
                "observation": comment["text"][:500],
                "opportunity_description": comment["text"][:300],
                "country": region,
                "contact_type": "profile" if author else "unknown",
                "contact": f"https://news.ycombinator.com/user?id={author}" if author else "",
            })
        return results
