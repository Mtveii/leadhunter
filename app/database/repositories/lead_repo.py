from datetime import UTC, datetime
from typing import Any

from dateutil import parser as date_parser
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.models import (
    Lead,
    LeadContact,
    LeadEvidence,
    LeadScore,
    SalesProfile,
    SavedLead,
    SavedSearch,
    SearchJob,
    User,
)


def _parse_date(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = date_parser.parse(str(value))
    except (ValueError, TypeError, OverflowError):
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


class LeadRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_lead_id(self, lead_id: str) -> Lead | None:
        return self.db.query(Lead).filter(Lead.lead_id == lead_id).first()

    def get_by_domain(self, domain: str) -> Lead | None:
        return self.db.query(Lead).filter(Lead.company_domain == domain).first()

    def create_or_update(self, lead_data: dict) -> Lead:
        existing = self.get_by_lead_id(lead_data.get("lead_id"))
        scalar_fields = {
            "normalized_name", "company_domain", "lead_type", "country", "city",
            "industry", "status",
        }
        if existing:
            for key, value in lead_data.items():
                if key in scalar_fields and value is not None:
                    setattr(existing, key, value)
            return existing
        lead = Lead(**{key: value for key, value in lead_data.items() if key in scalar_fields | {"lead_id"}})
        self.db.add(lead)
        self.db.flush()
        return lead

    def add_evidence(self, lead_id: int, evidence_data: dict) -> LeadEvidence:
        ev = LeadEvidence(lead_id=lead_id, **evidence_data)
        self.db.add(ev)
        self.db.commit()
        self.db.refresh(ev)
        return ev

    def add_contact(self, lead_id: int, contact_data: dict) -> LeadContact:
        contact = LeadContact(lead_id=lead_id, **contact_data)
        self.db.add(contact)
        self.db.commit()
        self.db.refresh(contact)
        return contact

    def add_score(self, lead_id: int, score_data: dict) -> LeadScore:
        score = LeadScore(lead_id=lead_id, **score_data)
        self.db.add(score)
        self.db.commit()
        self.db.refresh(score)
        return score

    def persist_lead(self, lead_data: dict) -> Lead:
        lead = self.create_or_update(lead_data)
        evidence = lead_data.get("evidence") or {}
        source_url = evidence.get("source_url")
        if source_url:
            exists = self.db.query(LeadEvidence).filter(
                LeadEvidence.lead_id == lead.id,
                LeadEvidence.source_url == source_url,
            ).first()
            if not exists:
                self.db.add(LeadEvidence(
                    lead_id=lead.id,
                    source_name=str(evidence.get("source_name") or "unknown")[:128],
                    source_url=source_url[:1024],
                    evidence_type="publication",
                    evidence_text=str(evidence.get("evidence_text") or "")[:2048],
                    published_at=_parse_date(evidence.get("published_at")),
                    verification_status=evidence.get("verification_status") or "pending",
                    raw_metadata={
                        "http_status": evidence.get("http_status"),
                        "checked_at": evidence.get("checked_at"),
                    },
                ))
        contact = lead_data.get("contact") or {}
        contact_value = contact.get("contact_value")
        if contact_value and str(contact_value).lower() not in ("unknown", "none"):
            exists = self.db.query(LeadContact).filter(
                LeadContact.lead_id == lead.id,
                LeadContact.contact_value == str(contact_value)[:256],
            ).first()
            if not exists:
                self.db.add(LeadContact(
                    lead_id=lead.id,
                    contact_type=str(contact.get("contact_type") or "unknown")[:32],
                    contact_value=str(contact_value)[:256],
                    source_url=source_url,
                ))
        score = lead_data.get("score") or {}
        if score:
            self.db.query(LeadScore).filter(LeadScore.lead_id == lead.id).delete()
            self.db.add(LeadScore(
                lead_id=lead.id,
                total_score=float(lead_data.get("lead_score") or score.get("total_score") or 0),
                component_scores=score.get("component_scores") or {},
                confidence=score.get("confidence") or "low",
                explanation=str(score.get("explanation") or "")[:1024],
                relevance=lead_data.get("relevance"),
                relevance_label=lead_data.get("relevance_label"),
            ))
        self.db.commit()
        self.db.refresh(lead)
        return lead

    def save_for_user(self, telegram_id: str, lead_data: dict) -> Lead:
        user_repo = UserRepository(self.db)
        user = user_repo.get_by_telegram_id(telegram_id) or user_repo.create_user(telegram_id)
        lead = self.persist_lead(lead_data)
        saved = self.db.query(SavedLead).filter(
            SavedLead.user_id == user.id,
            SavedLead.lead_id == lead.id,
        ).first()
        if not saved:
            self.db.add(SavedLead(
                user_id=user.id,
                lead_id=lead.id,
                notes=str(lead_data.get("description") or "")[:1024],
                next_action=lead_data.get("next_action"),
            ))
            self.db.commit()
        return lead

    def save_many(self, telegram_id: str, leads: list[dict]) -> int:
        for lead in leads:
            self.save_for_user(telegram_id, lead)
        return len(leads)

    def list_saved(self, telegram_id: str, limit: int = 10, offset: int = 0) -> list[SavedLead]:
        return (
            self.db.query(SavedLead)
            .join(User, SavedLead.user_id == User.id)
            .join(Lead, SavedLead.lead_id == Lead.id)
            .filter(User.telegram_id == str(telegram_id))
            .order_by(SavedLead.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )

    def count_saved(self, telegram_id: str) -> int:
        return (
            self.db.query(func.count(SavedLead.id))
            .join(User, SavedLead.user_id == User.id)
            .filter(User.telegram_id == str(telegram_id))
            .scalar()
            or 0
        )

    def search(
        self,
        query_text: str | None = None,
        lead_type: str | None = None,
        country: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ):
        q = self.db.query(Lead)
        if query_text:
            q = q.filter(Lead.normalized_name.ilike(f"%{query_text}%"))
        if lead_type:
            q = q.filter(Lead.lead_type == lead_type)
        if country:
            q = q.filter(Lead.country == country)
        return q.offset(offset).limit(limit).all()

    def list_confirmed(self, user_id: int, limit: int = 20):
        return self.db.query(SavedLead).filter(SavedLead.user_id == user_id).limit(limit).all()

    def create_search_job(self, user_id: int, mode: str, query: str | None = None, region: str | None = None) -> SearchJob:
        job = SearchJob(
            user_id=user_id,
            search_mode=mode,
            query=query,
            filters={"region": region},
            status="running",
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        return job

    def finish_search_job(self, job_id: int, results_count: int, error_code: str | None = None) -> None:
        job = self.db.query(SearchJob).filter(SearchJob.id == job_id).first()
        if job:
            job.status = "error" if error_code else "completed"
            job.results_count = results_count
            job.error_code = error_code
            job.completed_at = datetime.now(UTC).replace(tzinfo=None)
            self.db.commit()

    def get_or_create_profile(self, telegram_id: str, services: list[str] | None = None) -> SalesProfile:
        user_repo = UserRepository(self.db)
        user = user_repo.get_by_telegram_id(telegram_id) or user_repo.create_user(telegram_id)
        profile = self.db.query(SalesProfile).filter(SalesProfile.user_id == user.id).first()
        if not profile:
            profile = SalesProfile(
                user_id=user.id,
                name="Профиль по умолчанию",
                services=services or [],
                target_industries=[],
                target_regions=[],
                target_client_types=[],
                excluded_terms=[],
                preferred_sources=[],
            )
            self.db.add(profile)
            self.db.commit()
            self.db.refresh(profile)
        elif services is not None:
            profile.services = list(services)
            profile.updated_at = datetime.now(UTC).replace(tzinfo=None)
            self.db.commit()
            self.db.refresh(profile)
        return profile

    def create_saved_search(
        self,
        user_id: int,
        name: str,
        mode: str,
        query: str | None,
        services: list[str] | None,
        region: str | None,
        source_names: list[str] | None,
        interval: int,
    ) -> SavedSearch:
        search = SavedSearch(
            user_id=user_id,
            name=name[:128],
            mode=mode,
            query=query,
            services=list(services or []),
            region=region,
            source_names=list(source_names or []),
            interval=max(300, interval),
        )
        self.db.add(search)
        self.db.commit()
        self.db.refresh(search)
        return search

    def list_saved_searches(self, user_id: int) -> list[SavedSearch]:
        return self.db.query(SavedSearch).filter(SavedSearch.user_id == user_id).all()

    def get_saved_search(self, user_id: int, search_id: int) -> SavedSearch | None:
        return self.db.query(SavedSearch).filter(
            SavedSearch.user_id == user_id, SavedSearch.id == search_id
        ).first()

    def delete_saved_search(self, user_id: int, search_id: int) -> bool:
        search = self.get_saved_search(user_id, search_id)
        if not search:
            return False
        self.db.delete(search)
        self.db.commit()
        return True

    def toggle_saved_search(self, user_id: int, search_id: int) -> SavedSearch | None:
        search = self.get_saved_search(user_id, search_id)
        if search:
            search.enabled = not search.enabled
            self.db.commit()
            self.db.refresh(search)
        return search

    def mark_search_run(self, search_id: int) -> None:
        search = self.db.query(SavedSearch).filter(SavedSearch.id == search_id).first()
        if search:
            search.last_run_at = datetime.now(UTC).replace(tzinfo=None)
            self.db.commit()

    def set_saved_lead_status(
        self, telegram_id: str, lead_id: str, status: str, next_action: str | None = None
    ) -> bool:
        saved = (
            self.db.query(SavedLead)
            .join(User, SavedLead.user_id == User.id)
            .join(Lead, SavedLead.lead_id == Lead.id)
            .filter(User.telegram_id == str(telegram_id), Lead.lead_id == lead_id)
            .first()
        )
        if not saved:
            return False
        saved.status = status
        if next_action is not None:
            saved.next_action = next_action
        self.db.commit()
        return True


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_telegram_id(self, telegram_id: str) -> User | None:
        return self.db.query(User).filter(User.telegram_id == str(telegram_id)).first()

    def create_user(self, telegram_id: str) -> User:
        user = User(telegram_id=str(telegram_id))
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
