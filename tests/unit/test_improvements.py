from typing import Any

import httpx
import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.bot.handlers import commands
from app.bot.handlers.callbacks import set_lead_status
from app.core.config import settings
from app.core.http import is_safe_url
from app.database.models import LeadScore, SalesProfile
from app.database.repositories.lead_repo import LeadRepository
from app.database.session import Base
from app.services.search_service import SearchService
from app.sources.base import HttpSourceAdapter


class FakeUser:
    def __init__(self, user_id: int = 1):
        self.id = user_id


class FakeMessage:
    def __init__(self, text: str = ""):
        self.text = text
        self.from_user = FakeUser()
        self.answers: list[str] = []

    async def answer(self, text: str | None = None, **kwargs):
        self.answers.append(text or "")
        return self


class FakeCallbackQuery:
    def __init__(self, data: str):
        self.data = data
        self.from_user = FakeUser()
        self.message = FakeMessage()

    async def answer(self, text: str | None = None, **kwargs):
        return None


@pytest.fixture
def db_session(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False)()
    monkeypatch.setattr(commands, "SessionLocal", lambda: session)
    import app.bot.handlers.callbacks as callbacks_module

    monkeypatch.setattr(callbacks_module, "SessionLocal", lambda: session)
    yield session
    session.close()
    engine.dispose()


def make_context(user_id: int = 1) -> FSMContext:
    return FSMContext(
        MemoryStorage(),
        StorageKey(bot_id=1, chat_id=user_id, user_id=user_id),
    )


def test_profile_update_replaces_services(db_session):
    repo = LeadRepository(db_session)
    profile = repo.get_or_create_profile("1", ["Python"])
    assert profile.services == ["Python"]
    updated = repo.get_or_create_profile("1", ["Telegram"])
    assert updated.id == profile.id
    assert updated.services == ["Telegram"]
    assert db_session.query(SalesProfile).count() == 1


def test_score_is_replaced_not_accumulated(db_session):
    repo = LeadRepository(db_session)
    base = {
        "lead_id": "score-1",
        "normalized_name": "Need developer",
        "lead_type": "explicit_demand",
        "evidence": {"source_url": "https://example.test/1", "evidence_text": "Need developer"},
        "score": {"total_score": 40, "component_scores": {}, "confidence": "low", "explanation": ""},
    }
    repo.persist_lead({**base, "lead_score": 40, "relevance": 0.4, "relevance_label": "среднее совпадение"})
    repo.persist_lead({**base, "lead_score": 70, "relevance": 0.9, "relevance_label": "сильное совпадение"})
    scores = db_session.query(LeadScore).all()
    assert len(scores) == 1
    assert scores[0].total_score == 70
    assert scores[0].relevance == 0.9


class DummySource(HttpSourceAdapter):
    name = "dummy"

    async def search_active(self, query, region=None, **kwargs):
        return []

    async def search_opportunity(self, profile, region=None, **kwargs):
        return []


@pytest.mark.asyncio
async def test_rate_limit_records_request_time(monkeypatch):
    monkeypatch.setattr(settings, "enable_http_cache", False)
    monkeypatch.setattr(settings, "enable_rate_limit", True)
    monkeypatch.setattr(settings, "rate_limit_interval", 0.01)
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, text="ok")))
    adapter = DummySource(client=client)
    await adapter._get("https://remoteok.test/api")
    assert adapter._last_request
    await client.aclose()


@pytest.mark.asyncio
async def test_subscribe_saves_last_search(db_session):
    context = make_context()
    await context.update_data(last_search={
        "mode": "active",
        "query": "python developer",
        "services": ["Python"],
        "region": "UA",
        "source_names": ["remoteok"],
    })
    await commands.cmd_subscribe(FakeMessage("/subscribe python"), context)
    saved = LeadRepository(db_session).list_saved_searches(1)
    assert len(saved) == 1
    assert saved[0].name == "python"
    assert saved[0].query == "python developer"


@pytest.mark.asyncio
async def test_lead_status_callback_updates_saved_lead(db_session):
    repo = LeadRepository(db_session)
    repo.save_for_user("1", {
        "lead_id": "status-1",
        "normalized_name": "Need developer",
        "lead_type": "explicit_demand",
        "evidence": {"source_url": "https://example.test/1"},
        "score": {"total_score": 50, "component_scores": {}, "confidence": "medium", "explanation": ""},
    })
    await set_lead_status(FakeCallbackQuery("lead_status:status-1:contacted"))
    saved = repo.list_saved("1")[0]
    assert saved.status == "contacted"


@pytest.mark.asyncio
async def test_webhook_delivers_leads(monkeypatch):
    calls: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append({"method": request.method, "url": str(request.url)})
        return httpx.Response(200, text="ok")

    monkeypatch.setattr(settings, "lead_webhook_url", "https://hooks.test/leads")
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    service = SearchService(client=client)
    leads = [{
        "lead_id": "hook-1",
        "normalized_name": "Need python developer",
        "lead_type": "explicit_demand",
        "evidence": {"source_url": "https://example.test/1", "evidence_text": "Need python developer"},
        "contact": {},
    }]
    result = await service._finish(leads, {}, 5, False, query="python")
    assert result
    assert calls == [{"method": "POST", "url": "https://hooks.test/leads"}]
    await client.aclose()


@pytest.mark.asyncio
async def test_safe_url_rejects_private_addresses():
    assert await is_safe_url("http://127.0.0.1:8080") is False
    assert await is_safe_url("http://169.254.169.254/latest/meta-data") is False
    assert await is_safe_url("javascript:alert(1)") is False
