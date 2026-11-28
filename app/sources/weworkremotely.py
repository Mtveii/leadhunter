import xml.etree.ElementTree as ET

from app.core.utils import clean_text
from app.sources.job_board import JobBoardSource


class WeWorkRemotelySource(JobBoardSource):
    name = "weworkremotely"
    api_url = "https://weworkremotely.com/remote-jobs.rss"

    async def _fetch_items(self) -> list[dict]:
        text = await self._get_text(self.api_url)
        root = ET.fromstring(text)
        items = []
        for node in root.findall(".//item"):
            items.append({
                "title": node.findtext("title"),
                "url": node.findtext("link") or node.findtext("guid"),
                "description": node.findtext("description"),
                "date": node.findtext("pubDate"),
                "category": node.findtext("category"),
                "location": node.findtext("region"),
            })
        return items

    def _normalize(self, item: dict) -> dict:
        title = clean_text(item.get("title"), 200)
        company = title.split(":", 1)[0].strip() if ":" in title else None
        return {
            "title": title,
            "company": company or None,
            "url": item.get("url"),
            "description": clean_text(item.get("description"), 4000),
            "date": clean_text(item.get("date"), 60) or None,
            "budget": None,
            "contact_type": "form",
            "apply_url": item.get("url"),
            "category": clean_text(item.get("category"), 64) or None,
            "location": clean_text(item.get("location"), 128) or None,
            "tags": "",
        }
