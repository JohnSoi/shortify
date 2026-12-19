# Shortify

Self-hosted сервис коротких ссылок на **FastAPI + PostgreSQL + Redis + Vue 3 (TypeScript) + Nginx**.

Подробная техническая спецификация и поэтапный план разработки — в [`spec.md`](./spec.md).
Правила проекта и память для агентов — в [`AGENTS.md`](./AGENTS.md).

## Быстрый старт (Docker Compose)

1. Создайте файл окружения:

   ```bash
   cp .env.example .env
   ```

2. Соберите и запустите сервисы:

   ```bash
   docker compose up -d --build
   ```

3. Откройте приложение: <http://localhost:8080>

### Доступные адреса

| Адрес | Назначение |
|---|---|
| `http://localhost:8080/` | Frontend (Vue 3 SPA) |
| `http://localhost:8080/health` | Проверка состояния API, PostgreSQL и Redis |
| `http://localhost:8080/docs` | Swagger UI FastAPI |
| `http://localhost:8080/api/v1/...` | REST API |

Опционально: положите локальную базу MaxMind `GeoLite2-City.mmdb` в каталог `data/` — она монтируется в backend по пути `/data/GeoLite2-City.mmdb` (без файла сервис работает штатно, `geoip: false` в `/health`).

### Миграции базы данных

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend alembic downgrade -1   # откат одной последней таблицы
docker compose exec backend alembic check          # проверка расхождений моделей и БД
```

Каждая таблица создаётся отдельной миграцией: `0001_create_users_table`, `0002_create_links_table`, `0003_create_api_keys_table`, `0004_create_click_events_table`.

## Локальная разработка и проверки

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"   # Windows PowerShell
.venv\Scripts\python -m pytest -q
.venv\Scripts\ruff check .
.venv\Scripts\mypy app tests
```

### Frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173 (проксирует /api и /health на :8000)
npm run build      # проверка типов vue-tsc + production-сборка Vite
```

## Структура

```text
├── backend/       # FastAPI, SQLAlchemy, Alembic, тесты
├── frontend/      # Vue 3 + TypeScript + Vite + Tailwind CSS
├── nginx/         # Reverse proxy
├── data/          # Каталог для GeoLite2-City.mmdb (опционально)
├── docker-compose.yml
├── spec.md
└── AGENTS.md
```
