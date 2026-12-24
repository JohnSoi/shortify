# AGENTS.md — Правила проекта и память для сессий агентов

> Этот файл автоматически задаёт правила и контекст для всех будущих сессий ИИ-агентов в проекте **Shortify**.
> **Обязанность агента:** при получении от пользователя любых новых замечаний по коду, архитектуре или стилистике — **сразу добавлять их сюда**. Значимые технические рассуждения и принятые решения фиксировать в разделе «Журнал решений и контекста», чтобы новая сессия могла быстро включиться в работу.

---

## 1. Обязательные правила (код, стиль, процесс)

### Документация и язык
- **Всю документацию ведём на русском языке** (`spec.md`, `README.md`, `AGENTS.md`, описания задач и отчёты). Технические идентификаторы, пути файлов, эндпоинты API, SQL-типы и переменные окружения остаются в оригинальном написании.

### Документация кода (обязательно)
- **Каждый Python-файл начинается с краткого модульного docstring** на русском языке (одного-двух предложений о назначении модуля).
- **Python:** все публичные функции, методы и классы документируем **docstring'ами в стиле Google** на русском языке.
  - **Открывающие кавычки `"""` ставятся на отдельной строке, а описание начинается со следующей строки** (не в одну строку с кавычками):

    ```python
    """
    Создаёт короткую ссылку для указанного URL.
    """
    ```
  - Обязательно описываем: назначение, параметры (`Args`), результат (`Returns` / `Yields`), исключения (`Raises`), особенности и нюансы (`Notes`), а также **пример вызова публичной функции/метода** (`Examples`).
  - Секции, которые неприменимы (например, у функции нет параметров или она не выбрасывает исключений), можно опускать; `Notes` и `Examples` обязательны для публичных функций и методов.
  - **Приватные функции и методы** (начинаются с `_` или `__`) документируем кратко (назначение, при необходимости параметры/результат); секция `Examples` для них **не нужна**.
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

### Типизация (обязательно)
- **Все переменные типизируем явно**: локальные переменные, константы модулей, атрибуты классов и экземпляров получают аннотации типов (`token: str = ...`, `MAX_URL_LENGTH: int = 2048`, `result: bool = ...`).
- Не оставляем «голых» присваиваний без типа, даже если тип очевиден из правой части.
- Для распаковки кортежей сначала аннотируем результат или объявляем переменные заранее:
  ```python
  checks: tuple[bool, bool] = await asyncio.gather(check_database(), check_redis())
  db_ok, redis_ok = checks
  ```
- Пустые коллекции и `None`-значения аннотируем явно: `items: list[str] = []`, `value: str | None = None`. Для заведомо динамических данных используем `Any` осознанно.

### Линтер и форматирование
- **Длина строки в Python — 120 символов** (`[tool.ruff] line-length = 120` в `backend/pyproject.toml`).
- После изменений запускаем `ruff format .`, `ruff check .`, `mypy app tests`, `radon cc app -s -n C` (должен быть пустым), `pytest`.

### HTTP-статусы и константы
- **HTTP-статусы берём только из `fastapi.status`** (`status.HTTP_404_NOT_FOUND`, `status.HTTP_422_UNPROCESSABLE_CONTENT` и т. д.), не пишем числа в коде и тестах.
- **Константы храним в отдельном `consts.py`** (для ядра — `app/core/consts.py`, для моделей — `app/models/consts.py`; при необходимости — в своём пакете). Имена констант — без ведущего подчёркивания (`HTTP_ERROR_DEFAULTS`, `DEFAULT_HTTP_DETAILS`, `RESERVED_ALIASES`).
- Общие строковые константы (например, кодировка `UTF8_ENCODING = "utf-8"`) выносим в `app/core/consts.py` и переиспользуем.
- Настраиваемые параметры (JWT, API-ключи, TTL, лимиты) — в `Settings`, а не в `consts.py`.

### Разделение модулей внутри пакета
- `consts.py` — константы пакета.
- `types.py` — пользовательские типы и type alias'ы (например, `TokenType` в `app/core/types.py`).
- `schemas.py` — схемы данных (например, `TokenPayload` в `app/core/schemas.py`).
- `exceptions.py` — только классы исключений (в каждом пакете свой файл при необходимости).
- `utils.py` — служебные функции и обработчики (например, `register_exception_handlers` и обработчики ошибок в `app/core/utils.py`); в `exceptions.py` их не держим.
- `config.py` — `Settings` и зависящие от окружения параметры.

### Форматирование условий
- **До блока `if` / `elif` / `else` и после него всегда оставляем пустую строку** (кроме случаев, когда блок — самая первая или самая последняя конструкция функции; после докстринга перед первым `if` — пустая строка). Эталон — `resolve_http_error` в `app/core/utils.py`.

### Конфигурация (обязательно)
- **Не хардкодим настраиваемые константы в модулях.** Алгоритм JWT, префикс и длины API-ключей, TTL, лимиты, соли и прочие параметры окружения храним в `Settings` (`app/core/config.py`) и документируем в `.env.example` / `.env` / `spec.md`.
- В коде обращаемся к ним через `settings.<имя_поля>` (например, `settings.jwt_algorithm`, `settings.api_key_prefix`, `settings.api_key_random_part_length`, `settings.api_key_display_length`).
- В `app/core/__init__.py` такие константы не экспортируем — снаружи используется `settings`.

### Пакетные импорты (обязательно)
- Если функционал (функции, классы, константы, схемы, роутеры) используется **за пределами текущего пакета**, он обязан быть реэкспортирован в `__init__.py` этого пакета и импортироваться снаружи только из пакета:
  ```python
  from app.core import settings, hash_password, validate_url
  ```
  а не `from app.core.config import settings` / `from app.core.security import hash_password`.
- В `__init__.py` публичный API явно перечисляется в `__all__`.
- **Реэкспортируем только реально используемый за пределами пакета функционал.** Внутренние модули и схемы (например, `app.api.v1.health`, `HealthResponse`) наружу не выводятся, если их не используют другие пакеты/`app.main`/`alembic`.
- Внутри одного пакета модули импортируют соседние модули **только относительными импортами**: `from .consts import UTF8_ENCODING`, `from .config import settings`, а не `from app.core.consts import ...`. Абсолютные импорты `from app.<package> import ...` используются только внешними потребителями (другие пакеты, `app.main`, `alembic/env.py`, тесты).
- Правило относится к внешним потребителям (другие пакеты, `app.main`, `alembic/env.py`, тесты).
- Актуальные примеры: `app/core/__init__.py`, `app/models/__init__.py`, `app/api/v1/__init__.py`.

