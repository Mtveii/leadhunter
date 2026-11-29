import argparse
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.services.export_service import ExportService
from app.services.search_service import SearchService, build_search_service
from app.sources.registry import build_default_sources


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.cli",
        description="LeadHunter: поиск реальных B2B-лидов по публичным источникам",
    )
    parser.add_argument("--query", "-q", help="поисковый запрос (обязателен для режима active)")
    parser.add_argument("--mode", choices=("active", "opportunity"), default="active")
    parser.add_argument("--region", "-r", default=settings.default_region or None)
    parser.add_argument("--limit", "-n", type=int, default=10)
    parser.add_argument("--services", help="услуги через запятую для профиля и режима opportunity")
    parser.add_argument("--minimum-budget", help="минимальный бюджет, например 500 USD")
    parser.add_argument("--profile-file", type=Path, help="JSON-файл с профилем продаж")
    parser.add_argument("--source", action="append", help="использовать только указанный источник (можно повторять)")
    parser.add_argument("--format", default="csv,xlsx", help="форматы: csv,xlsx,json (через запятую)")
    parser.add_argument("--output", "-o", type=Path, default=Path("./leads_output"))
    parser.add_argument("--no-enrich", action="store_true", help="не загружать страницы для проверки и контактов")
    parser.add_argument("--quiet", action="store_true")
    return parser


def load_profile(args: argparse.Namespace) -> dict[str, Any]:
    profile: dict[str, Any] = {}
    if args.profile_file:
        profile.update(json.loads(args.profile_file.read_text(encoding="utf-8")))
    if args.services:
        profile["services"] = [item.strip() for item in args.services.split(",") if item.strip()]
    profile.setdefault("services", [item.strip() for item in settings.default_services.split(",") if item.strip()])
    if args.minimum_budget:
        profile["minimum_budget"] = args.minimum_budget
    return profile


async def run_search(args: argparse.Namespace, service: SearchService, profile: dict[str, Any]) -> list[dict[str, Any]]:
    if args.mode == "opportunity":
        return await service.search_opportunity(
            profile=profile,
            region=args.region,
            max_results=args.limit,
            enrich=not args.no_enrich,
        )
    if not args.query:
        raise SystemExit("Укажите --query или используйте --mode opportunity")
    return await service.search_active_demand(
        query=args.query,
        region=args.region,
        budget_min=args.minimum_budget,
        max_results=args.limit,
        profile=profile,
        enrich=not args.no_enrich,
    )


async def amain(args: argparse.Namespace) -> int:
    profile = load_profile(args)
    client = httpx.AsyncClient(timeout=settings.request_timeout, follow_redirects=True)
    try:
        sources = build_default_sources(client=client)
        if args.source:
            selected = set(args.source)
            sources = [source for source in sources if source.name in selected]
            unknown = selected - {source.name for source in sources}
            if unknown:
                raise SystemExit(f"Неизвестные или отключённые источники: {', '.join(sorted(unknown))}")
        service = build_search_service(sources=sources, client=client, profile=profile)
        leads = await run_search(args, service, profile)
    finally:
        await client.aclose()

    formats = [item.strip().lower() for item in args.format.split(",") if item.strip()]
    exporter = ExportService()
    args.output.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    written: list[str] = []
    for fmt in formats:
        path = args.output / f"leads-{args.mode}-{stamp}.{fmt}"
        if fmt == "csv":
            path.write_text(exporter.export_csv(leads), encoding="utf-8")
        elif fmt == "xlsx":
            exporter.export_xlsx(leads, str(path))
        elif fmt == "json":
            path.write_text(exporter.export_json(leads), encoding="utf-8")
        else:
            raise SystemExit(f"Неподдерживаемый формат: {fmt}")
        written.append(str(path))

    if not args.quiet:
        print(f"Найдено лидов: {len(leads)}")
        for lead in leads:
            print(
                f"{lead['lead_score']:>5} | {lead['lead_type']:<19} | "
                f"{lead['normalized_name'][:48]:<48} | {lead['evidence']['source_url']}"
            )
        for path in written:
            print(f"Файл: {path}")
    return 0


def main() -> int:
    args = build_parser().parse_args()
    return asyncio.run(amain(args))


if __name__ == "__main__":
    sys.exit(main())
