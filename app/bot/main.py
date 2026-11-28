import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from app.bot.handlers import callbacks, commands, menu, search_flow
from app.bot.middlewares.admin_only import AdminOnlyMiddleware
from app.bot.middlewares.user_tracking import UserTrackingMiddleware
from app.core.config import settings
from app.database.session import init_db

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)

BOT_COMMANDS = [
    BotCommand(command="start", description="Панель приветствия и меню"),
    BotCommand(command="menu", description="Показать меню"),
    BotCommand(command="search", description="Новый поиск лидов"),
    BotCommand(command="leads", description="Сохранённые лиды"),
    BotCommand(command="export", description="Экспорт CSV/XLSX"),
    BotCommand(command="settings", description="Услуги для поиска"),
    BotCommand(command="status", description="Статус и статистика"),
    BotCommand(command="plan", description="Тарифы"),
    BotCommand(command="help", description="Справка"),
]


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(AdminOnlyMiddleware())
    dp.message.middleware(UserTrackingMiddleware())
    dp.callback_query.middleware(AdminOnlyMiddleware())
    dp.callback_query.middleware(UserTrackingMiddleware())
    dp.include_router(menu.router)
    dp.include_router(commands.router)
    dp.include_router(search_flow.router)
    dp.include_router(callbacks.router)
    return dp


async def main():
    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN не задан. Укажи токен в .env (см. .env.example).")
    if not settings.super_admin_id:
        raise SystemExit("SUPER_ADMIN_ID не задан — бот будет молчать на все сообщения.")
    init_db()
    bot = Bot(
        token=settings.telegram_bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = build_dispatcher()
    await bot.set_my_commands(BOT_COMMANDS)
    logger.info("LeadHunter запущен; доступ разрешён только ADMIN=%s", settings.super_admin_id)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