### Структура кода и читаемость
- **Функции должны быть короткими и читаемыми:** одна функция — один логический шаг. Если функция разрастается (много последовательных запросов/этапов сборки данных, ориентир — более ~30–40 строк тела), её нужно разбить на несколько более мелких функций с говорящими именами. Вспомогательные функции-помощники не оставляем в основных модулях (роуты, сервисы) — выносим их в `utils.py` пакета как публичные функции с документацией. Эталон — `get_link_analytics` в `app/services/analytics_service.py` и функции запросов аналитики в `app/services/utils.py`.
- **Цикломатическая сложность (radon):** функции со сложностью **C и выше** (11+ по шкале radon: C, D, E, F) нужно разбивать на более мелкие функции. Вспомогательные шаги выносим в `utils.py` пакета (или в профильный модуль-валидатор/ядро) как публичные функции с документацией; после разбиения повторно проверяем `radon cc app -s -n C` — вывод должен быть пустым.
- **Схемы данных всегда лежат отдельно** — не смешиваем Pydantic-схемы с роутами и сервисами. Для API v1 используем `app/api/v1/schemas.py` (пример — `HealthResponse`), для общих схем допускается отдельный пакет `app/schemas/`.
- **Логические блоки внутри функций разделяем пустой строкой**: подготовка данных → основная операция → проверка/ветвление → возврат результата (см. `health_check` в `app/api/v1/health.py`).
- **Не добавляем приватные функции-помощники в основные модули** (роуты, сервисы) — это перегружает кодовую базу. Выносим их в отдельный `utils.py` (например, `app/api/v1/utils.py`) в виде публичных функций с обычной документацией. Пример: `is_geoip_available()` вынесена из `health.py` в `app/api/v1/utils.py`.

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
- Для локального запуска интеграционных тестов на хосте PostgreSQL и Redis из dev-`docker-compose.yml` проброшены на `127.0.0.1:15432` и `127.0.0.1:16379` (не на стандартные порты, чтобы не конфликтовать с локальными службами). `tests/conftest.py` подставляет эти адреса через `os.environ.setdefault` до импорта `app`.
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
- **2026-12-19 — Замечания по структуре кода (от пользователя):**
  - Схемы данных всегда выносятся в отдельный модуль (`app/api/v1/schemas.py`), не определяются в файлах роутов.
  - Логические блоки внутри функций разделяются пустыми строками (эталон — `health_check`).
  - Каждый Python-файл начинается с краткого модульного docstring.
  - Для приватных функций (`_`/`__`) секция `Examples` не нужна.
  - Приватные функции-помощники не добавляются в основные модули — выносятся в отдельный `utils.py` (эталон — `app/api/v1/utils.py` с `is_geoip_available`).
  - Все переменные типизируются явно (локальные, константы, атрибуты); для распаковки кортежей типизируется результат или переменные объявляются заранее.
  - Пакетные импорты: функционал, используемый за пределами пакета, реэкспортируется в `__init__.py` (с `__all__`) и импортируется только из пакета, не из модуля. Наружу выводится только реально используемый функционал: `health` и `HealthResponse` — внутренние для `app.api.v1`, поэтому в `app/api/v1/__init__.py` остались только `api_router` и `health_router`. В `app/core/__init__.py` оставлены только реально импортируемые снаружи сущности; `app.models` экспортирует только `Base` и модели.
  - Конфигурационные параметры (`JWT_ALGORITHM`, `API_KEY_PREFIX`, `API_KEY_RANDOM_PART_LENGTH`, `API_KEY_DISPLAY_LENGTH`) перенесены из `security.py` в `Settings` (`jwt_algorithm`, `api_key_prefix`, `api_key_random_part_length`, `api_key_display_length`) и добавлены в `.env.example` / `.env` / `spec.md`; в коде используются через `settings.*`.
- **2026-12-19 — Этап 1.1 (приведение структуры core к правилам):**
  - Длина строки увеличена до 120, код отформатирован `ruff format`.
  - Все HTTP-статусы переведены на `fastapi.status` (включая `status.HTTP_422_UNPROCESSABLE_CONTENT`).
  - Созданы `app/core/consts.py` (`UTF8_ENCODING`, `HTTP_ERROR_DEFAULTS`, `DEFAULT_HTTP_DETAILS`, `RESERVED_ALIASES`, URL/alias-константы, коды/сообщения ошибок), `app/core/types.py` (`TokenType`), `app/core/schemas.py` (`TokenPayload`), `app/core/utils.py` (утилиты формирования ошибок и `register_exception_handlers`), `app/models/consts.py` (`NAMING_CONVENTION`).
  - `app/core/exceptions.py` теперь содержит только классы исключений; служебные функции вынесены в `app/core/utils.py`; константы без ведущего `_`.
  - Кодировка `"utf-8"` заменена на `UTF8_ENCODING` из `app/core/consts.py`.
  - Введено правило пустой строки до и после блоков `if`/`elif`/`else`.
  - Внутри пакетов все соседние модули импортируются относительными импортами (`from .consts import ...`, `from .config import ...`); абсолютные `from app.<package>.<module>` внутри пакета запрещены.
- **2026-12-19 — Выбор HTTP-клиента:** на фронтенде зафиксирован `axios` (вместо альтернативы с `fetch`).
- **2026-12-19 — Гранулярность миграций:** решено создавать отдельную миграцию Alembic на каждую таблицу ради независимого отката изменений.
- **2026-12-19 — Этап 0 (инфраструктура):**
  - Иконки переведены с устаревшего пакета `lucide-vue-next` на `@lucide/vue` (в `spec.md` также обновлено).
  - `Settings.cors_origins` хранится строкой через запятую и разбирается свойством `cors_origins_list`: `pydantic-settings` пытается парсить `list[str]` из env как JSON и падает на формате `a,b`.
  - `GET /health` проверяет PostgreSQL (`SELECT 1`), Redis (`PING`) и наличие файла GeoIP; при ошибке БД/Redis возвращает `503`, `geoip` вычисляется по наличию файла без его загрузки. Проверки вынесены в `check_database()` / `check_redis()`, чтобы тесты могли их подменять без Docker.
  - В `backend/Dockerfile` используется `pip install .` (пакет `app` устанавливается через `[tool.setuptools.packages.find] include = ["app*"]`).
  - CORS во фронтенде: `axios`-инстанс в `frontend/src/api/client.ts` с `withCredentials: true`; Vite dev-сервер проксирует `/api`, `/health`, `/mcp`, `/docs`, `/redoc`, `/openapi.json` на `localhost:8000` (порт backend проброшен в dev-compose на `127.0.0.1:8000`).
  - Nginx (`nginx/nginx.conf`) — единая точка входа на `:8080`: проксирует API/системные пути на `backend:8000`, остальное — на `frontend:80` (статика SPA). В Этапе 4 сюда добавляется маршрутизация односегментных коротких кодов.
- **2026-12-19 — Этап 1 (модели, миграции, ядро безопасности):**
  - Модели: `User`, `Link`, `ApiKey`, `ClickEvent`; общие `UUIDPrimaryKeyMixin` и `TimestampMixin` в `app/models/base.py`. Для `Link` и `ClickEvent` индексы с `DESC` и функциональный индекс объявлены через `Index(...)` после класса (из-за ограничений стабов SQLAlchemy в mypy используется `# type: ignore[arg-type]`).
  - 4 отдельные миграции Alembic (`0001`–`0004`), по одной на таблицу. `alembic/env.py` импортирует `app.models`, чтобы все таблицы попадали в `Base.metadata`; исправлено обращение к настройке (`settings.database_url`).
  - **Нюанс naming convention Alembic:** для `CheckConstraint` в миграциях нужно передавать короткое имя (`created_via_valid`, `device_type_valid`), а не полное `ck_...`: convention `ck_%(table_name)s_%(constraint_name)s` добавит префикс сама, иначе имя удвоится.
  - `app/core/security.py`: Argon2id (`pwdlib` + `Argon2Hasher`), JWT HS256 с claims `sub/type/jti/iat/exp` (`create_access_token`, `create_refresh_token`, `decode_token`, `TokenPayload`), API-ключи `shrt_<32 urlsafe>` (`generate_api_key`, `extract_api_key_prefix`, `hash_api_key`), хэши IP (`hash_ip_address`, суточный `compute_visitor_hash`).
  - `app/core/reserved.py`: `RESERVED_ALIASES`, `is_reserved_alias`, `validate_alias` (сначала проверка резерва, затем шаблон), `validate_url` (http/https, ≤2048, без пробелов/управляющих символов, корректный порт, запрет самоссылки на хост `BASE_URL`).
  - `app/core/exceptions.py`: иерархия `AppError` → `InvalidURLError`, `InvalidAliasError`, `ReservedAliasError`, `TokenError`, `ExpiredTokenError`, `UnauthorizedError`, `ForbiddenError`, `NotFoundError`, `ConflictError`, `RateLimitExceededError`; единый JSON ошибок `{"error": {"code", "message", "details"}}`; `register_exception_handlers(app)` вызывается в `create_app()`.
