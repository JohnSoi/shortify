# Shortify — Техническая спецификация и поэтапный план разработки

> **Назначение:** Единый источник правды для ИИ-агентов и разработчиков, создающих **Shortify** — полнофункциональный сервис коротких ссылок на **FastAPI**, **PostgreSQL**, **Redis**, **Vue 3 (TypeScript)** со встроенным **MCP-сервером**.
>
> Выполняйте этапы строго последовательно. Не пропускайте проверку критериев готовности (DoD) в конце каждого этапа.

---

## 1. Обзор продукта

**Shortify** — self-hosted сервис сокращения ссылок, готовый к продакшену, с поддержкой **четырёх режимов доступа**, аналитикой кликов и локальной базой GeoIP, генерацией QR-кодов, кэшированием и rate limiting на Redis, двуязычным интерфейсом (**RU / EN**) и интеграцией с ИИ-агентами через **MCP**.

### 1.1 Матрица режимов доступа

| Возможность | Гость | Аккаунт (JWT) | API-ключ | MCP (через API-ключ) |
|---|---|---|---|---|
| Создание случайной короткой ссылки | Да (**5 / день / IP**) | Да | Да (`links:write`) | Да (`links:write`) |
| Кастомный алиас | Нет | Да | Да (`links:write`) | Да (`links:write`) |
| Срок действия (TTL) | Нет (системный дефолт) | Да | Да (`links:write`) | Да (`links:write`) |
| Защита паролем | Нет | Да | Да (`links:write`) | Да (`links:write`) |
| Просмотр списка своих ссылок | Нет | Да | Да (`links:read`) | Да (`links:read`) |
| Редактирование / отключение / удаление | Нет | Да | Да (`links:write` / `links:delete`) | Да (`links:write` / `links:delete`) |
| Аналитика кликов и GeoIP | Нет | Да | Да (`analytics:read`) | Да (`analytics:read`) |
| Генерация QR-кода (SVG/PNG) | Нет | Да | Да (`qr:read`) | Да (`qr:read`) |
| Управление API-ключами | Нет | Да | Нет | Нет |
| Лимиты запросов | Строгий (5 созданий/день) | Стандартный | Настраиваемый на ключ | Как у привязанного API-ключа |

> **Строгая политика для гостей:** Гостевой запрос принимает **только** поле `original_url` на `POST /api/v1/public/links`. Любые дополнительные параметры (алиас, TTL, пароль, аналитика, QR) для гостей **недоступны и отклоняются**. В ответе возвращаются только `short_code`, `short_url`, `expires_at` и `quota_remaining`.

### 1.2 Ключевые возможности
1. **Создание коротких ссылок и редиректы:** генерация кодов в Base62 (по умолчанию 7 символов, с повтором при коллизии), кэшированные в Redis редиректы `302` (`302` используется намеренно, чтобы аналитика, TTL и смена пароля срабатывали мгновенно).
2. **Кастомные алиасы:** пользовательские слаги (`^[a-zA-Z0-9_-]{3,32}$`) с проверкой уникальности (регистронезависимой) и чёрным списком зарезервированных путей.
3. **Срок действия (TTL) и деактивация:** опциональные поля `expires_at` (UTC) и флаг `is_active`. Истёкшие или отключённые ссылки ведут браузер на `/expired` (а API-клиентам возвращают `410 Gone`).
4. **Ссылки с паролем:** опциональный пароль ссылки, хэшируемый через Argon2id. При переходе на `/{code}` пользователь перенаправляется на экран ввода пароля `/p/{code}`; после успешной проверки происходит переход на целевой URL.
5. **Аналитика кликов и GeoIP:** неблокирующая запись кликов с временем перехода, доменом referer, разобранным браузером/ОС/типом устройства, обезличенным хэшем посетителя (для подсчёта уникальных кликов) и страной/городом через локальную базу MaxMind **GeoLite2** `.mmdb` (при отсутствии файла сервис работает штатно и возвращает `null`).
6. **QR-коды:** динамическая генерация в форматах `SVG` и `PNG` (настраиваемый размер, кратковременное кэширование в Redis).
7. **Rate Limiting:** лимитеры на базе Redis с заголовками `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` и ответом `429 Too Many Requests` с `Retry-After`.
8. **API-ключи:** привязаны к аккаунту пользователя, имеют префикс (`shrt_`), хранятся в БД в виде SHA-256 хэша (показываются один раз при создании), имеют название, опциональный `expires_at`, возможность отзыва и гранулярные `scopes`.
9. **Встроенный MCP-сервер:** Streamable HTTP / SSE эндпоинт внутри FastAPI по адресу `/mcp`, защищённый API-ключом с проверкой его `scopes`.
10. **Мультиязычность (i18n):** полный перевод интерфейса на русский (`ru`) и английский (`en`) с сохранением выбора в `localStorage`.

---

## 2. Архитектура и стек технологий

### 2.1 Архитектура системы

```text
                        ┌─────────────────────────────┐
   Браузер / API / MCP  │   Nginx (Reverse Proxy)     │
   ───────────────────► │  • Готовность к HTTPS       │
                        │  • X-Forwarded-For / Real-IP│
                        └──┬──────────────┬───────────┘
                           │              │
    Статические SPA-роуты  │              │ /api/*, /mcp/*, /docs, /health,
    (/, /login, ...)       │              │ и GET /{short_code}
                           ▼              ▼
                  ┌────────────────┐  ┌─────────────────────────────┐
                  │ Vue 3 Frontend │  │ FastAPI Backend             │
                  │ (Vite + TS +   │  │ • REST API (/api/v1/*)      │
                  │  Tailwind CSS) │  │ • Редиректы (/{code})       │
                  └────────────────┘  │ • MCP-сервер (/mcp)         │
                                      └───────┬─────────────┬───────┘
                                              │             │
                                    ┌─────────▼───┐   ┌─────▼───────┐
                                    │ PostgreSQL  │   │   Redis 7   │
                                    │     16      │   │ • Кэш       │
                                    │ (SQLAlchemy │   │   редиректов│
                                    │  + Alembic) │   │ • Rate limit│
                                    └─────────────┘   │ • Отзыв     │
                                                      │   токенов   │
                                                      │ • Кэш QR    │
                                                      └─────────────┘
```

### 2.2 Бэкенд-стек
- **Среда выполнения:** Python 3.12+
- **Веб-фреймворк:** FastAPI + Uvicorn (с поддержкой `proxy-headers`)
- **ORM и БД:** SQLAlchemy 2.0 (async) + `asyncpg` + PostgreSQL 16
- **Миграции:** Alembic (асинхронный шаблон)
- **Кэш и лимиты:** `redis[hiredis]` (Redis 7)
- **Валидация и конфиг:** Pydantic v2 + `pydantic-settings`
- **Безопасность:** `pwdlib[argon2]` (Argon2id), `PyJWT` (access/refresh JWT)
- **QR-коды:** `segno` (лёгкая генерация SVG/PNG без тяжёлых C-зависимостей)
- **Аналитика:** `user-agents` (парсинг UA), `geoip2` (опциональное чтение локального GeoLite2 `.mmdb`)
- **MCP:** официальный Python SDK `mcp` (`MCPServer` в `mcp` 2.x, ранее `FastMCP`; Streamable HTTP / SSE)
- **Наблюдаемость:** JSON-логи (`logging` + `JsonLogFormatter`), `prometheus-client` (`/metrics`), `sentry-sdk` (опционально), OpenTelemetry SDK + OTLP HTTP exporter и инструментирование FastAPI/SQLAlchemy/Redis/HTTPX; стек Prometheus + Grafana + Loki + Tempo + Alertmanager описан в §11
- **Тесты и качество кода:** `pytest`, `pytest-asyncio`, `httpx`, `ruff`, `mypy`

### 2.3 Фронтенд-стек
- **Фреймворк:** Vue 3 (Composition API, `<script setup lang="ts">`)
- **Сборка:** Vite 6 + TypeScript 5
- **Стили:** Tailwind CSS v4 (адаптивный дизайн, тёмная и светлая темы)
- **Состояние и роутинг:** Pinia + Vue Router 4
- **Локализация:** `vue-i18n` (RU / EN, язык из браузера или `ru` по умолчанию)
- **Графики:** `chart.js` + `vue-chartjs` (или `echarts`)
- **Иконки:** `@lucide/vue`
- **HTTP-клиент:** `axios` с типизированным инстансом и интерцепторами для автоматического single-flight обновления JWT
- **Тесты и качество кода:** `eslint`, `vue-tsc`, `vitest` (опционально для юнит-тестов)

### 2.4 Инфраструктура и CI
- **Контейнеры:** Docker и Docker Compose (`docker-compose.yml` для разработки, `docker-compose.prod.yml` для продакшена)
- **CI:** GitHub Actions (`.github/workflows/ci.yml`) — линтинг, проверка типов, тесты бэкенда, сборка фронтенда и сборка Docker-образов.

---

## 3. Структура репозитория

