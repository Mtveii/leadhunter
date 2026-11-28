from typing import Any

import httpx

from app.core.utils import is_public_http_url
from app.enrichment.page_enricher import extract_page_facts


class WebsiteChecker:
    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 15.0):
        self._client = client
        self._timeout = timeout

    async def check_site(self, url: str) -> dict[str, Any]:
        result: dict[str, Any] = {
            "url": url,
            "status_code": None,
            "https": url.startswith("https://"),
            "mobile_adaptation": "unknown",
            "performance_score": None,
            "seo_issues": [],
            "contact_forms_found": False,
            "errors_found": [],
            "checked_at": None,
            "page_title": None,
            "page_description": None,
        }
        if not is_public_http_url(url):
            result["errors_found"].append("unsupported or private URL")
            return result
        try:
            headers = {"User-Agent": "Mozilla/5.0 (compatible; LeadHunter/1.0)"}
            if self._client is not None:
                response = await self._client.get(url, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True, headers=headers) as client:
                    response = await client.get(url)
            result["status_code"] = response.status_code
            facts = extract_page_facts(response.text) if response.status_code == 200 else {}
            result["page_title"] = facts.get("page_title")
            result["page_description"] = facts.get("page_description")
            result["mobile_adaptation"] = "yes" if facts.get("has_viewport") else "no"
            result["contact_forms_found"] = bool(facts.get("has_form"))
            if response.status_code == 200:
                result["seo_issues"] = [issue for issue in (
                    "title missing" if not facts.get("has_title") else None,
                    "viewport missing" if not facts.get("has_viewport") else None,
                    "meta description missing" if not facts.get("page_description") else None,
                ) if issue]
            else:
                result["seo_issues"] = ["site unreachable"]
        except (httpx.HTTPError, ValueError) as exc:
            result["errors_found"].append(str(exc))
        return result