- **2026-12-19 — Этап 2 (rate limiter и аутентификация JWT):**
  - `app/core/rate_limit.py`: атомарный Lua-скрипт (INCR + EXPIRE + TIME), `check_rate_limit`, `enforce_rate_limit`, `build_rate_limit_headers`, `get_client_ip`, `seconds_until_utc_midnight`; результат — dataclass `RateLimitResult` в `app/core/schemas.py`. Заголовки `X-RateLimit-Limit/Remaining/Reset` добавляются к успешным ответам и к ответам с доменными ошибками (через `request.state.rate_limit_headers`, объединяется в `handle_app_error`); при `429` добавляется `Retry-After`.
  - Все лимиты из §5.3 вынесены в `Settings` (`AUTH_RATE_LIMIT`, `AUTH_RATE_WINDOW_SECONDS` и т. д.) и описаны в `.env.example` / `.env` / `spec.md`.
  - `app/schemas/`: `auth.py` (`RegisterRequest`, `LoginRequest`, `TokenResponse`, `AuthResponse`, dataclass `IssuedTokens`), `user.py` (`UserResponse`), `utils.py` (`normalize_email`), `consts.py`. Email валидируется регулярным выражением без внешней зависимости `email-validator`.
  - `app/services/auth_service.py`: регистрация с проверкой уникального email и `IntegrityError`, аутентификация (единое сообщение для неверного email/пароля), выпуск пары токенов с записью `refresh:{user_id}:{jti}` в Redis, ротация с одноразовым удалением старого `jti`, идемпотентный отзыв.
  - `app/api/v1/auth.py`: `POST /register` (201), `POST /login`, `POST /refresh`, `POST /logout` (204), `GET /me`. Refresh cookie: `refresh_token`, `HttpOnly`, `SameSite=Lax`, `Secure` при `ENVIRONMENT=production`, путь `/api/v1/auth`. Помощники cookie — в `app/api/v1/utils.py`.
  - `app/api/deps.py`: `get_current_user` (Bearer JWT, проверка активности пользователя) и `auth_rate_limit` (`rl:auth:{ip}`). В этапе 6 сюда добавится `require_auth(scope)` для API-ключей.
  - Тесты: для интеграционных тестов с реальными PostgreSQL/Redis добавлены async-фикстуры `api_client` и очистка тестовых данных (`test-%@example.com`, `rl:*`, `refresh:*`); в `pyproject.toml` loop scope pytest-asyncio переведён на `session`, чтобы общий пул соединений SQLAlchemy/Redis не пересекал event loop'ы. В dev-`docker-compose.yml` порты БД/Redis проброшены на `127.0.0.1:15432` и `127.0.0.1:16379`.
- **2026-12-23 — Этап 7 (встроенный MCP-сервер `/mcp`):**
  - **Нюанс SDK:** установлен `mcp` 2.x, где `FastMCP` переименован в `MCPServer` (`from mcp.server.mcpserver import MCPServer, Context`), а инструменты объявляются через `@mcp_server.tool()`; клиент — `mcp.client.client.Client` + `mcp.client.streamable_http.streamable_http_client` (в тестах транспорт поверх `httpx2.ASGITransport`). В `app/mcp/server.py` используется `MCPServer`.
  - `app/mcp/auth.py`: `McpPrincipal` (api_key_id, owner_id, scopes), ASGI-middleware `McpAuthMiddleware` (проверка ключа из `X-API-Key`/`Authorization: Bearer shrt_...` через `authenticate_api_key`, `401` в едином JSON-формате при ошибке, лимит `rl:apikey:{key_id}` с `429`/`Retry-After`, добавление `X-RateLimit-*` к успешным ответам, сохранение principal в `scope["state"]["mcp_principal"]`); `get_mcp_principal`/`require_mcp_scope(ctx, scope)` для инструментов (при нехватке scope — `ToolError` с понятным текстом).
  - `app/mcp/server.py`: инструменты `shorten_url` (`links:write`, `created_via="mcp"`), `list_links` (`links:read`, пагинация/поиск/статус), `get_link` (`links:read`, по `link_id` или `short_code`), `update_link` (`links:write`, частичное обновление + `password`/`remove_password`), `delete_link` (`links:delete`, `{"deleted": true}`), `get_link_analytics` (`analytics:read`), `get_link_qr` (`qr:read`, SVG-строка или Base64 PNG). Все инструменты переиспользуют сервисы напрямую (`create_link`, `list_links`, `update_link`, `delete_link`, `get_link_analytics`, `get_qr_image`), ошибки `AppError`/`ValueError` переводятся в `ToolError`.
  - `app/mcp/utils.py`: `build_short_url`, `serialize_link`, `serialize_link_list`, `build_update_changes`, `encode_qr_result` (сериализация и разбор аргументов MCP).
  - `app/services/link_service.py`: добавлена `get_owned_link_by_code` (поиск своей ссылки по коду без учёта регистра для MCP и будущих нужд).
  - `app/main.py`: MCP Streamable HTTP приложение (`streamable_http_app(streamable_http_path="/mcp", transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))`, обёрнутое middleware) подключается через `Route("/mcp", endpoint=mcp_http_app, include_in_schema=False)` **после API, но до** redirect-роутера; в `lifespan` запускается `async with mcp_server.session_manager.run()`. DNS-rebinding защита отключена, т.к. сервис за Nginx; `/mcp` без trailing slash работает напрямую.
  - Тесты: `tests/test_mcp.py` — `401` без/неверный/отозванный/просроченный ключ, список инструментов, полный цикл shorten/list/get/update/analytics/QR/delete через официальный MCP-клиент, отказ при нехватке scopes, Bearer-заголовок, `429` по лимиту ключа на `/mcp`. Нюанс тестов: `StreamableHTTPSessionManager.run()` можно вызывать только один раз за процесс, поэтому в `tests/conftest.py` фикстура `client` больше не запускает lifespan (`TestClient(app)` без `with`), а MCP-сценарии с реальным транспортом выполняются внутри одного теста под `async with mcp_server.session_manager.run()`. Итог: `pytest` — 110 passed; `ruff`/`mypy` чисто; `radon cc app -s -n C` пуст; smoke через Nginx `:8080` и реальный MCP-клиент прошёл.
