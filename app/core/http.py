import asyncio
import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from app.core.utils import is_public_http_url

TEST_SUFFIXES = (".test", ".example", ".invalid", ".localhost")


async def is_safe_url(url: str) -> bool:
    if not is_public_http_url(url):
        return False
    host = urlparse(url).hostname
    if not host:
        return False
    if host.endswith(TEST_SUFFIXES):
        return True
    try:
        infos = await asyncio.to_thread(socket.getaddrinfo, host, None)
    except (socket.gaierror, OSError):
        return False
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if address.is_private or address.is_loopback or address.is_link_local or address.is_reserved or address.is_multicast:
            return False
    return True


async def fetch_public(
    url: str,
    client: httpx.AsyncClient | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 10.0,
    max_redirects: int = 5,
) -> httpx.Response | None:
    current = url
    for _ in range(max_redirects + 1):
        if not await is_safe_url(current):
            return None
        try:
            if client is not None:
                response = await client.get(current, headers=headers, follow_redirects=False)
            else:
                async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers=headers) as session:
                    response = await session.get(current)
        except (httpx.HTTPError, ValueError):
            return None
        location = response.headers.get("location")
        if response.status_code in (301, 302, 303, 307, 308) and location:
            current = str(httpx.URL(current).join(location))
            continue
        return response
    return None
