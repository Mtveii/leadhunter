import csv
import io
import json
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font

FORMULA_PREFIXES = ("=", "+", "-", "@")


def safe_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    if text.startswith(FORMULA_PREFIXES):
        return "'" + text
    return text


HEADERS = [
    "Lead ID", "Name", "Type", "Country", "Industry",
    "Source URL", "Evidence", "Publication Date",
    "Contact", "Contact Source", "Lead Score", "Confidence",
    "Relevance", "Score Explanation", "Status", "Next Action",
    "Relevance Score", "Intent", "Outreach Draft",
]


def lead_row(lead: dict[str, Any]) -> list[str]:
    evidence = lead.get("evidence") or {}
    contact = lead.get("contact") or {}
    score = lead.get("score") or {}
    return [
        safe_cell(lead.get("lead_id")),
        safe_cell(lead.get("normalized_name")),
        safe_cell(lead.get("lead_type")),
        safe_cell(lead.get("country")),
        safe_cell(lead.get("industry")),
        safe_cell(evidence.get("source_url")),
        safe_cell(str(evidence.get("evidence_text") or "")[:200]),
        safe_cell(evidence.get("published_at")),
        safe_cell(contact.get("contact_value")),
        safe_cell(contact.get("source_url")),
        safe_cell(lead.get("lead_score", score.get("total_score", 0))),
        safe_cell(lead.get("confidence", score.get("confidence", "low"))),
        safe_cell(lead.get("relevance_label") or ""),
        safe_cell(str(score.get("explanation") or lead.get("score_explanation") or "").replace("\n", " ")),
        safe_cell(lead.get("status")),
        safe_cell(lead.get("next_action")),
        safe_cell(lead.get("relevance", "")),
        safe_cell(lead.get("intent", "")),
        safe_cell(lead.get("outreach_draft", "")),
    ]


class ExportService:
    def export_csv(self, leads: list[dict[str, Any]]) -> str:
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerow(HEADERS)
        for lead in leads:
            writer.writerow(lead_row(lead))
        return output.getvalue()

    def export_xlsx(self, leads: list[dict[str, Any]], output_path: str = "/tmp/leads.xlsx") -> str:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Leads"
        sheet.append(HEADERS)
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for lead in leads:
            sheet.append(lead_row(lead))
        for column in sheet.columns:
            width = max(len(str(cell.value or "")) for cell in column)
            sheet.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 60)
        workbook.save(output_path)
        return output_path

    def export_json(self, leads: list[dict[str, Any]]) -> str:
        return json.dumps(leads, ensure_ascii=False, indent=2)