- **2026-12-23 — Этап 6 (API-ключи и проверка scopes):**
  - `app/core/types.py`: тип `ApiKeyScope` (`links:read`, `links:write`, `links:delete`, `analytics:read`, `qr:read`), реэкспортирован из `app.core`; в `app/core/consts.py` добавлен префикс лимита `rl:apikey:` (`RATE_LIMIT_API_KEY_PREFIX`).
  - `app/schemas/api_key.py`: `ApiKeyCreateRequest` (имя 1–100, непустой список scopes, нормализация `expires_at` в UTC), `ApiKeyResponse` (метаданные без `plain_key`/`key_hash`), `ApiKeyCreateResponse` (одноразовый `plain_key`).
  - `app/services/api_key_service.py`: `create_api_key` (генерация `shrt_...`, сохранение только SHA-256 хэша и префикса, возврат `(ApiKey, plain_key)`), `list_api_keys` (свой список, новые сверху), `get_owned_api_key` (чужая → `404`), `revoke_api_key` (идемпотентный отзыв), `authenticate_api_key` (проверка формата/хэша/`is_revoked`/`expires_at`/активности владельца, троттлинг `last_used_at` раз в `API_KEY_LAST_USED_THROTTLE_SECONDS`).
  - `app/api/v1/api_keys.py`: `GET/POST /api/v1/api-keys`, `DELETE /api/v1/api-keys/{key_id}` — только по JWT через `get_current_user`.
  - `app/api/deps.py`: `extract_api_key_from_request` (`X-API-Key` или `Authorization: Bearer shrt_...`), `authorize_api_key_request` (проверка scope → `403` при нехватке, лимит `rl:apikey:{key_id}` через `enforce_rate_limit`, установка `request.state.created_via="api_key"`), `require_auth(scope)` — единая зависимость для JWT (все права) и API-ключей. `get_current_user` оставлен для `/auth/me` и `/api-keys` (только JWT).
  - Все `/api/v1/links/*` переведены на `require_auth`: создание/обновление — `links:write`, список/чтение — `links:read`, удаление — `links:delete`, QR — `qr:read`, аналитика — `analytics:read`. При создании ссылки по API-ключу `created_via="api_key"` (`get_request_created_via` из `app/api/utils.py`), по JWT — `"web"`.
  - Настройка `API_KEY_LAST_USED_THROTTLE_SECONDS=60` добавлена в `Settings`, `.env`, `.env.example`, `spec.md`.
  - Тесты: `tests/test_api_keys.py` — создание/список/отзыв, одноразовость `plain_key` и отсутствие хэша в БД/ответах, заголовки `X-API-Key`/Bearer, `created_via`, проверка всех scopes (`403`), чужие ссылки (`404`), неверный/просроченный ключ (`401`), запрет `/api-keys` по API-ключу, лимит `rl:apikey` (`429` + заголовки), троттлинг `last_used_at`. Итог: `pytest` — 107 passed; `ruff`/`mypy` чисто; `radon cc app -s -n C` пуст; smoke через Nginx `:8080` прошёл.
- **2026-12-23 — Этап 5 (аналитика кликов, GeoIP и QR-коды):**
  - `app/services/geoip_service.py`: ленивый читатель `geoip2.database.Reader` по `GEOIP_DB_PATH`, `get_geoip_reader`, `lookup_ip_location` (возвращает `GeoLocation` из `app/services/types.py`, при отсутствии/ошибке файла — `None`), `close_geoip_reader` (вызывается в `lifespan`). База открывается повторно при смене пути.
  - `app/services/analytics_service.py`: `record_click` (открывает собственную сессию `AsyncSessionLocal`, разбирает UA через `user-agents`, нормализует referer, считает `compute_visitor_hash`, пишет `ClickEvent`, атомарно инкрементирует `links.clicks_count`), `get_link_analytics` (итоги, `timeseries` по дням с заполнением нулями, срезы referer/браузер/ОС/устройства/страны/города; `null` → `Direct`/`Unknown`; referer и города — топ-10). Период задаётся `resolve_analytics_period` из `app/services/utils.py` (таймзона IANA через `ZoneInfo`, по умолчанию 7 дней; ошибки → `InvalidQueryError`).
  - `app/services/qr_service.py`: `render_qr_image` (`segno`, SVG/PNG, размер 128..1024, масштаб кратен модулям), `get_qr_image` (кэш `qr:{code_lower}:{fmt}:{size}` на `QR_CACHE_TTL_SECONDS`; из-за текстового Redis-клиента бинарное изображение хранится в base64, повреждённое значение перегенерируется). `invalidate_qr_cache` из `app/services/utils.py` вызывается при удалении ссылки в `delete_link`.
  - Интеграция: `redirect_short_code` и `verify_public_link_password` ставят `record_click` в `BackgroundTasks` только при успешном целевом переходе/проверке пароля.
  - API: `app/api/v1/analytics.py` — `GET /api/v1/links/{link_id}/analytics?from=&to=&tz=UTC` (схемы в `app/schemas/analytics.py`); в `links.py` — `GET /api/v1/links/{link_id}/qr?format=svg|png&size=256` (сейчас JWT, в этапе 6 — `require_auth(scope)`). `InvalidQueryError` добавлен в `app/core/exceptions.py` (`422`, код `invalid_query`).
  - Настройки: `qr_cache_ttl_seconds` (`QR_CACHE_TTL_SECONDS=3600` в `.env`/`.env.example`/`spec.md`); в зависимости добавлен `tzdata` (нужен `zoneinfo` на Windows и в slim-образах). В `tests/conftest.py` очистка дополнена `qr:*`.
  - Тесты: `tests/test_analytics.py` (запись кликов и метаданных, verify только при успехе, GeoIP fallback/мок, агрегация и таймзоны, валидация/доступ), `tests/test_qr.py` (SVG/PNG, кэш и его попадание, валидация, доступ, очистка при удалении, восстановление повреждённого кэша). Итог: `pytest` — 99 passed; `ruff`/`mypy` чисто; smoke через Nginx `:8080` прошёл (в контейнере после пересборки образа с `tzdata`).
  - По замечанию пользователя `get_link_analytics` разбита на короткие функции: оркестрация осталась в `analytics_service.py`, SQL-запросы вынесены в публичные функции `build_click_conditions`, `fetch_click_totals`, `fetch_click_timeseries`, `fetch_named_counts`, `fetch_*_counts` в `app/services/utils.py`; правило о коротких функциях и разбиении через `utils.py` добавлено в раздел «Структура кода и читаемость».
  - По замечанию пользователя добавлена проверка цикломатической сложности `radon` (`radon>=6.0.1` в dev-зависимостях): правило «C и выше — разбиваем» зафиксировано в `AGENTS.md`, команда `radon cc app -s -n C` должна давать пустой вывод. Разбиты функции, имевшие сложность C: `validate_url` (`normalize_url_candidate`, `parse_valid_url`, `is_own_host` в `app/core/reserved.py`), `decode_token` (`extract_token_claims`, `require_string_claim`, `require_numeric_claim`, `parse_token_type`, `parse_user_id` в `app/core/security.py`), `parse_user_agent` (`normalize_ua_family`, `detect_device_type` в `app/services/utils.py`).