```text
Shortify/
├── spec.md
├── .env.example
├── .gitignore
├── docker-compose.yml
├── docker-compose.prod.yml
├── .github/
│   └── workflows/
│       └── ci.yml
├── nginx/
│   ├── nginx.conf              # Базовый конфиг reverse proxy для разработки
│   └── nginx.prod.conf         # Прод-конфиг с подготовкой под HTTPS
├── docker-compose.monitoring.yml
├── monitoring/
│   ├── prometheus/             # prometheus.yml и alerts.yml
│   ├── alertmanager/           # Маршрутизация и webhook-шаблон
│   ├── loki/                   # Конфигурация хранилища логов
│   ├── tempo/                  # Конфигурация OTLP-хранилища трейсов
│   ├── promtail/               # Сбор Docker-логов
│   ├── blackbox/               # HTTPS/TLS-пробы
│   └── grafana/                # Provisioning и JSON-дашборды
├── backend/
│   ├── Dockerfile
│   ├── pyproject.toml          # Зависимости, конфиги ruff, mypy, pytest
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py             # Фабрика FastAPI, lifespan, роутеры, монтирование MCP
│   │   ├── core/
│   │   │   ├── audit.py        # Структурированный аудит-лог shortify.audit
│   │   │   ├── config.py       # Настройки через Pydantic Settings
│   │   │   ├── database.py     # Async SQLAlchemy engine и dependency сессии
│   │   │   ├── redis.py        # Async Redis клиент и жизненный цикл
│   │   │   ├── security.py     # Argon2id, JWT, генерация/хэширование API-ключей
│   │   │   ├── rate_limit.py   # Redis rate limiter и зависимости FastAPI
│   │   │   ├── exceptions.py   # Доменные исключения и обработчики HTTP
│   │   │   ├── logging.py      # JSON-логи, request_id, trace_id, редакция секретов
│   │   │   ├── metrics.py      # Prometheus-метрики и их обновление
│   │   │   ├── middleware.py   # RequestContextMiddleware: X-Request-ID, access-лог
│   │   │   ├── sentry.py       # Опциональная интеграция Sentry/GlitchTip
│   │   │   ├── tracing.py      # Опциональный OpenTelemetry OTLP-трейсинг
│   │   │   └── reserved.py     # Чёрный список алиасов и валидаторы URL
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── base.py         # DeclarativeBase + миксины UUID/timestamps
│   │   │   ├── user.py
│   │   │   ├── link.py
│   │   │   ├── api_key.py
│   │   │   └── click_event.py
│   │   ├── schemas/
│   │   │   ├── auth.py
│   │   │   ├── user.py
│   │   │   ├── link.py
│   │   │   ├── api_key.py
│   │   │   ├── analytics.py
│   │   │   └── common.py
│   │   ├── services/
│   │   │   ├── auth_service.py
│   │   │   ├── link_service.py
│   │   │   ├── redirect_service.py
│   │   │   ├── api_key_service.py
│   │   │   ├── analytics_service.py
│   │   │   ├── geoip_service.py
│   │   │   └── qr_service.py
│   │   ├── api/
│   │   │   ├── deps.py         # Зависимости авторизации (JWT, API-ключ, scopes)
│   │   │   ├── metrics.py      # Внутренний Prometheus-эндпоинт /metrics
│   │   │   ├── v1/
│   │   │   │   ├── router.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── public_links.py
│   │   │   │   ├── links.py
│   │   │   │   ├── api_keys.py
│   │   │   │   ├── analytics.py
│   │   │   │   └── health.py
│   │   │   └── redirect.py     # GET /{short_code} и проверка пароля
│   │   └── mcp/
│   │       ├── __init__.py
│   │       ├── consts.py       # Константы MCP-пакета
│   │       ├── metrics.py      # Middleware метрик MCP-инструментов
│   │       ├── server.py       # Инстанс FastMCP и инструменты
│   │       └── auth.py         # Middleware проверки API-ключа для /mcp
│   └── tests/
│       ├── conftest.py
│       ├── test_health.py
│       ├── test_auth.py
│       ├── test_public_links.py
│       ├── test_links.py
│       ├── test_redirect.py
│       ├── test_api_keys.py
│       ├── test_analytics.py
│       ├── test_qr.py
│       ├── test_rate_limit.py
│       ├── test_observability.py
│       ├── test_audit.py
│       └── test_mcp.py
└── frontend/
    ├── Dockerfile
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── main.ts
        ├── App.vue
        ├── style.css
        ├── i18n/
        │   ├── index.ts
        │   ├── ru.json
        │   └── en.json
        ├── api/
        │   ├── client.ts       # Axios-клиент с интерцепторами и авто-обновлением токена
        │   ├── auth.ts
        │   ├── links.ts
        │   ├── apiKeys.ts
        │   └── analytics.ts
        ├── stores/
        │   ├── auth.ts
        │   ├── links.ts
        │   └── ui.ts           # Тема, локаль, уведомления
        ├── router/
        │   └── index.ts
        ├── types/
        │   └── api.ts
        ├── components/
        │   ├── layout/         # Navbar, Footer, LanguageSwitcher, ThemeToggle
        │   ├── common/         # Button, Input, Modal, Badge, CopyButton, Toast
        │   ├── links/          # ShortenerForm, LinkTable, LinkModal, QrModal
        │   ├── analytics/      # ClicksChart, BreakdownList, StatCard
        │   └── apiKeys/        # ApiKeyTable, CreateApiKeyModal, McpGuideCard
        └── views/
            ├── HomeView.vue            # Публичная форма для гостей + описание сервиса
            ├── LoginView.vue
            ├── RegisterView.vue
            ├── DashboardView.vue       # Список ссылок и быстрое создание
            ├── LinkAnalyticsView.vue   # Детальная аналитика и QR конкретной ссылки
            ├── ApiKeysView.vue         # Управление API-ключами + инструкция MCP
            ├── PasswordGateView.vue    # Экран ввода пароля (/p/:code)
            ├── ExpiredView.vue         # Экран истёкшей/отключённой ссылки (/expired)
            └── NotFoundView.vue        # Экран 404 (/404)
```

---

## 4. Схема базы данных (PostgreSQL)

Все первичные ключи имеют тип `UUID` (`uuid4`). Все метки времени хранятся в `TIMESTAMPTZ` (UTC).

### 4.1 `users`
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `email` | `VARCHAR(255)` | UNIQUE, NOT NULL, INDEX | Хранится в нижнем регистре |
| `password_hash` | `VARCHAR(255)` | NOT NULL | Argon2id |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | |
| `is_admin` | `BOOLEAN` | NOT NULL, DEFAULT `false` | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

### 4.2 `links`
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `owner_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NULLABLE, INDEX | `NULL` для гостевых ссылок |
| `short_code` | `VARCHAR(32)` | UNIQUE, NOT NULL, INDEX | Хранится с исходным регистром; уникальность по `lower(short_code)` через функциональный индекс |
| `original_url` | `TEXT` | NOT NULL | Валидированный `http://` или `https://`, макс. 2048 символов |
| `is_custom_alias` | `BOOLEAN` | NOT NULL, DEFAULT `false` | |
| `title` | `VARCHAR(255)` | NULLABLE | Необязательная заметка/заголовок |
| `password_hash` | `VARCHAR(255)` | NULLABLE | Argon2id, если ссылка защищена паролем |
| `expires_at` | `TIMESTAMPTZ` | NULLABLE, INDEX | `NULL` — бессрочно (для гостей задаётся дефолтный TTL, например 7 дней) |
| `is_active` | `BOOLEAN` | NOT NULL, DEFAULT `true` | Ручное включение/выключение |
| `clicks_count` | `BIGINT` | NOT NULL, DEFAULT `0` | Денормализованный счётчик для быстрого вывода списков |
| `created_via` | `VARCHAR(16)` | NOT NULL | `'guest' \| 'web' \| 'api_key' \| 'mcp'` |
| `creator_ip_hash` | `VARCHAR(64)` | NULLABLE | Солёный SHA-256 хэш (для аудита злоупотреблений, без хранения сырого IP) |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL | |

### 4.3 `api_keys`
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `UUID` | PK | |
| `owner_id` | `UUID` | FK → `users.id` ON DELETE CASCADE, NOT NULL, INDEX | |
| `name` | `VARCHAR(100)` | NOT NULL | Человекочитаемое имя ключа |
| `prefix` | `VARCHAR(16)` | NOT NULL, INDEX | Первые символы, например `shrt_a1b2c3d4`, для отображения в UI |
| `key_hash` | `VARCHAR(64)` | UNIQUE, NOT NULL | SHA-256 хэш полного секретного ключа |
| `scopes` | `JSONB` | NOT NULL | Массив разрешённых областей доступа (см. §5.2) |
| `expires_at` | `TIMESTAMPTZ` | NULLABLE | `NULL` — без срока истечения |
| `last_used_at` | `TIMESTAMPTZ` | NULLABLE | Обновляется с троттлингом (не чаще раза в минуту) |
| `is_revoked` | `BOOLEAN` | NOT NULL, DEFAULT `false` | |
| `created_at` | `TIMESTAMPTZ` | NOT NULL | |

