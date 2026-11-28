from typing import Any

from app.core.utils import clean_text
from app.sources.job_board import JobBoardSource


class JobicySource(JobBoardSource):
    name = "jobicy"
    api_url = "https://jobicy.com/api/v2/remote-jobs"

    async def _fetch_items(self) -> list[dict[str, Any]]:
        payload = await self._get_json(self.api_url, params={"count": 50})
        jobs = payload.get("jobs", []) if isinstance(payload, dict) else []
        return jobs if isinstance(jobs, list) else []

    def _normalize(self, item: dict[str, Any]) -> dict[str, Any]:
        industries = item.get("jobIndustry") or []
        salary_min = item.get("salaryMin")
        salary_max = item.get("salaryMax")
        budget = None
        if salary_min or salary_max:
            currency = item.get("salaryCurrency") or "USD"
            budget = f"{salary_min or '?'}–{salary_max or '?'} {currency}"
        return {
            "title": clean_text(item.get("jobTitle"), 200),
            "company": clean_text(item.get("companyName"), 200) or None,
            "url": item.get("url"),
            "description": clean_text(item.get("jobExcerpt") or item.get("jobDescription"), 1500),
            "date": clean_text(item.get("pubDate"), 40) or None,
            "budget": budget,
            "contact_type": "form",
            "apply_url": item.get("url"),
            "category": clean_text(industries[0], 64) if industries else None,
            "location": clean_text(item.get("jobGeo"), 128) or None,
            "tags": " ".join(str(tag) for tag in industries),
        }
