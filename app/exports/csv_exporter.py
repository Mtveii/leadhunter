from app.services.export_service import ExportService


class CSVExporter:
    def __init__(self):
        self.service = ExportService()

    def export(self, leads: list) -> str:
        return self.service.export_csv(leads)
