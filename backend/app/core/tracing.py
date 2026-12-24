"""
Опциональная настройка OpenTelemetry-трейсинга backend (OTLP → Tempo/Jaeger).
"""

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

from .config import settings
from .consts import OTEL_EXCLUDED_URLS
from .database import engine

_tracer_provider: TracerProvider | None = None


def configure_tracing(app: FastAPI) -> bool:
    """
    Подключает OpenTelemetry-инструментирование FastAPI, SQLAlchemy, Redis и HTTPX.

    Args:
        app: Экземпляр FastAPI, создаваемый в ``create_app``.

    Returns:
        bool: ``True``, если трейсинг включён и настроен; ``False``, если
        ``OTEL_ENABLED`` выключен.

    Raises:
        Exception: Ошибки инициализации SDK/экспортёра не перехватываются и
            проявляются при старте приложения.

    Notes:
        При ``OTEL_ENABLED=false`` инструментирование не выполняется, чтобы
        не создавать фоновый экспортёр в тестах и локальной разработке.
        Эндпоинты ``/health`` и ``/metrics`` исключены из трейсов, чтобы не
        засорять выборку. Провайдер создаётся один раз на процесс; экспорт
        идёт батчами по OTLP HTTP на ``OTEL_EXPORTER_OTLP_ENDPOINT``.

    Examples:
        >>> app = FastAPI()
        >>> enabled = configure_tracing(app)  # doctest: +SKIP
        >>> enabled in (True, False)
        True
    """
    global _tracer_provider

    if not settings.otel_enabled:
        return False

    if _tracer_provider is not None:
        return True

    sample_ratio: float = min(max(settings.otel_traces_sample_ratio, 0.0), 1.0)
    resource: Resource = Resource.create(
        {
            "service.name": settings.otel_service_name,
            "deployment.environment": settings.environment,
        }
    )
    provider: TracerProvider = TracerProvider(
        resource=resource,
        sampler=ParentBased(TraceIdRatioBased(sample_ratio)),
    )

    if settings.otel_exporter_otlp_endpoint:
        exporter: OTLPSpanExporter = OTLPSpanExporter(endpoint=settings.otel_exporter_otlp_endpoint)
        provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)
    _tracer_provider = provider

    FastAPIInstrumentor.instrument_app(app, excluded_urls=OTEL_EXCLUDED_URLS)
    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)
    RedisInstrumentor().instrument()
    HTTPXClientInstrumentor().instrument()

    return True


def shutdown_tracing() -> None:
    """
    Принудительно отправляет накопленные спаны и останавливает провайдер.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается из ``lifespan`` FastAPI при остановке приложения. При
        отключённом трейсинге вызов ничего не делает.

    Examples:
        >>> shutdown_tracing()
    """
    global _tracer_provider

    if _tracer_provider is None:
        return

    _tracer_provider.shutdown()
    _tracer_provider = None
