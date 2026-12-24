"""
Prometheus-метрики приложения Shortify и функции их обновления.
"""

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from .consts import (
    HTTP_DURATION_BUCKETS,
    RATE_LIMIT_SCOPE_OTHER,
    RATE_LIMIT_SCOPE_PREFIXES,
)

HTTP_REQUESTS_TOTAL: Counter = Counter(
    "shortify_http_requests_total",
    "Общее число HTTP-запросов",
    ["method", "route", "status"],
)
HTTP_REQUEST_DURATION_SECONDS: Histogram = Histogram(
    "shortify_http_request_duration_seconds",
    "Длительность обработки HTTP-запросов в секундах",
    ["method", "route"],
    buckets=HTTP_DURATION_BUCKETS,
)
REDIRECTS_TOTAL: Counter = Counter(
    "shortify_redirects_total",
    "Результаты переходов по коротким ссылкам",
    ["result"],
)
LINKS_CREATED_TOTAL: Counter = Counter(
    "shortify_links_created_total",
    "Количество созданных коротких ссылок",
    ["created_via"],
)
RATE_LIMIT_EXCEEDED_TOTAL: Counter = Counter(
    "shortify_rate_limit_exceeded_total",
    "Запросы, отклонённые rate limiter'ом",
    ["scope"],
)
MCP_TOOL_CALLS_TOTAL: Counter = Counter(
    "shortify_mcp_tool_calls_total",
    "Вызовы MCP-инструментов",
    ["tool", "status"],
)
MCP_TOOL_CALL_DURATION_SECONDS: Histogram = Histogram(
    "shortify_mcp_tool_call_duration_seconds",
    "Длительность выполнения MCP-инструментов в секундах",
    ["tool"],
    buckets=HTTP_DURATION_BUCKETS,
)
CACHE_REQUESTS_TOTAL: Counter = Counter(
    "shortify_cache_requests_total",
    "Обращения к кэшам Redis",
    ["cache", "result"],
)
BACKGROUND_ERRORS_TOTAL: Counter = Counter(
    "shortify_background_errors_total",
    "Ошибки фоновых задач",
    ["task"],
)
GEOIP_FALLBACK_TOTAL: Counter = Counter(
    "shortify_geoip_fallback_total",
    "Случаи fallback при определении GeoIP",
    ["reason"],
)


