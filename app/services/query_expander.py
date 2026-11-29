import re

REPLACEMENTS = [
    ("telegram-бот", ["telegram bot", "телеграм бот"]),
    ("телеграм-бот", ["telegram bot", "telegram-бот"]),
    ("бот", ["bot", "telegram bot"]),
    ("сайт", ["website", "веб-сайт"]),
    ("веб-сайт", ["website", "сайт"]),
    ("автоматизация", ["automation"]),
    ("разработчик", ["developer", "engineer"]),
    ("веб", ["web"]),
]


def expand_query(query: str, max_variants: int = 3) -> list[str]:
    text = (query or "").strip()
    if not text or max_variants <= 1:
        return [text]
    variants = [text]
    seen = {text.lower()}
    for source, replacements in REPLACEMENTS:
        if not re.search(rf"\b{re.escape(source)}\b", text, re.IGNORECASE):
            continue
        for replacement in replacements:
            candidate = re.sub(rf"\b{re.escape(source)}\b", replacement, text, flags=re.IGNORECASE)
            if candidate.lower() in seen:
                continue
            seen.add(candidate.lower())
            variants.append(candidate)
            if len(variants) >= max_variants:
                return variants
    if len(text.split()) < 3:
        return variants
    for token in re.findall(r"[\w-]+", text.lower()):
        if len(token) <= 3 or token == text.lower() or token in seen:
            continue
        seen.add(token)
        variants.append(token)
        if len(variants) >= max_variants:
            break
    return variants
