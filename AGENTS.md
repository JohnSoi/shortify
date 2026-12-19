# AGENTS.md — Правила проекта и память для сессий агентов

> Этот файл автоматически задаёт правила и контекст для всех будущих сессий ИИ-агентов в проекте **Shortify**.
> **Обязанность агента:** при получении от пользователя любых новых замечаний по коду, архитектуре или стилистике — **сразу добавлять их сюда**. Значимые технические рассуждения и принятые решения фиксировать в разделе «Журнал решений и контекста», чтобы новая сессия могла быстро включиться в работу.

---

## 1. Обязательные правила (код, стиль, процесс)

### Документация и язык
- **Всю документацию ведём на русском языке** (`spec.md`, `README.md`, `AGENTS.md`, описания задач и отчёты). Технические идентификаторы, пути файлов, эндпоинты API, SQL-типы и переменные окружения остаются в оригинальном написании.

### Документация кода (обязательно)
- **Python:** все публичные функции, методы и классы документируем **docstring'ами в стиле Google** на русском языке.
  - **Открывающие кавычки `"""` ставятся на отдельной строке, а описание начинается со следующей строки** (не в одну строку с кавычками):

    ```python
    """
    Создаёт короткую ссылку для указанного URL.
    """
    ```
  - Обязательно описываем: назначение, параметры (`Args`), результат (`Returns` / `Yields`), исключения (`Raises`), особенности и нюансы (`Notes`), а также **пример вызова публичной функции/метода** (`Examples`).
  - Секции, которые неприменимы (например, у функции нет параметров или она не выбрасывает исключений), можно опускать; `Notes` и `Examples` обязательны для публичных функций и методов.
  - Пример оформления:

    ```python
    def create_link(url: str, alias: str | None = None) -> Link:
        """
        Создаёт короткую ссылку для указанного URL.

        Args:
            url: Исходный URL (только схемы ``http`` или ``https``).
            alias: Необязательный пользовательский алиас.

        Returns:
            Link: Созданная ORM-модель ссылки.

        Raises:
            InvalidURLError: Если URL не прошёл валидацию.
            AliasAlreadyExistsError: Если алиас уже занят.

        Notes:
            Для гостевых запросов ``alias`` всегда ``None`` — поле запрещено
            на уровне схемы запроса.

        Examples:
            >>> link = create_link("https://example.com", alias="promo")
            >>> link.short_code
            'promo'
        """
    ```
- **TypeScript / Vue:** для публичных функций и методов модулей (`src/api/*`, `src/stores/*` и т. п.) пишем JSDoc на русском языке с `@param`, `@returns`, `@throws`, `@remarks` (особенности) и `@example` (пример вызова).
- Правило распространяется на весь новый код; при изменении существующих публичных функций/методов их документацию приводим в соответствие.

### Фронтенд (Vue 3 + TypeScript)
- В качестве HTTP-клиента использовать **`axios`** (типизированный инстанс в `frontend/src/api/client.ts` с интерцепторами и single-flight обновлением JWT при `401`). Не заменять на сырой `fetch`.
- Интерфейс должен полностью поддерживать **RU и EN** через `vue-i18n` — никаких захардкоженных строк в компонентах.
- Access JWT хранить **только в памяти** (не в `localStorage` / `sessionStorage`).

### Бэкенд и база данных (FastAPI + PostgreSQL + Redis)
- **Каждая миграция Alembic — отдельная на одну таблицу** (последовательная цепочка с учётом внешних ключей), чтобы изменения конкретной таблицы можно было откатить независимо (`alembic downgrade -1`), а не откатывать всю схему сразу.
  - Начальный порядок: `0001_create_users_table` → `0002_create_links_table` → `0003_create_api_keys_table` → `0004_create_click_events_table`.
- **Строгая политика гостевого режима:** эндпоинт `POST /api/v1/public/links` принимает **только** `original_url` (`extra="forbid"`), лимит — **5 ссылок / день / IP** в Redis. Никаких дополнительных функций для гостей.
- Сырые IP-адреса посетителей **никогда не сохранять** в PostgreSQL (только солёный/суточный хэш).
- Пароли пользователей и ссылок хэшировать через **Argon2id**. API-ключи хранить только в виде **SHA-256** хэша и показывать в открытом виде один раз при создании.

