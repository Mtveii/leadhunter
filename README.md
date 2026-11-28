# LeadHunter

Telegram-бот и CLI для поиска реальных B2B-лидов по публичным источникам. Каждый лид содержит ссылку-доказательство (`source_url`); контакты не выдумываются — только то, что найдено на странице.

## Возможности

- Два режима: **Active Demand** (опубликованные заказы/вакансии) и **Opportunity Discovery** (компании с наблюдаемыми сигналами).
- Реальные источники без ключей: RemoteOK API, Working Nomads API, комментарии Hacker News через Algolia API.
- Опционально: Bing RSS, DuckDuckGo HTML, Google Custom Search, FreelanceHunt API (нужны ключи/флаги в `.env`).
- Дедупликация по URL и домену, изоляция ошибок источников, оценка лида 0–100 (сигнал, совпадение услуг, свежесть, бюджет, контакт, конкуренция).
- Обогащение: загрузка страницы-источника, поиск реальных `mailto:`, `tel:`, `t.me/`, форм, проверка HTTP-статуса и базовых SEO-признаков.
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

## Telegram-бот

```bash
cp .env.example .env
# заполни TELEGRAM_BOT_TOKEN
.venv/bin/python -m app.bot.main
```

Команды: `/start`, `/search` (или слово «поиск»), `/leads`, `/export`, `/settings`, `/plan`, `/help`.
Диалог: выбор режима → запрос/услуги → регион (можно пропустить) → результаты с оценкой и ссылкой → сохранение в БД → экспорт.

Docker: `docker-compose up --build`, миграции: `docker-compose run migrations`. Таблицы для SQLite создаются автоматически при старте.

## Переменные окружения

См. `.env.example`. Основные: `TELEGRAM_BOT_TOKEN`, `DATABASE_URL`, флаги `ENABLE_*`, `ENRICHMENT_LIMIT`, `SEARCH_API_KEY` + `SEARCH_ENGINE_ID`, `FREELANCEHUNT_API_KEY`.

## Ограничения

- Без ключей доступны только открытые API; Upwork-адаптер возвращает пустой результат без авторизации.
- Bing RSS и DuckDuckGo — опциональные и могут блокироваться/давать шум; включай осознанно.
- Проверка контактов ограничена публичной страницей источника; скрытые email не восстанавливаются.
- Адаптер AI — абстракция с эвристическим фолбэком; реальный LLM не подключён.

## Тесты

77 тестов: источники (включая opportunity-режимы и ключевые API), поисковый конвейер, экспорт, БД, все хендлеры бота, FSM, клавиатуры, middleware, фильтры, CLI, обогащение и AI-заглушки.

```bash
.venv/bin/python -m pytest -q
ruff check app tests
```
