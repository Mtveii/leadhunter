from aiogram import BaseMiddleware
from aiogram.types import Update

from app.database.repositories.lead_repo import UserRepository
from app.database.session import SessionLocal


class UserTrackingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Update, data: dict):
        if getattr(event, "callback_query", None):
            source = event.callback_query
        elif hasattr(event, "from_user"):
            source = event
        else:
            source = getattr(event, "message", None) or getattr(event, "edited_message", None)
        user = getattr(source, "from_user", None)
        if user:
            db = SessionLocal()
            try:
                repo = UserRepository(db)
                if not repo.get_by_telegram_id(str(user.id)):
                    repo.create_user(str(user.id))
            finally:
                db.close()
        return await handler(event, data)
