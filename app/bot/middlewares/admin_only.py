from aiogram import BaseMiddleware
from aiogram.types import Update

from app.core.config import settings


class AdminOnlyMiddleware(BaseMiddleware):
    def __init__(self, admin_id: str | None = None):
        self.admin_id = str(admin_id if admin_id is not None else settings.super_admin_id)

    async def __call__(self, handler, event: Update, data: dict):
        if getattr(event, "callback_query", None):
            source = event.callback_query
        elif hasattr(event, "from_user"):
            source = event
        else:
            source = getattr(event, "message", None) or getattr(event, "edited_message", None)
        user = getattr(source, "from_user", None)
        if not user or not self.admin_id or str(user.id) != self.admin_id:
            return None
        return await handler(event, data)
