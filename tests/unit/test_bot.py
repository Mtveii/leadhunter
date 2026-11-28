from typing import Any

import pytest
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.bot.filters.search_filter import SearchQueryFilter
from app.bot.handlers import callbacks, commands, search_flow
from app.bot.handlers.callbacks import SettingsStates
from app.bot.handlers.search_flow import SearchStates
from app.bot.keyboards.inline import (
    export_menu,
    leads_nav,
    main_menu,
    results_menu,
    search_modes,
    skip_region,
)
from app.core.config import settings
from app.database.models import SalesProfile, User
from app.database.repositories.lead_repo import LeadRepository
from app.database.session import Base
from app.enrichment.page_enricher import extract_contacts
from app.services.scoring_service import ScoringService


class FakeUser:
    def __init__(self, user_id: int = 1):
        self.id = user_id
        self.full_name = "Tester"
        self.username = "tester"


class FakeChat:
    def __init__(self, chat_id: int = 1):
        self.id = chat_id


class FakeMessage:
    def __init__(self, text: str = "", user_id: int = 1, chat_id: int | None = None):
        self.text = text
        self.from_user = FakeUser(user_id)
        self.chat = FakeChat(chat_id if chat_id is not None else user_id)
        self.answers: list[dict[str, Any]] = []
        self.documents: list[dict[str, Any]] = []

    async def answer(self, text: str | None = None, reply_markup=None, **kwargs):
        self.answers.append({"text": text, "markup": reply_markup, **kwargs})
        return self

    async def edit_text(self, text: str | None = None, reply_markup=None, **kwargs):
        self.answers.append({"text": text, "markup": reply_markup, **kwargs})
        return self

    async def answer_document(self, document, caption: str | None = None, **kwargs):
        self.documents.append({"document": document, "caption": caption})
        return self


class FakeCallbackQuery:
    def __init__(self, data: str, user_id: int = 1):
        self.data = data
        self.from_user = FakeUser(user_id)
        self.message = FakeMessage(user_id=user_id)
        self.answered = False

    async def answer(self, text: str | None = None):
        self.answered = True


def make_context(user_id: int = 1, chat_id: int | None = None) -> FSMContext:
    return FSMContext(
        MemoryStorage(),
        StorageKey(bot_id=1, chat_id=chat_id or user_id, user_id=user_id),
    )


@pytest.fixture
def db_session(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autocommit=False, autoflush=False)()
    monkeypatch.setattr(commands, "SessionLocal", lambda: session)
    monkeypatch.setattr(callbacks, "SessionLocal", lambda: session)
    monkeypatch.setattr(search_flow, "SessionLocal", lambda: session)
    yield session
    session.close()
    engine.dispose()


SAMPLE_LEAD = {
    "lead_id": "bot-test-1",
    "normalized_name": "Нужен Python-разработчик",
    "lead_type": "explicit_demand",
    "country": "UA",
    "lead_score": 80.0,
    "confidence": "high",
    "description": "Описание заказа",
    "evidence": {
        "source_name": "remoteok",
        "source_url": "https://remoteok.com/remote-jobs/1",
        "evidence_text": "Need python developer",
        "published_at": "2026-11-28",
    },
    "contact": {"contact_type": "email", "contact_value": "lead@example.org"},
    "score": {"total_score": 80.0, "component_scores": {}, "confidence": "high", "explanation": ""},
}


class FakeSearchService:
    def __init__(self, leads):
        self.leads = leads
        self.call_kwargs = None

    async def search(self, **kwargs):
        self.call_kwargs = kwargs
        return self.leads


def patch_search(monkeypatch, leads):
    monkeypatch.setattr(search_flow, "build_default_sources", list)
    monkeypatch.setattr(search_flow, "build_search_service", lambda **kwargs: FakeSearchService(leads))


@pytest.mark.asyncio
async def test_welcome_panel_shows_all_functions():
    from app.bot.handlers import menu

    message = FakeMessage()
    await menu.send_welcome(message)
    assert "супер-админ" in message.answers[0]["text"]
    assert "Opportunity Discovery" in message.answers[0]["text"]
    assert [button.text for button in message.answers[0]["markup"].keyboard[0]] == ["🔎 Поиск", "🎯 Лиды"]
    assert any(button.callback_data == "new_search" for row in message.answers[1]["markup"].inline_keyboard for button in row)