- **2026-12-23 — Этап 4 (редиректы, кэш Redis и защита паролем):**
  - `app/services/redirect_service.py`: `build_cached_link` (схема `CachedLink` из `app/schemas/redirect.py`, без `password_hash`, с `has_password`), `resolve_link_for_redirect` (чтение `link:{code_lower}` из Redis, при промахе — запрос в PostgreSQL без учёта регистра и прогрев кэша на `LINK_CACHE_TTL_SECONDS`, повреждённый JSON удаляется, несуществующие коды не кэшируются), `find_link_by_code`, `verify_link_password` (проверка `404` → `410` → `401` и Argon2id-пароля по актуальной записи БД), `is_cached_link_expired`.
  - `app/api/redirect.py`: `GET /{short_code}`, подключается в `app/main.py` **после** `health_router` и `api_router`. Браузеру: `302` на цель, `/p/{code}`, `/expired?code={code}`, `/404`; JSON-клиентам (`Accept: application/json`): `401 {"requires_password": true}`, `404`, `410`. Редиректы содержат `Cache-Control: no-store` и `X-RateLimit-*`; для JSON-ошибок заголовки лимита добавляются через `request.state.rate_limit_headers`.
  - `app/api/deps.py`: добавлены `redirect_rate_limit` (`rl:redir:{ip}`, 300/мин) и `password_attempt_rate_limit` (`rl:pwd:{code_lower}:{ip}`, 10/10 мин). Константы префиксов — в `app/core/consts.py`, пути SPA — в `app/api/consts.py`, утилиты `wants_json_response` и `build_no_store_headers` — в `app/api/utils.py`.
  - `app/api/v1/public_links.py`: добавлен `POST /api/v1/public/links/{short_code}/verify` (схемы `PasswordVerifyRequest`/`PasswordVerifyResponse`). Фоновая запись кликов через `BackgroundTasks` подключается в этапе 5.
  - `app/core/exceptions.py`: добавлен `GoneError` (`410 Gone`, код `gone`); в `Settings` добавлен `link_cache_ttl_seconds` (`LINK_CACHE_TTL_SECONDS`, описано в `.env.example`/`.env`/`spec.md`).
  - `nginx/nginx.conf`: regex-location односегментных коротких кодов (`^/[a-z0-9_-]{1,32}$`, только `GET`/`HEAD`) проксируется в backend; зарезервированные SPA/системные пути исключены и обрабатываются прежними location/фронтендом. Regex в nginx обязательно заключать в кавычки из-за `{1,32}`.
  - Тесты: `tests/test_redirect.py` — кэш и инвалидация при update/delete, повреждённый JSON, `302`/`404`/`410`/`401` для браузера и JSON, `has_password` в кэше без хэша, verify и его rate limit, лимит редиректов `429`. Итог: `pytest` — 89 passed (после правки одного теста — 89), `ruff`/`mypy` чисто; smoke через Nginx `:8080` подтвердил редиректы, защиту паролем и SPA-маршруты.
- **2026-12-19 — Этап 3 (сервис ссылок и гостевой эндпоинт):**
  - `app/services/link_service.py`: `create_link` (алиас через `validate_alias`, URL через `validate_url`, пароль Argon2id, Base62-код с повтором при `IntegrityError` до `MAX_CODE_GENERATION_ATTEMPTS`), `create_guest_link` (TTL из `GUEST_LINK_TTL_DAYS`, `created_via='guest'`), `get_owned_link` (чужая ссылка → `404`), `list_links` (пагинация, поиск `ilike` по коду/URL/заголовку, статусы `all|active|inactive|expired`, сортировка `created_at|clicks_count`), `update_link` (частичное обновление по `changes`, смена/снятие пароля), `delete_link`; обновление и удаление инвалидируют `link:{code_lower}` в Redis.
  - `app/services/utils.py` и `app/services/consts.py`: `generate_short_code`, `build_link_cache_key`, `invalidate_link_cache`, алфавит Base62, лимиты страниц; `app/services/types.py`: `CreatedVia`, `LinkStatus`, `LinkSort`.
  - `app/schemas/link.py`: `GuestLinkCreateRequest` (`extra="forbid"`), `GuestLinkResponse` (поля строго по §6.3), `CreateLinkRequest`, `UpdateLinkRequest` (взаимоисключающие `password`/`remove_password`), `LinkResponse` (без `password_hash`, с `has_password` и `short_url`), `LinkListResponse` (`items`, `total`, `page`, `page_size`, `pages`); `normalize_datetime` добавлена в `app/schemas/utils.py`.
  - `app/api/v1/public_links.py`: `POST /api/v1/public/links` с зависимостью `guest_create_rate_limit` (`app/api/deps.py`, ключ `rl:guest:create:{ip}`, окно до полуночи UTC, `GUEST_DAILY_LIMIT`); в `creator_ip_hash` пишется только солёный SHA-256 хэш IP.
  - `app/api/v1/links.py`: `POST/GET /api/v1/links`, `GET/PATCH/DELETE /api/v1/links/{link_id}`; пока используется `get_current_user` (JWT), в этапе 6 он будет заменён на `require_auth(scope)` для API-ключей. `build_short_url` и `build_link_response` — в `app/api/v1/utils.py`.
  - Тесты: `tests/test_public_links.py` (5/сутки, 6-я → 429, лишние поля → 422, `invalid_url`), `tests/test_links.py` (CRUD, владение, алиасы, фильтры/поиск/пагинация/сортировка, пароли, инвалидация кэша). В `tests/conftest.py` тестовый клиент ходит с фиксированным IP `203.0.113.10`, а очистка удаляет гостевые ссылки с его `creator_ip_hash`, пользователей `test-%@example.com` и ключи `rl:*`, `refresh:*`, `link:*`.
