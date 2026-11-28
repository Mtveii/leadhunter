import httpx
import pytest

from app.sources.arbeitnow import ArbeitnowSource
from app.sources.himalayas import HimalayasSource
from app.sources.jobicy import JobicySource
from app.sources.remotive import RemotiveSource


def json_client(payload):
    return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload)))


@pytest.mark.asyncio
async def test_remotive_maps_jobs_and_opportunities():
    payload = {"jobs": [{
        "id": 1,
        "title": "Python developer",
        "company_name": "Acme",
        "url": "https://remotive.com/remote-jobs/python-1",
        "description": "<p>Need python developer</p>",
        "publication_date": "2026-11-28",
        "category": "Development",
        "tags": ["python"],
        "candidate_required_location": "Europe",
        "salary": "50000 USD",
    }]}
    client = json_client(payload)
    async with client:
        active = await RemotiveSource(client=client).search_active("python", limit=5)
        opportunity = await RemotiveSource(client=client).search_opportunity({"services": ["python"]}, limit=5)
    assert len(active) == 1
    assert active[0]["description"] == "Need python developer"
    assert active[0]["budget"] == "50000 USD"
    assert len(opportunity) == 1
    assert opportunity[0]["company"] == "Acme"


@pytest.mark.asyncio
async def test_jobicy_maps_jobs():
    payload = {"jobs": [{
        "id": 1,
        "jobTitle": "Django developer",
        "companyName": "Beta",
        "url": "https://jobicy.com/jobs/1",
        "jobExcerpt": "Django job at Beta",
        "pubDate": "2026-11-28T10:00:00+00:00",
        "jobIndustry": ["Development"],
        "jobGeo": "EU",
        "salaryMin": 1000,
        "salaryMax": 2000,
        "salaryCurrency": "EUR",
    }]}
    client = json_client(payload)
    async with client:
        results = await JobicySource(client=client).search_active("django", limit=5)
    assert len(results) == 1
    assert results[0]["budget"] == "1000–2000 EUR"
    assert results[0]["location"] == "EU"


@pytest.mark.asyncio
async def test_arbeitnow_maps_epoch_date_and_skips_unrelated():
    payload = {"data": [{
        "title": "Python engineer",
        "company_name": "Gamma",
        "url": "https://www.arbeitnow.com/jobs/gamma-1",
        "description": "<p>Python work</p>",
        "created_at": 1795800000,
        "tags": ["python"],
        "location": "Berlin",
    }, {
        "title": "Unrelated job",
        "company_name": "Delta",
        "url": "https://www.arbeitnow.com/jobs/delta-1",
        "description": "Sales",
        "created_at": 1795800000,
        "tags": [],
    }]}
    client = json_client(payload)
    async with client:
        results = await ArbeitnowSource(client=client).search_active("python", limit=5)
    assert len(results) == 1
    assert results[0]["company"] == "Gamma"
    assert results[0]["date"].startswith("2026-")


@pytest.mark.asyncio
async def test_himalayas_maps_company_and_salary():
    payload = {"jobs": [{
        "title": "Python developer",
        "companyName": "Delta",
        "guid": "https://himalayas.app/companies/delta/jobs/python",
        "applicationLink": "https://himalayas.app/companies/delta/jobs/python?utm=api",
        "excerpt": "Python developer at Delta",
        "pubDate": 1795800000,
        "minSalary": 1000,
        "maxSalary": 2000,
        "currency": "USD",
        "seniority": ["Mid"],
        "locationRestrictions": ["Remote"],
    }]}
    client = json_client(payload)
    async with client:
        active = await HimalayasSource(client=client).search_active("python", limit=5)
        opportunity = await HimalayasSource(client=client).search_opportunity({"services": ["python"]}, limit=5)
    assert len(active) == 1
    assert active[0]["budget"] == "1000–2000 USD"
    assert active[0]["category"] == "Mid"
    assert len(opportunity) == 1
    assert opportunity[0]["company"] == "Delta"


@pytest.mark.asyncio
async def test_job_board_opportunity_respects_services():
    payload = {"data": [{
        "title": "Python developer",
        "company_name": "Acme",
        "url": "https://www.arbeitnow.com/jobs/acme-1",
        "description": "Python work",
    }, {
        "title": "Sales manager",
        "company_name": "Other",
        "url": "https://www.arbeitnow.com/jobs/other-1",
        "description": "Sales work",
    }]}
    client = json_client(payload)
    async with client:
        results = await ArbeitnowSource(client=client).search_opportunity({"services": ["python"]}, limit=5)
    assert len(results) == 1
    assert results[0]["company"] == "Acme"