@pytest.mark.asyncio
async def test_cmd_help_lists_commands():
    message = FakeMessage()
    await commands.cmd_help(message)
    assert "/search" in message.answers[0]["text"]
    assert "/export" in message.answers[0]["text"]


@pytest.mark.asyncio
async def test_cmd_leads_empty(db_session):
    message = FakeMessage()
    await commands.cmd_leads(message)
    assert "нет лидов" in message.answers[0]["text"]


@pytest.mark.asyncio
async def test_cmd_leads_with_saved_lead(db_session):
    LeadRepository(db_session).save_for_user("1", SAMPLE_LEAD)
    message = FakeMessage()
    await commands.cmd_leads(message)
    assert "Нужен Python-разработчик" in message.answers[0]["text"]
    assert "remoteok.com" in message.answers[0]["text"]


@pytest.mark.asyncio
async def test_cmd_export_sends_csv(db_session):
    LeadRepository(db_session).save_for_user("1", SAMPLE_LEAD)
    message = FakeMessage()
    await commands.cmd_export(message)
    content = message.documents[0]["document"].data.decode("utf-8")
    assert content.startswith("Lead ID,Name,Type")
    assert "bot-test-1" in content


@pytest.mark.asyncio
async def test_search_start_shows_presets_and_clears_state():
    context = make_context()
    await context.set_state(SearchStates.waiting_query)
    message = FakeMessage(text="/search")
    await search_flow.search_start(message, context)
    assert await context.get_state() is None
    data = [button.callback_data for row in message.answers[0]["markup"].inline_keyboard for button in row]
    assert "preset:dev" in data
    assert "preset_custom" in data


@pytest.mark.asyncio
async def test_new_search_callback_edits_menu():
    context = make_context()
    await context.set_state(SearchStates.waiting_query)
    cb = FakeCallbackQuery("new_search")
    await search_flow.new_search(cb, context)
    assert cb.answered
    assert await context.get_state() is None
    assert "Выбери готовый поиск" in cb.message.answers[0]["text"]


@pytest.mark.asyncio
async def test_mode_callbacks_set_states():
    active_context = make_context()
    await search_flow.mode_active(FakeCallbackQuery("mode_active"), active_context)
    assert await active_context.get_state() == SearchStates.waiting_query
    assert (await active_context.get_data())["mode"] == "active"

    opportunity_context = make_context()
    await search_flow.mode_opportunity(FakeCallbackQuery("mode_opportunity"), opportunity_context)
    assert await opportunity_context.get_state() == SearchStates.waiting_services
    assert (await opportunity_context.get_data())["mode"] == "opportunity"


@pytest.mark.asyncio
async def test_get_query_validation_and_transition():
    context = make_context()
    short = FakeMessage(text="ab")
    await search_flow.get_query(short, context)
    assert await context.get_state() is None

    await context.set_state(SearchStates.waiting_query)
    message = FakeMessage(text="Telegram-бот для записи")
    await search_flow.get_query(message, context)
    assert await context.get_state() == SearchStates.waiting_region
    assert (await context.get_data())["query"] == "Telegram-бот для записи"
    assert message.answers[0]["markup"] is not None


@pytest.mark.asyncio
async def test_get_services_splits_services():
    context = make_context()
    await context.set_state(SearchStates.waiting_services)
    message = FakeMessage(text="Telegram, сайт, автоматизация")
    await search_flow.get_services(message, context)
    assert (await context.get_data())["services"] == ["Telegram", "сайт", "автоматизация"]
    assert await context.get_state() == SearchStates.waiting_region


@pytest.mark.asyncio
async def test_fresh_jobs_and_find_companies_set_states():
    context = make_context()
    await search_flow.fresh_jobs(FakeCallbackQuery("fresh_jobs"), context)
    assert await context.get_state() == SearchStates.waiting_query
    context2 = make_context(user_id=2)
    await search_flow.find_companies(FakeCallbackQuery("find_companies"), context2)
    assert await context2.get_state() == SearchStates.waiting_services


@pytest.mark.asyncio
async def test_skip_region_performs_search_and_saves(db_session, monkeypatch):
    patch_search(monkeypatch, [SAMPLE_LEAD])
    context = make_context()
    await context.set_state(SearchStates.waiting_region)
    await context.update_data(mode="active", query="python")
    cb = FakeCallbackQuery("skip_region")
    await search_flow.skip_region_handler(cb, context)
    assert cb.answered
    assert await context.get_state() is None
    assert any("Нужен Python-разработчик" in str(answer["text"]) for answer in cb.message.answers)
    assert LeadRepository(db_session).count_saved("1") == 1


