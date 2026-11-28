import re
from typing import Any


class RelevanceReranker:
    def __init__(self, min_relevance: float = 0.2):
        self.min_relevance = min_relevance

    @staticmethod
    def _tokens(query: str | None, profile: dict[str, Any] | None) -> list[str]:
        parts = [query or ""]
        for key in ("services", "target_industries"):
            values = (profile or {}).get(key) or []
            parts.extend(str(value) for value in values)
        tokens: list[str] = []
        for part in parts:
            for token in re.findall(r"[\w-]+", part.lower()):
                if len(token) > 3 and token not in tokens:
                    tokens.append(token)
        return tokens

    def score(self, lead: dict[str, Any], query: str | None = None, profile: dict[str, Any] | None = None) -> float:
        tokens = self._tokens(query, profile)
        if not tokens:
            return 0.5
        evidence = lead.get("evidence") or {}
        text = " ".join(str(part) for part in (
            lead.get("normalized_name"),
            lead.get("description"),
            evidence.get("evidence_text"),
            lead.get("industry"),
        ) if part).lower()
        matched = sum(1 for token in tokens if re.search(rf"\b{re.escape(token)}\b", text))
        result = matched / len(tokens)
        if lead.get("lead_type") == "explicit_demand":
            result += 0.1
        if evidence.get("verification_status") == "verified":
            result += 0.05
        return min(1.0, result)

    def apply(
        self,
        leads: list[dict[str, Any]],
        query: str | None = None,
        profile: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        tokens = self._tokens(query, profile)
        for lead in leads:
            lead["relevance"] = round(self.score(lead, query, profile), 3)
        if not tokens:
            return leads
        filtered = [
            lead for lead in leads
            if lead["relevance"] >= self.min_relevance or (lead.get("evidence") or {}).get("verification_status") == "verified"
        ]
        filtered.sort(key=lambda lead: (lead["relevance"], lead.get("lead_score", 0)), reverse=True)
        return filtered
