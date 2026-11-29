from typing import Any

import httpx

from app.core.http import fetch_public
from app.core.utils import normalize_url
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
        if not page_url:
            return result
        headers = {"User-Agent": "Mozilla/5.0 (compatible; LeadHunter/1.0)"}
        response = await fetch_public(page_url, client=self._client, headers=headers, timeout=self._timeout)
        if response is None or response.status_code != 200:
            return result
        contacts = extract_contacts(response.text, page_url)
        contacts.pop("verified_at", None)
        result.update(contacts)
        if any(result.get(key) for key in ("email", "phone", "form_url", "telegram")):
            result["note"] = "Контакты найдены на публичной странице сайта."
        return result