@pytest.mark.asyncio
async def test_get_region_performs_search(db_session, monkeypatch):
    service = FakeSearchService([SAMPLE_LEAD])
    monkeypatch.setattr(search_flow, "build_default_sources", list)
    monkeypatch.setattr(search_flow, "build_search_service", lambda **kwargs: service)
    context = make_context()
    await context.set_state(SearchStates.waiting_region)
    await context.update_data(mode="active", query="python")
    await search_flow.get_region(FakeMessage(text="UA"), context)
    assert service.call_kwargs["region"] == "UA"
    assert service.call_kwargs["max_results"] == 5


@pytest.mark.asyncio
async def test_perform_search_with_no_results(db_session, monkeypatch):
    patch_search(monkeypatch, [])
    context = make_context()
    await context.update_data(mode="active", query="nothing")
    message = FakeMessage()
    await search_flow.perform_search(message, context, None)
    assert any("Ничего не найдено" in str(answer["text"]) for answer in message.answers)


@pytest.mark.asyncio
async def test_back_main_clears_state_and_returns_menu():
    context = make_context()
    await context.set_state(SearchStates.waiting_query)
    cb = FakeCallbackQuery("back_main")
    await callbacks.back_main(cb, context)
    assert await context.get_state() is None
    assert any(button.callback_data == "new_search" for row in cb.message.answers[0]["markup"].inline_keyboard for button in row)


@pytest.mark.asyncio
async def test_my_leads_and_favorites_render(db_session):
    LeadRepository(db_session).save_for_user("1", SAMPLE_LEAD)
    for data in ("my_leads", "favorites"):
        cb = FakeCallbackQuery(data)
        await callbacks.my_leads(cb)
        assert "Мои лиды" in cb.message.answers[0]["text"]
        assert "bot-test-1" in cb.message.answers[0]["text"] or "Нужен Python" in cb.message.answers[0]["text"]


@pytest.mark.asyncio
async def test_leads_page_parses_invalid_and_valid_page(db_session):
    cb = FakeCallbackQuery("leads_page:not-a-number")
    await callbacks.leads_page(cb)
    assert cb.answered
    cb2 = FakeCallbackQuery("leads_page:1")
    await callbacks.leads_page(cb2)
    assert cb2.answered


@pytest.mark.asyncio
async def test_stats_counts_leads_and_searches(db_session, monkeypatch):
    from app.bot.services import status as status_service

    LeadRepository(db_session).save_for_user(settings.super_admin_id, SAMPLE_LEAD)
    monkeypatch.setattr(status_service, "SessionLocal", lambda: db_session)
    cb = FakeCallbackQuery("stats")
    await callbacks.stats(cb)
    assert "Сохранено лидов" in cb.message.answers[0]["text"]
    assert "Поисков выполнено" in cb.message.answers[0]["text"]


@pytest.mark.asyncio
async def test_export_menu_callback():
    cb = FakeCallbackQuery("export_menu")
    await callbacks.export_menu_handler(cb)
    data = [button.callback_data for row in cb.message.answers[0]["markup"].inline_keyboard for button in row]
    assert data == ["export_csv", "export_xlsx", "back_main"]


@pytest.mark.asyncio
async def test_settings_flow(db_session):
    context = make_context()
    cb = FakeCallbackQuery("settings")
    await callbacks.settings_handler(cb, context)
    assert await context.get_state() == SettingsStates.waiting_services

    message = FakeMessage(text="Python, Telegram")
    await callbacks.save_settings(message, context)
    assert await context.get_state() is None
    profile = db_session.query(SalesProfile).filter_by(user_id=1).first()
    assert profile.services == ["Python", "Telegram"]


@pytest.mark.asyncio
async def test_settings_command_sets_state():
    context = make_context()
    await callbacks.settings_command(FakeMessage(text="/settings"), context)
    assert await context.get_state() == SettingsStates.waiting_services


@pytest.mark.asyncio
async def test_plan_callbacks():
    cb = FakeCallbackQuery("plan")
    await callbacks.plan(cb)
    assert "Free" in cb.message.answers[0]["text"]
    message = FakeMessage()
    await callbacks.plan_command(message)
    assert "Free" in message.answers[0]["text"]


