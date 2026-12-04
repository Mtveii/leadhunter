import argparse
import asyncio
import logging

from app.core.config import settings
from app.workers.scheduler import LeadHunterScheduler


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.scheduler_cli",
        description="Периодический поиск новых лидов с дедупликацией и опциональным дайджестом в Telegram",
    )
    parser.add_argument("--query", "-q", default="", help="поисковый запрос")
    parser.add_argument("--mode", choices=("active", "opportunity"), default="active")
    parser.add_argument("--services", help="услуги через запятую")
    parser.add_argument("--region", "-r", default=settings.default_region or None)
    parser.add_argument("--limit", "-n", type=int, default=10)
    parser.add_argument("--interval", type=int, default=settings.scheduler_interval)
    parser.add_argument("--chat-id", default=settings.scheduler_chat_id or None)
    parser.add_argument("--saved", action="store_true", help="выполнять только сохранённые в боте поиски")
    parser.add_argument("--once", action="store_true", help="выполнить один цикл и выйти")
    return parser


def main() -> int:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = build_parser().parse_args()
    if args.mode == "active" and not args.query and not args.saved:
        raise SystemExit("Укажите --query, --saved или используйте --mode opportunity")
    services = [item.strip() for item in (args.services or settings.default_services).split(",") if item.strip()]
    scheduler = LeadHunterScheduler(
        query=args.query,
        region=args.region,
        services=services,
        mode=args.mode,
        limit=args.limit,
        interval=args.interval,
        chat_id=args.chat_id,
        saved_only=args.saved,
    )
    if args.once:
        leads = [] if args.saved else asyncio.run(scheduler.run_once())
        leads = leads + asyncio.run(scheduler.run_saved_searches())
        print(f"Новых лидов: {len(leads)}")
        for lead in leads:
            print(f"{lead.get('lead_score', 0)} | {lead['normalized_name'][:60]} | {lead['evidence']['source_url']}")
        return 0
    try:
        asyncio.run(scheduler.run_forever())
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
