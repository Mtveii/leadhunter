import html

from app.core.config import settings
from app.sources.registry import build_default_sources


def enabled_sources() -> list[str]:
    return [source.name for source in build_default_sources()]


def welcome_panel() -> str:
    sources = enabled_sources()
    return (
        "<b>👋 LeadHunter — панель управления</b>\n\n"
        f"Режим: <b>супер-админ</b> (ID {html.escape(settings.super_admin_id)})\n"
        f"Источников подключено: <b>{len(sources)}</b>\n"
        f"<code>{html.escape(', '.join(sources))}</code>\n\n"
        "<b>Доступные функции:</b>\n"
        "• ⚡ Active Demand — заказы и вакансии\n"
        "• 🏢 Opportunity Discovery — компании с сигналами\n"
        "• 🎯 Лиды — сохранённые результаты с пагинацией\n"
        "• 📤 Экспорт — CSV и XLSX\n"
        "• ⚙️ Настройки — услуги для поиска компаний\n"
        "• 📊 Статус — источники, БД и статистика\n"
        "• 🕒 Автопоиск — периодический сбор новых лидов\n\n"
        "Каждый лид содержит реальную ссылку-доказательство. Контакты не выдумываются.\n"
        "Выбери действие в меню ниже или используй кнопки снизу."
    )


def status_panel(leads_count: int, searches_count: int, db_dialect: str, scheduler_interval: int) -> str:
    sources = enabled_sources()
    return (
        "<b>📊 Статус LeadHunter</b>\n\n"
        f"🔐 Админ: <code>{html.escape(settings.super_admin_id)}</code>\n"
        f"🗄 БД: <code>{html.escape(db_dialect)}</code>\n"
        f"🎯 Сохранено лидов: <b>{leads_count}</b>\n"
        f"🔎 Поисков выполнено: <b>{searches_count}</b>\n"
        f"🕒 Автопоиск: каждые <b>{scheduler_interval}</b> сек\n"
        f"🌐 Источники ({len(sources)}): <code>{html.escape(', '.join(sources))}</code>\n\n"
        "Ответы приходят только на сообщения супер-админа."
    )