- **2026-12-23 — Этап 8 (база фронтенда, авторизация и главная для гостей):**
  - Инфраструктура фронтенда: подключены `vue-router` (history-режим), `pinia`, `vue-i18n` (Composition API, `legacy: false`), Tailwind CSS v4 с class-based тёмной темой через `@custom-variant dark (&:where(.dark, .dark *));` в `frontend/src/style.css`; тема и язык сохраняются в `localStorage` (`shortify.theme`, `shortify.locale`), начальный язык — из браузера с fallback `ru`, начальная тема — из `prefers-color-scheme`.
  - `frontend/src/api/client.ts`: axios-инстанс с access JWT только в памяти (модульная переменная + `setAccessToken`/`getAccessToken`), `withCredentials: true`, интерцептором `Authorization` и single-flight обновлением через отдельный `refreshClient` (`POST /api/v1/auth/refresh`) при `401`; флаги `skipAuth`/`skipAuthRefresh`/`_retried` через module augmentation axios; при неудачном refresh вызывается зарегистрированный обработчик истечения сессии. В `main.ts` обработчик очищает auth-стор, показывает toast и редиректит защищённые маршруты на `/login?redirect=...`.
  - API-модули: `src/api/auth.ts` (`registerAccount`, `loginAccount`, `logoutAccount`, `fetchCurrentUser`), `src/api/links.ts` (`createGuestLink`, `verifyLinkPassword`), типы контракта в `src/types/api.ts`, разбор ошибок API и локализация по кодам в `src/utils/errors.ts`, валидация email в `src/utils/validation.ts`; общие константы — `src/consts.ts`.
  - Pinia-сторы: `stores/ui.ts` (тема, локаль, toast-очередь) и `stores/auth.ts` (пользователь, `isAuthenticated`, `initialize` через refresh cookie + `/auth/me`, `login`, `register`, `logout`, `refreshSession`, `clearSession`).
  - Роутер: `/`, `/login`, `/register`, `/dashboard`, `/p/:code`, `/expired`, `/404` и catch-all → `/404`; guards проверяют `requiresAuth` (редирект на login с `redirect`) и `guestOnly` (редирект авторизованного на dashboard), заголовок документа обновляется при навигации и смене языка.
  - UI-компоненты: `common/Button`, `Input`, `Modal`, `Badge`, `CopyButton`, `Toast`; `layout/AppNavbar` (адаптивное меню, состояние авторизации, выход), `LanguageSwitcher` (RU/EN), `ThemeToggle`, `AppFooter`.
  - Экраны: `HomeView` (гостевая форма только с URL, бейдж квоты `X / 5`, результат с копированием и сроком действия, блок исчерпания квоты с CTA, сетка возможностей аккаунта), `LoginView`, `RegisterView`, `PasswordGateView` (неверный пароль/429/404/410), `ExpiredView`, `NotFoundView`; добавлен временный `DashboardView`-заглушка для защищённого маршрута (полный кабинет — в этапе 9). Вся видимая текстовая часть интерфейса вынесена в `src/i18n/ru.json` и `en.json`.
  - **Нюанс vue-i18n:** символ `@` в сообщениях (например, placeholder `you@example.com`) является служебным синтаксисом linked message и ломает компиляцию сообщения; в JSON его нужно экранировать как `{'@'}`.
  - Проверка: `npm run typecheck` и `npm run build` проходят без ошибок; smoke через Nginx `:8080` подтвердил гостевой flow (квота 5 → 4 → ... → 0, на 6-й попытке 429 и понятный блок с CTA), переключение RU/EN и темы с сохранением после перезагрузки, регистрацию/вход/выход, восстановление сессии по refresh cookie после перезагрузки, редирект защищённого маршрута и экран пароля (неверный/верный пароль), `/expired` и `/404`.
- **2026-12-23 — Этап 9 (личный кабинет, аналитика, QR и API-ключи / MCP):**
  - API-модули: `src/api/links.ts` дополнен `createLink`, `listLinks`, `getLink`, `updateLink`, `deleteLink`, `getLinkQrImage` (blob); добавлены `src/api/analytics.ts` (`getLinkAnalytics`) и `src/api/apiKeys.ts` (`listApiKeys`, `createApiKey`, `revokeApiKey`); типы контракта расширены в `src/types/api.ts`.
  - Утилиты и стор: `src/utils/format.ts` (локализованное форматирование дат/чисел и конвертация `datetime-local` ↔ ISO), `src/utils/download.ts` (скачивание Blob), `src/utils/links.ts` (вычисление статуса ссылки), `src/stores/links.ts` (фильтры, пагинация, загрузка с защитой от устаревших ответов и CRUD-операции).
  - `DashboardView`: быстрая форма создания (`ShortenerForm`) с URL, кастомным алиасом, заголовком, TTL и паролем; поиск с debounce, фильтры по статусу, сортировка, пагинация, сброс фильтров, пустые состояния; `LinkTable` (адаптивная таблица на десктопе и карточки на мобильных) с копированием, QR, аналитикой, переключением активности, редактированием и удалением; `LinkModal` (частичное обновление, смена/снятие пароля) и подтверждение удаления.
  - `QrModal`: SVG-предпросмотр через blob URL, копирование короткой ссылки и скачивание QR в SVG/PNG (`shortify-{code}.svg|png`) через эндпоинт `/api/v1/links/{id}/qr`.
  - `LinkAnalyticsView` (маршрут `/analytics/:linkId`): KPI-карточки (`StatCard`), фильтр периода `from`/`to` с пресетами 7/30 дней, таймзона браузера, валидация диапазона, линейный график Chart.js (`ClicksChart` с учётом темы) и 6 срезов (`BreakdownList`: referer, браузеры, ОС, устройства, страны, города) с локализацией `Direct/Unknown` и типов устройств.
  - `ApiKeysView` (маршрут `/keys`): адаптивная таблица ключей (`ApiKeyTable`: имя, префикс, бейджи scopes, срок действия, последнее использование, статус, отзыв с подтверждением), модалка создания (`CreateApiKeyModal`) с чекбоксами scopes, сроком действия, валидацией и экраном одноразового показа `plain_key` с предупреждением; карточка `McpGuideCard` с точным URL `{origin}/mcp`, копируемым JSON-сниппетом конфигурации и пояснением про scopes.
  - Навигация/роутинг: добавлены ссылки `API-ключи` в `AppNavbar` (десктоп и мобильное меню), маршруты `/keys` и `/analytics/:linkId` с `requiresAuth`; `DashboardView`, `ApiKeysView` и `LinkAnalyticsView` переведены на ленивую загрузку (`() => import(...)`), чтобы вынести Chart.js в отдельный чанк (предупреждение Vite о чанке >500 kB исчезло).
  - i18n: RU/EN полностью синхронизированы (315 ключей в каждом, ошибок компиляции `@intlify/message-compiler` — 0); для кнопки QR используется отдельный ключ `links.qrAction`, т.к. `links.qr` — вложенный объект переводов.
  - Проверка: `npm run typecheck` и `npm run build` проходят без ошибок; smoke через Nginx `:8080` в браузере подтвердил создание/редактирование/снятие пароля/включение-отключение/поиск/удаление ссылок, QR-превью и скачивание SVG/PNG, аналитику с реальными кликами (3 клика / 1 уникальный, срезы), валидацию дат и пресеты, создание API-ключа с одноразовым секретом и отзыв, карточку MCP, RU/EN на всех новых экранах и ленивую загрузку маршрутов; smoke-данные и ключи Redis очищены.
