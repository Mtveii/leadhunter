from typing import Any

from app.core.utils import clean_text
from app.sources.job_board import JobBoardSource


class RemotiveSource(JobBoardSource):
    name = "remotive"
    api_url = "https://remotive.com/api/remote-jobs"

    async def _fetch_items(self) -> list[dict[str, Any]]:
        params = {"limit": 50}
        if self._current_query:
            params["search"] = self._current_query
        payload = await self._get_json(self.api_url, params=params)
        jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
        return jobs if isinstance(jobs, list) else []

    def _normalize(self, item: dict[str, Any]) -> dict[str, Any]:
        tags = item.get("tags") or []
        return {
            "title": clean_text(item.get("title"), 200),
            "company": clean_text(item.get("company_name"), 200) or None,
            "url": item.get("url"),
            "description": clean_text(item.get("description"), 1500),
            "date": clean_text(item.get("publication_date"), 40) or None,
            "budget": item.get("salary") or None,
            "contact_type": "form",
            "apply_url": item.get("url"),
            "category": clean_text(item.get("category"), 64) or None,
            "location": clean_text(item.get("candidate_required_location"), 128) or None,
            "tags": " ".join(str(tag) for tag in tags),
        }
