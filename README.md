# Shortify

Self-hosted сервис коротких ссылок на **FastAPI + PostgreSQL 16 + Redis 7 + Vue 3 (TypeScript) + Nginx**.
Поддерживает аналитику кликов с локальной базой GeoIP, QR-коды (SVG/PNG), пароли на ссылках,
API-ключи со scopes и встроенный **MCP-сервер** для ИИ-агентов.

Подробная техническая спецификация и поэтапный план разработки — в [`spec.md`](./spec.md).
Правила проекта и память для агентов — в [`AGENTS.md`](./AGENTS.md).

## Возможности

| Возможность | Гость | Аккаунт (JWT) | API-ключ | MCP (API-ключ) |
|---|---|---|---|---|
| Создание случайной короткой ссылки | Да (**5 / день / IP**) | Да | Да (`links:write`) | Да (`links:write`) |
| Кастомный алиас, TTL, пароль | Нет | Да | Да (`links:write`) | Да (`links:write`) |
| Просмотр и редактирование своих ссылок | Нет | Да | Да (`links:read` / `links:write`) | Да (`links:read` / `links:write`) |
| Удаление ссылок | Нет | Да | Да (`links:delete`) | Да (`links:delete`) |
| Аналитика кликов и GeoIP | Нет | Да | Да (`analytics:read`) | Да (`analytics:read`) |
| Генерация QR-кодов | Нет | Да | Да (`qr:read`) | Да (`qr:read`) |
| Управление API-ключами | Нет | Да (только JWT) | Нет | Нет |

Дополнительно:

- редиректы `302 Found` с кэшем в Redis и мгновенной инвалидацией при изменении/удалении ссылки;
- защита паролем (Argon2id), срок действия (`expires_at`) и ручное отключение ссылки;
- rate limiting на Redis с заголовками `X-RateLimit-Limit/Remaining/Reset` и `Retry-After` при `429`;
- структурированные JSON-логи с `X-Request-ID`, редакцией секретов и ротацией Docker-логов;
- внутренние Prometheus-метрики `GET /metrics` (не публикуются через Nginx);
- интерфейс на русском и английском языках (`RU / EN`), светлая и тёмная темы;
- сырые IP-адреса посетителей не сохраняются в PostgreSQL (только солёные хэши);
- graceful fallback по GeoIP: без файла `GeoLite2-City.mmdb` сервис работает штатно (`geoip: false`).

## Быстрый старт (Docker Compose)

1. Создайте файл окружения (при необходимости отредактируйте значения):

   ```bash
   cp .env.example .env
   ```

2. Соберите и запустите сервисы:

   ```bash
   docker compose up -d --build
   ```

3. Примените миграции базы данных:

   ```bash
   docker compose exec backend alembic upgrade head
   ```

4. Откройте приложение: <http://localhost:8080>

### Доступные адреса

| Адрес | Назначение |
|---|---|
| `http://localhost:8080/` | Frontend (Vue 3 SPA) |
| `http://localhost:8080/health` | Проверка состояния API, PostgreSQL и Redis |
| `http://localhost:8080/docs` | Swagger UI FastAPI |
| `http://localhost:8080/api/v1/...` | REST API |
| `http://localhost:8080/mcp` | Встроенный MCP-сервер (Streamable HTTP) |
| `http://localhost:8080/{short_code}` | Редирект по короткой ссылке |

В dev-режиме PostgreSQL и Redis проброшены только на localhost (`127.0.0.1:15432` и `127.0.0.1:16379`)
для локального запуска тестов на хосте.

### Миграции базы данных

