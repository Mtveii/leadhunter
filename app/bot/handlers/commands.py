import html
import tempfile
from pathlib import Path

from aiogram import Router, types
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext

from app.bot.handlers.callbacks import saved_to_dict
from app.bot.keyboards.inline import main_menu
from app.core.config import settings
from app.database.repositories.lead_repo import LeadRepository, UserRepository
from app.database.session import SessionLocal
from app.services.export_service import ExportService

router = Router()


@router.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(
        "📋 Команды:\n"
        "/start — панель приветствия и меню\n"
        "/menu — показать панель управления\n"
        "/search — новый поиск\n"
        "/leads — сохранённые лиды\n"
        "/export — экспорт в CSV и XLSX\n"
        "/settings — услуги для поиска компаний\n"
        "/profile — посмотреть сохранённый профиль\n"
        "/subscribe <имя> — повторять последний поиск автоматически\n"
        "/searches — список авто-поисков\n"
        "/status — статус и статистика\n"
        "/plan — тарифы\n"
        "/help — справка\n\n"
        "Поиск запускается только через /search или кнопку «🔎 Поиск»."
    )


@router.message(Command("leads"))
async def cmd_leads(message: types.Message):
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        leads = [saved_to_dict(item) for item in repo.list_saved(str(message.from_user.id), limit=5)]
    finally:
        db.close()
    if not leads:
        await message.answer("У тебя пока нет лидов. Запусти /search.", reply_markup=main_menu())
        return
    lines = ["<b>Мои лиды</b>", ""]
    for lead in leads:
        url = html.escape(str(lead["evidence"]["source_url"]), quote=True)
        lines.append(
            f"• <b>{html.escape(str(lead['normalized_name'])[:80])}</b> — {lead['lead_score']} "
            f"(<a href=\"{url}\">источник</a>)"
        )
    await message.answer("\n".join(lines), reply_markup=main_menu())


@router.message(Command("subscribe"))
async def cmd_subscribe(message: types.Message, state: FSMContext):
    parts = (message.text or "").split(maxsplit=1)
    name = parts[1].strip() if len(parts) > 1 else "Мой поиск"
    config = (await state.get_data()).get("last_search")
    if not config:
        await message.answer("Сначала запусти /search — тогда /subscribe сохранит этот поиск.", reply_markup=main_menu())
        return
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        user_repo = UserRepository(db)
        user = user_repo.get_by_telegram_id(str(message.from_user.id))
        user = user or user_repo.create_user(str(message.from_user.id))
        saved = repo.create_saved_search(
            user.id,
            name,
            config.get("mode", "active"),
            config.get("query"),
            config.get("services") or [],
            config.get("region"),
            config.get("source_names") or [],
            settings.scheduler_interval,
        )
    finally:
        db.close()
    await message.answer(
        f"📌 Поиск «{html.escape(saved.name)}» сохранён. Интервал: {saved.interval} сек.\n"
        "Запусти шедулер: <code>python -m app.scheduler_cli --saved</code>",
        reply_markup=main_menu(),
    )


@router.message(Command("searches"))
async def cmd_searches(message: types.Message):
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        user = UserRepository(db).get_by_telegram_id(str(message.from_user.id))
        items = repo.list_saved_searches(user.id) if user else []
    finally:
        db.close()
    if not items:
        await message.answer("Авто-поисков нет. Создай: /subscribe <имя>", reply_markup=main_menu())
        return
    lines = ["<b>Авто-поиски</b>"]
    for item in items:
        lines.append(
            f"• #{item.id} {html.escape(item.name)} — {item.mode}, каждые {item.interval} сек, "
            f"{'вкл' if item.enabled else 'выкл'}"
        )
    await message.answer("\n".join(lines), reply_markup=main_menu())


@router.message(Command("profile"))
async def cmd_profile(message: types.Message):
    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        profile = repo.get_or_create_profile(str(message.from_user.id))
    finally:
        db.close()
    services = ", ".join(profile.services or []) or "не заданы"
    industries = ", ".join(profile.target_industries or []) or "не заданы"
    await message.answer(
        f"⚙️ <b>Профиль</b> «{html.escape(profile.name)}»\n"
        f"Услуги: {html.escape(services)}\n"
        f"Отрасли: {html.escape(industries)}\n"
        f"Мин. бюджет: {html.escape(str(profile.minimum_budget or 'не задан'))}\n"
        "Изменить услуги: /settings",
        reply_markup=main_menu(),
    )


@router.message(Command("export"))
async def cmd_export(message: types.Message):
    db = SessionLocal()
    try:
        leads = [saved_to_dict(item) for item in LeadRepository(db).list_saved(str(message.from_user.id), limit=1000)]
    finally:
        db.close()
    exporter = ExportService()
    await message.answer_document(
        types.BufferedInputFile(exporter.export_csv(leads).encode("utf-8"), filename="leadhunter.csv"),
        caption=f"Лидов: {len(leads)}",
    )
    path = Path(tempfile.gettempdir()) / f"leadhunter-{message.from_user.id}.xlsx"
    exporter.export_xlsx(leads, str(path))
    try:
        await message.answer_document(
            types.BufferedInputFile(path.read_bytes(), filename="leadhunter.xlsx"),
        )
    finally:
        path.unlink(missing_ok=True)
