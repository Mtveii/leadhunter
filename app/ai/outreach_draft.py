from typing import Any

from app.ai.provider import LLMProvider


class OutreachDraftService:
    def __init__(self, provider: LLMProvider = None):
        self.provider = provider or LLMProvider()

    async def draft(self, lead: dict[str, Any]) -> str:
        # Only drafts from confirmed facts; never invent research
        evidence_text = (lead.get("evidence", {}) or {}).get("evidence_text", "")
        source_url = (lead.get("evidence", {}) or {}).get("source_url", "unknown")
        return (
            f"Здравствуйте! Видел публикацию ({source_url}). "
            f"Наблюдаю: {evidence_text[:200]}. "
            f"Можем предложить конкретное улучшение — актуально для проверки?"
        )
