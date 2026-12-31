# Shortify Monitoring Stack

Дополнительный стек наблюдаемости для Shortify: **Prometheus + Alertmanager + Grafana + Loki + Promtail**
и экспортёры `node_exporter`, `postgres_exporter`, `redis_exporter`, `blackbox_exporter`.

## Запуск

Основной стек (`docker-compose.yml` или `docker-compose.prod.yml`) должен быть уже запущен —
мониторинг использует его внешнюю сеть `shortify_default`:

```bash
docker compose -f docker-compose.monitoring.yml up -d
```

После запуска:

- **Grafana:** <http://127.0.0.1:3000> (порт привязан только к loopback; на удалённом сервере
  используйте SSH-туннель). Логин — `GRAFANA_ADMIN_USER`, пароль — `GRAFANA_ADMIN_PASSWORD`
  из корневого `.env`; пароль обязателен, пустое, короткое или шаблонное значение останавливает
  запуск контейнера Grafana.
- **Prometheus, Alertmanager, Loki и exporters** наружу не публикуются. Для отладки:

  ```bash
  docker compose -f docker-compose.monitoring.yml exec prometheus \
    wget -qO- http://localhost:9090/api/v1/targets
  ```

## Компоненты

| Сервис | Назначение | Конфигурация |
|---|---|---|
| Prometheus | Сбор метрик backend и exporters, вычисление алертов (retention 15d) | `prometheus/prometheus.yml`, `prometheus/alerts.yml` |
| Alertmanager | Маршрутизация алертов; webhook через `ALERT_WEBHOOK_URL` | `alertmanager/` |
| Loki | Хранилище логов (retention 7d) | `loki/loki.yml` |
| Tempo | Приём OTLP-трейсов по HTTP/gRPC (порты 4318/4317), retention 7d | `tempo/tempo.yml` |
| Promtail | Сбор JSON-логов контейнеров проекта `shortify` через Docker socket | `promtail/promtail.yml` |
| Grafana | Дашборды «Shortify — Обзор» и «Shortify — Инфраструктура», datasource Tempo для трейсов | `grafana/provisioning/`, `grafana/dashboards/` |
| Exporters | Метрики хоста, PostgreSQL, Redis; HTTPS/TLS-проба `https://nginx/health` | `blackbox/blackbox.yml` |

## Уведомления

- Если `ALERT_WEBHOOK_URL` пуст, Alertmanager использует no-op конфигурацию — алерты видны
  в его UI/API (`http://alertmanager:9093` из внутренней сети).
- Если задан `ALERT_WEBHOOK_URL`, entrypoint Alertmanager подставит URL в
  `alertmanager.webhook.yml.tmpl` и будет отправлять JSON-уведомления на этот webhook.
- Для Telegram/email добавьте соответствующий `receivers` в `alertmanager/alertmanager.yml`.

## Проверка конфигураций

```bash
docker compose -f docker-compose.monitoring.yml config

docker run --rm -v "$PWD/monitoring/prometheus:/etc/prometheus:ro" \
  --entrypoint /bin/promtool prom/prometheus:v2.55.1 \
  check config /etc/prometheus/prometheus.yml

docker run --rm -v "$PWD/monitoring/alertmanager:/etc/alertmanager:ro" \
  --entrypoint /bin/amtool prom/alertmanager:v0.27.0 \
  check-config /etc/alertmanager/alertmanager.yml

docker run --rm -v "$PWD/monitoring/loki/loki.yml:/etc/loki/loki.yml:ro" \
  --entrypoint /usr/bin/loki grafana/loki:3.3.2 \
  "-config.file=/etc/loki/loki.yml" "-verify-config"

docker run --rm -v "$PWD/monitoring/promtail/promtail.yml:/etc/promtail/config.yml:ro" \
  --entrypoint /usr/bin/promtail grafana/promtail:3.3.2 \
  "-config.file=/etc/promtail/config.yml" "-check-syntax"

docker run --rm -v "$PWD/monitoring/tempo/tempo.yml:/etc/tempo/tempo.yml:ro" \
  --entrypoint /tempo grafana/tempo:2.6.1 \
  "-config.file=/etc/tempo/tempo.yml" "-config.verify=true"
```

## Трейсинг OpenTelemetry

1. Включите трейсинг в корневом `.env`: `OTEL_ENABLED=true`, при необходимости измените
   `OTEL_EXPORTER_OTLP_ENDPOINT` (по умолчанию `http://tempo:4318/v1/traces`).
2. Перезапустите backend: `docker compose -f docker-compose.prod.yml up -d backend`.
3. В Grafana выберите datasource **Tempo** (Explore → Search по `service.name=shortify-backend`);
   JSON-логи backend/Nginx содержат `trace_id`/`span_id`, а Promtail отправляет логи с метками
   `project`, `service`, `level` в Loki. Tempo хранит трейсы 7 дней (`compactor.compaction.block_retention`).


## Бэкапы

Правило `ShortifyBackupStale` намеренно не добавлено, пока нет источника метрики бэкапов.
После настройки резервного копирования PostgreSQL экспортируйте, например,
`shortify_last_backup_timestamp_seconds` через `node_exporter` textfile collector и добавьте
правило `time() - shortify_last_backup_timestamp_seconds > 2 * 86400` в `alerts.yml`.