### 4.4 `click_events`
| Поле | Тип | Ограничения | Описание |
|---|---|---|---|
| `id` | `BIGINT` | PK (IDENTITY) | Таблица с частыми вставками |
| `link_id` | `UUID` | FK → `links.id` ON DELETE CASCADE, NOT NULL | |
| `clicked_at` | `TIMESTAMPTZ` | NOT NULL | |
| `visitor_hash` | `VARCHAR(64)` | NOT NULL | `sha256(daily_salt + ip + ua)` для приватной оценки уникальных кликов |
| `referer_domain` | `VARCHAR(255)` | NULLABLE | Нормализованный домен или `null` (прямой переход) |
| `browser` | `VARCHAR(64)` | NULLABLE | |
| `os` | `VARCHAR(64)` | NULLABLE | |
| `device_type` | `VARCHAR(32)` | NULLABLE | `'desktop' \| 'mobile' \| 'tablet' \| 'bot' \| 'other'` |
| `country_code` | `CHAR(2)` | NULLABLE | ISO 3166-1 alpha-2 из GeoIP |
| `country_name` | `VARCHAR(100)` | NULLABLE | |
| `city` | `VARCHAR(100)` | NULLABLE | |

**Индексы:**
- `ix_click_events_link_clicked` на `(link_id, clicked_at DESC)`
- `ix_links_short_code_lower` уникальный функциональный индекс на `lower(short_code)`
- `ix_links_owner_created` на `(owner_id, created_at DESC)`

---

## 5. Безопасность, аутентификация и Rate Limiting

### 5.1 Детали аутентификации
- **Пароли:** Argon2id через `pwdlib[argon2]`. Минимальная длина: 15 символов для аккаунта (однофакторная аутентификация, ориентир NIST SP 800-63B-4), 12 символов для пароля ссылки. Хэширование и проверка выполняются в ограниченном пуле потоков (`PASSWORD_HASH_MAX_WORKERS`, по умолчанию 4), чтобы не блокировать event loop.
- **JWT Access Token:** HS256 (или RS256), TTL **15 минут**, возвращается в JSON и хранится **в памяти** на фронтенде (не в `localStorage`).
- **JWT Refresh Token:** TTL **7 дней**, `jti` сохраняется в Redis (`refresh:{user_id}:{jti}`), идентификатор семейства `fam` — в `refresh:family:{user_id}:{fam}`. Передаётся в `httpOnly`, `SameSite=Lax`, `Secure` (в продакшене) cookie с областью `/api/v1/auth`.
  - Обновление токена выполняет ротацию (старый `jti` сразу удаляется из Redis, новый токен остаётся в том же семействе).
  - Повторное использование уже ротированного refresh-токена при существующем семействе считается reuse-атакой и отзывает всё семейство (текущий токен и его сессию), не затрагивая другие независимые входы пользователя.
  - Выход (logout) удаляет `jti` и семейство из Redis и очищает cookie.
  - Для несуществующего email при входе проверяется dummy Argon2id-хэш; неверные учётные данные и деактивированный аккаунт возвращают одинаковый публичный ответ `401`.
- **API-ключи:** формат `shrt_<32 случайных символа base62/urlsafe>`. В БД хранится только SHA-256 хэш. Передаются через:
  - `X-API-Key: shrt_...`
  - `Authorization: Bearer shrt_...`

### 5.2 Области доступа (Scopes) API-ключей
- `links:read` — чтение списка и данных своих ссылок
- `links:write` — создание и изменение своих ссылок (включая алиас, TTL, пароль)
- `links:delete` — удаление своих ссылок
- `analytics:read` — просмотр статистики и срезов кликов
- `qr:read` — получение QR-кодов в SVG/PNG

### 5.3 Rate Limiting (Redis)
| Сценарий | Шаблон ключа | Лимит по умолчанию |
|---|---|---|
| Создание ссылки гостем | `rl:guest:create:{ip}` | **5 запросов / сутки UTC** (жёсткое требование) |
| Логин / регистрация | `rl:auth:{ip}` | 10 запросов / минуту |
| Создание ссылки аккаунтом | `rl:user:create:{user_id}` | 60 запросов / минуту |
| Запросы по API-ключу / MCP | `rl:apikey:{key_id}` | 120 запросов / минуту |
| Создание API-ключа аккаунтом | `rl:apikey:create:{user_id}` | 10 запросов / минуту |
| Подбор пароля ссылки | `rl:pwd:{code}:{ip}` | 10 попыток / 10 минут |
| Переходы по коротким ссылкам | `rl:redir:{ip}` | 300 запросов / минуту |

Все ответы с ограничением содержат `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, а при `429` — дополнительно `Retry-After`.

### 5.4 Безопасность URL и алиасов
- Разрешены только схемы `http://` и `https://`. Запрещены `javascript:`, `data:`, `file:` и т. д.
- Запрещены циклические ссылки на собственный хост `BASE_URL` сервиса Shortify.
- **Зарезервированные алиасы** (регистронезависимо): `api`, `mcp`, `docs`, `redoc`, `openapi.json`, `health`, `ready`, `login`, `register`, `logout`, `dashboard`, `links`, `keys`, `settings`, `analytics`, `p`, `expired`, `404`, `assets`, `static`, `favicon.ico`, `robots.txt`, `sitemap.xml`, `admin`.
- Приватность: сырые IP-адреса посетителей никогда не сохраняются в PostgreSQL.

### 5.5 Структура ключей Redis
- `link:{code_lower}` → JSON `{id, original_url, expires_at, is_active, has_password, owner_id}` (TTL: 1 час, сбрасывается при обновлении/удалении)
- `qr:{code_lower}:{fmt}:{size}` → байты изображения (TTL: 1 час, сбрасывается при удалении)
- `refresh:{user_id}:{jti}` → `"1"` (TTL: 7 дней)
- `refresh:family:{user_id}:{fam}` → текущий `jti` семейства (TTL: 7 дней)
- `rl:...` → счётчик с `EXPIRE`

---

## 6. Контракт API

### 6.1 Проверка состояния
- `GET /health` → `{"status": "ok", "db": "ok", "redis": "ok", "geoip": true|false}`

### 6.2 Аутентификация (`/api/v1/auth`)
- `POST /api/v1/auth/register` — `{email, password}` → `201` `{access_token, token_type, user}` + установка refresh cookie
- `POST /api/v1/auth/login` — `{email, password}` → `200` `{access_token, token_type, user}` + установка refresh cookie
- `POST /api/v1/auth/refresh` — по refresh cookie → `200` `{access_token, token_type}` + ротация cookie
- `POST /api/v1/auth/logout` — отзыв refresh-токена и очистка cookie → `204`
- `GET /api/v1/auth/me` — требуется JWT → `200` `{id, email, is_active, created_at}`

### 6.3 Создание ссылки гостем (`/api/v1/public/links`)
- `POST /api/v1/public/links`
  - **Запрос:** `{"original_url": "https://example.com"}` (строгий режим `extra="forbid"`, любые лишние поля отклоняются с `422`)
  - **Ответ (`201`):**
    ```json
    {
      "short_code": "aB3xY9z",
      "short_url": "https://short.example.com/aB3xY9z",
      "expires_at": "2026-12-26T12:00:00Z",
      "quota_remaining": 4,
      "quota_limit": 5
    }
    ```
  - Возвращает `429`, когда IP достигает лимита 5 ссылок за текущие сутки UTC.

### 6.4 Управление ссылками (`/api/v1/links`)
Принимает **JWT** (полный доступ к своим ссылкам) или **API-ключ** (с проверкой scope).
- `POST /api/v1/links` (`links:write`) — создание ссылки с опциональными `custom_alias`, `title`, `expires_at` (не ранее чем через `LINK_MIN_TTL_MINUTES`, по умолчанию 60 минут от текущего момента), `password`. Ответ `201`. Нарушение минимального срока — `422` с кодом `invalid_expiration`.
- `GET /api/v1/links` (`links:read`) — список с пагинацией (`page`, `page_size`, `search`, `status`: `all|active|inactive|expired`, `sort`: `created_at|clicks_count`).
- `GET /api/v1/links/{link_id}` (`links:read`) — метаданные одной ссылки (`password_hash` не возвращается, только `has_password: bool`).
- `PATCH /api/v1/links/{link_id}` (`links:write`) — обновление `original_url`, `title`, `is_active`, `expires_at` (не ранее чем через `LINK_MIN_TTL_MINUTES` от текущего момента; `null` снимает ограничение), `password` (или `remove_password: true`). Инвалидирует кэш в Redis.
- `DELETE /api/v1/links/{link_id}` (`links:delete`) — удаляет ссылку и инвалидирует кэш. Ответ `204`.
- `GET /api/v1/links/{link_id}/qr?format=svg|png&size=256` (`qr:read`) — возвращает байты QR-кода с нужным `Content-Type` (`image/svg+xml` или `image/png`) и `Cache-Control`.

