# LeadHunter

Telegram-бот и CLI для поиска реальных B2B-лидов по публичным источникам. Каждый лид содержит ссылку-доказательство (`source_url`); контакты не выдумываются — только то, что найдено на странице.

## Возможности

- Два режима: **Active Demand** (опубликованные заказы/вакансии) и **Opportunity Discovery** (компании с наблюдаемыми сигналами).
- Реальные источники без ключей (10): RemoteOK, Working Nomads, Hacker News (Algolia), Remotive, Jobicy, Arbeitnow, Himalayas, We Work Remotely, Google News RSS (сигналы компаний), ProZorro/OpenProcurement (тендеры).
- Опционально: Bing RSS, DuckDuckGo HTML, Google Custom Search, FreelanceHunt API (нужны ключи/флаги в `.env`).
- Автоматическое расширение запроса синонимами (RU/EN), до `QUERY_VARIANTS` вариантов на поиск.
- Дедупликация по URL и домену, изоляция ошибок источников, HTTP-кэш и rate-limit по хосту.
- Оценка лида 0–100 (сигнал, совпадение услуг, свежесть, бюджет, контакт, конкуренция) + переранжирование по релевантности запроса.
- Обогащение: страница-источник и сайт работодателя, реальные `mailto:`, `tel:`, `t.me/`, формы, HTTP-статус; защита от SSRF (приватные адреса не загружаются).
- Шедулер: периодический поиск, дедупликация через БД и опциональный дайджест в Telegram.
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
```

При наличии `TELEGRAM_BOT_TOKEN` и `SCHEDULER_CHAT_ID` новые лиды присылаются дайджестом.

## Telegram-бот

```bash
cp .env.example .env
# заполни TELEGRAM_BOT_TOKEN
.venv/bin/python -m app.bot.main
```

Доступ разрешён **только супер-админу** (`SUPER_ADMIN_ID`): все остальные update молча игнорируются middleware.

`/start` и `/menu` показывают панель приветствия со списком функций, закреплённую кнопочную клавиатуру и инлайн-меню. Поиск запускается пресетами в один клик (Разработка / Маркетинг / Тендеры / Компании) или своим запросом. Релевантность не отсекает слабые совпадения, а подписывает их; в карточке лида и экспорте есть объяснение оценки. Команды: `/start`, `/menu`, `/search`, `/leads`, `/export`, `/settings`, `/status`, `/plan`, `/help`. Диалог: выбор режима → запрос/услуги → регион (можно пропустить) → результаты с оценкой и ссылкой → сохранение в БД → экспорт. При старте бот регистрирует список команд через `setMyCommands`.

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

См. `.env.example`. Основные: `TELEGRAM_BOT_TOKEN`, `DATABASE_URL`, флаги `ENABLE_*`, `ENRICHMENT_LIMIT`, `SEARCH_API_KEY` + `SEARCH_ENGINE_ID`, `FREELANCEHUNT_API_KEY`.

## Ограничения

- Без ключей доступны только открытые API; Upwork-адаптер возвращает пустой результат без авторизации.
- Bing RSS и DuckDuckGo — опциональные и могут блокироваться/давать шум; включай осознанно.
- Проверка контактов ограничена публичной страницей источника; скрытые email не восстанавливаются.
- Адаптер AI — абстракция с эвристическим фолбэком; реальный LLM не подключён.

## Тесты

107 тестов: источники (включая opportunity-режимы и ключевые API), расширение запросов, переранжирование, поисковый конвейер, экспорт, БД, все хендлеры бота, FSM, клавиатуры, middleware, фильтры, CLI, шедулер, обогащение, SSRF-защита и AI-заглушки.

```bash
.venv/bin/python -m pytest -q
ruff check app tests
```
