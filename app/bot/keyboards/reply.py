from aiogram.types import KeyboardButton, ReplyKeyboardMarkup


def main_reply_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🔎 Поиск"), KeyboardButton(text="🎯 Лиды")],
            [KeyboardButton(text="📤 Экспорт"), KeyboardButton(text="⚙️ Настройки")],
            [KeyboardButton(text="📊 Статус"), KeyboardButton(text="🕒 Автопоиск")],
            [KeyboardButton(text="💎 Тарифы"), KeyboardButton(text="❓ Помощь")],
            [KeyboardButton(text="🔄 Меню")],
        ],
        resize_keyboard=True,
        persistent=True,
    )