def record_http_request(
    *,
    method: str,
    route: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    """
    Учитывает выполненный HTTP-запрос в счётчике и гистограмме.

    Args:
        method: HTTP-метод запроса.
        route: Шаблон маршрута (например, ``/api/v1/links/{link_id}``).
        status_code: HTTP-статус ответа.
        duration_seconds: Длительность обработки запроса в секундах.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается ``RequestContextMiddleware`` после завершения обработки
        запроса. В метках используется только шаблон маршрута, чтобы не
        создавать высокую кардинальность.

    Examples:
        >>> record_http_request(method="GET", route="/health", status_code=200, duration_seconds=0.01)
    """
    HTTP_REQUESTS_TOTAL.labels(method=method, route=route, status=str(status_code)).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(method=method, route=route).observe(max(duration_seconds, 0.0))


def record_redirect_result(result: str) -> None:
    """
    Учитывает результат перехода по короткой ссылке.

    Args:
        result: Итог перехода: ``ok``, ``password``, ``expired`` или
            ``not_found``.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Используется в ``redirect_short_code`` для построения графика
        результатов редиректов (успешные, защищённые паролем, истёкшие,
        несуществующие).

    Examples:
        >>> record_redirect_result("ok")
    """
    REDIRECTS_TOTAL.labels(result=result).inc()


def record_link_created(created_via: str) -> None:
    """
    Учитывает созданную короткую ссылку по источнику создания.

    Args:
        created_via: Источник создания: ``guest``, ``web``, ``api_key`` или
            ``mcp``.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается из ``create_link`` после успешной записи ссылки в БД.

    Examples:
        >>> record_link_created("web")
    """
    LINKS_CREATED_TOTAL.labels(created_via=created_via).inc()


def _resolve_rate_limit_scope(redis_key: str) -> str:
    """
    Определяет сценарий rate limit по префиксу ключа Redis.
    """
    for prefix, scope in RATE_LIMIT_SCOPE_PREFIXES:
        if redis_key.startswith(prefix):
            return scope

    return RATE_LIMIT_SCOPE_OTHER


def record_rate_limit_exceeded(redis_key: str) -> None:
    """
    Учитывает запрос, отклонённый rate limiter'ом.

    Args:
        redis_key: Ключ счётчика Redis (например, ``rl:auth:203.0.113.10``).

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Сценарий определяется по префиксу ключа (``rl:auth:``,
        ``rl:guest:create:`` и т. д.); неизвестные ключи получают метку
        ``other``. Вызывается из ``enforce_rate_limit`` при превышении лимита.

    Examples:
        >>> record_rate_limit_exceeded("rl:auth:203.0.113.10")
    """
    scope: str = _resolve_rate_limit_scope(redis_key)
    RATE_LIMIT_EXCEEDED_TOTAL.labels(scope=scope).inc()


def record_mcp_tool_call(*, tool: str, status: str, duration_seconds: float) -> None:
    """
    Учитывает вызов MCP-инструмента и длительность его выполнения.

    Args:
        tool: Имя MCP-инструмента (``shorten_url``, ``get_link`` и т. д.).
        status: Итог вызова: ``ok`` или ``error``.
        duration_seconds: Длительность выполнения инструмента в секундах.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается из ``McpToolMetricsMiddleware``, оборачивающего
        ``tools/call`` в MCP SDK. Метка ``tool`` ограничена именами
        зарегистрированных инструментов.

    Examples:
        >>> record_mcp_tool_call(tool="shorten_url", status="ok", duration_seconds=0.05)
    """
    MCP_TOOL_CALLS_TOTAL.labels(tool=tool, status=status).inc()
    MCP_TOOL_CALL_DURATION_SECONDS.labels(tool=tool).observe(max(duration_seconds, 0.0))


def record_cache_request(*, cache: str, result: str) -> None:
    """
    Учитывает обращение к кэшу Redis.

    Args:
        cache: Имя кэша: ``redirect`` или ``qr``.
        result: Результат обращения: ``hit`` или ``miss``.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Используется в сервисах редиректов и QR-кодов для расчёта cache
        hit ratio на дашбордах.

    Examples:
        >>> record_cache_request(cache="redirect", result="hit")
    """
    CACHE_REQUESTS_TOTAL.labels(cache=cache, result=result).inc()


def record_background_error(task: str) -> None:
    """
    Учитывает ошибку фоновой задачи.

    Args:
        task: Имя фоновой задачи (например, ``analytics_record_click``).

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Фоновые задачи не должны ломать HTTP-ответ, поэтому их ошибки
        логируются и учитываются этой метрикой.

    Examples:
        >>> record_background_error("analytics_record_click")
    """
    BACKGROUND_ERRORS_TOTAL.labels(task=task).inc()


def record_geoip_fallback(reason: str) -> None:
    """
    Учитывает переход на fallback при определении местоположения по GeoIP.

    Args:
        reason: Причина fallback: ``missing_db``, ``open_error`` или
            ``lookup_error``.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Отсутствие базы GeoLite2 или ошибка чтения не являются ошибкой
        запроса: приложение продолжает работу, а метрика помогает заметить
        деградацию аналитики.

    Examples:
        >>> record_geoip_fallback("missing_db")
    """
    GEOIP_FALLBACK_TOTAL.labels(reason=reason).inc()


def render_metrics() -> tuple[bytes, str]:
    """
    Сериализует метрики реестра Prometheus.

    Returns:
        tuple[bytes, str]: Тело ответа в формате Prometheus и соответствующий
        ``Content-Type``.

    Notes:
        Используется внутренним эндпоинтом ``GET /metrics``; наружу через
        публичный Nginx эндпоинт не публикуется.

    Examples:
        >>> payload, content_type = render_metrics()
        >>> isinstance(payload, bytes)
        True
    """
    return generate_latest(), CONTENT_TYPE_LATEST
