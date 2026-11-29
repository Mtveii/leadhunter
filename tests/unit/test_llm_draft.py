import pytest

from app.ai.outreach_draft import OutreachDraftService
from app.core.config import settings

LEAD = {
    "normalized_name": "Need Telegram bot",
    "evidence": {
        "source_url": "https://example.test/job/1",
        "evidence_text": "Ищем разработчика Telegram-бота для записи клиентов",
    },
}


class FakeModels:
    def __init__(self, text=None, error=None):
        self.text = text
        self.error = error
        self.calls = []

    async def generate_content(self, model, contents):
        self.calls.append({"model": model, "contents": contents})
        if self.error:
            raise self.error
        return type("Response", (), {"text": self.text})()


class FakeAio:
    def __init__(self, models):
        self.models = models


class FakeClient:
    def __init__(self, text=None, error=None):
        self.models = FakeModels(text, error)
        self.aio = FakeAio(self.models)


@pytest.mark.asyncio
async def test_draft_uses_template_without_key(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    draft = await OutreachDraftService().draft(LEAD, ["Telegram-бот"])
    assert "https://example.test/job/1" in draft


@pytest.mark.asyncio
async def test_draft_uses_gemini_when_available(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "gemini_model", "gemini-3.5-flash")
    client = FakeClient(text="  Здравствуйте! Можем помочь с записью клиентов.  ")
    result = await OutreachDraftService(client=client).draft(LEAD, ["Telegram-бот"])
    assert result == "Здравствуйте! Можем помочь с записью клиентов."
    assert client.models.calls[0]["model"] == "gemini-3.5-flash"
    assert "Telegram-бот" in client.models.calls[0]["contents"]


@pytest.mark.asyncio
async def test_draft_falls_back_on_api_error(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    client = FakeClient(error=RuntimeError("quota exceeded"))
    result = await OutreachDraftService(client=client).draft(LEAD)
    assert "Ищем разработчика" in result