### 6.5 Аналитика (`/api/v1/links/{link_id}/analytics`)
Требуется JWT или API-ключ со scope `analytics:read`.
- `GET /api/v1/links/{link_id}/analytics?from=...&to=...&tz=UTC`
  - Возвращает:
    - `total_clicks`, `unique_clicks`
    - `timeseries`: `[{date, clicks, unique_clicks}]`
    - `referers`: `[{name, count}]` (топ-10)
    - `browsers`: `[{name, count}]`
    - `operating_systems`: `[{name, count}]`
    - `devices`: `[{name, count}]`
    - `countries`: `[{code, name, count}]`
    - `cities`: `[{country_code, name, count}]` (топ-10)

### 6.6 API-ключи (`/api/v1/api-keys`)
Доступно **только по JWT** (API-ключи не могут управлять API-ключами).
- `GET /api/v1/api-keys` — список своих ключей (только метаданные, без полного ключа и хэша).
- `POST /api/v1/api-keys` — `{name, scopes, expires_at?}` → `201`, возвращает `plain_key` **единожды**.
- `DELETE /api/v1/api-keys/{key_id}` — отзыв ключа → `204`.

### 6.7 Редиректы и проверка пароля
- `GET /{short_code}`:
  - Поиск в Redis → при промахе запрос в PostgreSQL → прогрев кэша в Redis.
  - Не найдена → редирект браузера на `/404` (или `404` JSON для `Accept: application/json`).
  - Неактивна или истекла (`expires_at <= now()`) → редирект на `/expired?code={code}` (или `410 Gone` JSON).
  - Защищена паролем → редирект на `/p/{code}` (или `401` JSON с `{"requires_password": true}`).
  - В остальных случаях → фоновая запись клика через `BackgroundTasks` и ответ `302 Found` с `Location: {original_url}` и `Cache-Control: no-store`.
- `POST /api/v1/public/links/{short_code}/verify`:
  - Запрос: `{"password": "..."}`
  - Ограничен rate limit по `code + ip`.
  - Неверный пароль → `401`.
  - Верный пароль → фоновая запись клика и ответ `{"original_url": "..."}`.

---

## 7. Спецификация MCP-сервера (`/mcp`)

Встроен внутрь FastAPI на базе официального Python SDK `mcp` (транспорт **Streamable HTTP** по адресу `/mcp`).

### 7.1 Аутентификация
- Каждый запрос к `/mcp` обязан содержать валидный **API-ключ** в заголовке `Authorization: Bearer shrt_...` или `X-API-Key: shrt_...`.
- Отсутствующий, неверный, отозванный или просроченный ключ → `401 Unauthorized`.
- Каждый инструмент проверяет `scopes` ключа и возвращает понятную ошибку при нехватке прав.
- Все ссылки, созданные через MCP, помечаются `created_via='mcp'`.

### 7.2 Инструменты MCP
| Имя инструмента | Требуемый scope | Параметры | Возвращаемое значение |
|---|---|---|---|
| `shorten_url` | `links:write` | `original_url`, `custom_alias?`, `title?`, `expires_at?`, `password?` | Объект ссылки с `short_url` |
| `list_links` | `links:read` | `page?`, `page_size?`, `search?`, `status?` | Список ссылок с пагинацией |
| `get_link` | `links:read` | `link_id` или `short_code` | Метаданные ссылки |
| `update_link` | `links:write` | `link_id`, `original_url?`, `title?`, `is_active?`, `expires_at?`, `password?`, `remove_password?` | Обновлённая ссылка |
| `delete_link` | `links:delete` | `link_id` | `{deleted: true}` |
| `get_link_analytics` | `analytics:read` | `link_id`, `from_date?`, `to_date?` | Сводка и срезы аналитики |
| `get_link_qr` | `qr:read` | `link_id`, `format?` (`svg`/`png`), `size?` | Base64 PNG или строка SVG |

---

## 8. Переменные окружения (`.env.example`)

```env
# Приложение
APP_NAME=Shortify
ENVIRONMENT=development           # development | production
LOG_LEVEL=INFO                    # DEBUG | INFO | WARNING | ERROR
BASE_URL=http://localhost:8080    # Публичный URL для генерации short_url
CORS_ORIGINS=http://localhost:5173,http://localhost:8080

# Секреты и параметры JWT / API-ключей (в продакшене сгенерируйте криптостойкие значения;
# значения change-me... и shortify отклоняются production-валидацией backend)
JWT_SECRET_KEY=change-me-super-secret-jwt-key
JWT_ALGORITHM=HS256
API_KEY_PREFIX=shrt_
API_KEY_RANDOM_PART_LENGTH=32
API_KEY_DISPLAY_LENGTH=12
IP_HASH_SALT=change-me-random-salt-for-ip-hashing
PASSWORD_HASH_MAX_WORKERS=4
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7

# База данных и Redis
DATABASE_URL=postgresql+asyncpg://shortify:shortify@db:5432/shortify
REDIS_URL=redis://redis:6379/0
# В production POSTGRES_PASSWORD обязателен (пустое значение разрешено только для dev)
POSTGRES_PASSWORD=

# Ссылки и лимиты
DEFAULT_CODE_LENGTH=7
GUEST_DAILY_LIMIT=5
GUEST_LINK_TTL_DAYS=7
LINK_MIN_TTL_MINUTES=60           # минимальный срок действия ссылки от текущего момента (минуты)

# Rate limiting (Redis): число запросов и окно в секундах
AUTH_RATE_LIMIT=10
AUTH_RATE_WINDOW_SECONDS=60
USER_CREATE_RATE_LIMIT=60
USER_CREATE_RATE_WINDOW_SECONDS=60
API_KEY_RATE_LIMIT=120
API_KEY_RATE_WINDOW_SECONDS=60
API_KEY_CREATE_RATE_LIMIT=10
API_KEY_CREATE_RATE_WINDOW_SECONDS=60
API_KEY_LAST_USED_THROTTLE_SECONDS=60
PASSWORD_ATTEMPT_LIMIT=10
PASSWORD_ATTEMPT_WINDOW_SECONDS=600
REDIRECT_RATE_LIMIT=300
REDIRECT_RATE_WINDOW_SECONDS=60

# Кэширование в Redis (TTL в секундах)
LINK_CACHE_TTL_SECONDS=3600
QR_CACHE_TTL_SECONDS=3600

# GeoIP (опциональный путь к локальной базе MaxMind)
GEOIP_DB_PATH=/data/GeoLite2-City.mmdb

# Sentry / GlitchTip (пусто — отключено)
SENTRY_DSN=
SENTRY_RELEASE=shortify-backend@0.1.0
SENTRY_TRACES_SAMPLE_RATE=0

# OpenTelemetry / Tempo
OTEL_ENABLED=false
OTEL_SERVICE_NAME=shortify-backend
OTEL_EXPORTER_OTLP_ENDPOINT=http://tempo:4318/v1/traces
OTEL_TRACES_SAMPLE_RATIO=1.0

# Мониторинг (docker-compose.monitoring.yml)
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=            # обязателен для запуска Grafana; не change-me...
GRAFANA_PORT=3000
ALERT_WEBHOOK_URL=

# Docker-сеть Nginx → backend (меняйте парой при конфликте подсети)
# SHORTIFY_EDGE_SUBNET=172.31.250.0/24
# SHORTIFY_NGINX_EDGE_IP=172.31.250.10

# Фронтенд (при сборке)
VITE_API_BASE_URL=
VITE_SENTRY_DSN=
VITE_SENTRY_ENVIRONMENT=development
VITE_SENTRY_TRACES_SAMPLE_RATE=0
```

---

## 9. Поэтапный план разработки

Каждый этап самодостаточен и содержит **задачи**, **ожидаемые артефакты** и **критерии готовности (DoD)**, чтобы ИИ-агенты могли выполнять и проверять разработку инкрементально.

---

### Этап 0 — Инициализация репозитория и инфраструктурный скелет
**Цель:** запускаемый пустой стек FastAPI + Vue 3 + PostgreSQL + Redis через Docker Compose.
- **Задачи:**
  1. Создать `.gitignore`, `.env.example`, `backend/pyproject.toml` (с настройками `ruff`, `mypy`, `pytest`), `backend/Dockerfile`, `frontend/Dockerfile`.
  2. Поднять минимальное FastAPI-приложение (`app/main.py`, `app/core/config.py`, `app/core/database.py`, `app/core/redis.py`, `app/api/v1/health.py`).
  3. Инициализировать проект Vue 3 + TypeScript + Vite + Tailwind CSS в папке `frontend/`.
  4. Настроить `docker-compose.yml` (`db`, `redis`, `backend`, `frontend`, `nginx`) и `nginx/nginx.conf`.
  5. Настроить Alembic (`alembic.ini`, асинхронный `alembic/env.py`).
- **Критерии готовности (DoD):**
  - `docker compose up --build` запускается без ошибок.
  - `GET /health` возвращает `200` с `db: "ok"` и `redis: "ok"`.
  - Фронтенд открывается по адресу `http://localhost:8080`.
  - `pytest` проходит на `test_health.py`.

---

