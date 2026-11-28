import asyncio
from typing import Any

from app.core.utils import clean_text, make_lead_id, matches_query
from app.sources.base import HttpSourceAdapter


class OpenProcurementSource(HttpSourceAdapter):
    name = "openprocurement"
    list_url = "https://api.openprocurement.org/api/0/tenders"
    public_url = "https://api.openprocurement.org/api/0/tenders/{}"

    async def _tenders(self, limit: int) -> list[dict[str, Any]]:
        payload = await self._get_json(self.list_url, params={"limit": 50, "descending": 1})
        ids = [item.get("id") for item in payload.get("data", []) if isinstance(item, dict) and item.get("id")]
        ids = ids[: min(max(limit, 1), 20)]
        responses = await asyncio.gather(
            *[self._get_json(self.public_url.format(tender_id)) for tender_id in ids],
            return_exceptions=True,
        )
        details = []
        for response in responses:
            if isinstance(response, dict) and isinstance(response.get("data"), dict):
                details.append(response["data"])
        return details

    @staticmethod
    def _text(item: dict[str, Any]) -> str:
        description = item.get("description") or ""
        items = item.get("items") or []
        extra = " ".join(str(part.get("description") or part.get("classification", {}).get("description") or "") for part in items if isinstance(part, dict))
        return f"{item.get('title') or ''} {description} {extra}"

    async def search_active(self, query: str, region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        results: list[dict[str, Any]] = []
        for tender in await self._tenders(limit):
            text = self._text(tender)
            if not matches_query(query, text):
                continue
            tender_id = tender.get("id")
            if not tender_id:
                continue
            url = self.public_url.format(tender_id)
            value = tender.get("value") or {}
            amount = value.get("amount")
            currency = value.get("currency") or "UAH"
            buyer = (tender.get("procuringEntity") or {}).get("name")
            results.append({
                "lead_id": make_lead_id(self.name, url),
                "title": clean_text(tender.get("title"), 200) or tender_id,
                "company": clean_text(buyer, 200) if buyer else None,
                "url": url,
                "description": clean_text(text, 1500),
                "date": clean_text(tender.get("dateModified") or tender.get("date"), 60) or None,
                "verified_url": True,
                "budget": f"{amount} {currency}" if amount else None,
                "competition": None,
                "contact_type": "unknown",
                "contact_value": "",
                "category": clean_text(tender.get("mainProcurementCategory"), 64) or None,
                "location": region or "UA",
            })
            if len(results) >= limit:
                break
        return results

    async def search_opportunity(self, profile: dict[str, Any], region: str | None = None, **kwargs) -> list[dict[str, Any]]:
        limit = int(kwargs.get("limit", 30))
        services = " ".join(profile.get("services") or [])
        results: list[dict[str, Any]] = []
        for tender in await self._tenders(limit):
            text = self._text(tender)
            if services and not matches_query(services, text):
                continue
            tender_id = tender.get("id")
            if not tender_id:
                continue
            url = self.public_url.format(tender_id)
            buyer = (tender.get("procuringEntity") or {}).get("name")
            value = tender.get("value") or {}
            amount = value.get("amount")
            currency = value.get("currency") or "UAH"
            results.append({
                "lead_id": make_lead_id(self.name + "-opp", url),
                "company": clean_text(buyer, 200) if buyer else None,
                "domain": None,
                "url": url,
                "observation": f"Замовник {buyer or 'не вказаний'} оголосив закупівлю «{tender.get('title') or tender_id}».",
                "opportunity_description": clean_text(text, 300),
                "country": region or "UA",
                "contact_type": "unknown",
                "contact": "",
                "budget": f"{amount} {currency}" if amount else None,
            })
            if len(results) >= limit:
                break
        return results
