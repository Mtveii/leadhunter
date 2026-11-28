from typing import Any


class CompanyVerifier:
    async def verify_company(self, company_name: str, country: str | None = None) -> dict[str, Any]:
        # Only confirms via permitted sources; does not invent data
        return {
            "verified": False,
            "official_domain": None,
            "registry_source": None,
            "checked_at": None,
            "note": "Проверка через разрешённые источники не выполнена.",
        }