- **2026-12-24 — Этап 10 (подготовка к продакшену, CI и финальная проверка):**
  - `nginx/nginx.prod.conf`: HTTP `:80` только ACME (`/.well-known/acme-challenge/`, webroot `/var/www/certbot`) и `301` на HTTPS; HTTPS `:443` с TLS 1.2/1.3 (`/etc/nginx/certs/fullchain.pem`, `privkey.pem`), HSTS, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `server_tokens off`, gzip, `http2 on`, `X-Real-IP`/`X-Forwarded-For/Proto/Host/Port`. `/assets/` кэшируются (`proxy_cache_path` + `Cache-Control: public, max-age=31536000, immutable`, HSTS-заголовки продублированы в location'ах с `add_header`, т.к. nginx не наследует их при наличии собственного `add_header`). Для API/MCP/health/редиректов `proxy_cache off` + `map $upstream_http_cache_control $shortify_cache_control` (если backend задал `Cache-Control`, например QR `public, max-age=3600`, он сохраняется; иначе подставляется `no-store`).
  - `nginx/certs/README.md` + `.gitkeep` и `nginx/acme/` + `.gitkeep`: каталоги для TLS-сертификатов (сами `*.pem/*.key` в `.gitignore`) и ACME-челленджей; для smoke генерировался самоподписанный сертификат через `alpine/openssl`.
  - `docker-compose.prod.yml`: `restart: always`, healthcheck для `db`, `redis`, `backend`, `frontend`, `nginx`, `security_opt: no-new-privileges:true`; наружу опубликованы только `80`/`443` nginx (порты БД/Redis/backend не пробрасываются); named volumes `postgres_data`, `redis_data`; GeoIP `./data:/data:ro`; `ENVIRONMENT=production` для backend; `GEOIP_DB_PATH=/data/GeoLite2-City.mmdb`; конфиг nginx и сертификаты монтируются read-only.
  - `frontend/Dockerfile` переведён на runtime-образ `nginxinc/nginx-unprivileged:1.27-alpine` (non-root UID 101) с прослушиванием порта `8080`; `frontend/nginx.conf` (`listen 8080`) и dev `nginx/nginx.conf` (upstream `frontend:8080`) синхронизированы. `backend/Dockerfile` копирует `app/`, `alembic/`, `alembic.ini` до `pip install .` и работает от `appuser` (UID 1000).
  - `.github/workflows/ci.yml`: jobs `backend` (Postgres 16 + Redis 7 сервисы, `ruff check`, `ruff format --check`, `mypy`, `radon`, `alembic upgrade head`, `pytest`), `frontend` (`npm ci`, `npm run typecheck`, `npm run build`), `docker` (сборка образов backend/frontend и `docker compose -f docker-compose.prod.yml config`).
  - `README.md` переписан на русском: возможности и матрица 4 режимов, быстрый старт, полное описание `.env`, GeoLite2, примеры API (гость, аккаунт, API-ключи, редиректы/аналитика/QR), настройка MCP и таблица инструментов, продакшен-развёртывание с TLS, структура проекта, локальные проверки и CI.
  - Проверка: `ruff check`, `ruff format --check`, `mypy app tests`, `radon cc app -s -n C` — чисто; `pytest` — 110 passed; `npm run typecheck` и `npm run build` — без ошибок; `docker compose -f docker-compose.prod.yml config` валиден; прод-стек собран и поднят, Nginx `nginx -t` успешно; smoke через HTTPS `:443` подтвердил все 4 режима (гость включая `422` на лишние поля и `302`; аккаунт включая `Secure`+`HttpOnly` refresh-cookie, пароль ссылки `401`/`200`, аналитику, QR и ротацию refresh; API-ключ включая `created_via=api_key`, список, запрет `/api/v1/api-keys` и сохранение QR `Cache-Control`; MCP реальным клиентом: список 7 инструментов, `shorten_url` с `created_via=mcp`, `get_link_qr`, `delete_link`), HTTP→HTTPS `301`, HSTS/security-заголовки, gzip и immutable-кэш `/assets`; smoke-данные и ключи Redis очищены, временные `.env` и самоподписанные сертификаты удалены; чек-лист приёмки §10 в `spec.md` отмечен выполненным.
- **2026-12-24 — Этап 11 (базовый контур наблюдаемости):**
  - `spec.md`: добавлен §11 «Мониторинг, логирование и наблюдаемость» (принципы приватности/кардинальности, формат логов, таблица метрик, алерты, рекомендованный стек, чек-лист) и этапы 11–13 в план разработки; в §2.2/§3/§8 добавлены `prometheus-client`, новые модули и `LOG_LEVEL`. Этап 11 отмечен выполненным.
  - `app/core/logging.py`: `JsonLogFormatter` (JSON в `stderr`, UTC ISO-время, `service`, `logger`, `message`, `request_id` из `ContextVar`, `exception`/`stack`, произвольные `extra`), `configure_logging()` (уровень из `LOG_LEVEL`, отключение дублирующего `uvicorn.access`, проброс `uvicorn.error` в JSON), `bind_request_id`/`reset_request_id`/`get_request_id`; редакция секретов `redact_log_value` (ключи с `password/token/authorization/cookie/secret/api_key/api-key/apikey/plain_key/credential` → `[REDACTED]`, в строках маскируются `shrt_...` и `Bearer ...`, рекурсивно для словарей/списков).
  - `app/core/middleware.py`: чистый ASGI `RequestContextMiddleware` (не ломает стриминг MCP): принимает `X-Request-ID` по шаблону `^[A-Za-z0-9._-]{1,64}$` или генерирует `uuid4().hex`, кладёт в `scope["state"]["request_id"]` и `ContextVar`, возвращает в ответе, пишет JSON access-лог `shortify.access` (`event`, `request_id`, `method`, `path` без query и обрезанный до 256, `route`, `status_code`, `duration_ms`, опционально `auth_method`/`created_via`; `ERROR` для 5xx) и обновляет HTTP-метрики; необработанные исключения передаёт в `handle_unhandled_exception` с сохранением `request_id`; не-HTTP scope пропускается.
  - `app/core/metrics.py` + `app/api/metrics.py`: `prometheus-client`; метрики `shortify_http_requests_total{method,route,status}`, `shortify_http_request_duration_seconds{method,route}`, `shortify_redirects_total{result}`, `shortify_links_created_total{created_via}`, `shortify_rate_limit_exceeded_total{scope}`; внутренний `GET /metrics` (вне OpenAPI, `Cache-Control: no-store`), реэкспорт из `app.core`/`app.api`; метрики подключены в `redirect_short_code` (все исходы), `create_link` (оба пути), `enforce_rate_limit` (при `429`, scope по префиксу ключа). `metrics` добавлен в `RESERVED_ALIASES` и исключён из regex коротких кодов.
  - **Нюанс FastAPI 0.168:** `scope["route"].path` у вложенных роутеров (`_IncludedRouter`) не содержит префикс `/api/v1`; middleware нормализует шаблон (`/api/v1/...`), если запрос пришёл по этому префиксу. Для несовпавших маршрутов метка `route="unmatched"`.
  - `app/main.py`: `configure_logging()` в `create_app()`, `RequestContextMiddleware` подключается после CORS (оказывается внешним middleware), `metrics_router` подключается до redirect-роутера; `app/api/__init__.py` реэкспортирует `metrics_router` и `redirect_router`.
  - Nginx dev/prod: JSON `log_format shortify_json` (`request_id="$request_id"`, method/path без query/status/duration/bytes/upstream_time, без `remote_addr`), `access_log` в JSON, `proxy_set_header X-Request-ID $request_id` для backend-локаций, `location = /metrics { return 404; }` в обоих серверах (HTTP/HTTPS); Nginx перезаписывает входящий `X-Request-ID` своим `$request_id`, backend его принимает.
  - `docker-compose.prod.yml`: YAML-якорь `x-logging` (`json-file`, `max-size: 10m`, `max-file: 5`) подключён ко всем сервисам. `Settings.log_level` (`LOG_LEVEL=INFO`) добавлен в `.env.example`, README и §8.
  - `geoip_service.py`: убран сырой IP из debug-лога ошибки GeoIP (требование приватности).
  - Тесты `tests/test_observability.py` (7 тестов): генерация/валидация/возврат `X-Request-ID`, JSON access-лог с полями и отсутствием query string, обработка необработанного исключения с `X-Request-ID`, редакция секретов в `JsonLogFormatter`, инкремент HTTP-метрик middleware, доменные счётчики и `/metrics`, резерв алиаса `metrics`.
  - Проверка: `ruff check`, `ruff format --check`, `mypy app tests`, `radon cc app -s -n C` — чисто; `pytest` — 117 passed; dev Nginx `nginx -t` и `docker compose -f docker-compose.prod.yml config` валидны; прод-стек пересобран, smoke через HTTPS снова прошёл все 4 режима, подтверждены `X-Request-ID`, совпадающий в JSON-логах Nginx и backend, публичный `/metrics` → `404`, внутренний `backend:8000/metrics` → `200` с метриками; smoke-данные, ключи Redis, временные `.env` и сертификаты очищены.

---

## 3. Текущее состояние проекта

- **Готово:**
  - `spec.md`, `AGENTS.md`, `README.md`.
  - **Этап 0 завершён и проверен:** `docker compose up -d --build` поднимает `db`, `redis`, `backend`, `frontend`, `nginx`; `GET http://localhost:8080/health` → `{"status":"ok","db":"ok","redis":"ok","geoip":false}`; фронтенд отдаётся на `http://localhost:8080/`; `pytest`, `ruff` и `mypy` зелёные; `npm run build` проходит.
  - **Этап 1 завершён и проверен:** миграции `0001`–`0004` применяются и пошагово откатываются в контейнере (`alembic upgrade head`, `alembic downgrade -1`, `alembic check` — без расхождений); `pytest` — 54 passed; `ruff`, `mypy` — чисто.
  - **Этап 2 завершён и проверен:** rate limiter на Redis и аутентификация JWT (`/api/v1/auth/register|login|refresh|logout|me`) реализованы; `pytest` — 66 passed (включая интеграционную цепочку регистрация → логин → `me` → refresh с ротацией → logout и тест `429` с заголовками `X-RateLimit-*`); `ruff`, `mypy` — чисто; smoke-проверка через Nginx `:8080` прошла.
  - **Этап 3 завершён и проверен:** сервис ссылок, строгий гостевой эндпоинт `POST /api/v1/public/links` (только `original_url`, 5/сутки UTC на IP) и CRUD `/api/v1/links` с проверкой владельца и инвалидацией кэша Redis реализованы; `pytest` — 78 passed; `ruff`, `mypy` — чисто; smoke-проверка через Nginx `:8080` прошла.
  - **Этап 4 завершён и проверен:** редиректы `GET /{short_code}` с кэшем Redis и fallback в PostgreSQL, обработка неактивных/истёкших/защищённых паролем/несуществующих ссылок для браузера и JSON, `POST /api/v1/public/links/{short_code}/verify` с rate limit и маршрутизация односегментных кодов в Nginx реализованы; `pytest` — 89 passed; `ruff`, `mypy` — чисто; smoke-проверка через Nginx `:8080` прошла.
  - **Этап 5 завершён и проверен:** фоновая запись кликов через `BackgroundTasks` (редирект и verify), локальный GeoIP с graceful fallback, аналитика с временным рядом и срезами, QR-коды SVG/PNG с кэшем Redis и эндпоинты `/api/v1/links/{link_id}/analytics` и `/qr` реализованы; `pytest` — 99 passed; `ruff`, `mypy` — чисто; smoke через Nginx `:8080` прошёл.
  - **Этап 6 завершён и проверен:** API-ключи (`/api/v1/api-keys`, одноразовый `plain_key`, SHA-256 в БД, отзыв), единая зависимость `require_auth(scope)` для JWT/API-ключей, проверка всех scopes на `/api/v1/links/*`, аналитике и QR, лимит `rl:apikey:{key_id}`, троттлинг `last_used_at` и `created_via='api_key'` реализованы; `pytest` — 107 passed; `ruff`, `mypy`, `radon` — чисто; smoke через Nginx `:8080` прошёл.
  - **Этап 7 завершён и проверен:** встроенный MCP-сервер `/mcp` (Streamable HTTP, middleware API-ключа, 7 инструментов с проверкой scopes, `created_via='mcp'`, лимит ключа, lifespan-интеграция) реализован; `pytest` — 110 passed; `ruff`, `mypy`, `radon` — чисто; smoke через Nginx и реальный MCP-клиент прошёл.
  - **Этап 8 завершён и проверен:** база фронтенда (Vue Router, Pinia, `vue-i18n` RU/EN, светлая/тёмная темы), типизированный axios-клиент с JWT в памяти и single-flight refresh, layout/UI-компоненты, гостевая главная с квотой, страницы входа/регистрации/пароля/истечения/404, защита `/dashboard` реализованы; `npm run typecheck` и `npm run build` проходят без ошибок; smoke через Nginx `:8080` в браузере подтвердил все сценарии DoD этапа (данные smoke-проверки очищены).
  - **Этап 9 завершён и проверен:** личный кабинет с формой создания, поиском/фильтрами/сортировкой/пагинацией и CRUD ссылок, редактирование и смена/снятие пароля, подтверждение удаления, QR-модалка с превью и скачиванием SVG/PNG, страница аналитики с KPI, графиком Chart.js и срезами по referer/браузерам/ОС/устройствам/странам/городам, управление API-ключами с одноразовым показом секрета и карточка настройки MCP реализованы; `npm run typecheck` и `npm run build` проходят без ошибок (без предупреждения о размере чанка); smoke через Nginx `:8080` в браузере подтвердил сценарии на RU и EN (данные smoke-проверки очищены).
  - **Этап 10 завершён и проверен:** продакшен-конфигурация Nginx (`nginx/nginx.prod.conf`: HTTPS/TLS, HTTP→HTTPS, ACME, security-заголовки, gzip, кэш `/assets`, `no-store` для API/редиректов с сохранением `Cache-Control` QR), `docker-compose.prod.yml` (healthchecks, restart-политики, named volumes, отсутствие проброса БД/Redis, read-only GeoIP, non-root frontend/backend, `no-new-privileges`), CI (`.github/workflows/ci.yml`: backend/frontend/docker) и `README.md` готовы; `ruff check`, `ruff format --check`, `mypy`, `radon` — чисто; `pytest` — 110 passed; `npm run typecheck` и `npm run build` — без ошибок; `docker compose -f docker-compose.prod.yml config` валиден; прод-стек собран и проверен smoke-сценарием через HTTPS по всем 4 режимам доступа (Гость, Аккаунт, API-ключ, MCP) с очисткой тестовых данных.
  - **Этап 11 завершён и проверен (наблюдаемость):** JSON-логи (`app/core/logging.py`: `JsonLogFormatter`, редакция секретов, `LOG_LEVEL`), `RequestContextMiddleware` (`X-Request-ID`, access-лог `shortify.access`, обработка исключений с сохранением `request_id`), Prometheus-метрики (`app/core/metrics.py`, внутренний `GET /metrics`: HTTP/редиректы/созданные ссылки/отказы rate limit), JSON-логи Nginx с `$request_id` и передачей `X-Request-ID`, блокировка `/metrics` снаружи (`404`), резерв алиаса `metrics`, ротация Docker-логов в `docker-compose.prod.yml`; `ruff check`, `ruff format --check`, `mypy`, `radon` — чисто; `pytest` — 117 passed; прод-smoke подтвердил метрики, `X-Request-ID` и JSON-логи (данные и временные файлы очищены).
- **Следующий шаг:** **Этап 12** — стек мониторинга (Prometheus + Grafana + Loki + exporters + Alertmanager, `docker-compose.monitoring.yml`), расширенные метрики MCP/кэша/фоновых задач, дашборды и алерты по §11 и этапу 12 `spec.md`.
