from aiogram import BaseMiddleware
from aiogram.types import Update

from app.database.repositories.lead_repo import UserRepository
from app.database.session import SessionLocal


class UserTrackingMiddleware(BaseMiddleware):
    async def __call__(self, handler, event: Update, data: dict):
        source = event.callback_query or event.message or event.edited_message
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
