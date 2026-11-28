import httpx
import pytest

from app.core.config import settings
from app.sources.google_news import GoogleNewsSource
from app.sources.openprocurement import OpenProcurementSource
from app.sources.registry import build_default_sources
from app.sources.weworkremotely import WeWorkRemotelySource


def text_client(text: str):
    return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=text)))


@pytest.mark.asyncio
async def test_weworkremotely_parses_rss_and_company():
    rss = """<?xml version="1.0"?><rss><channel>
    <item><title>Acme: Python developer</title><link>https://weworkremotely.com/remote-jobs/acme-python</link>
    <description>Need python developer</description><pubDate>Sat, 28 Nov 2026 20:00:42 +0000</pubDate>
    <category>Programming</category><region>USA Only</region></item>
    </channel></rss>"""
    client = text_client(rss)
    async with client:
        results = await WeWorkRemotelySource(client=client).search_active("python", limit=5)
    assert len(results) == 1
    assert results[0]["company"] == "Acme"
    assert results[0]["location"] == "USA Only"
    assert results[0]["url"] == "https://weworkremotely.com/remote-jobs/acme-python"


@pytest.mark.asyncio
async def test_google_news_maps_title_source_and_link():
    rss = """<?xml version="1.0"?><rss><channel>
    <item><title>Acme hiring python developers</title>
    <link>https://news.google.com/rss/articles/abc</link>
    <description>News about hiring</description><pubDate>Sat, 28 Nov 2026 20:00:42 GMT</pubDate>
    <source url="https://acme.test">Acme News</source></item>
    </channel></rss>"""
    client = text_client(rss)
    source = GoogleNewsSource(client=client)
    async with client:
        assert await source.search_active("python") == []
        results = await source.search_opportunity({"services": ["python"]}, limit=5)
    assert len(results) == 1
    assert results[0]["company"] == "Acme News"
    assert results[0]["observation"] == "Acme hiring python developers"
    assert results[0]["source_name"] == "google_news"


@pytest.mark.asyncio
async def test_openprocurement_maps_tender_details():
    list_payload = {"data": [{"id": "tender-1"}, {"id": "tender-2"}]}
    details = {
        "tender-1": {
            "id": "tender-1", "title": "Послуги з ремонту", "description": "Ремонт офісу",
            "dateModified": "2026-11-28T10:00:00+00:00", "value": {"amount": 15000, "currency": "UAH"},
            "procuringEntity": {"name": "ТОВ Акцент"}, "items": [],
        },
        "tender-2": {
            "id": "tender-2", "title": "Цемент", "description": "Поставка цементу",
            "dateModified": "2026-11-28T11:00:00+00:00", "value": {"amount": 5000, "currency": "UAH"},
            "procuringEntity": {"name": "КП Водоканал"}, "items": [],
        },
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/tenders"):
            return httpx.Response(200, json=list_payload)
        tender_id = request.url.path.rsplit("/", 1)[-1]
        return httpx.Response(200, json={"data": details[tender_id]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    source = OpenProcurementSource(client=client)
    async with client:
        active = await source.search_active("ремонт", limit=5)
        opportunity = await source.search_opportunity({}, limit=5)
    assert len(active) == 1
    assert active[0]["company"] == "ТОВ Акцент"
    assert active[0]["budget"] == "15000 UAH"
    assert len(opportunity) == 2


def test_registry_includes_eleven_free_sources_by_default(monkeypatch):
    for flag in ("enable_bing_rss", "enable_duckduckgo"):
        monkeypatch.setattr(settings, flag, False)
    for key in ("search_api_key", "freelancehunt_api_key"):
        monkeypatch.setattr(settings, key, "")
    names = [source.name for source in build_default_sources()]
    assert len(names) == 10
    assert {"weworkremotely", "google_news", "openprocurement"}.issubset(names)


def test_registry_flags_can_disable_new_sources(monkeypatch):
    monkeypatch.setattr(settings, "enable_remoteok", False)
    monkeypatch.setattr(settings, "enable_workingnomads", False)
    monkeypatch.setattr(settings, "enable_hackernews", False)
    monkeypatch.setattr(settings, "enable_remotive", False)
    monkeypatch.setattr(settings, "enable_jobicy", False)
    monkeypatch.setattr(settings, "enable_arbeitnow", False)
    monkeypatch.setattr(settings, "enable_himalayas", False)
    monkeypatch.setattr(settings, "enable_weworkremotely", False)
    monkeypatch.setattr(settings, "enable_google_news", False)
    monkeypatch.setattr(settings, "enable_openprocurement", False)
    assert build_default_sources() == []
