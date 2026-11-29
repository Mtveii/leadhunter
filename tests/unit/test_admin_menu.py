from typing import Any

import pytest

from app.bot.handlers import callbacks, commands, menu, search_flow
from app.bot.keyboards.inline import main_menu
from app.bot.keyboards.reply import main_reply_keyboard
from app.bot.middlewares.admin_only import AdminOnlyMiddleware
from app.bot.panels import status_panel, welcome_panel
from app.core.config import settings
from tests.unit.test_bot import FakeCallbackQuery, FakeMessage, make_context


class FakeUpdate:
    def __init__(self, callback_query=None, message=None):
        self.callback_query = callback_query
        self.message = message
        self.edited_message = None


@pytest.mark.asyncio
async def test_admin_middleware_allows_only_super_admin(monkeypatch):
    monkeypatch.setattr(settings, "super_admin_id", "5149883442")
    middleware = AdminOnlyMiddleware()
    calls: list[Any] = []

    async def handler(event, data):
        calls.append(event)
        return "ok"

    admin_update = FakeUpdate(message=FakeMessage(user_id=5149883442))
    assert await middleware(handler, admin_update, {}) == "ok"
    assert calls == [admin_update]

    other_update = FakeUpdate(message=FakeMessage(user_id=12345))
    assert await middleware(handler, other_update, {}) is None
    assert calls == [admin_update]

    cb_update = FakeUpdate(callback_query=FakeCallbackQuery("stats", user_id=5149883442))
    assert await middleware(handler, cb_update, {}) == "ok"
    assert await middleware(handler, FakeCallbackQuery("stats", user_id=5149883442), {}) == "ok"
    assert await middleware(handler, FakeCallbackQuery("stats", user_id=999), {}) is None
    assert await middleware(handler, FakeMessage(user_id=5149883442), {}) == "ok"
    assert await middleware(handler, FakeMessage(user_id=999), {}) is None
    no_user = FakeUpdate(message=FakeMessage())
    no_user.message.from_user = None
    assert await middleware(handler, no_user, {}) is None


@pytest.mark.asyncio
async def test_admin_middleware_denies_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "super_admin_id", "")

    async def handler(event, data):
        return "ok"

    middleware = AdminOnlyMiddleware()
    assert await middleware(handler, FakeUpdate(message=FakeMessage(user_id=1)), {}) is None


def test_panels_include_sources_and_admin():
    welcome = welcome_panel()
    assert "супер-админ" in welcome
    assert "Источников подключено" in welcome
    status = status_panel(3, 7, "sqlite", 3600)
    assert "Сохранено лидов" in status and ">3<" in status
    assert "Поисков выполнено" in status and ">7<" in status
    assert "3600" in status


@pytest.mark.asyncio
async def test_presets_trigger_one_click_search(monkeypatch):
    from app.services.presets import get_preset, presets_keyboard

    keyboard = [button.callback_data for row in presets_keyboard().inline_keyboard for button in row]
    assert keyboard == ["preset:dev", "preset:marketing", "preset:tenders", "preset:companies", "preset_custom"]
    assert get_preset("tenders")["sources"] == ["openprocurement"]

    calls = []

    async def fake_perform(target, state, region, telegram_id=None):
        calls.append((target, region, await state.get_data(), telegram_id))

    monkeypatch.setattr(search_flow, "perform_search", fake_perform)
    context = make_context()
    cb = FakeCallbackQuery("preset:tenders")
    await search_flow.preset_search(cb, context)
    assert cb.answered
    assert calls[0][1] == (settings.default_region or None)
    assert calls[0][2]["source_names"] == ["openprocurement"]
    assert calls[0][3] == str(cb.from_user.id)
    assert await context.get_state() is None


def test_reply_and_inline_menus_cover_all_functions():
    reply = [button.text for row in main_reply_keyboard().keyboard for button in row]
    assert reply == [
        "🔎 Поиск", "🎯 Лиды", "📤 Экспорт", "⚙️ Настройки",
        "📊 Статус", "🕒 Автопоиск", "💎 Тарифы", "❓ Помощь", "🔄 Меню",
    ]
    inline = [button.callback_data for row in main_menu().inline_keyboard for button in row]
    for callback in ("new_search", "fresh_jobs", "find_companies", "my_leads", "favorites", "stats", "scheduler_info", "export_menu", "settings", "plan"):
        assert callback in inline


@pytest.mark.asyncio
async def test_menu_buttons_call_expected_handlers(monkeypatch):
    calls = []

    async def fake_search(message):
        calls.append("search")

    async def fake_leads(message):
        calls.append("leads")

    async def fake_export(message):
        calls.append("export")

    async def fake_settings(message, state):
        calls.append("settings")

    async def fake_plan(message):
        calls.append("plan")

    monkeypatch.setattr(search_flow, "show_presets", fake_search)
    monkeypatch.setattr(commands, "cmd_leads", fake_leads)
    monkeypatch.setattr(commands, "cmd_export", fake_export)
    monkeypatch.setattr(callbacks, "settings_command", fake_settings)
    monkeypatch.setattr(callbacks, "plan_command", fake_plan)

    await menu.menu_search(FakeMessage())
    await menu.menu_leads(FakeMessage())
    await menu.menu_export(FakeMessage())
    await menu.menu_settings(FakeMessage(), make_context())
    await menu.menu_plan(FakeMessage())
    assert calls == ["search", "leads", "export", "settings", "plan"]


@pytest.mark.asyncio
async def test_menu_status_and_scheduler_button(monkeypatch):
    def fake_status():
        return "<b>статус</b>"

    monkeypatch.setattr(menu, "get_status_text", fake_status)
    try:
        message = FakeMessage()
        await menu.menu_status(message)
        assert "статус" in message.answers[0]["text"]
    finally:
        monkeypatch.undo()

    message2 = FakeMessage()
    await menu.menu_scheduler(message2)
    assert "scheduler_cli" in message2.answers[0]["text"]


@pytest.mark.asyncio
async def test_scheduler_info_callback():
    cb = FakeCallbackQuery("scheduler_info")
    await callbacks.scheduler_info(cb)
    assert cb.answered
    assert "Автопоиск" in cb.message.answers[0]["text"]


@pytest.mark.asyncio
async def test_main_requires_admin_id(monkeypatch):
    from app.bot import main as bot_main

    monkeypatch.setattr(settings, "telegram_bot_token", "dummy")
    monkeypatch.setattr(settings, "super_admin_id", "")
    with pytest.raises(SystemExit, match="SUPER_ADMIN_ID"):
        await bot_main.main()
