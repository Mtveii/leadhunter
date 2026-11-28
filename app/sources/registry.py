
from app.core.config import settings
from app.sources.base import SourceAdapter
from app.sources.bing_rss import BingRSSSource
from app.sources.duckduckgo import DuckDuckGoSource
from app.sources.freelancehunt import FreelancehuntSource
from app.sources.hackernews import HackerNewsSource
from app.sources.remoteok import RemoteOKSource
from app.sources.search_api import SearchAPIAdapter
from app.sources.upwork_search import UpworkSearchAdapter
from app.sources.workingnomads import WorkingNomadsSource


def build_default_sources(client=None) -> list[SourceAdapter]:
    sources: list[SourceAdapter] = []
    if settings.enable_remoteok:
        sources.append(RemoteOKSource(client=client, timeout=settings.request_timeout))
    if settings.enable_workingnomads:
        sources.append(WorkingNomadsSource(client=client, timeout=settings.request_timeout))
    if settings.enable_hackernews:
        sources.append(HackerNewsSource(client=client, timeout=settings.request_timeout))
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
    "BingRSSSource",
    "DuckDuckGoSource",
    "FreelancehuntSource",
    "HackerNewsSource",
    "RemoteOKSource",
    "SearchAPIAdapter",
    "SourceAdapter",
    "UpworkSearchAdapter",
    "WorkingNomadsSource",
    "build_default_sources",
]