### Репозиторий и поэтапная разработка
- Источник правды по архитектуре, контрактам API и этапам разработки — `spec.md`.
- Выполнять разработку строго по этапам (Этап 0 → Этап 10) с проверкой всех критериев готовности (DoD) перед переходом к следующему этапу.

### Особенности локального окружения (Windows)
- Из-за политики выполнения PowerShell скрипт `npm.ps1` заблокирован — для команд npm использовать `npm.cmd` (например, `npm.cmd install`, `npm.cmd run build`).
- Python 3.13 установлен глобально; зависимости бэкенда ставить в `backend/.venv` (`.\.venv\Scripts\python.exe -m pip install -e ".[dev]"`).
- Для запуска Docker требуется предварительно запустить Docker Desktop; проверить готовность: `docker version`.
- В `docker-compose.yml` backend монтируется из `./backend` с `--reload` (dev-режим), данные GeoIP — из `./data:/data:ro`.
- В `.env` (не коммитится) локально лежат dev-настройки; шаблон — `.env.example`.

---

## 2. Журнал решений и контекста

Фиксируются ключевые решения и «почему сделано именно так», чтобы не переобсуждать их в новых сессиях.

- **2026-12-19 — Формирование архитектуры и `spec.md`:**
  - Проект `Shortify` — self-hosted сервис коротких ссылок на `FastAPI + PostgreSQL 16 + Redis 7 + Vue 3 (TS, Vite, Tailwind) + Nginx`.
  - Поддерживаются **4 режима доступа**: Гость (строго только создание, 5/день/IP), Аккаунт (Email + пароль + JWT access в памяти + refresh в `httpOnly` cookie с ротацией в Redis), API-ключ (префикс `shrt_`, со scopes и сроком действия), MCP (встроенный в FastAPI Streamable HTTP сервер на `/mcp`, авторизация по API-ключу).
  - Редиректы отдаются со статусом **`302 Found`** (не `301`), чтобы аналитика кликов, изменение TTL/активности и защита паролем срабатывали сразу без агрессивного кэширования браузером.
  - Геолокация кликов реализована через локальную базу **GeoLite2** (`.mmdb`) с graceful fallback: если файл отсутствует, приложение продолжает работать и записывает `null` в поля страны/города.
  - Роутинг Nginx разделяет SPA-маршруты, системные префиксы (`/api/*`, `/mcp/*`, `/docs`, `/health`) и односегментные короткие коды (`GET /{short_code}` проксируется в FastAPI).
- **2026-12-19 — Замечание по документации:** вся документация ведётся исключительно на русском языке.
- **2026-12-19 — Правило документации кода:** публичные функции, методы и классы Python документируются Google-style docstring'ами (Args, Returns/Yields, Raises, Notes, Examples с примером вызова); для публичных TS-функций — JSDoc с @param/@returns/@throws/@remarks/@example. Docstring начинается с новой строки после открывающих `"""`.
- **2026-12-19 — Выбор HTTP-клиента:** на фронтенде зафиксирован `axios` (вместо альтернативы с `fetch`).
- **2026-12-19 — Гранулярность миграций:** решено создавать отдельную миграцию Alembic на каждую таблицу ради независимого отката изменений.
- **2026-12-19 — Этап 0 (инфраструктура):**
  - Иконки переведены с устаревшего пакета `lucide-vue-next` на `@lucide/vue` (в `spec.md` также обновлено).
  - `Settings.cors_origins` хранится строкой через запятую и разбирается свойством `cors_origins_list`: `pydantic-settings` пытается парсить `list[str]` из env как JSON и падает на формате `a,b`.
  - `GET /health` проверяет PostgreSQL (`SELECT 1`), Redis (`PING`) и наличие файла GeoIP; при ошибке БД/Redis возвращает `503`, `geoip` вычисляется по наличию файла без его загрузки. Проверки вынесены в `check_database()` / `check_redis()`, чтобы тесты могли их подменять без Docker.
  - В `backend/Dockerfile` используется `pip install .` (пакет `app` устанавливается через `[tool.setuptools.packages.find] include = ["app*"]`).
  - CORS во фронтенде: `axios`-инстанс в `frontend/src/api/client.ts` с `withCredentials: true`; Vite dev-сервер проксирует `/api`, `/health`, `/mcp` на `localhost:8000`.
  - Nginx (`nginx/nginx.conf`) — единая точка входа на `:8080`: проксирует API/системные пути на `backend:8000`, остальное — на `frontend:80` (статика SPA). В Этапе 4 сюда добавляется маршрутизация односегментных коротких кодов.