Каждая таблица создаётся отдельной миграцией, чтобы её можно было откатить независимо:
`0001_create_users_table`, `0002_create_links_table`, `0003_create_api_keys_table`,
`0004_create_click_events_table`.

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend alembic downgrade -1   # откат одной последней таблицы
docker compose exec backend alembic check          # проверка расхождений моделей и БД
```

## Переменные окружения (`.env`)

Шаблон со всеми параметрами — в [`.env.example`](./.env.example). В продакшене обязательно
замените секреты (`JWT_SECRET_KEY`, `IP_HASH_SALT`, `POSTGRES_PASSWORD`, `GRAFANA_ADMIN_PASSWORD`)
на криптостойкие значения: backend проверяет их при `ENVIRONMENT=production` и не запускается с
пустыми, короткими или шаблонными `change-me...`/`shortify`. Для генерации подходящего значения:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### Приложение

| Переменная | По умолчанию | Описание |
|---|---|---|
| `APP_NAME` | `Shortify` | Название приложения |
| `ENVIRONMENT` | `development` | `development` или `production` (включает `Secure` у refresh cookie) |
| `LOG_LEVEL` | `INFO` | Уровень JSON-логирования: `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `BASE_URL` | `http://localhost:8080` | Публичный URL для генерации `short_url` |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:8080` | Разрешённые origin'ы через запятую |

### Секреты и параметры JWT / API-ключей

| Переменная | По умолчанию | Описание |
|---|---|---|
| `JWT_SECRET_KEY` | `change-me-...` | Секрет подписи JWT (HS256) |
| `JWT_ALGORITHM` | `HS256` | Алгоритм JWT |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | TTL access-токена (хранится в памяти фронтенда) |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `7` | TTL refresh-токена (httpOnly cookie + Redis) |
| `API_KEY_PREFIX` | `shrt_` | Префикс API-ключей |
| `API_KEY_RANDOM_PART_LENGTH` | `32` | Длина случайной части API-ключа |
| `API_KEY_DISPLAY_LENGTH` | `12` | Длина отображаемого префикса ключа |
| `IP_HASH_SALT` | `change-me-...` | Соль для хэширования IP и `visitor_hash` |
| `PASSWORD_HASH_MAX_WORKERS` | `4` | Размер ограниченного пула потоков для Argon2id |

### База данных и Redis

| Переменная | По умолчанию | Описание |
|---|---|---|
| `POSTGRES_USER` | `shortify` | Пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | пусто (`shortify` только в dev) | Пароль PostgreSQL; в production и monitoring обязателен |
| `POSTGRES_DB` | `shortify` | Имя базы данных |
| `DATABASE_URL` | `postgresql+asyncpg://shortify:shortify@db:5432/shortify` | DSN PostgreSQL для backend |
| `REDIS_URL` | `redis://redis:6379/0` | DSN Redis для кэша, лимитов и refresh-токенов |

### Ссылки, кэш и GeoIP

| Переменная | По умолчанию | Описание |
|---|---|---|
| `DEFAULT_CODE_LENGTH` | `7` | Длина генерируемого Base62-кода |
| `GUEST_DAILY_LIMIT` | `5` | Лимит гостевых ссылок в сутки UTC на IP |
| `GUEST_LINK_TTL_DAYS` | `7` | Срок жизни гостевой ссылки (дни) |
| `LINK_MIN_TTL_MINUTES` | `60` | Минимальный срок действия ссылки от текущего момента (минуты) |
| `LINK_CACHE_TTL_SECONDS` | `3600` | TTL кэша редиректов в Redis |
| `QR_CACHE_TTL_SECONDS` | `3600` | TTL кэша QR-изображений в Redis |
| `GEOIP_DB_PATH` | `/data/GeoLite2-City.mmdb` | Путь к локальной базе MaxMind GeoLite2 City |

### Rate limiting

