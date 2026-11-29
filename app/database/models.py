from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database.session import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    telegram_id = Column(String(32), unique=True, index=True, nullable=False)
    language = Column(String(8), default="ru")
    status = Column(String(16), default="active")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    sales_profiles = relationship("SalesProfile", back_populates="user")
    saved_leads = relationship("SavedLead", back_populates="user")
    saved_searches = relationship("SavedSearch", back_populates="user", cascade="all, delete-orphan")


class SalesProfile(Base):
    __tablename__ = "sales_profiles"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    services = Column(JSON, default=list)
    target_industries = Column(JSON, default=list)
    target_regions = Column(JSON, default=list)
    target_client_types = Column(JSON, default=list)
    minimum_budget = Column(String(64), nullable=True)
    excluded_terms = Column(JSON, default=list)
    preferred_sources = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    user = relationship("User", back_populates="sales_profiles")


class SearchJob(Base):
    __tablename__ = "search_jobs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    sales_profile_id = Column(Integer, ForeignKey("sales_profiles.id"), nullable=True)
    search_mode = Column(String(32), nullable=False)  # active_demand | opportunity
    query = Column(String(1024), nullable=True)
    filters = Column(JSON, default=dict)
    status = Column(String(32), default="pending")  # pending, running, completed, error
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)
    results_count = Column(Integer, default=0)
    error_code = Column(String(64), nullable=True)


class Lead(Base):
    __tablename__ = "leads"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(String(32), unique=True, index=True, nullable=False)
    normalized_name = Column(String(512), index=True, nullable=False)
    company_domain = Column(String(255), nullable=True)
    lead_type = Column(String(32), nullable=False)  # explicit_demand, active_project, inferred_opportunity, unverified
    country = Column(String(64), nullable=True)
    city = Column(String(128), nullable=True)
    industry = Column(String(128), nullable=True)
    status = Column(String(32), default="new")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    evidences = relationship("LeadEvidence", back_populates="lead", cascade="all, delete-orphan")
    contacts = relationship("LeadContact", back_populates="lead", cascade="all, delete-orphan")
    scores = relationship("LeadScore", back_populates="lead", cascade="all, delete-orphan")
    saved_by = relationship("SavedLead", back_populates="lead")


class LeadEvidence(Base):
    __tablename__ = "lead_evidence"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    source_name = Column(String(128), nullable=False)
    source_url = Column(String(1024), nullable=False, index=True)
    evidence_type = Column(String(32), nullable=False)
    evidence_text = Column(String(2048), nullable=True)
    published_at = Column(DateTime(timezone=True), nullable=True)
    checked_at = Column(DateTime(timezone=True), server_default=func.now())
    verification_status = Column(String(32), default="pending")  # pending, verified, failed
    raw_metadata = Column(JSON, default=dict)
    lead = relationship("Lead", back_populates="evidences")


class LeadContact(Base):
    __tablename__ = "lead_contacts"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    contact_type = Column(String(32), nullable=False)  # email, phone, form, telegram
    contact_value = Column(String(256), nullable=False)
    source_url = Column(String(1024), nullable=True)
    is_public_business_contact = Column(Boolean, default=True)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    lead = relationship("Lead", back_populates="contacts")


class LeadScore(Base):
    __tablename__ = "lead_scores"
    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    sales_profile_id = Column(Integer, ForeignKey("sales_profiles.id"), nullable=True)
    total_score = Column(Float, default=0.0)
    component_scores = Column(JSON, default=dict)
    confidence = Column(String(16), default="low")  # high, medium, low
    explanation = Column(String(1024), nullable=True)
    relevance = Column(Float, nullable=True)
    relevance_label = Column(String(32), nullable=True)
    calculated_at = Column(DateTime(timezone=True), server_default=func.now())
    lead = relationship("Lead", back_populates="scores")


class SavedLead(Base):
    __tablename__ = "saved_leads"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    status = Column(String(32), default="saved")
    notes = Column(String(1024), nullable=True)
    next_action = Column(String(256), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user = relationship("User", back_populates="saved_leads")
    lead = relationship("Lead", back_populates="saved_by")


class SavedSearch(Base):
    __tablename__ = "saved_searches"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    name = Column(String(128), nullable=False)
    mode = Column(String(32), nullable=False)
    query = Column(String(1024), nullable=True)
    services = Column(JSON, default=list)
    region = Column(String(64), nullable=True)
    source_names = Column(JSON, default=list)
    interval = Column(Integer, default=3600)
    enabled = Column(Boolean, default=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user = relationship("User", back_populates="saved_searches")

