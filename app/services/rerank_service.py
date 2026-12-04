import re
from typing import Any

TOKEN_SYNONYMS = {
    "telegram": ("telegram", "телеграм", "tg"),
    "bot": ("bot", "бот", "robot", "робот"),
    "site": ("site", "сайт", "website", "веб"),
    "website": ("website", "сайт", "site", "веб"),
    "developer": ("developer", "разработчик", "engineer", "инженер"),
    "designer": ("designer", "дизайнер"),
    "automation": ("automation", "автоматизация"),
}

MULTILINGUAL_SYNONYMS = {
    "телеграм": ("telegram", "телеграм", "tg"),
    "телеграмм": ("telegram", "телеграм", "телеграмм", "tg"),
    "бот": ("bot", "бот", "robot", "робот"),
    "разработчик": ("developer", "разработчик", "engineer", "инженер"),
    "сайт": ("site", "сайт", "website", "веб"),
    "автоматизация": ("automation", "автоматизация"),
    "заказ": ("order", "project", "заказ", "проект"),
}


class RelevanceReranker:
    def __init__(self, min_relevance: float = 0.0):
        self.min_relevance = min_relevance

    @staticmethod
    def label(score: float) -> str:
        if score >= 0.7:
            return "сильное совпадение"
        if score >= 0.4:
            return "среднее совпадение"
        if score > 0:
            return "слабое совпадение"
        return "без явного совпадения"

    @staticmethod
    def _tokens(query: str | None, profile: dict[str, Any] | None) -> list[str]:
        parts = [query or ""]
        for key in ("services", "target_industries"):
            values = (profile or {}).get(key) or []
            parts.extend(str(value) for value in values)
        tokens: list[str] = []
        stopwords = {"для", "под", "ищу", "нужен", "нужна", "нужно", "заказ", "поиск", "with", "for", "the"}
        for part in parts:
            for token in re.findall(r"[\w-]+", part.lower()):
                if len(token) > 2 and token not in stopwords and token not in tokens:
                    tokens.append(token)
        return tokens

    @staticmethod
    def _matches(token: str, text: str) -> bool:
        variants = MULTILINGUAL_SYNONYMS.get(token, TOKEN_SYNONYMS.get(token, (token,)))
        return any(re.search(rf"\b{re.escape(variant)}\b", text) for variant in variants)

    def score(self, lead: dict[str, Any], query: str | None = None, profile: dict[str, Any] | None = None) -> float:
        tokens = self._tokens(query, profile)
        if not tokens:
            return 0.0
        evidence = lead.get("evidence") or {}
        text = " ".join(str(part) for part in (
            lead.get("normalized_name"),
            lead.get("description"),
            evidence.get("evidence_text"),
            lead.get("industry"),
        ) if part).lower()
        matched = sum(1 for token in tokens if self._matches(token, text))
        result = matched / len(tokens)
        if matched:
            if lead.get("lead_type") == "explicit_demand":
                result += 0.1
            if evidence.get("verification_status") == "verified":
                result += 0.05
        if lead.get("intent") == "offer":
            result *= 0.5
        return min(1.0, round(result, 3))

    def apply(
        self,
        leads: list[dict[str, Any]],
        query: str | None = None,
        profile: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        tokens = self._tokens(query, profile)
        for lead in leads:
            lead["relevance"] = round(self.score(lead, query, profile), 3)
            lead["relevance_label"] = self.label(lead["relevance"])
        if not tokens:
            return leads
        filtered = [lead for lead in leads if lead["relevance"] >= self.min_relevance]
        filtered.sort(key=lambda lead: (lead["relevance"], lead.get("lead_score", 0)), reverse=True)
        return filtered