| Переменная | По умолчанию | Описание |
|---|---|---|
| `AUTH_RATE_LIMIT` / `AUTH_RATE_WINDOW_SECONDS` | `10` / `60` | Регистрация, вход и обновление токена на IP |
| `USER_CREATE_RATE_LIMIT` / `USER_CREATE_RATE_WINDOW_SECONDS` | `60` / `60` | Создание ссылок аккаунтом |
| `API_KEY_RATE_LIMIT` / `API_KEY_RATE_WINDOW_SECONDS` | `120` / `60` | Запросы по API-ключу и MCP |
| `API_KEY_CREATE_RATE_LIMIT` / `API_KEY_CREATE_RATE_WINDOW_SECONDS` | `10` / `60` | Создание API-ключей по JWT |
| `API_KEY_LAST_USED_THROTTLE_SECONDS` | `60` | Троттлинг обновления `last_used_at` ключа |
| `PASSWORD_ATTEMPT_LIMIT` / `PASSWORD_ATTEMPT_WINDOW_SECONDS` | `10` / `600` | Подбор пароля ссылки |
| `REDIRECT_RATE_LIMIT` / `REDIRECT_RATE_WINDOW_SECONDS` | `300` / `60` | Переходы по коротким ссылкам |

### Наблюдаемость, Sentry и OpenTelemetry

| Переменная | По умолчанию | Описание |
|---|---|---|
| `SENTRY_DSN` | пусто | DSN Sentry/GlitchTip для backend (пусто — интеграция отключена) |
| `SENTRY_RELEASE` | `shortify-backend@0.1.0` | Релиз backend в событиях Sentry |
| `SENTRY_TRACES_SAMPLE_RATE` | `0` | Доля трейсов Sentry (0 — только ошибки) |
| `OTEL_ENABLED` | `false` | Включение OpenTelemetry-трейсинга backend |
| `OTEL_SERVICE_NAME` | `shortify-backend` | Имя сервиса в трейсах |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | `http://tempo:4318/v1/traces` | OTLP HTTP endpoint экспортёра (Tempo/Jaeger) |
| `OTEL_TRACES_SAMPLE_RATIO` | `1.0` | Доля сэмплирования трейсов (0.0–1.0) |

### Фронтенд

| Переменная | По умолчанию | Описание |
|---|---|---|
| `VITE_API_BASE_URL` | пусто | Базовый URL API при сборке Vite (пусто — тот же origin) |
| `VITE_SENTRY_DSN` | пусто | DSN Sentry/GlitchTip для frontend (передаётся build-arg при сборке) |
| `VITE_SENTRY_ENVIRONMENT` | `development` | Окружение для событий Sentry frontend |
| `VITE_SENTRY_TRACES_SAMPLE_RATE` | `0` | Доля трейсов Sentry frontend |

## GeoLite2 (опционально)

Скачайте бесплатную базу MaxMind **GeoLite2-City** (`.mmdb`) и положите файл в каталог `data/`:

```text
data/GeoLite2-City.mmdb
```

Каталог `data/` монтируется в backend только для чтения по пути `/data`. Если файла нет,
приложение продолжает работать, а страна/город в аналитике остаются пустыми (`geoip: false` в `/health`).

## Примеры работы с API

Все примеры используют `http://localhost:8080` (dev-прокси Nginx).

### Гость: сокращение ссылки

Эндпоинт принимает **только** поле `original_url`; любые лишние поля отклоняются с `422`.

```bash
curl -i -X POST http://localhost:8080/api/v1/public/links \
  -H "Content-Type: application/json" \
  -d '{"original_url": "https://example.com"}'
```

Ответ `201`:

```json
{
  "short_code": "aB3xY9z",
  "short_url": "http://localhost:8080/aB3xY9z",
  "expires_at": "2026-12-31T12:00:00Z",
  "quota_remaining": 4,
  "quota_limit": 5
}
```

Шестая попытка за сутки UTC с одного IP вернёт `429 Too Many Requests`.

### Аккаунт: регистрация, вход и ссылки

