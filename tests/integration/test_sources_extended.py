import httpx
import pytest

from app.core.config import settings
from app.sources.base import HttpSourceAdapter
from app.sources.bing_rss import BingRSSSource
from app.sources.duckduckgo import DuckDuckGoSource
from app.sources.freelancehunt import FreelancehuntSource
from app.sources.hackernews import HackerNewsSource
from app.sources.registry import build_default_sources
from app.sources.remoteok import RemoteOKSource
from app.sources.search_api import ManualImportSource, SearchAPIAdapter
from app.sources.upwork_search import UpworkSearchAdapter
from app.sources.workingnomads import WorkingNomadsSource


def text_client(text: str, capture: dict | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if capture is not None:
            capture["authorization"] = request.headers.get("Authorization")
            capture["params"] = dict(request.url.params)
        return httpx.Response(200, text=text, request=request)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def json_client(payload, capture: dict | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        if capture is not None:
            capture["authorization"] = request.headers.get("Authorization")
            capture["params"] = dict(request.url.params)
        return httpx.Response(200, json=payload, request=request)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_remoteok_opportunity_returns_companies():
    payload = [{
        "id": "1", "position": "Python developer", "company": "Acme",
        "url": "https://remoteok.com/remote-jobs/python-1",
        "description": "We build python tools", "tags": ["python"],
    }]
    client = json_client(payload)
    async with client:
        results = await RemoteOKSource(client=client).search_opportunity({"services": ["python"]}, limit=5)
    assert len(results) == 1
    assert results[0]["company"] == "Acme"
    assert "вакансию" in results[0]["observation"]
    assert results[0]["url"].startswith("https://remoteok.com/")


@pytest.mark.asyncio
async def test_workingnomads_opportunity_returns_companies():
    payload = [{
        "title": "Django developer", "company_name": "Beta",
        "url": "https://www.workingnomads.com/job/python/1/",
        "description": "Django company product", "tags": ["django"],
    }]
    client = json_client(payload)
    async with client:
        results = await WorkingNomadsSource(client=client).search_opportunity({"services": ["django"]}, limit=5)
    assert len(results) == 1
    assert results[0]["company"] == "Beta"
    assert results[0]["domain"] is None


@pytest.mark.asyncio
async def test_hackernews_opportunity_uses_profile_services():
    payload = {"hits": [{
        "objectID": "7", "author": "carol",
        "comment_text": "<p>We are hiring a python engineer to join our company and build automation. Long term remote work.</p>",
        "created_at": "2026-11-28T10:00:00Z",
    }]}
    capture = {}
    client = json_client(payload, capture)
    async with client:
        results = await HackerNewsSource(client=client).search_opportunity(
            {"services": ["python"], "target_industries": ["IT"]}, limit=5
        )
    assert len(results) == 1
    assert results[0]["company"] == "HN:carol"
    assert capture["params"]["tags"] == "comment"


@pytest.mark.asyncio
async def test_bing_opportunity_maps_domain():
    xml = """<?xml version="1.0"?><rss><channel>
    <item><title>Acme needs python</title><link>https://acme.test/jobs/1</link>
    <description>Company needs python developer</description></item>
    </channel></rss>"""
    client = text_client(xml)
    async with client:
        results = await BingRSSSource(client=client).search_opportunity(
            {"services": ["python"], "target_industries": ["IT"]}, limit=5
        )
    assert len(results) == 1
    assert results[0]["domain"] == "acme.test"


@pytest.mark.asyncio
async def test_duckduckgo_active_decodes_redirect_and_filters_internal_links():
    html = """
    <div class="result">
      <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fjobs.example%2Fjob%2F1">Python job</a>
      <a class="result__snippet">We are hiring a python developer</a>
    </div>
    <div class="result">
      <a class="result__a" href="https://duckduckgo.com/internal">Internal result</a>
    </div>
    """
    client = text_client(html)
    async with client:
        results = await DuckDuckGoSource(client=client).search_active("python", limit=5)
    assert len(results) == 1
    assert results[0]["url"] == "https://jobs.example/job/1"
    assert results[0]["company"] == "jobs.example"


@pytest.mark.asyncio
async def test_duckduckgo_opportunity_maps_company_signal():
    html = """
    <div class="result">
      <a class="result__a" href="https://acme.test/about">Acme company needs python</a>
      <a class="result__snippet">Company needs python automation services</a>
    </div>
    """
    client = text_client(html)
    async with client:
        results = await DuckDuckGoSource(client=client).search_opportunity(
            {"services": ["python"], "target_industries": ["IT"]}, limit=5
        )
    assert len(results) == 1
    assert results[0]["company"] == "acme.test"
    assert results[0]["observation"]


@pytest.mark.asyncio
async def test_duckduckgo_returns_empty_on_antibot_page():
    client = text_client("<html><body>Anti-bot challenge</body></html>")
    async with client:
        results = await DuckDuckGoSource(client=client).search_active("python", limit=5)
    assert results == []


@pytest.mark.asyncio
async def test_freelancehunt_without_key_returns_empty():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(settings, "freelancehunt_api_key", "")
    try:
        assert await FreelancehuntSource().search_active("python") == []
        assert await FreelancehuntSource().search_opportunity({}) == []
    finally:
        monkeypatch.undo()


@pytest.mark.asyncio
async def test_freelancehunt_uses_bearer_token_and_maps_project():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(settings, "freelancehunt_api_key", "secret-token")
    payload = {"data": [{
        "id": 1,
        "attributes": {
            "name": "Python project", "description": "Need python developer",
            "url": "https://freelancehunt.com/project/1", "created_at": "2026-11-28",
            "budget": {"amount": 500}, "offers_count": 3,
        },
    }]}
    capture = {}
    client = json_client(payload, capture)
    try:
        async with client:
            results = await FreelancehuntSource(client=client).search_active("python", limit=5)
    finally:
        monkeypatch.undo()
    assert len(results) == 1
    assert capture["authorization"] == "Bearer secret-token"
    assert results[0]["budget"] == "500"
    assert results[0]["competition"] == 3


@pytest.mark.asyncio
async def test_search_api_with_key_maps_google_results():
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(settings, "search_api_key", "key")
    monkeypatch.setattr(settings, "search_engine_id", "cx")
    payload = {"items": [{
        "title": "Python job", "link": "https://jobs.example/1", "snippet": "Hiring python developer",
    }]}
    capture = {}
    client = json_client(payload, capture)
    try:
        async with client:
            active = await SearchAPIAdapter(client=client).search_active("python", region="UA", limit=5)
            opportunity = await SearchAPIAdapter(client=client).search_opportunity(
                {"services": ["python"], "target_industries": ["IT"]}, limit=5
            )
    finally:
        monkeypatch.undo()
    assert len(active) == 1
    assert active[0]["url"] == "https://jobs.example/1"
    assert active[0]["location"] == "UA"
    assert len(opportunity) == 1
    assert capture["params"]["key"] == "key"
    assert capture["params"]["cx"] == "cx"


@pytest.mark.asyncio
async def test_manual_import_and_upwork_never_fabricate():
    assert await ManualImportSource().search_active("python") == []
    assert await ManualImportSource().search_opportunity({}) == []
    assert await UpworkSearchAdapter().search_active("python") == []
    assert await UpworkSearchAdapter().search_opportunity({}) == []


@pytest.mark.asyncio
async def test_http_adapter_raises_on_bad_status_and_exposes_helpers():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/bad":
            return httpx.Response(500, text="error", request=request)
        return httpx.Response(200, text='{"ok": true}', request=request)

    class Adapter(HttpSourceAdapter):
        name = "test"

        async def search_active(self, query, region=None, **kwargs):
            return []

        async def search_opportunity(self, profile, region=None, **kwargs):
            return []

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = Adapter(client=client)
    async with client:
        assert await adapter._get_json("https://example.test/good") == {"ok": True}
        assert await adapter._get_text("https://example.test/good") == '{"ok": true}'
        with pytest.raises(httpx.HTTPStatusError):
            await adapter._get("https://example.test/bad")


def test_registry_respects_enabled_flags(monkeypatch):
    monkeypatch.setattr(settings, "enable_remoteok", False)
    monkeypatch.setattr(settings, "enable_workingnomads", False)
    monkeypatch.setattr(settings, "enable_hackernews", True)
    monkeypatch.setattr(settings, "enable_remotive", False)
    monkeypatch.setattr(settings, "enable_jobicy", False)
    monkeypatch.setattr(settings, "enable_arbeitnow", False)
    monkeypatch.setattr(settings, "enable_himalayas", False)
    monkeypatch.setattr(settings, "enable_weworkremotely", False)
    monkeypatch.setattr(settings, "enable_google_news", False)
    monkeypatch.setattr(settings, "enable_openprocurement", False)
    monkeypatch.setattr(settings, "enable_bing_rss", True)
    monkeypatch.setattr(settings, "enable_duckduckgo", True)
    monkeypatch.setattr(settings, "search_api_key", "")
    monkeypatch.setattr(settings, "freelancehunt_api_key", "")
    assert [source.name for source in build_default_sources()] == ["hackernews", "bing_rss", "duckduckgo"]


def test_registry_includes_keyed_sources_when_configured(monkeypatch):
    monkeypatch.setattr(settings, "enable_remoteok", True)
    monkeypatch.setattr(settings, "enable_workingnomads", True)
    monkeypatch.setattr(settings, "enable_hackernews", True)
    monkeypatch.setattr(settings, "enable_bing_rss", False)
    monkeypatch.setattr(settings, "enable_duckduckgo", False)
    monkeypatch.setattr(settings, "search_api_key", "key")
    monkeypatch.setattr(settings, "search_engine_id", "cx")
    monkeypatch.setattr(settings, "freelancehunt_api_key", "token")
    names = [source.name for source in build_default_sources()]
    assert "search_api" in names
    assert "freelancehunt" in names