### Этап 1 — Модели БД, ядро безопасности и миграции
**Цель:** полная схема PostgreSQL и базовые криптографические и валидационные примитивы.
- **Задачи:**
  1. Реализовать модели SQLAlchemy 2.0: `User`, `Link`, `ApiKey`, `ClickEvent` со всеми индексами и ограничениями (включая функциональный уникальный индекс на `lower(short_code)`).
  2. Сгенерировать и проверить **4 отдельные последовательные миграции Alembic — по одной на каждую таблицу**, чтобы можно было независимо откатывать изменения конкретной таблицы, а не всех сразу (учитывая порядок внешних ключей):
     - `0001_create_users_table` — таблица `users` и её индексы.
     - `0002_create_links_table` — таблица `links`, внешний ключ на `users`, функциональный индекс `lower(short_code)` и остальные индексы.
     - `0003_create_api_keys_table` — таблица `api_keys`, внешний ключ на `users` и индексы.
     - `0004_create_click_events_table` — таблица `click_events`, внешний ключ на `links` и индексы.
  3. Реализовать `app/core/security.py`: хэширование/проверка Argon2id, выпуск/декодирование JWT access/refresh, генератор API-ключей (`shrt_...`) и SHA-256 хэширование, солёный хэш посетителя.
  4. Реализовать `app/core/reserved.py`: чёрный список зарезервированных алиасов, валидацию URL (схема, длина, защита от самоссылок), проверку формата алиаса.
  5. Реализовать `app/core/exceptions.py` и единый формат JSON-ошибок.
- **Критерии готовности (DoD):**
  - В `alembic/versions/` ровно 4 отдельные миграции (по одной на таблицу).
  - `alembic upgrade head` применяется чисто, пошаговый откат `alembic downgrade -1` корректно откатывает по одной таблице, а `alembic downgrade base` полностью очищает схему.
  - Юнит-тесты покрывают хэширование паролей, цикл/срок JWT, формат API-ключей, валидацию URL и алиасов.

---

### Этап 2 — Rate Limiter на Redis и аутентификация (JWT)
**Цель:** полный жизненный цикл аккаунта и ограничение запросов через Redis.
- **Задачи:**
  1. Реализовать `app/core/rate_limit.py` (атомарный счётчик Redis с TTL, заголовки остатка/сброса, ответ `429`).
  2. Реализовать `app/services/auth_service.py` и `app/api/v1/auth.py` (`register`, `login`, `refresh` с ротацией и хранением `jti` в Redis, `logout`, `me`).
  3. Настроить refresh cookie (`httpOnly`, `SameSite=Lax`, `Secure` в продакшене).
  4. Реализовать `app/api/deps.py` (`get_current_user` по JWT).
- **Критерии готовности (DoD):**
  - Интеграционные тесты проверяют цепочку: регистрация → логин → `me` → refresh (старый токен отклоняется) → logout (refresh отклоняется).
  - Тест лимитера проверяет `429` и заголовки `X-RateLimit-*` при частых попытках входа.

---

### Этап 3 — Сервис ссылок и строгий гостевой эндпоинт
**Цель:** CRUD коротких ссылок для аккаунтов и строго ограниченное создание ссылок гостями.
- **Задачи:**
  1. Реализовать `app/services/link_service.py`:
     - Генерация случайного кода Base62 с повторами при коллизии.
     - Гостевое создание (`owner_id=None`, `created_via='guest'`, `expires_at=now + GUEST_LINK_TTL_DAYS`).
     - Создание для авторизованных пользователей (кастомный алиас, заголовок, TTL, опциональный пароль Argon2id).
     - Список с пагинацией, поиском, фильтром по статусу (`all|active|inactive|expired`) и сортировкой.
     - Обновление и удаление с немедленной инвалидацией кэша Redis.
  2. Реализовать `app/api/v1/public_links.py` (`POST /api/v1/public/links` с `extra="forbid"` и лимитом **5/день/IP** в Redis).
  3. Реализовать `app/api/v1/links.py` (полный CRUD для владельца).
- **Критерии готовности (DoD):**
  - Тесты подтверждают: гость может создать 5 ссылок в день, 6-я возвращает `429`.
  - Тесты подтверждают: лишние поля (`custom_alias`, `password`, `expires_at`) в гостевом запросе возвращают `422`.
  - Тесты подтверждают: пользователь не может читать/изменять/удалять чужие ссылки (`404`/`403`).
  - Дублирующиеся алиасы (без учёта регистра) и зарезервированные слова отклоняются с `409`/`422`.

---

### Этап 4 — Механизм редиректов, кэш Redis и защита паролем
**Цель:** быстрые кэшированные редиректы с поддержкой срока действия, отключения и пароля.
- **Задачи:**
  1. Реализовать `app/services/redirect_service.py` (чтение из Redis, fallback в PostgreSQL, прогрев кэша).
  2. Реализовать `GET /{short_code}` в `app/api/redirect.py` (подключается **после** всех API/MCP/системных роутеров).
     - Обработка браузерных редиректов (`302` на цель, `/p/{code}`, `/expired`, `/404`) и JSON-клиентов (`401`, `410`, `404`).
  3. Реализовать `POST /api/v1/public/links/{short_code}/verify` для разблокировки пароля (с rate limit).
  4. Настроить Nginx так, чтобы односегментные короткие коды проксировались в FastAPI, а роуты SPA обрабатывались фронтендом.
- **Критерии готовности (DoD):**
  - Повторный редирект обслуживается из кэша Redis (подтверждено тестом/моком).
  - Обновление, отключение или удаление ссылки мгновенно сбрасывает кэш.
  - Истёкшие, отключённые, несуществующие и защищённые паролем ссылки корректно обрабатываются и для браузера, и для JSON-запросов.

---

### Этап 5 — Аналитика кликов, локальный GeoIP и QR-коды
**Цель:** детальная аналитика с опциональной базой GeoLite2 и кэшированная генерация QR.
- **Задачи:**
  1. Реализовать `app/services/geoip_service.py` (ленивая загрузка `GEOIP_DB_PATH`, безопасный возврат `None` при отсутствии файла, извлечение `country_code`, `country_name`, `city`).
  2. Реализовать `app/services/analytics_service.py`:
     - `record_click(...)`, вызываемый через `BackgroundTasks`: парсинг UA (`user-agents`), нормализация домена referer, вычисление приватного `visitor_hash`, определение GeoIP, вставка в `click_events`, атомарный инкремент `links.clicks_count`.
     - `get_link_analytics(...)`: агрегированный временной ряд и топы по referer, браузерам, ОС, устройствам, странам и городам.
  3. Реализовать `app/services/qr_service.py` (`segno`, форматы SVG/PNG, ограничение размера `128..1024`, кэширование в Redis).
  4. Открыть эндпоинты `GET /api/v1/links/{link_id}/analytics` и `GET /api/v1/links/{link_id}/qr`.
- **Критерии готовности (DoD):**
  - Редирект не блокируется записью аналитики.
  - Эндпоинт аналитики возвращает корректные итоги, уникальных посетителей, ряд по дням и срезы за выбранный период.
  - Приложение стартует и пишет клики без ошибок, даже если `GeoLite2-City.mmdb` отсутствует.
  - QR-эндпоинт отдаёт валидные SVG/PNG и использует кэш Redis.

---

### Этап 6 — API-ключи и проверка прав по scopes
**Цель:** полный жизненный цикл API-ключей и единая зависимость авторизации для JWT и API-ключа.
- **Задачи:**
  1. Реализовать `app/services/api_key_service.py` (создание с одноразовой выдачей `plain_key`, список метаданных, отзыв, проверка хэша/срока/отзыва, троттлинг обновления `last_used_at`).
  2. Реализовать `app/api/v1/api_keys.py` (CRUD только по JWT).
  3. Расширить `app/api/deps.py` функцией `require_auth(scope=...)`, поддерживающей JWT (все права) и API-ключ (`X-API-Key` или `Authorization: Bearer shrt_...` с проверкой scope и лимита на ключ).
  4. Подключить `require_auth(scope)` ко всем `/api/v1/links/*`, аналитике и QR.
  5. При создании ссылки по ключу проставлять `created_via='api_key'`.
- **Критерии готовности (DoD):**
  - Открытый API-ключ никогда не сохраняется в БД и не возвращается повторно.
  - Нехватка scope возвращает `403`, отозванный или просроченный ключ — `401`.
  - API-ключ не имеет доступа к `/api/v1/api-keys`.

---

### Этап 7 — Встроенный MCP-сервер (`/mcp`)
**Цель:** полноценный доступ ИИ-агентов через Streamable HTTP MCP-эндпоинт внутри FastAPI.
- **Задачи:**
  1. Реализовать `app/mcp/auth.py` middleware для проверки API-ключа `shrt_...` на `/mcp`.
  2. Реализовать `app/mcp/server.py` на `MCPServer` (в `mcp` 2.x; ранее `FastMCP`) с инструментами из §7.2: `shorten_url`, `list_links`, `get_link`, `update_link`, `delete_link`, `get_link_analytics`, `get_link_qr`.
  3. Переиспользовать напрямую `link_service`, `analytics_service`, `qr_service` (без лишних HTTP-запросов к самому себе).
  4. Проверять `scopes` внутри каждого инструмента и проставлять `created_via='mcp'` при создании ссылок.
  5. Смонтировать MCP ASGI-приложение в `app/main.py` по пути `/mcp` и связать его lifespan с lifespan FastAPI.
