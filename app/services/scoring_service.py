from datetime import UTC, datetime
from typing import Any, ClassVar

from dateutil import parser as date_parser

from app.core.config import settings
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

    def _days_since(self, value: Any) -> int | None:
        if not value:
            return None
        try:
            published = date_parser.parse(str(value))
        except (ValueError, TypeError, OverflowError):
            return None
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        return (datetime.now(UTC) - published).days

    def _recency_score(self, value: Any) -> float:
        days = self._days_since(value)
        if days is None:
            return 0.0
        if days <= 7:
            return 20.0
        if days <= 30:
            return 15.0
        if days <= 90:
            return 10.0
        if days <= 365:
            return 5.0
        return 0.0

    def _decay(self, days: int | None) -> float:
        if days is None:
            return 1.0
        if days > settings.signal_expire_days:
            return 0.5
        if days > settings.signal_decay_days:
            return 0.75
        return 1.0

    def calculate(self, lead: dict, profile: dict | None = None) -> dict[str, Any]:
        scores: dict[str, float] = {}
        reasons: list[str] = []
        lead_type = lead.get("lead_type", "unverified")
        intent = lead.get("intent") or "neutral"

        if intent == "offer":
            scores["signal_strength"] = 0
            reasons.append("+0 — автор предлагает услуги, а не ищет исполнителя")
        else:
            scores["signal_strength"] = {
                "explicit_demand": 30,
                "active_project": 25,
                "inferred_opportunity": 15,
            }.get(lead_type, 0)
            signal_reasons = {
                "explicit_demand": "опубликованный заказ или вакансия",
                "active_project": "активный проект",
                "inferred_opportunity": "наблюдаемый сигнал у компании",
            }
            reasons.append(
                f"+{int(scores['signal_strength'])} — {signal_reasons.get(lead_type, 'тип лида не подтверждён')}"
            )
            if intent == "buying":
                reasons.append("признак спроса в тексте источника")

        evidence = lead.get("evidence") or {}
        services = (profile or {}).get("services") or []
        excluded = [str(term).lower() for term in (profile or {}).get("excluded_terms") or []]
        description = " ".join(
            str(part) for part in (
                lead.get("normalized_name"),
                lead.get("description"),
                evidence.get("evidence_text"),
                lead.get("industry"),
                evidence.get("source_name"),
            ) if part
        ).lower()
        tokens = [token.lower() for service in services for token in str(service).split() if len(token) > 3]
        matched = [token for token in tokens if token in description]
        excluded_hit = [term for term in excluded if term and term in description]
        if excluded_hit:
            scores["service_match"] = 0
            reasons.append(f"-0 — исключённые термины: {', '.join(excluded_hit[:3])}")
        elif matched:
            scores["service_match"] = 25 if len(matched) >= max(1, len(tokens) // 2) else 15
            reasons.append(f"+{int(scores['service_match'])} — совпадение с услугами: {', '.join(matched[:3])}")
        elif services:
            scores["service_match"] = 0
            reasons.append("+0 — услуги профиля не совпали с текстом источника")
        else:
            scores["service_match"] = 0
            reasons.append("+0 — профиль услуг не задан")

        published_at = evidence.get("published_at") or lead.get("date")
        days = self._days_since(published_at)
        scores["recency"] = self._recency_score(published_at)
        if days is None:
            reasons.append("+0 — дата публикации неизвестна")
        elif days <= 7:
            reasons.append(f"+20 — свежая публикация ({days} дн. назад)")
        elif days <= 30:
            reasons.append(f"+15 — публикация {days} дн. назад")
        elif days <= 90:
            reasons.append(f"+10 — публикация {days} дн. назад")
        elif days <= 365:
            reasons.append(f"+5 — публикация {days} дн. назад")
        else:
            reasons.append("+0 — публикация старше года")

        budget_value = lead.get("budget")
        amount = parse_budget(budget_value)
        minimum = parse_budget((profile or {}).get("minimum_budget"))
        if amount is not None and minimum is not None:
            scores["budget_client_match"] = 10 if amount >= minimum else 2
            note = "бюджет выше минимума" if amount >= minimum else "бюджет ниже минимума"
            reasons.append(f"+{int(scores['budget_client_match'])} — {note}: {str(budget_value)[:40]}")
        elif amount is not None:
            scores["budget_client_match"] = 8
            reasons.append(f"+8 — указан бюджет: {str(budget_value)[:40]}")
        elif budget_value:
            scores["budget_client_match"] = 5
            reasons.append("+5 — бюджет указан текстом")
        else:
            scores["budget_client_match"] = 0
            reasons.append("+0 — бюджет не указан")

        contact_value = str((lead.get("contact") or {}).get("contact_value") or "")
        profile_link = any(
            marker in contact_value.lower() for marker in ("user?id=", "/user/", "/profile/")
        )
        has_contact = (
            contact_value
            and contact_value.lower() not in ("unknown", "none", "example.com")
            and not profile_link
        )
        scores["contact_available"] = 10 if has_contact else 0
        reasons.append(
            f"+10 — найден публичный контакт: {contact_value[:40]}" if has_contact
            else "+0 — публичный контакт не найден"
        )

        competition = lead.get("competition")
        if isinstance(competition, str):
            try:
                competition = int(competition)
            except ValueError:
                competition = None
        if competition is None:
            scores["low_competition"] = 0
            reasons.append("+0 — данных о конкуренции нет")
        elif competition < 5:
            scores["low_competition"] = 5
            reasons.append("+5 — низкая конкуренция")
        elif competition < 20:
            scores["low_competition"] = 2
            reasons.append("+2 — средняя конкуренция")
        else:
            scores["low_competition"] = 0
            reasons.append("+0 — высокая конкуренция")

        raw_total = min(100, sum(scores.values()))
        decay = self._decay(days)
        total = round(raw_total * decay, 1)
        if decay < 1:
            reasons.append(f"×{decay:g} — сигнал устарел ({days} дн.)")

        verified = evidence.get("verification_status") == "verified"
        quality = sum((verified, days is not None, scores["service_match"] >= 15, (lead.get("relevance") or 0) >= 0.4))
        confidence = "high" if quality >= 4 else "medium" if quality >= 2 else "low"
        return {
            "total_score": total,
            "component_scores": scores,
            "confidence": confidence,
            "explanation": "\n".join(f"• {reason}" for reason in reasons),
            "decay_factor": decay,
            "intent": intent,
            "raw_score": raw_total,
        }
