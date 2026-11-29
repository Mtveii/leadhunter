import html
import tempfile
from pathlib import Path

from aiogram import F, Router, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from app.bot.keyboards.inline import export_menu, leads_nav, main_menu, saved_searches_keyboard
from app.bot.services.status import get_status_text
from app.core.config import settings
from app.database.repositories.lead_repo import LeadRepository, UserRepository
from app.database.session import SessionLocal
from app.services.export_service import ExportService

router = Router()

PAGE_SIZE = 5


class SettingsStates(StatesGroup):
    waiting_services = State()


def saved_to_dict(saved) -> dict:
    lead = saved.lead
    evidence = lead.evidences[0] if lead.evidences else None
    contact = lead.contacts[0] if lead.contacts else None
    score = max(lead.scores, key=lambda item: item.id, default=None)
    return {
        "lead_id": lead.lead_id,
        "normalized_name": lead.normalized_name,
        "lead_type": lead.lead_type,
        "country": lead.country,
        "industry": lead.industry,
        "status": lead.status,
        "next_action": saved.next_action,
        "description": saved.notes,
        "lead_score": score.total_score if score else 0,
        "confidence": score.confidence if score else "low",
        "relevance": score.relevance if score else None,
        "relevance_label": score.relevance_label if score else "",
        "score_explanation": score.explanation if score else "",
        "evidence": {
            "source_name": evidence.source_name if evidence else "unknown",
            "source_url": evidence.source_url if evidence else "",
            "evidence_text": evidence.evidence_text if evidence else "",
            "published_at": evidence.published_at.isoformat() if evidence and evidence.published_at else None,
        },
        "contact": {
            "contact_type": contact.contact_type if contact else "unknown",
            "contact_value": contact.contact_value if contact else "",
            "source_url": contact.source_url if contact else None,
        },
    }


async def render_leads(cb: types.CallbackQuery, page: int) -> None:
    telegram_id = str(cb.from_user.id)
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        total = repo.count_saved(telegram_id)
        saved = repo.list_saved(telegram_id, limit=PAGE_SIZE, offset=page * PAGE_SIZE)
        leads = [saved_to_dict(item) for item in saved]
    finally:
        db.close()
    if not leads:
        await cb.message.edit_text("У тебя пока нет сохранённых лидов. Запусти /search.", reply_markup=main_menu())
        return
    lines = [f"<b>Мои лиды</b> (всего: {total}, стр. {page + 1})", ""]
    for lead in leads:
        url = html.escape(str(lead["evidence"]["source_url"]), quote=True)
        lines.append(
            f"• <b>{html.escape(str(lead['normalized_name'])[:90])}</b> — {lead['lead_score']} "
            f"(<a href=\"{url}\">{html.escape(str(lead['evidence']['source_name']))}</a>)"
        )
    await cb.message.edit_text(
        "\n".join(lines),
        reply_markup=leads_nav(page, (page + 1) * PAGE_SIZE < total),
    )


