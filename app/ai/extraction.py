
from app.ai.provider import LLMProvider


class ExtractionService:
    def __init__(self, provider: LLMProvider = None):
        self.provider = provider or LLMProvider()

    async def classify_intent(self, text: str) -> str:
        result = await self.provider.extract_from_text(text, {"intent_type": "string"})
        extracted = (result.get("data") or {}).get("intent_type")
        if extracted in {"explicit_demand", "inferred_opportunity", "unverified"}:
            return extracted
        text_lower = text.lower()
        if "нужен" in text_lower or "ищем" in text_lower or "required" in text_lower:
            return "explicit_demand"
        return "unverified"
