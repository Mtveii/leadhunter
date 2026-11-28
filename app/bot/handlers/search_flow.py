import html
from typing import Any

from aiogram import F, Router, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from app.bot.keyboards.inline import results_menu, search_modes, skip_region
from app.core.config import settings
from app.database.repositories.lead_repo import LeadRepository, UserRepository
from app.database.session import SessionLocal
from app.services.presets import get_preset, preset_caption, presets_keyboard
from app.services.search_service import build_search_service
from app.sources.registry import build_default_sources

router = Router()


class SearchStates(StatesGroup):
    waiting_query = State()
    waiting_services = State()
    waiting_region = State()


async def show_presets(target: types.Message) -> None:
    await target.answer(preset_caption(), reply_markup=presets_keyboard())


async def show_search_modes(target: types.Message) -> None:
    await target.answer(
        "Выбери режим поиска. Каждый результат содержит ссылку на реальный источник и оценку.",
        reply_markup=search_modes(),
    )


@router.message(Command("search"), StateFilter(None))
@router.message(F.text.contains("поиск"), StateFilter(None))
async def search_start(message: types.Message, state: FSMContext):
    await state.clear()
    await show_presets(message)


@router.callback_query(F.data == "new_search")
async def new_search(cb: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.answer()
    await cb.message.edit_text(preset_caption(), reply_markup=presets_keyboard())


@router.callback_query(F.data.startswith("preset:"))
async def preset_search(cb: types.CallbackQuery, state: FSMContext):
    preset = get_preset(cb.data.split(":", 1)[1])
    if not preset:
        await cb.answer("Неизвестный пресет", show_alert=True)
        return
    await cb.answer()
    await state.clear()
    await state.update_data(
        mode=preset["mode"],
        query=preset["query"],
        services=preset["services"],
        source_names=preset.get("sources"),
    )
    await perform_search(cb.message, state, settings.default_region or None)


@router.callback_query(F.data == "preset_custom")
async def preset_custom(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.clear()
    await cb.message.edit_text("Выбери режим поиска:", reply_markup=search_modes())


@router.callback_query(F.data == "mode_active")
async def mode_active(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(SearchStates.waiting_query)
    await state.update_data(mode="active")
    await cb.message.edit_text(
        "⚡ <b>Active Demand</b> — поиск опубликованных заказов и вакансий.\n"
        "Пример: <code>Telegram-бот для записи клиентов</code>.\n"
        "Отправь запрос текстом."
    )


@router.callback_query(F.data == "mode_opportunity")
async def mode_opportunity(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(SearchStates.waiting_services)
    await state.update_data(mode="opportunity")
    await cb.message.edit_text(
        "🏢 <b>Opportunity Discovery</b> — поиск компаний с наблюдаемыми сигналами.\n"
        "Напиши услуги через запятую, например: <code>Telegram-бот, сайт, автоматизация</code>."
    )


@router.message(SearchStates.waiting_query)
async def get_query(message: types.Message, state: FSMContext):
    if not message.text or len(message.text.strip()) < 3:
        await message.answer("Запрос слишком короткий. Напиши, что ты ищешь.")
        return
    await state.update_data(query=message.text.strip())
    await state.set_state(SearchStates.waiting_region)
    await message.answer(
        "Укажи регион (например, UA или Ukraine) или пропусти:",
        reply_markup=skip_region(),
    )


@router.message(SearchStates.waiting_services)
async def get_services(message: types.Message, state: FSMContext):
    if not message.text or len(message.text.strip()) < 3:
        await message.answer("Укажи услуги через запятую.")
        return
    services = [item.strip() for item in message.text.split(",") if item.strip()]
    await state.update_data(services=services, query=" ".join(services))
    await state.set_state(SearchStates.waiting_region)
    await message.answer(
        "Укажи регион или пропусти:",
        reply_markup=skip_region(),
    )


def lead_card(lead: dict[str, Any]) -> str:
    evidence = lead.get("evidence") or {}
    contact = lead.get("contact") or {}
    name = html.escape(str(lead.get("normalized_name") or "Без названия")[:120])
    url = html.escape(str(evidence.get("source_url") or ""), quote=True)
    score = lead.get("lead_score", 0)
    confidence = html.escape(str(lead.get("confidence") or "low"))
    text = (
        f"<b>{name}</b>\n"
        f"Оценка: {score} ({confidence}) · {html.escape(str(lead.get('lead_type') or ''))}\n"
    )
    relevance_label = lead.get("relevance_label")
    if relevance_label:
        text += f"Релевантность: {html.escape(str(relevance_label))}\n"
    text += f"Источник: <a href=\"{url}\">{html.escape(str(evidence.get('source_name') or 'ссылка'))}</a>"
    explanation = str((lead.get("score") or {}).get("explanation") or "")
    if explanation:
        short = " ".join(line.strip("• ") for line in explanation.splitlines()[:3])
        text += f"\nПочему: {html.escape(short[:200])}"
    snippet = str(evidence.get("evidence_text") or "").strip()
    if snippet:
        text += f"\n{html.escape(snippet[:220])}"
    contact_value = str(contact.get("contact_value") or "")
    if contact_value and contact_value.lower() not in ("unknown", "none"):
        text += f"\nКонтакт: {html.escape(contact_value[:120])}"
    return text


async def perform_search(target: types.Message, state: FSMContext, region: str | None) -> None:
    data = await state.get_data()
    mode = data.get("mode", "active")
    query = data.get("query") or ""
    services = data.get("services") or [
        item.strip() for item in settings.default_services.split(",") if item.strip()
    ]
    source_names = data.get("source_names")
    profile = {"services": services}
    telegram_id = str(target.from_user.id if target.from_user else target.chat.id)
    await state.clear()
    await target.answer(f"🔎 Ищу по публичным источникам: {html.escape(query[:120])} ...")

    sources = build_default_sources()
    if source_names:
        sources = [source for source in sources if source.name in source_names]
    service = build_search_service(sources=sources, profile=profile)
    leads = await service.search(
        mode=mode,
        query=query,
        region=region,
        profile=profile,
        max_results=5,
        enrich=True,
    )

    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        user_repo = UserRepository(db)
        user = user_repo.get_by_telegram_id(telegram_id) or user_repo.create_user(telegram_id)
        job = repo.create_search_job(user.id, mode, query, region)
        repo.save_many(telegram_id, leads)
        repo.finish_search_job(job.id, len(leads))
    finally:
        db.close()

    if not leads:
        await target.answer(
            "Ничего не найдено по этому запросу. Попробуй другой запрос или режим поиска компаний.",
            reply_markup=results_menu(),
        )
        return
    for lead in leads[:5]:
        await target.answer(lead_card(lead))
    await target.answer(
        f"Найдено и сохранено: {len(leads)}. Экспорт доступен ниже.",
        reply_markup=results_menu(),
    )


@router.callback_query(F.data == "skip_region", SearchStates.waiting_region)
async def skip_region_handler(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await perform_search(cb.message, state, None)


@router.callback_query(F.data == "fresh_jobs")
async def fresh_jobs(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(SearchStates.waiting_query)
    await state.update_data(mode="active")
    await cb.message.edit_text("Введи запрос для поиска заказов и вакансий.")


@router.callback_query(F.data == "find_companies")
async def find_companies(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(SearchStates.waiting_services)
    await state.update_data(mode="opportunity")
    await cb.message.edit_text("Введи услуги через запятую для поиска компаний.")


@router.message(SearchStates.waiting_region)
async def get_region(message: types.Message, state: FSMContext):
    region = message.text.strip() if message.text else None
    await perform_search(message, state, region)