@router.callback_query(F.data == "back_main")
async def back_main(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.clear()
    await cb.message.edit_text("Главное меню:", reply_markup=main_menu())


@router.callback_query(F.data.in_({"my_leads", "favorites"}))
async def my_leads(cb: types.CallbackQuery):
    await cb.answer()
    await render_leads(cb, 0)


@router.callback_query(F.data.startswith("leads_page:"))
async def leads_page(cb: types.CallbackQuery):
    await cb.answer()
    try:
        page = max(0, int(cb.data.split(":", 1)[1]))
    except (ValueError, IndexError):
        page = 0
    await render_leads(cb, page)


@router.callback_query(F.data == "stats")
async def stats(cb: types.CallbackQuery):
    await cb.answer()
    await cb.message.edit_text(get_status_text(str(cb.from_user.id)), reply_markup=main_menu())


@router.callback_query(F.data == "profile_info")
async def profile_info(cb: types.CallbackQuery):
    await cb.answer()
    db = SessionLocal()
    try:
        profile = LeadRepository(db).get_or_create_profile(str(cb.from_user.id))
        services = ", ".join(profile.services or []) or "не заданы"
    finally:
        db.close()
    await cb.message.edit_text(
        f"⚙️ <b>Профиль</b>\nУслуги: {html.escape(services)}\nИзменить: /settings",
        reply_markup=main_menu(),
    )


@router.callback_query(F.data == "scheduler_info")
async def scheduler_info(cb: types.CallbackQuery):
    await cb.answer()
    await cb.message.edit_text(
        "🕒 <b>Автопоиск</b>\n"
        f"Интервал: <b>{settings.scheduler_interval}</b> сек.\n\n"
        "Однократный запуск:\n"
        '<code>python -m app.scheduler_cli -q "python developer" --once</code>\n\n'
        "Непрерывный режим: убери <code>--once</code>. Новые лиды сохраняются в БД без повторов "
        "и присылаются дайджестом, если заданы TELEGRAM_BOT_TOKEN и SCHEDULER_CHAT_ID.",
        reply_markup=main_menu(),
    )


@router.callback_query(F.data == "saved_searches")
async def saved_searches(cb: types.CallbackQuery):
    await cb.answer()
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        user = UserRepository(db).get_by_telegram_id(str(cb.from_user.id))
        items = repo.list_saved_searches(user.id) if user else []
    finally:
        db.close()
    if not items:
        await cb.message.edit_text(
            "Сохранённых поисков нет. Запусти /search, затем /subscribe <имя>.",
            reply_markup=main_menu(),
        )
        return
    lines = ["<b>Сохранённые поиски</b>"]
    for item in items:
        lines.append(
            f"• {html.escape(item.name)} — {item.mode}, каждые {item.interval} сек, "
            f"{'вкл' if item.enabled else 'выкл'}"
        )
    await cb.message.edit_text("\n".join(lines), reply_markup=saved_searches_keyboard(items))


@router.callback_query(F.data.startswith("search_toggle:"))
async def toggle_saved_search(cb: types.CallbackQuery):
    await cb.answer()
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        user = UserRepository(db).get_by_telegram_id(str(cb.from_user.id))
        if user:
            repo.toggle_saved_search(user.id, int(cb.data.split(":", 1)[1]))
    finally:
        db.close()
    await saved_searches(cb)


@router.callback_query(F.data.startswith("search_delete:"))
async def delete_saved_search(cb: types.CallbackQuery):
    await cb.answer()
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        user = UserRepository(db).get_by_telegram_id(str(cb.from_user.id))
        if user:
            repo.delete_saved_search(user.id, int(cb.data.split(":", 1)[1]))
    finally:
        db.close()
    await saved_searches(cb)


@router.callback_query(F.data.startswith("lead_status:"))
async def set_lead_status(cb: types.CallbackQuery):
    _, lead_id, status = cb.data.split(":", 2)
    db = SessionLocal()
    try:
        updated = LeadRepository(db).set_saved_lead_status(str(cb.from_user.id), lead_id, status)
    finally:
        db.close()
    await cb.answer("Статус обновлён" if updated else "Лид не найден в сохранённых", show_alert=not updated)
    if updated:
        await cb.message.answer(f"Статус лида: {html.escape(status)}")


@router.callback_query(F.data == "export_menu")
async def export_menu_handler(cb: types.CallbackQuery):
    await cb.answer()
    await cb.message.edit_text("Выбери формат экспорта сохранённых лидов:", reply_markup=export_menu())


@router.callback_query(F.data == "settings")
async def settings_handler(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(SettingsStates.waiting_services)
    await cb.message.edit_text("Напиши услуги через запятую, которые ты продаёшь (для поиска компаний):")


@router.message(Command("settings"))
async def settings_command(message: types.Message, state: FSMContext):
    await state.set_state(SettingsStates.waiting_services)
    await message.answer("Напиши услуги через запятую, которые ты продаёшь (для поиска компаний):")


@router.message(Command("plan"))
async def plan_command(message: types.Message):
    await message.answer(
        "💎 <b>Free</b>: поиск по публичным источникам, до 5 лидов за запрос, CSV/XLSX.\n"
        "Дополнительные источники с ключами API подключаются через переменные окружения."
    )


@router.message(SettingsStates.waiting_services)
async def save_settings(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("Нужен список услуг через запятую.")
        return
    services = [item.strip() for item in message.text.split(",") if item.strip()]
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        repo.get_or_create_profile(str(message.from_user.id), services)
    finally:
        db.close()
    await state.clear()
    await message.answer(f"Профиль сохранён: {html.escape(', '.join(services))}", reply_markup=main_menu())


@router.callback_query(F.data == "plan")
async def plan(cb: types.CallbackQuery):
    await cb.answer()
    await cb.message.edit_text(
        "💎 <b>Free</b>: поиск по публичным источникам, до 5 лидов за запрос, CSV/XLSX.\n"
        "Дополнительные источники с ключами API подключаются через переменные окружения.",
        reply_markup=main_menu(),
    )


@router.callback_query(F.data.in_({"export_csv", "export_xlsx"}))
async def export_leads(cb: types.CallbackQuery):
    await cb.answer("Готовлю файл...")
    telegram_id = str(cb.from_user.id)
    db = SessionLocal()
    try:
        leads = [saved_to_dict(item) for item in LeadRepository(db).list_saved(telegram_id, limit=1000)]
    finally:
        db.close()
    exporter = ExportService()
    if cb.data == "export_csv":
        content = exporter.export_csv(leads).encode("utf-8")
        document = types.BufferedInputFile(content, filename="leadhunter.csv")
    else:
        path = Path(tempfile.gettempdir()) / f"leadhunter-{telegram_id}.xlsx"
        exporter.export_xlsx(leads, str(path))
        document = types.BufferedInputFile(path.read_bytes(), filename="leadhunter.xlsx")
        path.unlink(missing_ok=True)
    await cb.message.answer_document(document, caption=f"Лидов: {len(leads)}")
