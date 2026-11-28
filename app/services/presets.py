from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

SEARCH_PRESETS = [
    {
        "key": "dev",
        "label": "💻 Разработка",
        "query": "python developer",
        "services": ["разработка", "Python", "Telegram-бот", "сайт"],
        "mode": "active",
        "description": "Заказы и вакансии по разработке, ботам и автоматизации",
    },
    {
        "key": "marketing",
        "label": "📣 Маркетинг",
        "query": "digital marketing SMM контент реклама",
        "services": ["маркетинг", "SMM", "контент", "реклама"],
        "mode": "active",
        "description": "Заказы на продвижение, контент и рекламу",
    },
    {
        "key": "tenders",
        "label": "📄 Тендеры",
        "query": "",
        "services": ["послуги", "поставка", "ремонт"],
        "mode": "active",
        "sources": ["openprocurement"],
        "description": "Госзакупки и тендеры ProZorro",
    },
    {
        "key": "companies",
        "label": "🏢 Компании",
        "query": "",
        "services": ["Telegram-бот", "сайт", "автоматизация"],
        "mode": "opportunity",
        "description": "Компании с наблюдаемыми сигналами роста и найма",
    },
]


def get_preset(key: str) -> dict | None:
    return next((preset for preset in SEARCH_PRESETS if preset["key"] == key), None)


def presets_keyboard() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text=preset["label"], callback_data=f"preset:{preset['key']}")]
            for preset in SEARCH_PRESETS]
    rows.append([InlineKeyboardButton(text="✏️ Свой запрос", callback_data="preset_custom")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def preset_caption() -> str:
    lines = ["<b>Выбери готовый поиск</b> — это один клик:", ""]
    for preset in SEARCH_PRESETS:
        lines.append(f"• {preset['label']} — {preset['description']}")
    lines.append("\nИли отправь свой запрос вручную.")
    return "\n".join(lines)
