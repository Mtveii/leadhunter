import logging
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


class OutreachDraftService:
    def __init__(self, client: Any = None, model: str | None = None):
        self._client = client
        self.model = model or settings.gemini_model

    def _get_client(self) -> Any | None:
        if self._client is None and settings.gemini_api_key:
            try:
                from google import genai

                self._client = genai.Client(api_key=settings.gemini_api_key)
            except Exception:
                logger.warning("Не удалось создать Gemini-клиент", exc_info=True)
        return self._client

    @staticmethod
    def template(lead: dict[str, Any]) -> str:
        evidence_text = (lead.get("evidence") or {}).get("evidence_text", "")
        source_url = (lead.get("evidence") or {}).get("source_url", "unknown")
        return (
            f"Здравствуйте! Видел публикацию ({source_url}). "
            f"Наблюдаю: {evidence_text[:200]}. "
            f"Можем предложить конкретное улучшение — актуально для проверки?"
        )

    async def draft(self, lead: dict[str, Any], services: list[str] | None = None) -> str:
        template = self.template(lead)
        client = self._get_client()
        if client is None:
            return template
        evidence = lead.get("evidence") or {}
        prompt = (
            "Напиши короткое вежливое сообщение на русском (до 300 символов) для B2B-продаж.\n"
            "Используй ТОЛЬКО приведённые факты. Не выдумывай имена, компании, контакты и бюджет.\n"
            f"Мои услуги: {', '.join(services or []) or 'не указаны'}.\n"
            f"Публикация: {str(evidence.get('evidence_text') or '')[:600]}\n"
            f"Источник: {evidence.get('source_url') or 'неизвестен'}\n"
            "Верни только текст сообщения, без пояснений."
        )
        try:
            response = await client.aio.models.generate_content(model=self.model, contents=prompt)
            text = (response.text or "").strip()
        except Exception:
            logger.warning("Gemini не ответил, используется шаблон", exc_info=True)
            return template
        return text[:500] if text else template
