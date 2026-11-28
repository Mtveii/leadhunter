import asyncio
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote, urljoin

import httpx
from bs4 import BeautifulSoup

from app.core.utils import is_public_http_url

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def extract_contacts(html: str, page_url: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    result: dict[str, Any] = {
        "email": None,
        "phone": None,
        "telegram": None,
        "form_url": None,
        "source_url": page_url,
        "verified_at": datetime.now(UTC).isoformat(),
    }
    for anchor in soup.select("a[href]"):
        href = anchor.get("href", "").strip()
        if href.startswith("mailto:") and not result["email"]:
            email = unquote(href[7:].split("?")[0])
            if EMAIL_RE.match(email):
                result["email"] = email
        elif href.startswith("tel:") and not result["phone"]:
            phone = unquote(href[4:]).strip()
            if len(phone) >= 5:
                result["phone"] = phone
        elif "t.me/" in href and not result["telegram"]:
            telegram = urljoin(page_url, href)
            if telegram.startswith("http"):
                result["telegram"] = telegram
    form = soup.find("form")
    if form:
        action = form.get("action")
        result["form_url"] = urljoin(page_url, action) if action else page_url
    return result


def extract_page_facts(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else None
    description = None
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        description = meta["content"]
    return {
        "page_title": title[:300] if title else None,
        "page_description": description[:500] if description else None,
        "has_title": bool(title),
        "has_viewport": bool(soup.find("meta", attrs={"name": "viewport"})),
        "has_form": bool(soup.find("form")),
    }


class PageEnricher:
    user_agent = "Mozilla/5.0 (compatible; LeadHunter/1.0)"

    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 10.0, limit: int = 5):
        self._client = client
        self._timeout = timeout
        self.limit = limit

    async def fetch(self, url: str) -> httpx.Response | None:
        if not is_public_http_url(url):
            return None
        headers = {"User-Agent": self.user_agent, "Accept": "text/html,application/xhtml+xml"}
        try:
            if self._client is not None:
                response = await self._client.get(url, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self._timeout, follow_redirects=True, headers=headers) as client:
                    response = await client.get(url)
            return response
        except (httpx.HTTPError, ValueError):
            return None

    async def enrich_lead(self, lead: dict[str, Any]) -> dict[str, Any]:
        evidence = lead.get("evidence") or {}
        url = evidence.get("source_url")
        if not url:
            return lead
        response = await self.fetch(url)
        checked_at = datetime.now(UTC).isoformat()
        if response is None:
            evidence["verification_status"] = "failed"
            evidence["checked_at"] = checked_at
            lead["evidence"] = evidence
            return lead
        html = response.text if response.status_code == 200 else ""
        contacts = extract_contacts(html, url)
        facts = extract_page_facts(html) if html else {}
        evidence["verification_status"] = "verified" if response.status_code == 200 else "failed"
        evidence["checked_at"] = checked_at
        evidence["http_status"] = response.status_code
        if facts.get("page_description") and not evidence.get("evidence_text"):
            evidence["evidence_text"] = facts["page_description"]
        lead["evidence"] = evidence
        lead["website_check"] = {
            "status_code": response.status_code,
            "https": url.startswith("https://"),
            "has_title": facts.get("has_title", False),
            "has_viewport": facts.get("has_viewport", False),
            "contact_form_found": facts.get("has_form", False),
        }
        current = lead.get("contact") or {}
        if not current.get("contact_value"):
            if contacts["email"]:
                lead["contact"] = {"contact_type": "email", "contact_value": contacts["email"], "source_url": url}
            elif contacts["telegram"]:
                lead["contact"] = {"contact_type": "telegram", "contact_value": contacts["telegram"], "source_url": url}
            elif contacts["form_url"]:
                lead["contact"] = {"contact_type": "form", "contact_value": contacts["form_url"], "source_url": url}
        lead["extracted_contacts"] = contacts
        return lead

    async def enrich_leads(self, leads: list[dict[str, Any]], limit: int | None = None) -> list[dict[str, Any]]:
        count = self.limit if limit is None else limit
        targets = leads[:count]
        if not targets:
            return leads
        enriched = await asyncio.gather(*[self.enrich_lead(lead) for lead in targets])
        return enriched + leads[count:]
