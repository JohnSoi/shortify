"""
Схемы данных аналитики кликов по коротким ссылкам.
"""

from datetime import date

from pydantic import BaseModel


class TimeseriesPoint(BaseModel):
    """
    Точка временного ряда аналитики за один день.

    Attributes:
        date: Дата в часовом поясе запроса.
        clicks: Общее число кликов за день.
        unique_clicks: Число уникальных посетителей за день.
    """

    date: date
    clicks: int
    unique_clicks: int


class NamedCount(BaseModel):
    """
    Агрегированный срез аналитики по имени (referer, браузер, ОС, устройство).

    Attributes:
        name: Название группы (например, домен источника или браузер).
        count: Количество кликов в группе.
    """

    name: str
    count: int


class CountryCount(BaseModel):
    """
    Агрегированный срез аналитики по стране.

    Attributes:
        code: Код страны ISO 3166-1 alpha-2.
        name: Название страны.
        count: Количество кликов.
    """

    code: str
    name: str
    count: int


class CityCount(BaseModel):
    """
    Агрегированный срез аналитики по городу.

    Attributes:
        country_code: Код страны ISO 3166-1 alpha-2 или ``None``.
        name: Название города.
        count: Количество кликов.
    """

    country_code: str | None
    name: str
    count: int


class AnalyticsResponse(BaseModel):
    """
    Сводный ответ аналитики по одной короткой ссылке.

    Attributes:
        total_clicks: Общее число кликов за период.
        unique_clicks: Число уникальных посетителей за период.
        timeseries: Ряд по дням (включая дни без кликов).
        referers: Топ-10 доменов-источников.
        browsers: Срез по браузерам.
        operating_systems: Срез по операционным системам.
        devices: Срез по типам устройств.
        countries: Срез по странам.
        cities: Топ-10 городов.
    """

    total_clicks: int
    unique_clicks: int
    timeseries: list[TimeseriesPoint]
    referers: list[NamedCount]
    browsers: list[NamedCount]
    operating_systems: list[NamedCount]
    devices: list[NamedCount]
    countries: list[CountryCount]
    cities: list[CityCount]
