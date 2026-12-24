"""
Внутренний эндпоинт экспорта метрик Prometheus ``GET /metrics``.
"""

from fastapi import APIRouter
from fastapi.responses import Response

from app.core import METRICS_ROUTE_PATH, render_metrics

router: APIRouter = APIRouter(tags=["metrics"])


@router.get(METRICS_ROUTE_PATH, include_in_schema=False)
async def metrics_endpoint() -> Response:
    """
    Возвращает метрики приложения в формате Prometheus.

    Returns:
        Response: Текст формата Prometheus с ``Content-Type`` из
        ``prometheus_client`` и заголовком ``Cache-Control: no-store``.

    Notes:
        Эндпоинт предназначен только для внутреннего сбора (Prometheus в
        Docker-сети); в публичных Nginx-конфигах ``/metrics`` возвращает
        ``404``.

    Examples:
        >>> response = await metrics_endpoint()
        >>> response.media_type
        'text/plain; version=0.0.4; charset=utf-8'
    """
    payload, content_type = render_metrics()

    return Response(
        content=payload,
        media_type=content_type,
        headers={"Cache-Control": "no-store"},
    )
