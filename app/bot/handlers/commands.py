import html

from aiogram import Router, types
from aiogram.filters import Command, CommandStart

from app.bot.handlers.callbacks import saved_to_dict
from app.bot.keyboards.inline import main_menu
from app.database.repositories.lead_repo import LeadRepository
from app.database.session import SessionLocal
from app.services.export_service import ExportService

router = Router()


@router.message(CommandStart())
async def cmd_start(message: types.Message):
    text = (
        "👋 Привет! Я <b>LeadHunter</b>.\n"
        "Ищу реальных клиентов по публичным источникам: заказы, вакансии и компании с сигналами.\n"
        "Каждый результат содержит ссылку-доказательство — я не придумываю контакты.\n\n"
        "Нажми «Новый поиск» или отправь /search."
    )
    await message.answer(text, reply_markup=main_menu())


@router.message(Command("help"))
async def cmd_help(message: types.Message):
    await message.answer(
        "📋 Команды:\n"
        "/search — новый поиск\n"
        "/leads — сохранённые лиды\n"
        "/export — экспорт в CSV/XLSX\n"
        "/settings — услуги для поиска компаний\n"
        "/plan — тарифы\n"
        "/help — справка\n\n"
        "Также можно написать слово «поиск»."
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


@router.message(Command("export"))
async def cmd_export(message: types.Message):
    db = SessionLocal()
    try:
        leads = [saved_to_dict(item) for item in LeadRepository(db).list_saved(str(message.from_user.id), limit=1000)]
    finally:
        db.close()
    content = ExportService().export_csv(leads).encode("utf-8")
    await message.answer_document(
        types.BufferedInputFile(content, filename="leadhunter.csv"),
        caption=f"Лидов: {len(leads)}",
    )
