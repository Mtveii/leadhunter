# LeadHunter

Telegram-бот и CLI для поиска реальных B2B-лидов по публичным источникам. Каждый лид содержит ссылку-доказательство (`source_url`); контакты не выдумываются — только то, что найдено на странице.

## Возможности

- Два режима: **Active Demand** (опубликованные заказы/вакансии) и **Opportunity Discovery** (компании с наблюдаемыми сигналами).
- Реальные источники без ключей (10): RemoteOK, Working Nomads, Hacker News (Algolia), Remotive, Jobicy, Arbeitnow, Himalayas, We Work Remotely, Google News RSS (сигналы компаний), ProZorro/OpenProcurement (тендеры).
- Опционально: Bing RSS, DuckDuckGo HTML, Google Custom Search, FreelanceHunt API (нужны ключи/флаги в `.env`).
- Автоматическое расширение запроса синонимами (RU/EN), до `QUERY_VARIANTS` вариантов на поиск.
- Дедупликация по URL и домену, изоляция ошибок источников, HTTP-кэш и rate-limit по хосту.
- Интент-фильтр: объявления «ищу подрядчика» отделяются от «предлагаю услуги» и информационных постов; слабые совпадения отсекаются порогом релевантности по умолчанию.
- Оценка лида 0–100 (сигнал, совпадение услуг, свежесть с затуханием, бюджет, контакт, конкуренция) + переранжирование; `confidence` зависит от качества доказательств, а не от самой оценки.
- Обогащение: страница-источник, сайт работодателя и домен компании, реальные `mailto:`, `tel:`, `t.me/`, формы, HTTP-статус; SSRF-защита с резолвингом DNS и проверкой каждого редиректа.
- Черновик первого сообщения на основе фактов из источника (без выдуманных данных).
- Шедулер: периодический поиск, дедупликация через БД, сохранённые в боте поиски (`/subscribe`) и опциональный дайджест в Telegram.
- Воронка в боте: статусы лида «в работу / ответил / квалифицирован / отклонён».
- Вебхук `LEAD_WEBHOOK_URL` — найденные лиды уходят в CRM/автоматизацию.
- Хранение лидов в SQLite/Postgres, история поиска, список сохранённых лидов и пагинация в боте.
- Экспорт в CSV/XLSX/JSON с экранированием формул.

## Быстрый старт без Telegram-токена

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.cli -q "Telegram-бот" -n 10 --region UA
.venv/bin/python -m app.cli --mode opportunity --services "Telegram, Python" -n 10
```

Файлы появятся в `./leads_output/` (CSV + XLSX по умолчанию). Форматы выбираются флагом `--format csv,xlsx,json`, путь — `--output`.

Периодический поиск (без токена работает как фоновый сборщик в БД):

```bash
.venv/bin/python -m app.scheduler_cli -q "python developer" --once
.venv/bin/python -m app.scheduler_cli -q "python developer" --interval 3600 --chat-id <ваш_chat_id>
# только сохранённые из бота через /subscribe:
.venv/bin/python -m app.scheduler_cli --saved --interval 3600
```

При наличии `TELEGRAM_BOT_TOKEN` и `SCHEDULER_CHAT_ID` новые лиды присылаются дайджестом.

## Telegram-бот

```bash
cp .env.example .env
# заполни TELEGRAM_BOT_TOKEN
.venv/bin/python -m app.bot.main
```

Доступ разрешён **только супер-админу** (`SUPER_ADMIN_ID`): все остальные update молча игнорируются middleware.

`/start` и `/menu` показывают панель приветствия со списком функций, закреплённую кнопочную клавиатуру и инлайн-меню. Поиск запускается пресетами в один клик (Разработка / Маркетинг / Тендеры / Компании) или своим запросом. Слабые совпадения отсекаются порогом `RELEVANCE_MIN_SCORE`, в карточке лида есть оценка, релевантность, объяснение и черновик сообщения. Команды: `/start`, `/menu`, `/search`, `/leads`, `/export`, `/settings`, `/profile`, `/subscribe <имя>`, `/searches`, `/status`, `/plan`, `/help`. Диалог: выбор режима → запрос/услуги → регион (можно пропустить) → результаты → сохранение в БД → статус воронки → экспорт. `/settings` реально влияет на поиск и скоринг; `/subscribe` превращает последний поиск в авто-поиск. При старте бот регистрирует список команд через `setMyCommands`.

## Docker и автозапуск

```bash
docker compose up -d --build bot
docker compose logs -f bot
```

Токен и настройки берутся из `.env` (не попадает в образ: `.dockerignore`), путь БД переопределяется через `.env.container` на `/app/data/leadhunter.db`; данные хранятся в именованном томе `leadhunter_leadhunter_data`.

Служба пользователя systemd уже установлена и включена:

```bash
systemctl --user status leadhunter.service
systemctl --user restart leadhunter.service
systemctl --user disable --now leadhunter.service
```

`loginctl show-user $USER -p Linger` → `yes`, значит сервис стартует после перезагрузки без входа. У контейнера `restart: unless-stopped` — при падении процесса бот поднимается автоматически.

Дополнительный фоновый поиск: `docker compose --profile scheduler up -d scheduler`.

## Переменные окружения

См. `.env.example`. Основные: `TELEGRAM_BOT_TOKEN`, `SUPER_ADMIN_ID`, `DATABASE_URL`, флаги `ENABLE_*`, `ENRICHMENT_LIMIT`, `SEARCH_API_KEY` + `SEARCH_ENGINE_ID`, `FREELANCEHUNT_API_KEY`. Качество выдачи: `RELEVANCE_MIN_SCORE` (по умолчанию 0.35), `RELEVANCE_GATE`, `ENABLE_INTENT_FILTER`, `SIGNAL_DECAY_DAYS`/`SIGNAL_EXPIRE_DAYS`. Интеграции: `LEAD_WEBHOOK_URL`, `SCHEDULER_CHAT_ID`, `GEMINI_API_KEY` + `GEMINI_MODEL`. Схема БД: `python -m app.bot.main` (автосоздание) или `python -m alembic upgrade head`.

## Ограничения

- Без ключей доступны только открытые API; Upwork-адаптер возвращает пустой результат без авторизации.
- Bing RSS и DuckDuckGo — опциональные и могут блокироваться/давать шум; включай осознанно.
- Проверка контактов ограничена публичной страницей источника; скрытые email не восстанавливаются.
- Черновики сообщений строятся Gemini (`GEMINI_API_KEY`, модель по умолчанию `gemini-3.5-flash`); если ключа нет или API недоступен — автоматически используется шаблон из подтверждённых фактов.
- Статусы воронки и фильтры хранятся локально; для нескольких инстансов бота нужен общий FSM-storage (Redis) вместо MemoryStorage.

## Тесты

109 тестов: источники (включая opportunity-режимы и ключевые API), интент-фильтр, расширение запросов, переранжирование, поисковый конвейер, экспорт, БД, все хендлеры бота, FSM, клавиатуры, middleware, CLI, сохранённые поиски, воронка, вебхук, шедулер, обогащение и SSRF-защита.

```bash
.venv/bin/python -m pytest -q
ruff check app tests
```
