from datetime import UTC, datetime
from typing import Any

from app.core.utils import clean_text
from app.sources.job_board import JobBoardSource


class HimalayasSource(JobBoardSource):
    name = "himalayas"
    api_url = "https://himalayas.app/jobs/api"

    async def _fetch_items(self) -> list[dict[str, Any]]:
        payload = await self._get_json(self.api_url, params={"limit": 100})
        jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
        return jobs if isinstance(jobs, list) else []

    def _normalize(self, item: dict[str, Any]) -> dict[str, Any]:
        published = item.get("pubDate")
        date = None
        if isinstance(published, (int, float)):
            date = datetime.fromtimestamp(published, UTC).isoformat()
        salary_min, salary_max = item.get("minSalary"), item.get("maxSalary")
        budget = None
        if salary_min or salary_max:
            currency = item.get("currency") or "USD"
            budget = f"{salary_min or '?'}–{salary_max or '?'} {currency}"
        restrictions = item.get("locationRestrictions") or []
        seniority = item.get("seniority") or []
        if isinstance(seniority, list):
            seniority = seniority[0] if seniority else None
        return {
            "title": clean_text(item.get("title"), 200),
            "company": clean_text(item.get("companyName"), 200) or None,
            "url": item.get("guid") or item.get("applicationLink"),
            "description": clean_text(item.get("description") or item.get("excerpt"), 1500),
            "date": date,
            "budget": budget,
            "contact_type": "form" if item.get("applicationLink") else "unknown",
            "apply_url": item.get("applicationLink"),
            "category": clean_text(seniority, 64) or None,
            "location": clean_text(restrictions[0], 128) if restrictions else None,
            "tags": "",
        }
