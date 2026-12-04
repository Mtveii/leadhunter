import asyncio
import logging
from typing import Any

import httpx

from app.ai.outreach_draft import OutreachDraftService
from app.core.config import settings
from app.core.utils import domain_from_url, normalize_url
from app.enrichment.contact_finder import ContactFinder
from app.enrichment.employer_enricher import EmployerEnricher
from app.enrichment.page_enricher import PageEnricher
from app.services.intent_service import classify_intent
from app.services.query_expander import expand_query
from app.services.rerank_service import RelevanceReranker
from app.services.scoring_service import ScoringService
from app.sources.base import SourceAdapter

logger = logging.getLogger(__name__)


class SearchService:
    def __init__(
        self,
        sources: list[SourceAdapter] | None = None,
        enricher: PageEnricher | None = None,
        scorer: ScoringService | None = None,
        profile: dict[str, Any] | None = None,
        employer_enricher=None,
        draft_service: OutreachDraftService | None = None,
        client: httpx.AsyncClient | None = None,
        contact_finder: ContactFinder | None = None,
    ):
        self.client = client
        self.sources = sources or []
        self.enricher = enricher
        self.employer_enricher = employer_enricher
        self.contact_finder = contact_finder
        self.draft_service = draft_service
        self.scorer = scorer or ScoringService()
        self.profile = profile or {}

    def register_source(self, source: SourceAdapter):
        self.sources.append(source)

    async def _collect(self, mode: str, query: Any, region: str | None, limit: int) -> list[dict[str, Any]]:
        tasks = []
        for source in self.sources:
            if mode == "active":
                tasks.append(source.search_active(query=query, region=region, limit=limit))
            else:
                tasks.append(source.search_opportunity(profile=query, region=region, limit=limit))
        if not tasks:
            return []
        responses = await asyncio.gather(*tasks, return_exceptions=True)
        results: list[dict[str, Any]] = []
        for source, response in zip(self.sources, responses):
            if isinstance(response, Exception):
                logger.warning("Source %s failed: %s: %s", source.name, type(response).__name__, response)
                continue
            if not isinstance(response, list):
                logger.warning("Source %s returned non-list response", source.name)
                continue
            for item in response:
                if isinstance(item, dict):
                    results.append(item)
        return results

    @staticmethod
    def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[str] = set()
        unique: list[dict[str, Any]] = []
        for item in items:
            url = normalize_url(item.get("evidence", {}).get("source_url"))
            if not url:
                continue
            domain = domain_from_url(url) or ""
            key = url or item.get("lead_id") or item.get("normalized_name")
            domain_key = f"domain:{domain}:{(item.get('normalized_name') or '').lower()}" if domain else ""
            if key in seen or (domain_key and domain_key in seen):
                continue
            seen.add(key)
            if domain_key:
                seen.add(domain_key)
            unique.append(item)
        return unique

    async def _finish(
        self,
        items: list[dict[str, Any]],
        profile: dict[str, Any],
        max_results: int,
        enrich: bool,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        unique = self._dedupe(items)[: max(max_results * 3, max_results)]
        if enrich and self.enricher:
            unique = await self.enricher.enrich_leads(unique)
        if enrich and settings.enable_employer_enrichment and self.employer_enricher:
            unique = await self.employer_enricher.enrich_leads(unique)
        if enrich and self.contact_finder:
            for lead in unique:
                if (lead.get("contact") or {}).get("contact_value") or not lead.get("company_domain"):
                    continue
                contacts = await self.contact_finder.find_published_contacts(lead["company_domain"])
                for kind, key in (("email", "email"), ("telegram", "telegram"), ("form", "form_url"), ("phone", "phone")):
                    if contacts.get(key):
                        lead["contact"] = {
                            "contact_type": kind,
                            "contact_value": contacts[key],
                            "source_url": contacts.get("source_url"),
                        }
                        break
        for lead in unique:
            lead["intent"] = classify_intent(lead) if settings.enable_intent_filter else "neutral"
            lead["score"] = self.scorer.calculate(lead, profile)
            lead["lead_score"] = lead["score"]["total_score"]
            lead["confidence"] = lead["score"]["confidence"]
        if settings.enable_relevance_filter and (query or profile):
            unique = RelevanceReranker(min_relevance=settings.relevance_min_score).apply(unique, query or "", profile)
        else:
            unique.sort(key=lambda lead: lead["lead_score"], reverse=True)
        unique = unique[:max_results]
        if settings.enable_outreach_draft and self.draft_service:
            for lead in unique:
                lead["outreach_draft"] = await self.draft_service.draft(lead, profile.get("services"))
        if unique and settings.lead_webhook_url and self.client is not None:
            try:
                await self.client.post(settings.lead_webhook_url, json={"leads": unique})
            except Exception:
                logger.warning("Lead webhook delivery failed", exc_info=True)
        return unique

    async def search_active_demand(
        self,
        query: str,
        region: str | None = None,
        budget_min: str | None = None,
        max_results: int = 10,
        profile: dict[str, Any] | None = None,
        enrich: bool = True,
    ) -> list[dict[str, Any]]:
        active_profile = dict(self.profile)
        if profile:
            active_profile.update(profile)
        if budget_min:
            active_profile["minimum_budget"] = budget_min
        variants = expand_query(query, settings.query_variants) if settings.enable_query_expansion else [query]
        items: list[dict[str, Any]] = []
        for variant in variants:
            items.extend(await self._collect("active", variant, region, max_results))
        normalized = []
        for item in items:
            url = normalize_url(item.get("url"))
            if not url:
                continue
            lead_intent = classify_intent({
                "normalized_name": item.get("title") or item.get("company") or "",
                "description": item.get("description"),
                "evidence": {"evidence_text": item.get("description") or ""},
            })
            if lead_intent == "offer":
                continue
            normalized.append({
                "lead_id": item.get("lead_id") or url,
                "normalized_name": item.get("title") or item.get("company") or domain_from_url(url) or url,
                "company_name": item.get("company"),
                "lead_type": "explicit_demand",
                "country": item.get("country") or item.get("location") or region,
                "industry": item.get("category"),
                "status": "new",
                "budget": item.get("budget"),
                "competition": item.get("competition"),
                "description": item.get("description"),
                "evidence": {
                    "source_name": item.get("source_name") or url.split("/")[2],
                    "source_url": url,
                    "evidence_text": item.get("description") or "",
                    "published_at": item.get("date"),
                    "verification_status": "verified" if item.get("verified_url") else "pending",
                },
                "contact": {
                    "contact_type": item.get("contact_type") or "unknown",
                    "contact_value": item.get("contact_value") or "",
                    "source_url": url,
                },
            })
        return await self._finish(normalized, active_profile, max_results, enrich, query=query)

    async def search_opportunity(
        self,
        profile: dict[str, Any],
        region: str | None = None,
        max_results: int = 10,
        enrich: bool = True,
    ) -> list[dict[str, Any]]:
        active_profile = dict(self.profile)
        active_profile.update(profile or {})
        profiles = [active_profile]
        if settings.enable_query_expansion:
            base_query = " ".join(active_profile.get("services") or [])
            for variant in expand_query(base_query, settings.query_variants)[1:]:
                variant_profile = dict(active_profile)
                variant_profile["services"] = [variant]
                profiles.append(variant_profile)
        items: list[dict[str, Any]] = []
        for current_profile in profiles:
            items.extend(await self._collect("opportunity", current_profile, region, max_results))
        normalized = []
        for item in items:
            url = normalize_url(item.get("url"))
            if not url:
                continue
            opportunity_intent = classify_intent({
                "normalized_name": item.get("company") or "",
                "description": item.get("opportunity_description"),
                "evidence": {"evidence_text": item.get("observation") or item.get("opportunity_description") or ""},
            })
            if opportunity_intent == "offer":
                continue
            normalized.append({
                "lead_id": item.get("lead_id") or item.get("domain") or url,
                "normalized_name": item.get("company") or domain_from_url(url) or url,
                "company_domain": item.get("domain") or domain_from_url(url),
                "lead_type": "inferred_opportunity",
                "country": item.get("country") or region,
                "city": item.get("city"),
                "industry": item.get("industry"),
                "status": "new",
                "description": item.get("opportunity_description"),
                "evidence": {
                    "source_name": item.get("source_name") or url.split("/")[2],
                    "source_url": url,
                    "evidence_text": item.get("observation") or item.get("opportunity_description") or "",
                    "verification_status": "pending",
                },
                "contact": {
                    "contact_type": item.get("contact_type") or "unknown",
                    "contact_value": item.get("contact") or "",
                },
            })
        return await self._finish(normalized, active_profile, max_results, enrich, query=" ".join(active_profile.get("services") or []))

    async def search(
        self,
        mode: str,
        query: str,
        region: str | None = None,
        profile: dict[str, Any] | None = None,
        max_results: int = 10,
        enrich: bool = True,
    ) -> list[dict[str, Any]]:
        if mode == "opportunity":
            return await self.search_opportunity(profile or {}, region, max_results, enrich)
        return await self.search_active_demand(query, region, None, max_results, profile, enrich)


def build_search_service(
    sources: list[SourceAdapter] | None = None,
    client=None,
    profile: dict[str, Any] | None = None,
) -> SearchService:
    page_enricher = PageEnricher(client=client, limit=settings.enrichment_limit)
    return SearchService(
        sources=sources,
        enricher=page_enricher,
        employer_enricher=EmployerEnricher(fetcher=page_enricher, limit=settings.employer_enrichment_limit),
        profile=profile,
        draft_service=OutreachDraftService(),
        client=client,
        contact_finder=ContactFinder(client=client),
    )

