import sys

import httpx
import pytest

from app.ai.extraction import ExtractionService
from app.ai.lead_summary import LeadSummaryService
from app.ai.outreach_draft import OutreachDraftService
from app.ai.provider import LLMProvider
from app.billing.providers.base import BillingProvider
from app.cli import build_parser, load_profile, main
from app.core.utils import make_lead_id, normalize_url, parse_budget
from app.enrichment.company_verifier import CompanyVerifier
from app.enrichment.contact_finder import ContactFinder
from app.enrichment.page_enricher import PageEnricher
from app.enrichment.website_checker import WebsiteChecker
from app.exports.csv_exporter import CSVExporter
from app.exports.xlsx_exporter import XLSXExporter
from app.services.search_service import SearchService
from app.sources.base import SourceAdapter
from app.workers.tasks import BackgroundTaskQueue


class FakeService:
    async def search_active_demand(self, **kwargs):
        return [{
            "lead_id": "cli-1",
            "normalized_name": "CLILead",
            "lead_type": "explicit_demand",
            "evidence": {"source_url": "https://example.test/1", "evidence_text": "Need dev"},
            "contact": {},
            "lead_score": 50,
            "confidence": "medium",
        }]

    async def search_opportunity(self, **kwargs):
        return []


class BrokenSource(SourceAdapter):
    name = "broken"

    async def search_active(self, query, region=None, **kwargs):
        raise RuntimeError("source down")

    async def search_opportunity(self, profile, region=None, **kwargs):
        raise RuntimeError("source down")


def test_cli_parser_and_profile(tmp_path):
    parser = build_parser()
    args = parser.parse_args(["-q", "python", "-n", "3", "--services", "Python, Telegram"])
    assert args.query == "python"
    assert args.limit == 3
    profile = load_profile(args)
    assert profile["services"] == ["Python", "Telegram"]

    profile_file = tmp_path / "profile.json"
    profile_file.write_text('{"minimum_budget": "500 USD"}', encoding="utf-8")
    args2 = parser.parse_args(["--profile-file", str(profile_file)])
    assert load_profile(args2)["minimum_budget"] == "500 USD"


def test_cli_writes_files(monkeypatch, tmp_path):
    monkeypatch.setattr("app.cli.build_default_sources", list)
    monkeypatch.setattr("app.cli.build_search_service", lambda **kwargs: FakeService())
    monkeypatch.setattr(sys, "argv", ["app.cli", "-q", "python", "--format", "csv,json", "-o", str(tmp_path)])
    assert main() == 0
    files = list(tmp_path.glob("leads-active-*"))
    assert sorted(path.suffix for path in files) == [".csv", ".json"]


def test_export_wrappers(tmp_path):
    leads = [{"lead_id": "x", "normalized_name": "Y", "evidence": {}, "contact": {}}]
    assert "Lead ID" in CSVExporter().export(leads)
    path = XLSXExporter().export(leads, str(tmp_path / "leads.xlsx"))
    assert path.endswith("leads.xlsx")


@pytest.mark.asyncio
async def test_llm_provider_never_fabricates():
    provider = LLMProvider()
    extracted = await provider.extract_from_text("some text", {})
    assert extracted["extracted"] is False
    assert extracted["data"] == {}
    summary = await provider.generate_summary({"normalized_name": "Acme"})
    assert "Проверка источника необходима" in summary


@pytest.mark.asyncio
async def test_ai_services_use_confirmed_facts():
    extraction = ExtractionService()
    assert await extraction.classify_intent("Нужен разработчик") == "explicit_demand"
    assert await extraction.classify_intent("Просто новость") == "unverified"

    lead = {
        "normalized_name": "Acme",
        "evidence": {"evidence_text": "Publically posted order", "source_url": "https://example.test/order"},
    }
    summary = await LeadSummaryService().summarize(lead)
    assert "Publically posted order" in summary
    draft = await OutreachDraftService().draft(lead)
    assert "https://example.test/order" in draft
    assert "Publically posted order" in draft


@pytest.mark.asyncio
async def test_website_checker_parses_public_page():
    html = '<html><head><title>Acme</title><meta name="description" content="We build things"><meta name="viewport" content="width=device-width"></head><body><form></form></body></html>'
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=html)))
    async with client:
        result = await WebsiteChecker(client=client).check_site("https://acme.test")
    assert result["page_title"] == "Acme"
    assert result["mobile_adaptation"] == "yes"
    assert result["contact_forms_found"] is True
    assert result["seo_issues"] == []


@pytest.mark.asyncio
async def test_website_checker_reports_errors():
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(500, text="error")))
    async with client:
        result = await WebsiteChecker(client=client).check_site("https://acme.test")
    assert result["status_code"] == 500
    assert result["seo_issues"] == ["site unreachable"]


@pytest.mark.asyncio
async def test_contact_finder_extracts_published_email():
    html = '<a href="mailto:hello@acme.test">mail</a>'
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=html)))
    async with client:
        result = await ContactFinder(client=client).find_published_contacts("acme.test")
    assert result["email"] == "hello@acme.test"
    assert result["source_url"] == "https://acme.test"


@pytest.mark.asyncio
async def test_company_verifier_never_invents():
    result = await CompanyVerifier().verify_company("Unknown Ltd", "UA")
    assert result["verified"] is False
    assert result["official_domain"] is None
    assert result["registry_source"] is None


@pytest.mark.asyncio
async def test_page_enricher_handles_missing_and_failed_url():
    lead = {"evidence": {}}
    enriched = await PageEnricher().enrich_lead(lead)
    assert enriched["evidence"] == {}

    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(404, text="missing")))
    async with client:
        enriched = await PageEnricher(client=client).enrich_lead({
            "evidence": {"source_url": "https://acme.test/job"}
        })
    assert enriched["evidence"]["verification_status"] == "failed"
    assert enriched["evidence"]["http_status"] == 404


@pytest.mark.asyncio
async def test_search_service_isolates_source_failure():
    service = SearchService(sources=[BrokenSource()], enricher=None)
    assert await service.search_active_demand("python", max_results=3) == []
    assert await service.search_opportunity({}, max_results=3) == []


@pytest.mark.asyncio
async def test_billing_and_worker_stubs_are_safe():
    assert await BillingProvider().check_quota(1, "search") is True
    assert await BackgroundTaskQueue().enqueue_search(1, 1, "active", "python") is None


def test_core_utils_helpers():
    assert normalize_url("https://Example.com/path/?a=1") == "https://example.com/path"
    assert normalize_url("//jobs.example/job/1") == "https://jobs.example/job/1"
    assert normalize_url("not a url") == ""
    first = make_lead_id("remoteok", "https://example.com/1")
    second = make_lead_id("remoteok", "https://example.com/1")
    assert first == second
    assert len(first) <= 32
    assert parse_budget("500 USD") == 500
    assert parse_budget("2k EUR") == 2000
    assert parse_budget(None) is None
