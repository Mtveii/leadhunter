import re
from typing import Any

OFFER_PATTERNS = [
    r"\bищу (?:заказ|заказы|проект|работу|подработку)\b",
    r"\bпредлагаю (?:услуги|свои услуги)\b",
    r"\bopen to work\b",
    r"\bopen to (?:freelance|contract|remote|work|offers)\b",
    r"\bavailable for (?:hire|work|freelance)\b",
    r"\bhire me\b",
    r"\blooking for a (?:job|position|role)\b",
    r"\b(?:i(?:'|’)?m|i am)\s+(?:a\s+)?(?:freelance(?:r)?|contractor)\b",
    r"\b(?:freelance|contract)\s+(?:offers|work|developer|engineer|designer)\b",
    r"\b(?:resume|résumé|cv)\b",
    r"\bwilling to relocate\b",
    r"\b(?:resume|portfolio|freelancer profile)\b",
    r"\bshow hn\b",
    r"\bi(?:'|’)?ve been (?:running|building|working on)\b",
    r"\bi (?:built|created|made|developed|launched)\b",
    r"\b(?:introducing|announcing|just launched|we launched)\b",
    r"\bmy (?:new )?(?:side )?project\b",
    r"\bi(?:'| a)m (?:a |the )?(?:freelancer|developer|designer)\b",
]

BUYING_PATTERNS = [
    r"\b(?:нужен|нужна|нужно|ищем|ищу)\s+(?:подрядчик|исполнитель|разработчик|дизайнер|специалист|команду)\b",
    r"\b(?:we|i) (?:are )?(?:looking for|need|hiring)\b",
    r"\b(?:hire|hiring|contract|freelance)\s+(?:a|an|the)?\s*(?:developer|designer|specialist|engineer|agency)\b",
    r"\b(?:тендер|закупка|запрос предложений|rfp|rfq)\b",
    r"\b(?:look(?:ing)? for a|need a|searching for a)\s+\w+\s+(?:developer|designer|bot|site|website|automation)\b",
    r"\b(?:вакансия|требуется|ищем на работу)\b",
    r"\bjob (?:post|opening|description)\b",
]


def classify_intent(lead: dict[str, Any]) -> str:
    evidence = lead.get("evidence") or {}
    text = " ".join(
        str(part) for part in (
            lead.get("normalized_name"),
            lead.get("description"),
            evidence.get("evidence_text"),
        ) if part
    ).lower()
    if any(re.search(pattern, text) for pattern in OFFER_PATTERNS):
        return "offer"
    if any(re.search(pattern, text) for pattern in BUYING_PATTERNS):
        return "buying"
    return "neutral"
