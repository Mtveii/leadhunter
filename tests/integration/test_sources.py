import httpx
import pytest

from app.sources.bing_rss import BingRSSSource
from app.sources.hackernews import HackerNewsSource
from app.sources.remoteok import RemoteOKSource
from app.sources.search_api import SearchAPIAdapter
from app.sources.workingnomads import WorkingNomadsSource


def json_client(payload):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload, request=request)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_remoteok_maps_real_fields():
    payload = [{
        "id": "123",
        "position": "Python developer",
        "company": "Acme",
        "url": "https://remoteok.com/remote-jobs/python-developer-123",
        "description": "<p>Need Python developer</p>",
        "date": "2026-11-28T10:00:00+00:00",
        "tags": ["python"],
        "salary_min": 1000,
        "salary_max": 2000,
        "apply_url": "https://acme.example/apply",
    }]
    client = json_client(payload)
    async with client:
        results = await RemoteOKSource(client=client).search_active("python", limit=5)
    assert len(results) == 1
    item = results[0]
    assert item["url"].startswith("https://remoteok.com/")
    assert item["description"] == "Need Python developer"
    assert item["contact_value"] == "https://acme.example/apply"
    assert item["budget"] == "1000–2000 USD"


@pytest.mark.asyncio
async def test_workingnomads_maps_real_fields():
    payload = [{
        "title": "Django developer",
        "company_name": "Beta",
        "url": "https://www.workingnomads.com/job/python/1/",
        "description": "<p>Django job</p>",
        "pub_date": "2026-11-28",
        "category_name": "Development",
        "tags": ["django"],
    }]
    client = json_client(payload)
    async with client:
        results = await WorkingNomadsSource(client=client).search_active("django", limit=5)
    assert len(results) == 1
    assert results[0]["company"] == "Beta"
    assert results[0]["date"] == "2026-11-28"


@pytest.mark.asyncio
async def test_hackernews_filters_non_hiring_comments():
    payload = {"hits": [
        {"objectID": "1", "author": "alice", "comment_text": "<p>We are hiring a Python developer, remote. Write to us if interested in long term work with our small product team.</p>", "created_at": "2026-11-28T10:00:00Z"},
        {"objectID": "2", "author": "bob", "comment_text": "<p>This news article is about the weather and has nothing to do with work.</p>"},
    ]}
    client = json_client(payload)
    async with client:
        results = await HackerNewsSource(client=client).search_active("python", limit=5)
    assert len(results) == 1
    assert results[0]["url"] == "https://news.ycombinator.com/item?id=1"
    assert results[0]["contact_value"] == "https://news.ycombinator.com/user?id=alice"


@pytest.mark.asyncio
async def test_bing_rss_parses_items():
    xml = """<?xml version="1.0"?><rss><channel>
    <item><title>Python job remote</title><link>https://example.com/jobs/1</link>
    <description>Hiring python developer</description><pubDate>Fri, 27 Nov 2026 10:00:00 GMT</pubDate></item>
    </channel></rss>"""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=xml, request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    async with client:
        results = await BingRSSSource(client=client).search_active("python", limit=5)
    assert len(results) == 1
    assert results[0]["url"] == "https://example.com/jobs/1"


@pytest.mark.asyncio
async def test_search_api_without_key_returns_no_fake_leads():
    results = await SearchAPIAdapter().search_active("anything")
    assert results == []
