
from app.core.config import settings
from app.sources.arbeitnow import ArbeitnowSource
from app.sources.base import SourceAdapter
from app.sources.bing_rss import BingRSSSource
from app.sources.duckduckgo import DuckDuckGoSource
from app.sources.freelancehunt import FreelancehuntSource
from app.sources.google_news import GoogleNewsSource
from app.sources.hackernews import HackerNewsSource
from app.sources.himalayas import HimalayasSource
from app.sources.jobicy import JobicySource
from app.sources.openprocurement import OpenProcurementSource
from app.sources.remoteok import RemoteOKSource
from app.sources.remotive import RemotiveSource
from app.sources.search_api import SearchAPIAdapter
from app.sources.upwork_search import UpworkSearchAdapter
from app.sources.weworkremotely import WeWorkRemotelySource
from app.sources.workingnomads import WorkingNomadsSource


def build_default_sources(client=None) -> list[SourceAdapter]:
    sources: list[SourceAdapter] = []
    if settings.enable_remoteok:
        sources.append(RemoteOKSource(client=client, timeout=settings.request_timeout))
    if settings.enable_workingnomads:
        sources.append(WorkingNomadsSource(client=client, timeout=settings.request_timeout))
    if settings.enable_hackernews:
        sources.append(HackerNewsSource(client=client, timeout=settings.request_timeout))
    if settings.enable_remotive:
        sources.append(RemotiveSource(client=client, timeout=settings.request_timeout))
    if settings.enable_jobicy:
        sources.append(JobicySource(client=client, timeout=settings.request_timeout))
    if settings.enable_arbeitnow:
        sources.append(ArbeitnowSource(client=client, timeout=settings.request_timeout))
    if settings.enable_himalayas:
        sources.append(HimalayasSource(client=client, timeout=settings.request_timeout))
    if settings.enable_weworkremotely:
        sources.append(WeWorkRemotelySource(client=client, timeout=settings.request_timeout))
    if settings.enable_google_news:
        sources.append(GoogleNewsSource(client=client, timeout=settings.request_timeout))
    if settings.enable_openprocurement:
        sources.append(OpenProcurementSource(client=client, timeout=settings.request_timeout))
    if settings.enable_bing_rss:
        sources.append(BingRSSSource(client=client, timeout=settings.request_timeout))
    if settings.enable_duckduckgo:
        sources.append(DuckDuckGoSource(client=client, timeout=settings.request_timeout))
    if SearchAPIAdapter(client=client, timeout=settings.request_timeout).configured:
        sources.append(SearchAPIAdapter(client=client, timeout=settings.request_timeout))
    if FreelancehuntSource(client=client, timeout=settings.request_timeout).configured:
        sources.append(FreelancehuntSource(client=client, timeout=settings.request_timeout))
    return sources


__all__ = [
    "ArbeitnowSource",
    "BingRSSSource",
    "DuckDuckGoSource",
    "FreelancehuntSource",
    "GoogleNewsSource",
    "HackerNewsSource",
    "HimalayasSource",
    "JobicySource",
    "OpenProcurementSource",
    "RemoteOKSource",
    "RemotiveSource",
    "SearchAPIAdapter",
    "SourceAdapter",
    "UpworkSearchAdapter",
    "WeWorkRemotelySource",
    "WorkingNomadsSource",
    "build_default_sources",
]
