from datetime import UTC, datetime, timedelta

import pytest

from app.services.scoring_service import ScoringService


@pytest.mark.asyncio
async def test_scoring_explicit_demand_high_score():
    service = ScoringService()
    lead = {"lead_type": "explicit_demand", "normalized_name": "Project"}
    result = service.calculate(lead)
    assert result["total_score"] >= 30
    assert "signal_strength" in result["component_scores"]


def test_recency_is_calculated_from_publication_date():
    service = ScoringService()
    published = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    lead = {
        "lead_type": "explicit_demand",
        "evidence": {"published_at": published},
    }
    result = service.calculate(lead, profile={"services": ["python"]})
    assert result["component_scores"]["recency"] == 20


def test_old_publication_scores_lower():
    service = ScoringService()
    lead = {"lead_type": "explicit_demand", "evidence": {"published_at": "2020-01-01"}}
    assert service.calculate(lead)["component_scores"]["recency"] == 0


def test_budget_respects_profile_minimum():
    service = ScoringService()
    lead = {"lead_type": "explicit_demand", "budget": "300 USD"}
    low = service.calculate(lead, profile={"minimum_budget": "100 USD"})
    high = service.calculate(lead, profile={"minimum_budget": "900 USD"})
    assert low["component_scores"]["budget_client_match"] == 10
    assert high["component_scores"]["budget_client_match"] == 2


def test_explanation_is_human_readable():
    lead = {
        "lead_type": "explicit_demand",
        "description": "Need python developer",
        "budget": "500 USD",
        "evidence": {"published_at": (datetime.now(UTC) - timedelta(days=2)).isoformat()},
        "contact": {"contact_value": "hello@acme.test"},
    }
    result = ScoringService().calculate(lead, profile={"services": ["python"]})
    explanation = result["explanation"]
    assert "опубликованный заказ" in explanation
    assert "совпадение с услугами" in explanation
    assert "свежая публикация" in explanation
    assert "публичный контакт" in explanation
    assert explanation.startswith("• ")


def test_no_fabricated_contact_is_not_scored():
    service = ScoringService()
    lead = {"lead_type": "explicit_demand", "contact": {"contact_value": "unknown"}}
    assert service.calculate(lead)["component_scores"]["contact_available"] == 0
