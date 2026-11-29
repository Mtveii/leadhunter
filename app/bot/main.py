import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, Update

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
    BotCommand(command="profile", description="Мой профиль продаж"),
    BotCommand(command="subscribe", description="Автоповтор последнего поиска"),
    BotCommand(command="searches", description="Список авто-поисков"),
    BotCommand(command="status", description="Статус и статистика"),
    BotCommand(command="plan", description="Тарифы"),
    BotCommand(command="help", description="Справка"),
]


async def handle_error(update: Update, exception: Exception) -> bool:
    logger.error("Unhandled bot error on %s: %s", update, exception, exc_info=exception)
    if update.message:
        await update.message.answer("Произошла ошибка. Детали записаны в лог, попробуй ещё раз.")
    elif update.callback_query:
        await update.callback_query.answer("Произошла ошибка, попробуй ещё раз.", show_alert=True)
    return True


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.errors.register(handle_error)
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
