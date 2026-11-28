from datetime import UTC, datetime
from typing import Any, ClassVar

from dateutil import parser as date_parser

from app.core.utils import parse_budget


class ScoringService:
    DEFAULT_WEIGHTS: ClassVar[dict[str, float]] = {
        "signal_strength": 30,
        "service_match": 25,
        "recency": 20,
        "budget_client_match": 10,
        "contact_available": 10,
        "low_competition": 5,
    }

    def __init__(self, weights: dict[str, float] | None = None):
        self.weights = weights or self.DEFAULT_WEIGHTS

    def _recency_score(self, value: Any) -> float:
        if not value:
            return 0.0
        try:
            published = date_parser.parse(str(value))
        except (ValueError, TypeError, OverflowError):
            return 0.0
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        days = (datetime.now(UTC) - published).days
        if days <= 7:
            return 20.0
        if days <= 30:
            return 15.0
        if days <= 90:
            return 10.0
        if days <= 365:
            return 5.0
        return 0.0

    def calculate(self, lead: dict, profile: dict | None = None) -> dict[str, Any]:
        scores: dict[str, float] = {}
        lead_type = lead.get("lead_type", "unverified")
        scores["signal_strength"] = {
            "explicit_demand": 30,
            "active_project": 25,
            "inferred_opportunity": 15,
        }.get(lead_type, 5)

        services = (profile or {}).get("services") or []
        evidence = lead.get("evidence") or {}
        description = " ".join(
            str(part) for part in (
                lead.get("description"),
                evidence.get("evidence_text"),
                lead.get("category"),
                evidence.get("source_name"),
            ) if part
        ).lower()
        tokens = [token.lower() for service in services for token in str(service).split() if len(token) > 3]
        matched = [token for token in tokens if token in description]
        if matched:
            scores["service_match"] = 25 if len(matched) >= max(1, len(tokens) // 2) else 15
        elif services:
            scores["service_match"] = 0
        else:
            scores["service_match"] = 10

        scores["recency"] = self._recency_score(evidence.get("published_at") or lead.get("date"))

        budget_value = lead.get("budget")
        amount = parse_budget(budget_value)
        minimum = parse_budget((profile or {}).get("minimum_budget"))
        if amount is not None and minimum is not None:
            scores["budget_client_match"] = 10 if amount >= minimum else 2
        elif amount is not None:
            scores["budget_client_match"] = 8
        elif budget_value:
            scores["budget_client_match"] = 5
        else:
            scores["budget_client_match"] = 0

        contact_value = str((lead.get("contact") or {}).get("contact_value") or "")
        has_contact = contact_value and contact_value.lower() not in ("unknown", "none", "example.com")
        scores["contact_available"] = 10 if has_contact else 0

        competition = lead.get("competition")
        if isinstance(competition, str):
            try:
                competition = int(competition)
            except ValueError:
                competition = None
        if competition is None or competition < 5:
            scores["low_competition"] = 5
        elif competition < 20:
            scores["low_competition"] = 2
        else:
            scores["low_competition"] = 0

        total = min(100, sum(scores.values()))
        confidence = "high" if total >= 70 else "medium" if total >= 40 else "low"
        return {
            "total_score": total,
            "component_scores": scores,
            "confidence": confidence,
            "explanation": "; ".join(f"{key}={value}" for key, value in scores.items()),
        }
