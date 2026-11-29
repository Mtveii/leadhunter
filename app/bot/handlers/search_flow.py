import html
import logging
from typing import Any

import httpx
from aiogram import F, Router, types
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

from app.bot.keyboards.inline import lead_actions, main_menu, results_menu, search_modes, skip_region
from app.core.config import settings
from app.database.repositories.lead_repo import LeadRepository, UserRepository
from app.database.session import SessionLocal
from app.services.presets import get_preset, preset_caption, presets_keyboard
from app.services.search_service import build_search_service
from app.sources.registry import build_default_sources

router = Router()
logger = logging.getLogger(__name__)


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


def load_profile(telegram_id: str) -> dict[str, Any]:
    db = SessionLocal()
    try:
        profile = LeadRepository(db).get_or_create_profile(telegram_id)
        return {
            "services": list(profile.services or []),
            "target_industries": list(profile.target_industries or []),
            "target_regions": list(profile.target_regions or []),
            "excluded_terms": list(profile.excluded_terms or []),
            "minimum_budget": profile.minimum_budget,
        }
    finally:
        db.close()


@router.message(Command("search"), StateFilter(None))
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
    await perform_search(cb.message, state, settings.default_region or None, telegram_id=str(cb.from_user.id))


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
    draft = str(lead.get("outreach_draft") or "")
    if draft:
        text += f"\nЧерновик: {html.escape(draft[:200])}"
    return text


async def perform_search(
    target: types.Message,
    state: FSMContext,
    region: str | None,
    telegram_id: str | None = None,
) -> None:
    data = await state.get_data()
    mode = data.get("mode", "active")
    query = data.get("query") or ""
    owner_id = str(telegram_id or (target.from_user.id if target.from_user else target.chat.id))
    saved_profile = load_profile(owner_id)
    services = data.get("services") or saved_profile["services"] or [
        item.strip() for item in settings.default_services.split(",") if item.strip()
    ]
    profile = dict(saved_profile)
    profile["services"] = services
    source_names = data.get("source_names")
    await state.clear()
    await state.update_data(last_search={
        "mode": mode,
        "query": query,
        "services": services,
        "region": region,
        "source_names": source_names,
    })
    await target.answer(f"🔎 Ищу по публичным источникам: {html.escape(query[:120])} ...")

    client = httpx.AsyncClient(timeout=settings.request_timeout, follow_redirects=True)
    try:
        sources = build_default_sources(client=client)
        if source_names:
            sources = [source for source in sources if source.name in source_names]
        service = build_search_service(sources=sources, client=client, profile=profile)
        leads = await service.search(
            mode=mode,
            query=query,
            region=region,
            profile=profile,
            max_results=settings.search_result_limit,
            enrich=True,
        )
    except Exception as exc:
        logger.exception("Search failed for user %s", owner_id)
        await target.answer(
            f"Ошибка поиска: {html.escape(type(exc).__name__)}. Попробуй позже или другой запрос.",
            reply_markup=main_menu(),
        )
        return
    finally:
        await client.aclose()

    db = SessionLocal()
    try:
        repo = LeadRepository(db)
        user_repo = UserRepository(db)
        user = user_repo.get_by_telegram_id(owner_id) or user_repo.create_user(owner_id)
        job = repo.create_search_job(user.id, mode, query, region)
        repo.save_many(owner_id, leads)
        repo.finish_search_job(job.id, len(leads))
    except Exception:
        logger.exception("Failed to persist search results for user %s", owner_id)
    finally:
        db.close()

    if not leads:
        await target.answer(
            "Ничего релевантного не найдено. Проверь /settings (услуги) или попробуй другой запрос/режим.",
            reply_markup=results_menu(),
        )
        return
    for lead in leads:
        await target.answer(lead_card(lead), reply_markup=lead_actions(str(lead.get("lead_id") or "")))
    weak = sum(1 for lead in leads if (lead.get("relevance") or 0) < settings.relevance_gate)
    note = f"\n⚠️ Ниже порога релевантности: {weak} из {len(leads)} — проверь источник перед отправкой."
    await target.answer(
        f"Найдено и сохранено: {len(leads)}.{note if weak else ''}",
        reply_markup=results_menu(),
    )


@router.callback_query(F.data == "skip_region", SearchStates.waiting_region)
async def skip_region_handler(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await perform_search(cb.message, state, None, telegram_id=str(cb.from_user.id))


@router.callback_query(F.data == "fresh_jobs")
async def fresh_jobs(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(SearchStates.waiting_query)
    await state.update_data(mode="active", source_names=None)
    await cb.message.edit_text("Введи запрос для поиска заказов и вакансий.")


@router.callback_query(F.data == "find_companies")
async def find_companies(cb: types.CallbackQuery, state: FSMContext):
    await cb.answer()
    await state.set_state(SearchStates.waiting_services)
    await state.update_data(mode="opportunity", source_names=None)
    await cb.message.edit_text("Введи услуги через запятую для поиска компаний.")


@router.message(SearchStates.waiting_region)
async def get_region(message: types.Message, state: FSMContext):
    region = message.text.strip() if message.text else None
    await perform_search(message, state, region, telegram_id=str(message.from_user.id))
