import asyncio
import html
import logging
from typing import Any

from app.core.config import settings
from app.database.repositories.lead_repo import LeadRepository, UserRepository
from app.database.session import SessionLocal, init_db
from app.services.search_service import build_search_service
from app.sources.registry import build_default_sources

logger = logging.getLogger(__name__)


class LeadHunterScheduler:
    def __init__(
        self,
        query: str,
        region: str | None = None,
        services: list[str] | None = None,
        mode: str = "active",
        limit: int = 10,
        interval: int | None = None,
        chat_id: str | None = None,
    ):
        self.query = query
        self.region = region
        self.services = services or [item.strip() for item in settings.default_services.split(",") if item.strip()]
        self.mode = mode
        self.limit = limit
        self.interval = interval or settings.scheduler_interval
        self.chat_id = chat_id or settings.scheduler_chat_id

    @staticmethod
    def format_lead(lead: dict[str, Any]) -> str:
        evidence = lead.get("evidence") or {}
        url = html.escape(str(evidence.get("source_url") or ""), quote=True)
        name = html.escape(str(lead.get("normalized_name") or "")[:120])
        return (
            f"<b>{name}</b>\n"
            f"Оценка: {lead.get('lead_score', 0)} · релевантность: {lead.get('relevance', '-')}\n"
            f"<a href=\"{url}\">Источник</a>"
        )

    async def run_once(self) -> list[dict[str, Any]]:
        init_db()
        profile = {"services": self.services}
        service = build_search_service(sources=build_default_sources(), profile=profile)
        if self.mode == "opportunity":
            leads = await service.search_opportunity(
                profile=profile, region=self.region, max_results=self.limit, enrich=True
            )
        else:
            leads = await service.search_active_demand(
                query=self.query,
                region=self.region,
                max_results=self.limit,
                profile=profile,
                enrich=True,
            )
        db = SessionLocal()
        new_leads: list[dict[str, Any]] = []
        try:
            repo = LeadRepository(db)
            user_repo = UserRepository(db)
            if not user_repo.get_by_telegram_id("scheduler"):
                user_repo.create_user("scheduler")
            for lead in leads:
                if repo.get_by_lead_id(lead.get("lead_id")):
                    continue
                repo.save_for_user("scheduler", lead)
                new_leads.append(lead)
        finally:
            db.close()
        return new_leads

    async def notify(self, leads: list[dict[str, Any]]) -> bool:
        if not leads or not settings.telegram_bot_token or not self.chat_id:
            return False
        from aiogram import Bot

        bot = Bot(token=settings.telegram_bot_token)
        try:
            for lead in leads[:5]:
                await bot.send_message(
                    self.chat_id,
                    self.format_lead(lead),
                    parse_mode="HTML",
                )
            return True
        finally:
            await bot.session.close()

    async def run_forever(self, stop_event: asyncio.Event | None = None) -> None:
        while True:
            try:
                new_leads = await self.run_once()
                sent = await self.notify(new_leads)
                logger.info("Scheduler cycle: %s new leads, notified=%s", len(new_leads), sent)
            except Exception:
                logger.exception("Scheduler cycle failed")
            if stop_event is not None:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=self.interval)
                    break
                except TimeoutError:
                    continue
            await asyncio.sleep(self.interval)