- **Критерии готовности (DoD):**
  - Автотест MCP-клиента подключается к `/mcp` с API-ключом, получает список инструментов, создаёт/читает/обновляет/удаляет ссылку, получает аналитику и QR, проверяет отказ при отсутствии нужного scope.
  - Неавторизованный запрос к `/mcp` возвращает `401`.

---

### Этап 8 — База фронтенда, авторизация и главная для гостей
**Цель:** аккуратная оболочка Vue 3 SPA, локализация (RU/EN), светлая/тёмная темы, форма для гостей и страницы входа.
- **Задачи:**
  1. Настроить Vue Router, Pinia сторы (`auth`, `ui`), `vue-i18n` (`ru.json`, `en.json`), токены Tailwind CSS и переключатель темы.
  2. Реализовать типизированный `axios`-клиент (`src/api/client.ts`) с интерцепторами, хранением JWT в памяти и single-flight обновлением при `401`.
  3. Создать компоненты лэйаута (`Navbar`, `LanguageSwitcher`, `ThemeToggle`, `Toast`) и базовые UI-компоненты (`Button`, `Input`, `Modal`, `Badge`, `CopyButton`).
  4. Реализовать `HomeView.vue`: чистый первый экран с формой для гостей (только ввод URL, бейдж остатка квоты `X / 5`, кнопка копирования результата, призыв зарегистрироваться ради кастомных алиасов, TTL, паролей, QR, аналитики, API-ключей и MCP).
  5. Реализовать `LoginView.vue`, `RegisterView.vue`, `PasswordGateView.vue` (`/p/:code`), `ExpiredView.vue` (`/expired`), `NotFoundView.vue` (`/404`).
- **Критерии готовности (DoD):**
  - `npm run build` и `vue-tsc --noEmit` проходят без ошибок.
  - Переключение RU/EN мгновенно переводит весь интерфейс и сохраняется после перезагрузки.
  - Гость может сократить ссылку, видит уменьшение квоты и получает понятное сообщение на 6-й попытке.
  - Авторизация работает от начала до конца с автоматическим обновлением токена.

---

### Этап 9 — Личный кабинет, аналитика, QR и интерфейс API-ключей / MCP
**Цель:** полный пользовательский интерфейс для управления ссылками, статистикой и интеграциями.
- **Задачи:**
  1. Реализовать `DashboardView.vue`:
     - Быстрое создание ссылки через форму/модалку с кастомным алиасом, заголовком, датой истечения (TTL) и опциональным паролем.
     - Поиск, фильтры по статусу (`all`, `active`, `inactive`, `expired`), сортировка, копирование ссылки, переключение активности, редактирование, модалка QR, переход в аналитику, подтверждение удаления.
  2. Реализовать `QrModal.vue`: превью и кнопки скачивания SVG / PNG.
  3. Реализовать `LinkAnalyticsView.vue`: фильтр диапазона дат, карточки KPI (всего и уникальных кликов), линейный график Chart.js, блоки срезов по referer, браузерам, ОС, устройствам, странам и городам.
  4. Реализовать `ApiKeysView.vue`:
     - Таблица API-ключей (имя, префикс, бейджи scopes, срок действия, последнее использование, отзыв).
     - Модалка создания с чекбоксами `scopes`, сроком действия и **экраном одноразового показа ключа** с предупреждением.
     - Карточка **«Настройка MCP»** с точным URL эндпоинта `/mcp` и копируемым JSON-сниппетом для MCP-клиентов.
- **Критерии готовности (DoD):**
  - Все операции со ссылками, скачивание QR, графики аналитики и управление API-ключами удобно работают на десктопе и мобильных экранах.
  - В интерфейсе нет захардкоженных непереведённых строк ни в `ru`, ни в `en`.

---

### Этап 10 — Подготовка к продакшену, Nginx, CI и финальная проверка
**Цель:** надёжный деплой через Docker Compose, автоматический CI и полный контроль качества.
- **Задачи:**
  1. Доработать `nginx/nginx.prod.conf` (заглушки HTTPS/TLS, security-заголовки, gzip, `X-Forwarded-For` / `X-Real-IP`, кэш для `/assets/*` и отключение кэша для редиректов/API).
  2. Доработать `docker-compose.prod.yml` (политики перезапуска, healthcheck, запуск от непривилегированных пользователей в Dockerfile, постоянные тома для Postgres/Redis/GeoIP, отсутствие проброшенных портов БД и Redis наружу).
  3. Создать `.github/workflows/ci.yml`:
     - Бэкенд: `ruff check`, `mypy`, `pytest` (с сервис-контейнерами Postgres и Redis).
     - Фронтенд: `vue-tsc --noEmit`, `npm run build`.
     - Docker: сборка образов бэкенда и фронтенда.
  4. Написать краткий `README.md` на русском языке с быстрым стартом, описанием `.env`, подключением GeoLite2, примерами работы с API и MCP.
- **Критерии готовности (DoD):**
  - Все тесты бэкенда, `ruff`, `mypy`, проверка типов и сборка фронтенда проходят чисто.
  - Прод-конфигурация compose проходит валидацию (`docker compose -f docker-compose.prod.yml config`).
  - Smoke-проверка подтверждает работу всех 4 режимов доступа: Гость, Аккаунт, API-ключ и MCP.

---

### Этап 11 — Базовый контур наблюдаемости (логи, request ID, метрики, ротация)
**Цель:** структурированные JSON-логи, сквозной `X-Request-ID`, базовые метрики Prometheus и безопасная ротация логов без тяжёлого мониторинг-стека.
- **Задачи:**
  1. Реализовать `app/core/logging.py`:
     - JSON-форматтер `JsonLogFormatter` (поля `timestamp`, `level`, `service`, `logger`, `message`, `request_id` из `ContextVar`, `exception` при ошибке, произвольные `extra`-поля);
     - редакция секретов: ключи, содержащие `password`, `token`, `authorization`, `cookie`, `secret`, `api_key`/`api-key`/`apikey`, `plain_key`, `credential`, заменяются на `[REDACTED]`; в строках маскируются `shrt_...` и `Bearer ...`;
     - `configure_logging()`: вывод JSON в `stderr`, уровень из `LOG_LEVEL`, отключение дублирующего `uvicorn.access` (собственный access-лог пишет middleware), проброс `uvicorn.error` в общий JSON-поток;
     - контекст `request_id` (`bind_request_id`, `reset_request_id`, `get_request_id`).
  2. Реализовать `app/core/middleware.py` — `RequestContextMiddleware` (чистый ASGI, совместим со стримингом MCP):
     - принимает `X-Request-ID`, валидирует `^[A-Za-z0-9._-]{1,64}$`, при отсутствии/некорректности генерирует `uuid4().hex`;
     - сохраняет `request_id` в `scope["state"]["request_id"]` и `ContextVar`, добавляет `X-Request-ID` в ответ;
     - пишет структурированный access-лог `shortify.access`: `event="http_request"`, `request_id`, `method`, `path` (без query, обрезан), `route` (шаблон маршрута для метрик/логов), `status_code`, `duration_ms`, опционально `auth_method` и `created_via`;
     - для `5xx` пишет уровень `ERROR`, для остальных — `INFO`; исключения обрабатывает через `handle_unhandled_exception` с сохранением `request_id`;
     - не логирует заголовки, тела, IP-адреса, query string, токены, пароли и email.
  3. Реализовать `app/core/metrics.py` и `app/api/metrics.py`:
     - подключить зависимость `prometheus-client`;
     - внутренний `GET /metrics` (вне OpenAPI), метрики:
       - `shortify_http_requests_total{method,route,status}` и `shortify_http_request_duration_seconds{method,route}` (заполняет middleware);
       - `shortify_redirects_total{result}` (`ok`, `password`, `expired`, `not_found`);
       - `shortify_links_created_total{created_via}` (`guest`, `web`, `api_key`, `mcp`);
       - `shortify_rate_limit_exceeded_total{scope}` (`guest_create`, `auth`, `password_attempt`, `redirect`, `api_key`, `other`);
     - в метках использовать только шаблон маршрута (`route`), без `short_code`, `user_id`, URL и др. высококардинальных значений;
     - добавить `metrics` в `RESERVED_ALIASES`; в публичных Nginx-конфигах `/metrics` возвращает `404`, наружу эндпоинт не публикуется (сбор только из внутренней Docker-сети).
  4. Добавить `LOG_LEVEL=INFO` в `Settings` (`.env.example`, README, §8).
  5. Настроить логирование Nginx (`nginx/nginx.conf`, `nginx/nginx.prod.conf`):
     - JSON `log_format shortify_json` (поля `timestamp`, `level`, `service="nginx"`, `event`, `request_id="$request_id"`, `method`, `path="$uri"`, `status`, `duration_seconds="$request_time"`, `bytes_sent`, `upstream_response_time`), без `remote_addr` и query string;
     - `access_log /var/log/nginx/access.log shortify_json;`;
     - передача `X-Request-ID $request_id` в backend для API, MCP, health, docs и коротких ссылок;
     - `location = /metrics { return 404; }` и исключение `metrics` из regex коротких кодов.
  6. Добавить ротацию Docker-логов в `docker-compose.prod.yml` для всех сервисов: `driver: json-file`, `max-size: 10m`, `max-file: 5`.
  7. Тесты `tests/test_observability.py`: генерация/проверка/подмена `X-Request-ID`, поля access-лога и `request_id` в контексте, редакция секретов в `JsonLogFormatter`, `GET /metrics` и инкременты счётчиков.
