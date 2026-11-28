from typing import Any

import httpx

from app.core.utils import is_public_http_url, normalize_url
from app.enrichment.page_enricher import extract_contacts


class ContactFinder:
    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 10.0):
        self._client = client
        self._timeout = timeout

    async def find_published_contacts(self, domain: str) -> dict[str, Any]:
        result: dict[str, Any] = {
            "email": None,
            "phone": None,
            "form_url": None,
            "telegram": None,
            "source_url": None,
            "verified_at": None,
            "note": "Не найдено — не восстановлено по шаблону.",
        }
        if not domain:
            return result
        page_url = normalize_url(domain if domain.startswith("http") else f"https://{domain}")
        if not page_url or not is_public_http_url(page_url):
            return result
        try:
            headers = {"User-Agent": "Mozilla/5.0 (compatible; LeadHunter/1.0)"}
            if self._client is not None:
                response = await self._client.get(page_url, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True, headers=headers) as client:
                    response = await client.get(page_url)
            if response.status_code != 200:
                return result
        except (httpx.HTTPError, ValueError):
            return result
        contacts = extract_contacts(response.text, page_url)
        contacts.pop("verified_at", None)
        result.update(contacts)
        if any(result.get(key) for key in ("email", "phone", "form_url", "telegram")):
            result["note"] = "Контакты найдены на публичной странице сайта."
        return result
