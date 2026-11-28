import asyncio
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.core.utils import domain_from_url, is_public_http_url
from app.enrichment.page_enricher import PageEnricher, extract_contacts

JOB_BOARD_DOMAINS = {
    "remoteok.com", "www.remoteok.com",
    "workingnomads.com", "www.workingnomads.com",
    "remotive.com", "www.remotive.com",
    "jobicy.com", "www.jobicy.com",
    "arbeitnow.com", "www.arbeitnow.com",
    "himalayas.app", "www.himalayas.app",
    "hackernews.com", "news.ycombinator.com",
    "upwork.com", "freelancehunt.com",
}


class EmployerEnricher:
    def __init__(self, fetcher: PageEnricher | None = None, limit: int = 3):
        self.fetcher = fetcher or PageEnricher()
        self.limit = limit

    async def enrich_lead(self, lead: dict[str, Any]) -> dict[str, Any]:
        source_url = (lead.get("evidence") or {}).get("source_url")
        company = str(lead.get("company_name") or lead.get("normalized_name") or "").strip()
        if not source_url or not company:
            return lead
        source_response = await self.fetcher.fetch(source_url)
        if source_response is None or source_response.status_code != 200:
            return lead
        candidate = self._company_link(source_response.text, source_url, company)
        if not candidate:
            return lead
        company_response = await self.fetcher.fetch(candidate)
        if company_response is None or company_response.status_code != 200:
            return lead
        contacts = extract_contacts(company_response.text, candidate)
        lead["employer"] = {
            "website": candidate,
            "contacts": contacts,
            "evidence_url": source_url,
            "checked_at": datetime.now(UTC).isoformat(),
        }
        current = lead.get("contact") or {}
        if not current.get("contact_value") and contacts.get("email"):
            lead["contact"] = {
                "contact_type": "email",
                "contact_value": contacts["email"],
                "source_url": candidate,
            }
        return lead

    def _company_link(self, html: str, source_url: str, company: str) -> str | None:
        soup = BeautifulSoup(html, "html.parser")
        source_domain = domain_from_url(source_url)
        company_lower = company.lower()
        for anchor in soup.select("a[href]"):
            href = urljoin(source_url, anchor.get("href", ""))
            if not is_public_http_url(href):
                continue
            domain = domain_from_url(href)
            if not domain or domain == source_domain or domain in JOB_BOARD_DOMAINS:
                continue
            text = anchor.get_text(" ", strip=True).lower()
            if company_lower in text or company_lower.split()[0] in href.lower():
                return href
        return None

    async def enrich_leads(self, leads: list[dict[str, Any]], limit: int | None = None) -> list[dict[str, Any]]:
        count = self.limit if limit is None else limit
        targets = leads[:count]
        if not targets:
            return leads
        enriched = await asyncio.gather(*[self.enrich_lead(lead) for lead in targets])
        return enriched + leads[count:]
