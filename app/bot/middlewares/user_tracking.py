from aiogram import BaseMiddleware
from aiogram.types import Update

from app.database.repositories.lead_repo import UserRepository
from app.database.session import SessionLocal


class UserTrackingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Update, data: dict):
        source = (
            getattr(event, "callback_query", None)
            or getattr(event, "message", None)
            or getattr(event, "edited_message", None)
            or event
        )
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