@pytest.mark.asyncio
async def test_export_leads_sends_csv_and_xlsx(db_session):
    LeadRepository(db_session).save_for_user("1", SAMPLE_LEAD)
    csv_cb = FakeCallbackQuery("export_csv")
    await callbacks.export_leads(csv_cb)
    assert csv_cb.answered
    assert csv_cb.message.documents[0]["document"].filename == "leadhunter.csv"

    xlsx_cb = FakeCallbackQuery("export_xlsx")
    await callbacks.export_leads(xlsx_cb)
    assert xlsx_cb.message.documents[0]["document"].filename == "leadhunter.xlsx"
    assert len(xlsx_cb.message.documents[0]["document"].data) > 0


@pytest.mark.asyncio
async def test_user_tracking_middleware_creates_user_once(db_session, monkeypatch):
    from app.bot.middlewares import user_tracking

    class FakeUpdate:
        def __init__(self, callback_query=None, message=None):
            self.callback_query = callback_query
            self.message = message
            self.edited_message = None

    middleware = user_tracking.UserTrackingMiddleware()
    monkeypatch.setattr(user_tracking, "SessionLocal", lambda: db_session)
    calls = []

    async def handler(event, data):
        calls.append(event)
        return "ok"

    cb = FakeCallbackQuery("stats", user_id=77)
    update = FakeUpdate(callback_query=cb)
    assert await middleware(handler, update, {}) == "ok"
    assert calls == [update]
    assert db_session.query(User).filter_by(telegram_id="77").count() == 1

    message = FakeMessage(user_id=77)
    await middleware(handler, FakeUpdate(message=message), {})
    assert db_session.query(User).filter_by(telegram_id="77").count() == 1


@pytest.mark.asyncio
async def test_search_query_filter():
    search_filter = SearchQueryFilter()
    assert await search_filter(FakeMessage(text="python developer")) is True
    assert await search_filter(FakeMessage(text="abc")) is False
    assert await search_filter(FakeMessage(text="")) is False


def test_keyboards_contain_expected_callback_data():
    assert [button.callback_data for button in main_menu().inline_keyboard[0]] == ["new_search"]
    assert [button.callback_data for row in search_modes().inline_keyboard for button in row] == [
        "mode_active", "mode_opportunity", "back_main"
    ]
    assert [button.callback_data for row in skip_region().inline_keyboard for button in row] == ["skip_region", "back_main"]
    assert [button.callback_data for row in results_menu().inline_keyboard for button in row] == [
        "export_csv", "export_xlsx", "my_leads", "new_search"
    ]
    assert [button.callback_data for row in export_menu().inline_keyboard for button in row] == [
        "export_csv", "export_xlsx", "back_main"
    ]
    nav = leads_nav(1, True)
    assert [button.callback_data for button in nav.inline_keyboard[0]] == ["leads_page:0", "leads_page:2", "back_main"]


def test_lead_card_escapes_html_and_shows_contact():
    card = search_flow.lead_card(SAMPLE_LEAD)
    assert "lead@example.org" in card
    assert "https://remoteok.com/remote-jobs/1" in card.replace("&amp;", "&")


def test_dispatcher_routes_registered():
    from app.bot.handlers import menu

    routers = [menu.router, commands.router, search_flow.router, callbacks.router]
    assert sum(len(router.message.handlers) for router in routers) >= 20
    assert sum(len(router.callback_query.handlers) for router in routers) >= 15


@pytest.mark.asyncio
async def test_bot_main_requires_token(monkeypatch):
    from app.bot import main as bot_main

    monkeypatch.setattr(settings, "telegram_bot_token", "")
    with pytest.raises(SystemExit, match="TELEGRAM_BOT_TOKEN"):
        await bot_main.main()


@pytest.mark.asyncio
async def test_contact_finder_never_invents_without_page():
    from app.enrichment.contact_finder import ContactFinder

    result = await ContactFinder().find_published_contacts("")
    assert result["email"] is None
    assert result["note"].startswith("Не найдено")


def test_scoring_and_extraction_helpers():
    assert extract_contacts("<p>nothing</p>", "https://example.test")["email"] is None
    score = ScoringService().calculate(SAMPLE_LEAD)
    assert score["total_score"] > 0
    assert score["confidence"] in {"low", "medium", "high"}
