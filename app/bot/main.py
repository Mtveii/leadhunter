import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.bot.handlers import callbacks, commands, search_flow
from app.bot.middlewares.user_tracking import UserTrackingMiddleware
from app.core.config import settings
from app.database.session import init_db

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)


def build_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(UserTrackingMiddleware())
    dp.callback_query.middleware(UserTrackingMiddleware())
    dp.include_router(commands.router)
    dp.include_router(search_flow.router)
    dp.include_router(callbacks.router)
    return dp


async def main():
    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN не задан. Укажи токен в .env (см. .env.example).")
    init_db()
    bot = Bot(token=settings.telegram_bot_token, parse_mode=ParseMode.HTML)
    dp = build_dispatcher()
    logger.info("Запуск LeadHunter, источники: remoteok, workingnomads, hackernews (+ опциональные)")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
