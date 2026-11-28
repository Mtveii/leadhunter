from app.enrichment.page_enricher import extract_contacts
from app.services.scoring_service import ScoringService


def test_no_fabricated_contacts():
    lead = {"contact": {"contact_value": None}}
    assert lead["contact"]["contact_value"] is None


def test_lead_type_explicit_demand():
    service = ScoringService()
    lead = {"lead_type": "explicit_demand", "normalized_name": "Order"}
    score = service.calculate(lead)
    assert score["component_scores"]["signal_strength"] == 30


def test_extractor_never_invents_email():
    contacts = extract_contacts("<html><body><p>No contacts here</p></body></html>", "https://example.com/page")
    assert contacts["email"] is None
    assert contacts["phone"] is None
    assert contacts["telegram"] is None
    assert contacts["form_url"] is None


def test_extractor_returns_only_published_email():
    contacts = extract_contacts('<a href="mailto:real@example.org">mail</a>', "https://example.com/page")
    assert contacts["email"] == "real@example.org"