- **Критерии готовности (DoD):**
  - `ruff check`, `ruff format --check`, `mypy`, `radon cc app -s -n C` — чисто; `pytest` зелёный.
  - Ответы содержат `X-Request-ID`; access-логи backend и Nginx — валидный JSON с совпадающим `request_id`.
  - Секреты (`password`, `token`, `authorization`, `cookie`, `plain_key`, `shrt_...`, `Bearer ...`) не попадают в логи.
  - `GET /metrics` доступен внутри backend и содержит метрики, но возвращает `404` через публичный Nginx; алиас `metrics` зарезервирован.
  - В прод-compose задана ротация логов; `docker compose -f docker-compose.prod.yml config` валиден.

---

### Этап 12 — Стек мониторинга: Prometheus, Grafana, Loki и алерты
**Цель:** централизованный сбор метрик и логов, дашборды и алертинг для продакшена.
- **Задачи:**
  1. Создать `docker-compose.monitoring.yml` (или отдельный профиль `monitoring`) с сервисами:
     - `prometheus` (скрейп `backend:8000/metrics`, `postgres_exporter`, `redis_exporter`, `node_exporter`, `cadvisor` — по необходимости);
     - `grafana` с провижинингом datasource'ов и дашбордов;
     - `loki` + `promtail`/`grafana alloy` для сбора JSON-логов контейнеров и Nginx;
     - `alertmanager` (или Grafana Alerting) и канал уведомлений (Telegram/email/webhook);
     - `uptime-kuma` или внешняя проверка `/health`.
  2. Настроить сеть/доступ: сервисы мониторинга не публикуются через публичный Nginx; Grafana доступна только через внутреннюю сеть/VPN/SSH-туннель или basic auth + IP allowlist; постоянные тома и retention для Prometheus/Loki/Grafana.
  3. Расширить метрики backend:
     - `shortify_mcp_tool_calls_total{tool,status}` и длительность вызовов MCP-инструментов;
     - `shortify_cache_requests_total{cache,result}` для кэша редиректов/QR (hit/miss);
     - `shortify_background_errors_total{task}` (аналитика, GeoIP и т. п.);
     - `shortify_geoip_fallback_total` и gauge'и по активным пользователям/ссылкам/ключам при необходимости.
  4. Создать дашборды Grafana:
     - HTTP/API: RPS, `4xx/5xx`, p50/p95/p99, топ маршрутов;
     - редиректы и лимиты: результаты редиректов, `429` по сценариям, cache hit ratio;
     - MCP: вызовы и ошибки по инструментам;
     - PostgreSQL/Redis: соединения, latency, память, eviction, ошибки;
     - инфраструктура: CPU/RAM/диск/сеть, состояние контейнеров;
     - безопасность: всплески `401/403/429`, неуспешные проверки паролей.
  5. Настроить алерты: `5xx` > порога, p95 latency, перезапуски/unhealthy контейнеров, рост `429`, недоступность БД/Redis, заполнение диска > 80–85 %, память Redis/eviction, истечение TLS-сертификата < 14 дней, устаревание бэкапа PostgreSQL.
  6. Задокументировать запуск мониторинга в `README.md` и переменные (`GRAFANA_ADMIN_PASSWORD` и т. п.) в `.env.example`.
- **Критерии готовности (DoD):**
  - `docker compose -f docker-compose.monitoring.yml config` валиден; стек поднимается вместе с прод-стеком.
  - Дашборды отображают живые метрики и логи backend/Nginx с общим `request_id`.
  - Тестовое срабатывание алерта подтверждено; сервисы мониторинга не доступны публично без защиты.
  - Секреты Grafana/Alertmanager не хранятся в репозитории.

---

### Этап 13 — Трейсинг, трекинг ошибок и аудит (опционально)
**Цель:** сквозная диагностика запросов и ошибок при росте нагрузки.
- **Задачи:**
  1. Подключить Sentry или self-hosted GlitchTip для backend и frontend (DSN через переменные окружения, `environment`, `release`, тег `request_id`; без передачи секретов/PII).
  2. Внедрить OpenTelemetry для FastAPI, SQLAlchemy, Redis и исходящих HTTP-запросов с OTLP-экспортом в Tempo/Jaeger; пробрасывать `trace_id` в JSON-логи.
  3. Реализовать аудит-лог значимых действий (регистрация/вход, создание/обновление/удаление ссылок, создание/отзыв API-ключей, MCP-вызовы) без секретов и сырых IP.
  4. Определить retention и политику хранения логов/трейсов/аудита с учётом приватности.
- **Критерии готовности (DoD):**
  - Ошибки backend/frontend видны в Sentry/GlitchTip с контекстом запроса; трейсы от Nginx до БД/Redis доступны в Tempo/Jaeger.
  - Аудит-события пишутся структурированно и не содержат секретов/персональных данных сверх необходимого.
  - Все новые переменные описаны в `.env.example` и README.

---

## 10. Общий чек-лист приёмки (для агентов)

- [x] Гостевой эндпоинт принимает строго **только** `original_url` и ограничивает создание лимитом **5 ссылок / день / IP**.
- [x] Пароли (пользователей и ссылок) хэшируются через Argon2id; API-ключи хранятся как SHA-256 хэши и показываются один раз.
- [x] Access JWT хранится только в памяти на фронтенде; refresh JWT — в `httpOnly` cookie с ротацией в Redis.
- [x] Зарезервированные пути нельзя использовать как кастомные алиасы.
- [x] Сырые IP-адреса посетителей не сохраняются в PostgreSQL.
- [x] Редиректы кэшируются в Redis и мгновенно инвалидируются при изменении/удалении ссылки.
- [x] Приложение корректно работает при отсутствии файла `GeoLite2-City.mmdb`.
- [x] MCP-эндпоинт `/mcp` проверяет API-ключ и его `scopes`.
- [x] Локализация `RU` и `EN` полностью заполнена.
- [x] Для каждой таблицы БД (`users`, `links`, `api_keys`, `click_events`) создана отдельная миграция Alembic с независимым откатом.
- [x] Секреты не попадают в репозиторий; все переменные описаны в `.env.example`.

---

## 11. Мониторинг, логирование и наблюдаемость

### 11.1 Принципы

- **Никаких секретов и чувствительных данных в логах/метриках:** запрещены пароли, JWT, refresh/API-ключи, `Authorization`/`Set-Cookie`, полные URL с токенами, query string, email; сырые IP-адреса не пишутся ни в PostgreSQL, ни в логи (для корреляции используются `request_id` и существующие солёные хэши).
- **Низкая кардинальность меток:** в метриках только шаблоны маршрутов (`/api/v1/links/{link_id}`), статус, метод, результат, `created_via`, `scope`; запрещены `short_code`, `user_id`, email, IP, произвольные URL.
- **Внутренний контур:** `/metrics` и стек мониторинга не публикуются через публичный Nginx; доступ только из внутренней Docker-сети, через VPN или basic auth + allowlist.
- **Единый контекст запроса:** Nginx генерирует `$request_id` и передаёт его в backend как `X-Request-ID`; backend принимает/валидирует заголовок или генерирует свой, возвращает его клиенту и добавляет во все JSON-логи, включая фоновые задачи и исключения.
- **Ротация и retention:** логи Docker ограничены (`max-size: 10m`, `max-file: 5`), для Prometheus/Loki/Grafana в этапе 12 задаются явные сроки хранения.

### 11.2 Логирование

**Backend (`app/core/logging.py`, `app/core/middleware.py`):**

- Формат — JSON-строки в `stderr` (структурированные логи):
  ```json
  {"timestamp":"2026-12-24T12:00:00+00:00","level":"INFO","service":"shortify-backend","logger":"shortify.access","message":"HTTP-запрос обработан","request_id":"4f8c...","event":"http_request","method":"GET","path":"/api/v1/links","route":"/api/v1/links","status_code":200,"duration_ms":12.34,"auth_method":"jwt","created_via":"web","trace_id":"8f0c...","span_id":"5b2e..."}
  ```
