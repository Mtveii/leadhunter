from aiogram.filters import Filter
from aiogram.types import Message


class SearchQueryFilter(Filter):
    async def __call__(self, message: Message) -> bool:
        return bool(message.text and len(message.text) > 3)
