import hashlib
import html as html_module
import ipaddress
import re
from typing import Any
from urllib.parse import unquote, urlparse, urlunparse

from bs4 import BeautifulSoup

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def strip_html(value: Any) -> str:
    if not value:
        return ""
    text = BeautifulSoup(str(value), "html.parser").get_text(" ", strip=True)
    return _WS_RE.sub(" ", html_module.unescape(text)).strip()


def clean_text(value: Any, limit: int = 2000) -> str:
    return strip_html(value)[:limit]


def normalize_url(url: str | None) -> str:
    if not url:
        return ""
    url = html_module.unescape(url.strip())
    if url.startswith("//"):
        url = "https:" + url
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        match = re.search(r"https?://[^\s&]+", unquote(url))
        if not match:
            return ""
        url = match.group(0)
        parsed = urlparse(url)
    path = parsed.path.rstrip("/")
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, parsed.params, parsed.query, ""))


def is_public_http_url(url: str | None) -> bool:
    parsed = urlparse(normalize_url(url))
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return False
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith((".localhost", ".local")):
        return False
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (address.is_private or address.is_loopback or address.is_link_local or address.is_multicast or address.is_reserved)


def domain_from_url(url: str | None) -> str | None:
    host = urlparse(normalize_url(url)).hostname
    if not host:
        return None
    return host.removeprefix("www.")


def make_lead_id(source: str, url: str | None, fallback: str | None = None) -> str:
    raw = f"{source}:{normalize_url(url) or fallback or ''}"
    return f"{source[:8]}-{hashlib.sha1(raw.encode('utf-8')).hexdigest()[:20]}"


def parse_budget(value: Any) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace("\u20ac", " EUR").replace("$", " USD").replace("\u20b4", " UAH")
    match = re.search(r"(\d[\d\s,\.]*)\s*(k|thousand|тыс)?\s*(USD|EUR|UAH|RUB)?", text, re.IGNORECASE)
    if not match:
        return None
    number = match.group(1).replace(" ", "").replace(",", ".")
    try:
        amount = float(number)
    except ValueError:
        return None
    if match.group(2):
        amount *= 1000
    return amount


def format_budget(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return f"{int(value)}"
    return clean_text(str(value), 64) or None


def matches_query(query: str, text: str) -> bool:
    if not query:
        return True
    haystack = text.lower()
    stopwords = {
        "для", "под", "ищу", "нужен", "нужна", "нужно", "поиск",
        "за", "на", "в", "и", "а", "with", "for", "the", "a", "an", "to",
    }
    synonyms = {
        "телеграм": {"telegram", "телеграм", "tg"},
        "telegram": {"telegram", "телеграм", "tg"},
        "бот": {"bot", "бот", "робот", "robot"},
        "бота": {"bot", "бот", "робот", "robot"},
        "разработчик": {"developer", "разработчик", "engineer", "инженер"},
        "developer": {"developer", "разработчик", "engineer", "инженер"},
        "сайт": {"site", "сайт", "website", "веб-сайт", "веб"},
        "website": {"site", "сайт", "website", "веб-сайт", "веб"},
        "автоматизация": {"automation", "автоматизация", "автомат"},
        "automation": {"automation", "автоматизация", "автомат"},
    }
    raw_tokens = [t for t in re.findall(r"[\w\-]+", query.lower()) if len(t) > 2]
    tokens = [token for token in raw_tokens if token not in stopwords]
    tokens = list(dict.fromkeys(tokens))
    if not tokens:
        return True
    matched = 0
    for token in tokens:
        variants = synonyms.get(token, {token})
        if any(re.search(rf"\b{re.escape(variant)}\b", haystack, re.IGNORECASE) for variant in variants):
            matched += 1
    required = 1 if len(tokens) == 1 else max(2, (len(tokens) + 1) // 2)
    return matched >= required
