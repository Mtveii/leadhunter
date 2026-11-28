from typing import Any


class LLMProvider:
    async def extract_from_text(self, text: str, schema: dict[str, Any]) -> dict[str, Any]:
        # Abstraction; real integration uses configurable provider
        return {"extracted": False, "data": {}, "raw_text_snippet": text[:200]}

    async def generate_summary(self, lead: dict[str, Any]) -> str:
        return f"Потенциальная возможность: {lead.get('normalized_name', 'неизвестно')}. Проверка источника необходима."