```bash
# Регистрация (refresh-cookie сохраняется в cookies.txt)
curl -i -c cookies.txt -X POST http://localhost:8080/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "strong-password"}'

# Вход и обновление access-токена по refresh-cookie
curl -i -c cookies.txt -X POST http://localhost:8080/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "strong-password"}'

curl -i -b cookies.txt -c cookies.txt -X POST http://localhost:8080/api/v1/auth/refresh
```

Создание ссылки с алиасом, сроком и паролем (подставьте `ACCESS_TOKEN` из ответа):

```bash
curl -X POST http://localhost:8080/api/v1/links \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "original_url": "https://example.com/page",
    "custom_alias": "promo",
    "title": "Promo page",
    "expires_at": "2027-01-01T00:00:00Z",
    "password": "secret"
  }'
```

Список, аналитика и QR:

```bash
curl "http://localhost:8080/api/v1/links?page=1&page_size=20&status=active" \
  -H "Authorization: Bearer $ACCESS_TOKEN"

curl "http://localhost:8080/api/v1/links/{link_id}/analytics?from=2026-12-01T00:00:00Z&to=2026-12-31T23:59:59Z&tz=UTC" \
  -H "Authorization: Bearer $ACCESS_TOKEN"

curl -o qr.png "http://localhost:8080/api/v1/links/{link_id}/qr?format=png&size=256" \
  -H "Authorization: Bearer $ACCESS_TOKEN"
```

Редирект (для браузера — `302`; для JSON-клиентов ошибки отдаются в JSON):

```bash
curl -i http://localhost:8080/promo
```

### API-ключи

Создать ключ можно **только по JWT**; `plain_key` возвращается один раз:

```bash
curl -X POST http://localhost:8080/api/v1/api-keys \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "automation",
    "scopes": ["links:read", "links:write", "links:delete", "analytics:read", "qr:read"],
    "expires_at": null
  }'
```

Использование ключа в заголовке `X-API-Key` или `Authorization: Bearer shrt_...`:

```bash
curl -X POST http://localhost:8080/api/v1/links \
  -H "X-API-Key: shrt_ВАШ_КЛЮЧ" \
  -H "Content-Type: application/json" \
  -d '{"original_url": "https://example.com", "custom_alias": "from-api"}'
```

Ссылки, созданные по ключу, получают `created_via: "api_key"`. Список и отзыв ключей —
`GET /api/v1/api-keys` и `DELETE /api/v1/api-keys/{key_id}`.

## MCP-сервер

MCP-сервер встроен в FastAPI и доступен по адресу `/mcp` (транспорт Streamable HTTP).
Каждый запрос должен содержать API-ключ в `Authorization: Bearer shrt_...` или `X-API-Key: shrt_...`.
API-ключ создаётся в кабинете (`/keys`) или через `POST /api/v1/api-keys`.

Пример конфигурации MCP-клиента:

```json
{
  "mcpServers": {
    "shortify": {
      "type": "http",
      "url": "https://shortify.example.com/mcp",
      "headers": {
        "Authorization": "Bearer shrt_ВАШ_КЛЮЧ"
      }
    }
  }
}
```

Для локального запуска используйте `"url": "http://localhost:8080/mcp"`.

| Инструмент | Требуемый scope | Назначение |
|---|---|---|
| `shorten_url` | `links:write` | Создать короткую ссылку (алиас, TTL, пароль) |
| `list_links` | `links:read` | Список своих ссылок с пагинацией, поиском и фильтром статуса |
| `get_link` | `links:read` | Метаданные ссылки по `link_id` или `short_code` |
| `update_link` | `links:write` | Обновить ссылку, активность, TTL, пароль |
| `delete_link` | `links:delete` | Удалить ссылку |
| `get_link_analytics` | `analytics:read` | Сводка и срезы аналитики за период |
| `get_link_qr` | `qr:read` | QR-код в SVG или Base64 PNG |

Ссылки, созданные через MCP, получают `created_via: "mcp"`. При нехватке scope инструмент
возвращает понятную ошибку, неверный/отозванный/просроченный ключ — `401`.

