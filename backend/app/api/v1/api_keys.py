"""
Роуты управления API-ключами текущего пользователя (только по JWT).
"""

import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import authorize_api_key_creation, get_current_user
from app.core import get_db
from app.models import ApiKey, User
from app.schemas import ApiKeyCreateRequest, ApiKeyCreateResponse, ApiKeyResponse
from app.services import create_api_key, list_api_keys, revoke_api_key

from .utils import build_api_key_response, build_created_api_key_response

router: APIRouter = APIRouter(prefix="/api-keys", tags=["api-keys"])


@router.get(
    "",
    response_model=list[ApiKeyResponse],
    summary="Список API-ключей",
)
async def list_my_api_keys(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[ApiKeyResponse]:
    """
    Возвращает список API-ключей текущего пользователя.

    Args:
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        list[ApiKeyResponse]: Метаданные ключей пользователя (включая
        отозванные) без полного ключа и хэша.

    Raises:
        UnauthorizedError: Если JWT отсутствует или недействителен.

    Notes:
        Доступно только по JWT: API-ключи не могут управлять API-ключами.

    Examples:
        >>> keys = await list_my_api_keys(current_user=user, session=session)
        >>> isinstance(keys, list)
        True
    """
    keys: list[ApiKey] = await list_api_keys(session, owner_id=current_user.id)
    responses: list[ApiKeyResponse] = [build_api_key_response(api_key) for api_key in keys]

    return responses


@router.post(
    "",
    response_model=ApiKeyCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Создание API-ключа",
)
async def create_my_api_key(
    payload: ApiKeyCreateRequest,
    current_user: User = Depends(authorize_api_key_creation),
    session: AsyncSession = Depends(get_db),
) -> ApiKeyCreateResponse:
    """
    Создаёт новый API-ключ и один раз показывает его полный секрет.

    Args:
        payload: Название, список scopes и необязательный срок действия.
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        ApiKeyCreateResponse: Метаданные ключа и поле ``plain_key`` с полным
        секретом.

    Raises:
        UnauthorizedError: Если JWT отсутствует или недействителен.
        RateLimitExceededError: Если превышен лимит
            ``API_KEY_CREATE_RATE_LIMIT``.
        RequestValidationError: Если имя или scopes некорректны (``422``).

    Notes:
        В БД сохраняется только SHA-256 хэш ключа; ``plain_key`` больше
        никогда не возвращается. Доступно только по JWT; создание ключей
        ограничено лимитом ``rl:apikey:create:{user_id}``.

    Examples:
        >>> response = await create_my_api_key(
        ...     ApiKeyCreateRequest(name="MCP", scopes=["links:read"]),
        ...     current_user=user,
        ...     session=session,
        ... )
        >>> response.plain_key.startswith("shrt_")
        True
    """
    api_key, plain_key = await create_api_key(
        session,
        owner_id=current_user.id,
        name=payload.name,
        scopes=payload.scopes,
        expires_at=payload.expires_at,
    )

    return build_created_api_key_response(api_key, plain_key)


@router.delete(
    "/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Отзыв API-ключа",
)
async def revoke_my_api_key(
    key_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> None:
    """
    Отзывает API-ключ текущего пользователя.

    Args:
        key_id: Идентификатор отзываемого ключа.
        current_user: Авторизованный пользователь из JWT.
        session: Асинхронная сессия SQLAlchemy.

    Returns:
        None: Ответ ``204 No Content`` без тела.

    Raises:
        UnauthorizedError: Если JWT отсутствует или недействителен.
        NotFoundError: Если ключ не существует или принадлежит другому
            пользователю (``404``).

    Notes:
        Отзыв идемпотентен; после отзыва ключ отклоняется при авторизации с
        ``401``. Доступно только по JWT.

    Examples:
        >>> await revoke_my_api_key(key_id, current_user=user, session=session)
    """
    await revoke_api_key(
        session,
        key_id=key_id,
        owner_id=current_user.id,
    )
