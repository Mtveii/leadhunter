from app.bot.panels import status_panel
from app.core.config import settings
from app.database.models import SearchJob
from app.database.repositories.lead_repo import LeadRepository
from app.database.session import SessionLocal


def get_status_text(telegram_id: str | None = None) -> str:
    db = SessionLocal()
    try:
        leads = LeadRepository(db).count_saved(telegram_id or settings.super_admin_id)
        searches = db.query(SearchJob).count()
    finally:
        db.close()
    return status_panel(
        leads_count=leads,
        searches_count=searches,
        db_dialect=settings.database_url.split(":")[0],
        scheduler_interval=settings.scheduler_interval,
    )