## Наблюдаемость

- **Логи backend** — структурированный JSON в `stderr` (поля `timestamp`, `level`, `service`, `logger`, `message`, `request_id`, при необходимости `exception` и `extra`). Пароли, токены, cookie, `Authorization`, `plain_key`, `shrt_...` и `Bearer ...` автоматически редактируются в `[REDACTED]`.
- **`X-Request-ID`** — Nginx генерирует `$request_id` и передаёт его в backend; backend валидирует заголовок (или генерирует новый), возвращает его клиенту и пишет во все логи запроса. Access-логи backend (`shortify.access`) и Nginx (`shortify_json`) — JSON-строки с общим `request_id`.
- **Метрики** — внутренний `GET /metrics` в формате Prometheus: HTTP-запросы и латентность, результаты редиректов, созданные ссылки по `created_via`, отказы rate limiter'а по сценариям, вызовы и длительность MCP-инструментов, попадания/промахи кэша редиректов и QR, ошибки фоновых задач и GeoIP fallback. Через публичный Nginx `/metrics` возвращает `404`; сбор выполняется из внутренней Docker-сети (`http://backend:8000/metrics`).
- **Трейсинг (OpenTelemetry + Tempo)** — при `OTEL_ENABLED=true` backend инструментирует FastAPI, SQLAlchemy, Redis и HTTPX, экспортирует OTLP HTTP-трейсы в Tempo (`http://tempo:4318/v1/traces`), а JSON-логи получают поля `trace_id` и `span_id`. Входной `traceparent` (W3C Trace Context) пробрасывается через Nginx в backend. В Grafana добавлен datasource `Tempo` со связкой «трейс → логи Loki». Записи `GET /health` и `GET /metrics` исключены из трейсов.
- **Ошибки (Sentry/GlitchTip)** — опционально включается через `SENTRY_DSN` (backend) и `VITE_SENTRY_DSN` (frontend). Персональные данные отключены (`send_default_pii=False` / `dataCollection` без PII), тела запросов и чувствительные заголовки вычищаются, к событиям backend добавляется тег `request_id`. Frontend-переменные `VITE_*` передаются как build-args Dockerfile — после их изменения пересоберите frontend.
- **Аудит-лог** — отдельный поток `shortify.audit` в JSON-логах: события `auth.register`, `auth.login` (успех/неудача), `auth.logout`, `link.create`, `link.update`, `link.delete`, `api_key.create`, `api_key.revoke`, `mcp.tool_call`. Поля: `event`, `actor_type`, `actor_id`, `entity_type`, `entity_id`, `result`, безопасные `details`, `request_id` и `trace_id`. Пароли, токены, `plain_key`, email, сырые IP и URL в аудит не попадают.
- **Ротация и retention** — в `docker-compose.prod.yml` для всех сервисов настроен драйвер `json-file` с `max-size: 10m` и `max-file: 5`; Prometheus хранит метрики 15 дней, Loki — логи 7 дней (можно изменить в `monitoring/loki/loki.yml`), Tempo — трейсы 7 дней (`monitoring/tempo/tempo.yml`).

### Стек мониторинга (Prometheus + Grafana + Loki)

Дополнительный стек описан в [`docker-compose.monitoring.yml`](./docker-compose.monitoring.yml) и каталоге [`monitoring/`](./monitoring):

| Сервис | Назначение |
|---|---|
| `prometheus` | Сбор метрик backend (`/metrics`), exporters и blackbox-probe |
| `alertmanager` | Маршрутизация алертов; webhook задаётся через `ALERT_WEBHOOK_URL` |
| `loki` + `promtail` | Централизованный сбор JSON-логов контейнеров проекта `shortify` |
| `tempo` | Приём OTLP-трейсов от backend и их хранение (Tempo datasource в Grafana) |
| `grafana` | Дашборды «Shortify — Обзор» и «Shortify — Инфраструктура», Explore для логов и трейсов |
| `node_exporter`, `postgres_exporter`, `redis_exporter` | Метрики хоста, PostgreSQL и Redis |
| `blackbox_exporter` | Проверка HTTPS `/health` и срока действия TLS-сертификата |

