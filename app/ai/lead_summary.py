from typing import Any

from app.ai.provider import LLMProvider


class LeadSummaryService:
    def __init__(self, provider: LLMProvider = None):
        self.provider = provider or LLMProvider()

    async def summarize(self, lead: dict[str, Any]) -> str:
        summary = await self.provider.generate_summary(lead)
        evidence_text = str((lead.get("evidence", {}) or {}).get("evidence_text") or "")
        if evidence_text:
            summary += f" Подтверждено источником: {evidence_text[:150]}"
        return summary
