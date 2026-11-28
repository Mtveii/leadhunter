from aiogram import F, Router, types
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext

from app.bot.handlers import callbacks, commands, search_flow
from app.bot.keyboards.inline import main_menu
from app.bot.keyboards.reply import main_reply_keyboard
from app.bot.panels import welcome_panel
from app.bot.services.status import get_status_text
from app.core.config import settings

router = Router()


async def send_welcome(message: types.Message) -> None:
    await message.answer(welcome_panel(), reply_markup=main_reply_keyboard())
    await message.answer("Быстрые действия:", reply_markup=main_menu())


@router.message(CommandStart())
@router.message(Command("menu"))
@router.message(F.text == "🔄 Меню")
async def menu_start(message: types.Message):
    await send_welcome(message)


@router.message(Command("status"))
@router.message(F.text == "📊 Статус")
async def menu_status(message: types.Message):
    await message.answer(get_status_text(), reply_markup=main_menu())


@router.message(F.text == "🔎 Поиск")
async def menu_search(message: types.Message):
    await search_flow.show_search_modes(message)


@router.message(F.text == "🎯 Лиды")
async def menu_leads(message: types.Message):
    await commands.cmd_leads(message)


@router.message(F.text == "📤 Экспорт")
async def menu_export(message: types.Message):
    await commands.cmd_export(message)


@router.message(F.text == "⚙️ Настройки")
async def menu_settings(message: types.Message, state: FSMContext):
    await callbacks.settings_command(message, state)


@router.message(F.text == "🕒 Автопоиск")
async def menu_scheduler(message: types.Message):
    await message.answer(
        "🕒 <b>Автопоиск</b>\n"
        f"Интервал: <b>{settings.scheduler_interval}</b> сек.\n"
        "Запуск из терминала:\n"
        "<code>python -m app.scheduler_cli -q \"python developer\" --once</code>\n"
        "Для непрерывного режима убери <code>--once</code>. При наличии токена и SCHEDULER_CHAT_ID "
        "новые лиды присылаются дайджестом."
    )


@router.message(F.text == "💎 Тарифы")
async def menu_plan(message: types.Message):
    await callbacks.plan_command(message)


@router.message(F.text == "❓ Помощь")
async def menu_help(message: types.Message):
    await commands.cmd_help(message)