Запуск (основной стек должен быть уже поднят — используется его сеть `shortify_default`):

```bash
docker compose -f docker-compose.monitoring.yml up -d
```

- Grafana доступна только на localhost: <http://127.0.0.1:3000> (на удалённом сервере — через SSH-туннель). Логин/пароль берутся из `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` (см. `.env.example`); пустой, короткий или шаблонный пароль Grafana останавливает запуск контейнера.
- Prometheus, Alertmanager, Loki, Tempo и exporters наружу не публикуются; отладка — через `docker compose -f docker-compose.monitoring.yml exec ...`.
- Метрики сохраняются 15 дней, логи в Loki — 7 дней (`monitoring/loki/loki.yml`), трейсы в Tempo — 7 дней (`monitoring/tempo/tempo.yml`), дашборды и datasource'ы провижинятся автоматически (`monitoring/grafana/provisioning/`).
- Чтобы включить трейсинг backend, задайте `OTEL_ENABLED=true` в `.env` (по умолчанию `false`, чтобы не шуметь без Tempo). При запуске backend раньше Tempo первый батч экспортёра может залогировать предупреждение таймаута — последующие спаны экспортируются штатно.
- Правила алертов — в [`monitoring/prometheus/alerts.yml`](./monitoring/prometheus/alerts.yml): доступность backend/PostgreSQL/Redis, доля 5xx, p95 latency, всплеск `429`, ошибки фоновых задач, GeoIP fallback, диск, соединения PostgreSQL, память/eviction Redis, TLS-сертификат и HTTPS-проверка.
- Для уведомлений в Telegram/email/webhook задайте `ALERT_WEBHOOK_URL` в `.env` (Alertmanager отправит JSON на этот URL); без него алерты видны в UI Alertmanager.
- Алерт об устаревании бэкапа PostgreSQL подключается после появления метрики бэкапов (например, `shortify_last_backup_timestamp_seconds` через `node_exporter` textfile collector).

## Продакшен-развёртывание

В репозитории есть отдельная конфигурация для продакшена:
[`docker-compose.prod.yml`](./docker-compose.prod.yml) и [`nginx/nginx.prod.conf`](./nginx/nginx.prod.conf).

1. Подготовьте `.env` (на основе `.env.example`): задайте `BASE_URL` с `https://`, реальный
   `CORS_ORIGINS`, надёжные `JWT_SECRET_KEY`, `IP_HASH_SALT`, `POSTGRES_PASSWORD` и
   `GRAFANA_ADMIN_PASSWORD` (если используется стек мониторинга). Сгенерируйте каждый секрет
   отдельно командой из раздела «Переменные окружения»; шаблонные `change-me...` и `shortify`
   отклоняются production-валидацией backend и проверкой Grafana. В прод-конфигурации
   `ENVIRONMENT=production` принудительно включает `Secure` у refresh-cookie.
   Backend доверяет `X-Forwarded-*` только статическому IP Nginx в выделенной сети `edge`
   (`SHORTIFY_NGINX_EDGE_IP`, по умолчанию `172.31.250.10`). При конфликте подсети с локальной
   сетью измените `SHORTIFY_EDGE_SUBNET` и `SHORTIFY_NGINX_EDGE_IP` парой. При обновлении уже
   развёрнутого экземпляра запланируйте ротацию `JWT_SECRET_KEY`, `IP_HASH_SALT` и паролей БД/Grafana:
   ротация JWT-секрета инвалидирует ранее выданные access-токены (потребуется повторный вход), а
   смена `IP_HASH_SALT` не позволит сопоставлять старые IP-хэши и `visitor_hash` с новыми.
