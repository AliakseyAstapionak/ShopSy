import uuid
from fastapi import Request, Header, HTTPException, status
from app.database import async_session
from typing import AsyncGenerator
from app.client import CatalogClient
from app.publish_events import EventPublisher
from sqlalchemy.ext.asyncio import AsyncSession



async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session

def get_publisher(request: Request) -> EventPublisher:
    return request.app.state.publisher

async def get_current_user_id(
    x_user_id: int | None = Header(default=None),
) -> int:
    if x_user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нет данных о пользователе")
    return x_user_id

def get_catalog(request: Request) -> CatalogClient:
    return request.app.state.catalog


def get_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str:
    if idempotency_key is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нужен заголовок Idempotency-Key")
    try:
        return str(uuid.UUID(idempotency_key))
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Idempotency-Key должен быть UUID")
