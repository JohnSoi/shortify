"""
Асинхронное подключение к PostgreSQL и сессии SQLAlchemy.
"""

from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

engine: AsyncEngine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
)

AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    Создаёт асинхронную сессию SQLAlchemy на время HTTP-запроса.

    Yields:
        AsyncSession: Сессия БД, автоматически закрываемая после завершения
        обработки запроса.

    Notes:
        Предназначена для использования как FastAPI-зависимость через
        ``Depends(get_db)``.

    Examples:
        >>> from fastapi import Depends
        >>> async def handler(db: AsyncSession = Depends(get_db)) -> None:
        ...     await db.execute(text("SELECT 1"))
    """
    async with AsyncSessionLocal() as session:
        yield session


async def check_database() -> bool:
    """
    Проверяет доступность PostgreSQL простым запросом ``SELECT 1``.

    Returns:
        bool: ``True``, если соединение установлено и запрос выполнен успешно,
        иначе ``False``.

    Notes:
        Любые исключения подключения перехватываются и преобразуются в
        ``False``, чтобы эндпоинт ``/health`` мог вернуть структурированный
        ответ ``503`` вместо необработанной ошибки.

    Examples:
        >>> import asyncio
        >>> asyncio.run(check_database())
        True
    """
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def dispose_database() -> None:
    """
    Закрывает пул соединений SQLAlchemy при завершении приложения.

    Returns:
        None: Функция ничего не возвращает.

    Notes:
        Вызывается из ``lifespan`` FastAPI после остановки сервера.

    Examples:
        >>> import asyncio
        >>> asyncio.run(dispose_database())
    """
    await engine.dispose()
