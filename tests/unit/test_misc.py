import sys

import httpx
import pytest

from app.cli import build_parser, load_profile, main
from app.core.utils import make_lead_id, normalize_url, parse_budget
from app.enrichment.contact_finder import ContactFinder
from app.enrichment.page_enricher import PageEnricher
from app.enrichment.website_checker import WebsiteChecker
from app.services.export_service import ExportService
from app.services.intent_service import classify_intent
from app.services.search_service import SearchService
from app.sources.base import SourceAdapter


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
    monkeypatch.setattr("app.cli.build_default_sources", lambda client=None: [])
    monkeypatch.setattr("app.cli.build_search_service", lambda **kwargs: FakeService())
    monkeypatch.setattr(sys, "argv", ["app.cli", "-q", "python", "--format", "csv,json", "-o", str(tmp_path)])
    assert main() == 0
    files = list(tmp_path.glob("leads-active-*"))
    assert sorted(path.suffix for path in files) == [".csv", ".json"]


def test_export_includes_relevance_and_draft():
    lead = {
        "lead_id": "x",
        "normalized_name": "Y",
        "evidence": {},
        "contact": {},
        "relevance": 0.6,
        "intent": "buying",
        "outreach_draft": "Здравствуйте!",
    }
    csv_text = ExportService().export_csv([lead])
    assert "Relevance Score" in csv_text
    assert "Здравствуйте!" in csv_text


@pytest.mark.asyncio
async def test_intent_filter_separates_demand_and_offer():
    assert classify_intent({
        "normalized_name": "Need Telegram bot developer",
        "evidence": {"evidence_text": "We are looking for a freelancer"},
    }) == "buying"
    assert classify_intent({
        "normalized_name": "Hi HN, I've been running this bot",
        "evidence": {"evidence_text": "show hn"},
    }) == "offer"
    assert classify_intent({
        "normalized_name": "I build AI chatbots",
        "evidence": {"evidence_text": "I'm open to freelance and contract offers"},
    }) == "offer"
    assert classify_intent({"normalized_name": "Some news", "evidence": {}}) == "neutral"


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


def test_core_utils_helpers():
    assert normalize_url("https://Example.com/path/?a=1") == "https://example.com/path?a=1"
    assert normalize_url("//jobs.example/job/1") == "https://jobs.example/job/1"
    assert normalize_url("not a url") == ""
    first = make_lead_id("remoteok", "https://example.com/1")
    second = make_lead_id("remoteok", "https://example.com/1")
    assert first == second
    assert len(first) <= 32
    assert parse_budget("500 USD") == 500
    assert parse_budget("2k EUR") == 2000
    assert parse_budget(None) is None