- Обязательные поля: `timestamp`, `level`, `service`, `logger`, `message`; при наличии — `request_id`, `trace_id`/`span_id` (активный OpenTelemetry-спан), `exception` (traceback), `extra`-поля.
- Аудит-события пишутся отдельным логгером `shortify.audit` (`audit: true`) и также получают `request_id`, `trace_id`, `span_id` (см. §11.7).
- Редакция: ключи с `password`, `token`, `authorization`, `cookie`, `secret`, `api_key`/`api-key`/`apikey`, `plain_key`, `credential` → `[REDACTED]`; в текстовых значениях маскируются `shrt_...` и `Bearer ...`.
- Access-лог `shortify.access` пишется на каждый HTTP-запрос; уровень `ERROR` для `5xx`, `INFO` для остальных. `uvicorn.access` отключается, чтобы не дублировать записи.
- Уровень логирования задаётся `LOG_LEVEL` (по умолчанию `INFO`).

**Nginx (`nginx/nginx.conf`, `nginx/nginx.prod.conf`):**

- JSON `log_format shortify_json` с полями `timestamp`, `level`, `service="nginx"`, `event="http_request"`, `request_id="$request_id"`, `method`, `path="$uri"` (без query), `status`, `duration_seconds`, `bytes_sent`, `upstream_response_time`.
- `X-Request-ID: $request_id` передаётся в backend для `/api/`, `/mcp`, `/health`, `/openapi.json`, `/docs`, `/redoc` и коротких ссылок.
- `access_log` направляется в stdout/stderr контейнера; `error_log` остаётся в stderr и попадает в общий Docker-лог.

### 11.3 Метрики (Prometheus)

| Метрика | Тип | Метки | Назначение |
|---|---|---|---|
| `shortify_http_requests_total` | Counter | `method`, `route`, `status` | Общее число HTTP-запросов |
| `shortify_http_request_duration_seconds` | Histogram | `method`, `route` | Латентность HTTP-запросов (p50/p95/p99) |
| `shortify_redirects_total` | Counter | `result` (`ok`, `password`, `expired`, `not_found`) | Результаты переходов по коротким ссылкам |
| `shortify_links_created_total` | Counter | `created_via` (`guest`, `web`, `api_key`, `mcp`) | Созданные ссылки по источнику |
| `shortify_rate_limit_exceeded_total` | Counter | `scope` (`guest_create`, `auth`, `user_create`, `api_key_create`, `password_attempt`, `redirect`, `api_key`, `other`) | Отказы `429` по сценариям лимитов |
| `shortify_mcp_tool_calls_total` | Counter | `tool`, `status` (`ok`, `error`) | Вызовы MCP-инструментов |
| `shortify_mcp_tool_call_duration_seconds` | Histogram | `tool` | Длительность выполнения MCP-инструментов |
| `shortify_cache_requests_total` | Counter | `cache` (`redirect`, `qr`), `result` (`hit`, `miss`) | Эффективность кэша редиректов/QR |
| `shortify_background_errors_total` | Counter | `task` (`analytics_record_click`) | Ошибки фоновых задач |
| `shortify_geoip_fallback_total` | Counter | `reason` (`missing_db`, `open_error`, `lookup_error`) | Случаи fallback при определении GeoIP |

Эндпоинт `GET /metrics` (вне OpenAPI) доступен на backend только из внутренней сети и возвращает формат Prometheus (`text/plain; version=0.0.4`). В публичных Nginx-конфигах `/metrics` возвращает `404`, а `metrics` входит в `RESERVED_ALIASES`.

### 11.4 Алерты

Минимальный набор правил (этап 12):

- `5xx` > 1 % запросов за 5 минут или абсолютный порог;
- p95 latency API/редиректов выше SLO (например, 500 мс);
- контейнер перезапускается или `unhealthy`;
- всплеск `429` по одному из сценариев (абуз или слишком жёсткий лимит);
- PostgreSQL: исчерпание соединений, медленные запросы, рост размера БД/диска;
- Redis: недоступность, заполнение памяти, eviction/ошибки;
- диск хоста > 80–85 %, недоступность сервисов;
- TLS-сертификат истекает менее чем через 14 дней;
- бэкап PostgreSQL не выполнялся дольше регламента (подключается после появления метрики бэкапов, например `shortify_last_backup_timestamp_seconds` через `node_exporter` textfile collector).

Уведомления — Telegram/email/webhook через Alertmanager или Grafana Alerting.

### 11.5 Рекомендуемый стек

| Задача | Инструмент |
|---|---|
| Метрики | Prometheus + `node_exporter`, `postgres_exporter`, `redis_exporter`, `blackbox_exporter` |
| Дашборды и алерты | Grafana (+ Alertmanager или Grafana Alerting) |
| Логи | Loki + Promtail/Grafana Alloy |
| Доступность снаружи | Uptime Kuma, blackbox-проба HTTPS или внешняя проверка `/health` |
| Ошибки исключений | Sentry или self-hosted GlitchTip (этап 13) |
| Трассировка | OpenTelemetry → Tempo/Jaeger (этап 13) |

Мониторинг вынесен в отдельный `docker-compose.monitoring.yml` (каталог `monitoring/`) и использует внешнюю сеть `shortify_default`, чтобы не утяжелять основной стек. Сервисы мониторинга не публикуются наружу; Grafana проброшена только на `127.0.0.1`.

### 11.6 Чек-лист внедрения наблюдаемости

**Этап 11 — базовый контур (внедрено):**
- [x] `app/core/logging.py`: JSON-форматтер, редакция секретов, `configure_logging()`, контекст `request_id`.
- [x] `app/core/middleware.py`: `RequestContextMiddleware` с `X-Request-ID`, access-логом и обработкой исключений.
- [x] `app/core/metrics.py` и `app/api/metrics.py`: `/metrics`, HTTP/redirect/links/rate-limit метрики.
- [x] `LOG_LEVEL` в `Settings`, `.env.example`, README и §8.
- [x] JSON-логи и `X-Request-ID` в Nginx (dev + prod), блокировка `/metrics` снаружи, резерв алиаса `metrics`.
- [x] Ротация Docker-логов в `docker-compose.prod.yml`.
- [x] Тесты `tests/test_observability.py`; `ruff`/`mypy`/`radon`/`pytest` зелёные (117 passed).

**Этап 12 — стек мониторинга (внедрено):**
- [x] `docker-compose.monitoring.yml` (Prometheus, Grafana, Alertmanager, Loki, Promtail, `node_exporter`, `postgres_exporter`, `redis_exporter`, `blackbox_exporter`) и конфиги в `monitoring/`.
- [x] Расширенные метрики MCP (вызовы и длительность), кэша редиректов/QR, фоновых ошибок и GeoIP fallback.
- [x] Дашборды Grafana (`shortify-overview`, `shortify-infrastructure`) и 14 правил алертов; проверено реальное срабатывание `ShortifyBackendDown` с доставкой в Alertmanager.
- [x] Сервисы мониторинга не публикуются наружу (Grafana только на `127.0.0.1`); запуск и доступ описаны в README; webhook Alertmanager настраивается через `ALERT_WEBHOOK_URL`.

**Этап 13 — трейсинг, ошибки, аудит (внедрено, опциональные интеграции):**
- [x] Sentry/GlitchTip для backend (`SENTRY_DSN`, чистка тел/заголовков, тег `request_id`) и frontend (`VITE_SENTRY_DSN`, `dataCollection` без PII, build-args Dockerfile).
- [x] OpenTelemetry-трейсинг FastAPI/SQLAlchemy/Redis/HTTPX с OTLP HTTP-экспортом в Tempo (`OTEL_ENABLED`, `trace_id`/`span_id` в JSON-логах, datasource Tempo в Grafana, retention 7 дней).
- [x] Аудит-лог `shortify.audit` для регистрации/входа/выхода, CRUD ссылок, создания/отзыва API-ключей и вызовов MCP-инструментов без секретов, email, сырых IP и URL.
- [x] Retention и политика хранения описаны в README / `monitoring/README.md` (логи 7д, трейсы 7д, метрики 15д, аудит — в Loki 7д).

### 11.7 Аудит-лог

Аудит пишется структурированным JSON-логгером `shortify.audit` (поток JSON-логов → Loki) и не содержит секретов, паролей, токенов, `plain_key`, email, сырых IP и полных URL.

| Поле | Описание |
|---|---|
| `audit` | Всегда `true` (признак аудит-события) |
| `event` | `auth.register`, `auth.login`, `auth.logout`, `link.create`, `link.update`, `link.delete`, `api_key.create`, `api_key.revoke`, `mcp.tool_call` |
| `actor_type` | `user`, `mcp` или `anonymous` |
| `actor_id` | UUID пользователя/владельца (если известен) |
| `entity_type` / `entity_id` | Тип (`user`, `link`, `api_key`, `mcp_tool`) и UUID объекта (если применимо) |
| `result` | `success` или `failure` |
| `details` | Безопасные детали: `created_via`, `is_custom_alias`, `changed_fields`, `scopes`, `tool` и т. п. |
| `request_id`, `trace_id`, `span_id` | Корреляция с HTTP-запросом, трейсом и логами |

Хранение аудита определяется retention Loki (по умолчанию 7 дней); при необходимости долгосрочного хранения лог `shortify.audit` может быть направлен в отдельный sink/БД без изменения формата событий.
