import csv
import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.bot.handlers.search_flow import lead_card
from app.bot.main import build_dispatcher
from app.database.repositories.lead_repo import LeadRepository
from app.database.session import Base
from app.enrichment.page_enricher import PageEnricher
from app.services.export_service import ExportService
from app.services.search_service import SearchService
from app.sources.base import SourceAdapter


class FakeSource(SourceAdapter):
    name = "fake"

    def __init__(self, items):
        self.items = items

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return self.items

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        return self.items


@pytest.fixture
def source_items():
    return [
        {
            "lead_id": "fake-1",
            "url": "https://jobs.example/job/1",
            "title": "Python developer",
            "description": "Need Python developer",
            "date": "2026-11-27",
            "contact_type": "unknown",
            "contact_value": "",
        },
        {
            "lead_id": "fake-2",
            "url": "https://jobs.example/job/1",
            "title": "Python developer duplicate",
            "description": "Same job",
        },
        {"lead_id": "fake-3", "title": "No URL", "description": "Must be discarded"},
    ]


@pytest.mark.asyncio
async def test_pipeline_dedup_enrich_and_score(source_items):
    html = """<html><head><title>Acme</title></head><body>
    <a href="mailto:hello@acme.test">Написать</a></body></html>"""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=html, request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    async with client:
        service = SearchService(
            sources=[FakeSource(source_items)],
            enricher=PageEnricher(client=client),
            profile={"services": ["python"]},
        )
        leads = await service.search_active_demand("python", max_results=5)
    assert len(leads) == 1
    lead = leads[0]
    assert lead["evidence"]["verification_status"] == "verified"
    assert lead["contact"]["contact_value"] == "hello@acme.test"
    assert lead["lead_score"] > 0
    assert lead["evidence"]["source_url"] == "https://jobs.example/job/1"


@pytest.mark.asyncio
async def test_search_service_filters_offer_profiles_and_preserves_source_region():
    items = [
        {
            "lead_id": "offer-1",
            "url": "https://news.example/item?id=1",
            "title": "I build Telegram bots",
            "company": "HN:freelancer",
            "description": "I'm open to freelance and contract offers",
        },
        {
            "lead_id": "demand-1",
            "url": "https://jobs.example/job/2",
            "title": "Python developer",
            "company": "Acme",
            "description": "We are looking for a Python developer",
            "location": "Berlin",
        },
    ]
    service = SearchService(sources=[FakeSource(items)], enricher=None)
    leads = await service.search_active_demand("Python developer", region="UA", max_results=5)
    assert len(leads) == 1
    assert leads[0]["normalized_name"] == "Python developer"
    assert leads[0]["country"] == "Berlin"


def test_export_escapes_formulas_and_writes_xlsx(tmp_path: Path):
    leads = [{
        "lead_id": "=CMD(1)",
        "normalized_name": "+test",
        "lead_type": "explicit_demand",
        "lead_score": 70,
        "evidence": {"source_url": "https://example.com/1"},
        "contact": {},
    }]
    service = ExportService()
    rows = list(csv.reader(io.StringIO(service.export_csv(leads))))
    assert rows[1][0] == "'=CMD(1)"
    assert rows[1][1] == "'+test"
    path = service.export_xlsx(leads, str(tmp_path / "leads.xlsx"))
    assert Path(path).stat().st_size > 0


def test_persist_leads_to_isolated_sqlite(source_items):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    repo = LeadRepository(session)
    lead = {
        "lead_id": "db-1",
        "normalized_name": "Test",
        "lead_type": "explicit_demand",
        "lead_score": 70.0,
        "evidence": {"source_name": "fake", "source_url": "https://example.com/1", "evidence_text": "text"},
        "contact": {"contact_type": "email", "contact_value": "a@b.test"},
        "score": {"total_score": 70.0, "component_scores": {}, "confidence": "high"},
    }
    repo.save_for_user("999", lead)
    assert repo.count_saved("999") == 1
    assert repo.list_saved("999")[0].lead.normalized_name == "Test"
    session.close()
    engine.dispose()


def test_lead_card_escapes_html():
    card = lead_card({
        "normalized_name": "<script>bad</script>",
        "lead_score": 42,
        "confidence": "low",
        "lead_type": "explicit_demand",
        "evidence": {"source_url": "https://example.com/1?a=1&b=2", "source_name": "example", "evidence_text": "ok"},
        "contact": {},
    })
    assert "&lt;script&gt;" in card
    assert "<script>" not in card
    assert "a=1&amp;b=2" in card


def test_dispatcher_has_handlers():
    dp = build_dispatcher()
    assert sum(len(router.message.handlers) for router in dp.sub_routers) >= 5
    assert sum(len(router.callback_query.handlers) for router in dp.sub_routers) >= 10