2. Положите TLS-сертификаты в `nginx/certs/`:
   - `fullchain.pem`
   - `privkey.pem`

   Для тестового запуска можно сгенерировать самоподписанный сертификат:

   ```bash
   openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
     -keyout nginx/certs/privkey.pem \
     -out nginx/certs/fullchain.pem \
     -subj "/CN=localhost"
   ```

   Для Let's Encrypt HTTP-челлендж использует каталог `nginx/acme` (монтируется в `/var/www/certbot`).
3. Соберите и запустите:

   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
   ```

Что настроено в продакшене:

- наружу публикуются только Nginx-порты `80` и `443`; PostgreSQL и Redis недоступны с хоста;
- TLS 1.2/1.3, редирект HTTP → HTTPS, HSTS, `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`, gzip;
- кэширование `/assets/*` (immutable) и отключение кэша для API, MCP, `/health` и редиректов;
- постоянные тома `postgres_data`, `redis_data` и read-only монтирование `./data` с GeoIP;
- политики `restart: always`, healthcheck для всех сервисов, `no-new-privileges`;
- backend и frontend работают от непривилегированных пользователей (frontend — `nginx-unprivileged` на порту `8080`).

Проверка конфигурации без запуска:

```bash
docker compose -f docker-compose.prod.yml config
```

## Локальная разработка и проверки

### Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"   # Windows PowerShell
.venv\Scripts\python -m pytest -q
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\mypy app tests
.venv\Scripts\radon cc app -s -n C
```

Для тестов на хосте поднимите PostgreSQL и Redis из dev-`docker-compose.yml`
(`docker compose up -d db redis`): тесты используют `127.0.0.1:15432` и `127.0.0.1:16379`.

### Frontend

```bash
cd frontend
npm install
npm run typecheck
npm run build
```

### CI

[`.github/workflows/ci.yml`](./.github/workflows/ci.yml) выполняет:

- **Backend:** `ruff check`, `ruff format --check`, `mypy`, `radon`, `alembic upgrade head`, `pytest`
  с сервис-контейнерами PostgreSQL 16 и Redis 7;
- **Frontend:** `npm ci`, `npm run typecheck`, `npm run build`;
- **Docker:** сборку образов backend и frontend, валидацию `docker-compose.prod.yml` и `docker-compose.monitoring.yml`.

## Структура

```text
├── backend/                  # FastAPI, SQLAlchemy, Alembic, MCP, тесты
├── frontend/                 # Vue 3 + TypeScript + Vite + Tailwind CSS
├── nginx/
│   ├── nginx.conf            # Reverse proxy для разработки
│   ├── nginx.prod.conf       # Продакшен-конфиг (HTTPS, security-заголовки, gzip, кэш)
│   ├── certs/                # TLS-сертификаты (не коммитятся)
│   └── acme/                 # Webroot для ACME HTTP-челленджа
├── monitoring/
│   ├── prometheus/           # Конфигурация сбора метрик и правила алертов
│   ├── alertmanager/         # Маршрутизация алертов и webhook-шаблон
│   ├── loki/                 # Хранилище логов
│   ├── tempo/                # Хранилище OTLP-трейсов
│   ├── promtail/             # Сбор Docker-логов
│   ├── blackbox/             # HTTPS/TLS-пробы
│   └── grafana/              # Provisioning datasource'ов и дашборды
├── data/                     # Каталог для GeoLite2-City.mmdb (опционально)
├── .github/workflows/ci.yml  # CI
├── docker-compose.yml        # Dev-окружение
├── docker-compose.prod.yml   # Продакшен-окружение
├── docker-compose.monitoring.yml  # Мониторинг (Prometheus, Grafana, Loki)
├── .env.example              # Шаблон переменных окружения
├── spec.md                   # Техническая спецификация
└── AGENTS.md                 # Правила проекта для ИИ-агентов
```
