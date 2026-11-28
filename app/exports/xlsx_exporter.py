from typing import Any

from app.services.export_service import ExportService


class XLSXExporter:
    def __init__(self):
        self.service = ExportService()

    def export(self, leads: list[dict[str, Any]], output_path: str = "/tmp/leads.xlsx") -> str:
        return self.service.export_xlsx(leads, output_path)
