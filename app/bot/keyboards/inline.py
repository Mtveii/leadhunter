from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def main_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔎 Новый поиск", callback_data="new_search")],
            [InlineKeyboardButton(text="⚡ Свежие заказы", callback_data="fresh_jobs")],
            [InlineKeyboardButton(text="🏢 Поиск компаний", callback_data="find_companies")],
            [InlineKeyboardButton(text="🎯 Мои лиды", callback_data="my_leads")],
            [InlineKeyboardButton(text="⭐ Избранное", callback_data="favorites")],
            [InlineKeyboardButton(text="📊 Статус и статистика", callback_data="stats")],
            [InlineKeyboardButton(text="🕒 Автопоиск", callback_data="scheduler_info")],
            [InlineKeyboardButton(text="📤 Экспорт", callback_data="export_menu")],
            [InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")],
            [InlineKeyboardButton(text="💎 Тарифы", callback_data="plan")],
        ]
    )


def search_modes() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⚡ Active Demand", callback_data="mode_active")],
            [InlineKeyboardButton(text="🏢 Opportunity Discovery", callback_data="mode_opportunity")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_main")],
        ]
    )


def skip_region() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➡️ Без региона", callback_data="skip_region")],
            [InlineKeyboardButton(text="🔙 Отмена", callback_data="back_main")],
        ]
    )


def results_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📤 CSV", callback_data="export_csv")],
            [InlineKeyboardButton(text="📊 XLSX", callback_data="export_xlsx")],
            [InlineKeyboardButton(text="🎯 Мои лиды", callback_data="my_leads")],
            [InlineKeyboardButton(text="🔎 Новый поиск", callback_data="new_search")],
        ]
    )


def export_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📤 CSV", callback_data="export_csv")],
            [InlineKeyboardButton(text="📊 XLSX", callback_data="export_xlsx")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_main")],
        ]
    )


def leads_nav(page: int, has_next: bool) -> InlineKeyboardMarkup:
    row = []
    if page > 0:
        row.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"leads_page:{page - 1}"))
    if has_next:
        row.append(InlineKeyboardButton(text="➡️ Дальше", callback_data=f"leads_page:{page + 1}"))
    row.append(InlineKeyboardButton(text="🔙 Меню", callback_data="back_main"))
    return InlineKeyboardMarkup(inline_keyboard=[row])
