from datetime import UTC, datetime
from typing import Any

from app.core.utils import clean_text
from app.sources.job_board import JobBoardSource


class ArbeitnowSource(JobBoardSource):
    name = "arbeitnow"
    api_url = "https://www.arbeitnow.com/api/job-board-api"

    async def _fetch_items(self) -> list[dict[str, Any]]:
        payload = await self._get_json(self.api_url)
        jobs = payload.get("data", []) if isinstance(payload, dict) else []
        return jobs if isinstance(jobs, list) else []

    def _normalize(self, item: dict[str, Any]) -> dict[str, Any]:
        created = item.get("created_at")
        date = None
        if isinstance(created, (int, float)):
            date = datetime.fromtimestamp(created, UTC).isoformat()
        tags = item.get("tags") or []
        return {
            "title": clean_text(item.get("title"), 200),
            "company": clean_text(item.get("company_name"), 200) or None,
            "url": item.get("url"),
            "description": clean_text(item.get("description"), 1500),
            "date": date,
            "budget": None,
            "contact_type": "form",
            "apply_url": item.get("url"),
            "category": clean_text(tags[0], 64) if tags else None,
            "location": clean_text(item.get("location"), 128) or None,
            "tags": " ".join(str(tag) for tag in tags),
        }
