import asyncio

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.utils import is_public_http_url
from app.database.repositories.lead_repo import LeadRepository
from app.database.session import Base
from app.enrichment.employer_enricher import EmployerEnricher
from app.enrichment.page_enricher import PageEnricher
from app.scheduler_cli import build_parser
from app.services.query_expander import expand_query
from app.services.rerank_service import RelevanceReranker
from app.sources.base import SourceAdapter
from app.workers.scheduler import LeadHunterScheduler


class FakeSource(SourceAdapter):
    name = "fake"

    def __init__(self, items):
        self.items = items

    async def search_active(self, query, region=None, **kwargs):
        return self.items

    async def search_opportunity(self, profile, region=None, **kwargs):
        return self.items


class FakeSearchService:
    def __init__(self, leads):
        self.leads = leads

    async def search_active_demand(self, **kwargs):
        return self.leads

    async def search_opportunity(self, **kwargs):
        return self.leads


LEAD = {
    "lead_id": "sched-1",
    "normalized_name": "Python developer",
    "lead_type": "explicit_demand",
    "company_name": "Acme",
    "lead_score": 70.0,
    "relevance": 1.0,
    "evidence": {"source_url": "https://jobs.example/1", "evidence_text": "Need python developer"},
    "contact": {},
}


def test_expand_query_generates_synonyms():
    variants = expand_query("telegram-бот", max_variants=4)
    assert variants[0] == "telegram-бот"
    assert "telegram bot" in variants
    assert len(variants) <= 4
    assert expand_query("python") == ["python"]
    assert expand_query("python", max_variants=1) == ["python"]


def test_relevance_reranker_filters_and_sorts():
    relevant = {
        "lead_type": "explicit_demand",
        "normalized_name": "Python developer",
        "lead_score": 50,
        "evidence": {"evidence_text": "Need python developer", "verification_status": "verified"},
    }
    irrelevant = {
        "lead_type": "explicit_demand",
        "normalized_name": "Sales manager",
        "lead_score": 100,
        "evidence": {"evidence_text": "Selling things", "verification_status": "pending"},
    }
    result = RelevanceReranker().apply([irrelevant, relevant], query="python")
    assert len(result) == 2
    assert result[0] is relevant
    assert result[0]["relevance_label"] == "сильное совпадение"
    assert result[1]["relevance_label"] == "без явного совпадения"
    strict = RelevanceReranker(min_relevance=0.5).apply([irrelevant, relevant], query="python")
    assert strict == [relevant]


def test_ssrf_protection():
    assert is_public_http_url("https://example.com/job") is True
    assert is_public_http_url("http://127.0.0.1:8080") is False
    assert is_public_http_url("http://192.168.1.10") is False
    assert is_public_http_url("http://localhost/admin") is False
    assert is_public_http_url("javascript:alert(1)") is False


@pytest.mark.asyncio
async def test_employer_enricher_finds_company_site_and_contact():
    job_html = """
    <html><body><a href="https://acme.test/about">Acme</a></body></html>
    """
    company_html = '<html><body><a href="mailto:hello@acme.test">Contacts</a></body></html>'
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        url = str(request.url)
        text = company_html if "acme.test" in url else job_html
        return httpx.Response(200, text=text)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    fetcher = PageEnricher(client=client)
    lead = {
        "normalized_name": "Python developer",
        "company_name": "Acme",
        "evidence": {"source_url": "https://jobs.example/job/1"},
        "contact": {},
    }
    async with client:
        enriched = await EmployerEnricher(fetcher=fetcher, limit=1).enrich_lead(lead)
    assert enriched["employer"]["website"] == "https://acme.test/about"
    assert enriched["contact"]["contact_value"] == "hello@acme.test"
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_employer_enricher_ignores_job_board_links():
    job_html = '<a href="https://remoteok.com/company/acme">Acme</a>'
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=job_html)))
    async with client:
        enriched = await EmployerEnricher(
            fetcher=PageEnricher(client=client), limit=1
        ).enrich_lead({
            "normalized_name": "Python developer",
            "company_name": "Acme",
            "evidence": {"source_url": "https://jobs.example/job/1"},
        })
    assert "employer" not in enriched


@pytest.mark.asyncio
async def test_http_cache_avoids_second_request():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json={"ok": True})

    from app.sources.base import HttpSourceAdapter

    class Adapter(HttpSourceAdapter):
        name = "cache-test"

        async def search_active(self, query, region=None, **kwargs):
            return []

        async def search_opportunity(self, profile, region=None, **kwargs):
            return []

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = Adapter(client=client)
    async with client:
        assert await adapter._get_json("https://example.test/api") == {"ok": True}
        assert await adapter._get_json("https://example.test/api") == {"ok": True}
    assert len(calls) == 1


@pytest.fixture
def scheduler_db(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False)()
    monkeypatch.setattr("app.workers.scheduler.SessionLocal", lambda: session)
    monkeypatch.setattr("app.workers.scheduler.init_db", lambda: None)
    yield session
    session.close()
    engine.dispose()


@pytest.mark.asyncio
async def test_scheduler_dedups_across_runs(scheduler_db, monkeypatch):
    monkeypatch.setattr("app.workers.scheduler.build_default_sources", lambda client=None: [])
    monkeypatch.setattr("app.workers.scheduler.build_search_service", lambda **kwargs: FakeSearchService([LEAD]))
    scheduler = LeadHunterScheduler(query="python")
    first = await scheduler.run_once()
    second = await scheduler.run_once()
    assert len(first) == 1
    assert second == []
    assert LeadRepository(scheduler_db).get_by_lead_id("sched-1") is not None


@pytest.mark.asyncio
async def test_scheduler_notify_skips_without_token(monkeypatch):
    monkeypatch.setattr(settings, "telegram_bot_token", "")
    scheduler = LeadHunterScheduler(query="python", chat_id="123")
    assert await scheduler.notify([LEAD]) is False


@pytest.mark.asyncio
async def test_scheduler_run_forever_stops_on_event(monkeypatch):
    scheduler = LeadHunterScheduler(query="python", interval=1)

    async def fake_cycle():
        return []

    monkeypatch.setattr(scheduler, "run_once", fake_cycle)
    event = asyncio.Event()
    task = asyncio.create_task(scheduler.run_forever(event))
    await asyncio.sleep(0.05)
    event.set()
    await asyncio.wait_for(task, timeout=1)


def test_scheduler_cli_parser():
    parser = build_parser()
    args = parser.parse_args(["-q", "python", "--once", "--interval", "60"])
    assert args.query == "python"
    assert args.once is True
    assert args.interval == 60