- **2026-12-19 — Этап 1 (модели, миграции, ядро безопасности):**
  - Модели: `User`, `Link`, `ApiKey`, `ClickEvent`; общие `UUIDPrimaryKeyMixin` и `TimestampMixin` в `app/models/base.py`. Для `Link` и `ClickEvent` индексы с `DESC` и функциональный индекс объявлены через `Index(...)` после класса (из-за ограничений стабов SQLAlchemy в mypy используется `# type: ignore[arg-type]`).
  - 4 отдельные миграции Alembic (`0001`–`0004`), по одной на таблицу. `alembic/env.py` импортирует `app.models`, чтобы все таблицы попадали в `Base.metadata`; исправлено обращение к настройке (`settings.database_url`).
  - **Нюанс naming convention Alembic:** для `CheckConstraint` в миграциях нужно передавать короткое имя (`created_via_valid`, `device_type_valid`), а не полное `ck_...`: convention `ck_%(table_name)s_%(constraint_name)s` добавит префикс сама, иначе имя удвоится.
  - `app/core/security.py`: Argon2id (`pwdlib` + `Argon2Hasher`), JWT HS256 с claims `sub/type/jti/iat/exp` (`create_access_token`, `create_refresh_token`, `decode_token`, `TokenPayload`), API-ключи `shrt_<32 urlsafe>` (`generate_api_key`, `extract_api_key_prefix`, `hash_api_key`), хэши IP (`hash_ip_address`, суточный `compute_visitor_hash`).
  - `app/core/reserved.py`: `RESERVED_ALIASES`, `is_reserved_alias`, `validate_alias` (сначала проверка резерва, затем шаблон), `validate_url` (http/https, ≤2048, без пробелов/управляющих символов, корректный порт, запрет самоссылки на хост `BASE_URL`).
  - `app/core/exceptions.py`: иерархия `AppError` → `InvalidURLError`, `InvalidAliasError`, `ReservedAliasError`, `TokenError`, `ExpiredTokenError`, `UnauthorizedError`, `ForbiddenError`, `NotFoundError`, `ConflictError`, `RateLimitExceededError`; единый JSON ошибок `{"error": {"code", "message", "details"}}`; `register_exception_handlers(app)` вызывается в `create_app()`.

---

## 3. Текущее состояние проекта

- **Готово:**
  - `spec.md`, `AGENTS.md`, `README.md`.
  - **Этап 0 завершён и проверен:** `docker compose up -d --build` поднимает `db`, `redis`, `backend`, `frontend`, `nginx`; `GET http://localhost:8080/health` → `{"status":"ok","db":"ok","redis":"ok","geoip":false}`; фронтенд отдаётся на `http://localhost:8080/`; `pytest`, `ruff` и `mypy` зелёные; `npm run build` проходит.
  - **Этап 1 завершён и проверен:** миграции `0001`–`0004` применяются и пошагово откатываются в контейнере (`alembic upgrade head`, `alembic downgrade -1`, `alembic check` — без расхождений); `pytest` — 54 passed; `ruff`, `mypy` — чисто.
- **Следующий шаг:** **Этап 2** — Redis rate limiter (`app/core/rate_limit.py`), сервис и эндпоинты аутентификации (`/api/v1/auth/*` с JWT access/refresh, ротацией `jti` в Redis, `httpOnly` cookie), зависимость `get_current_user`.
