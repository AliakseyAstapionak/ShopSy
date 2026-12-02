from fastapi import Request, Header, HTTPException, status, Depends
from app.database import async_session
from typing import AsyncGenerator
# from app.publish_events import EventPublisher
# from app.clients import OrdersClient, UsersClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.client import CatalogClient
from app.models import ConversationModel
from app.repositories import ConversationRepo
from app.hub import ConnectionHub
from redis.asyncio import Redis



async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session

# def get_publisher(request: Request) -> EventPublisher:
#     return request.app.state.publisher

async def get_current_user_id(
    x_user_id: int | None = Header(default=None),
) -> int:
    if x_user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нет данных о пользователе")
    return x_user_id

def get_catalog(request: Request) -> CatalogClient:
    return request.app.state.catalog_client


def get_hub(request: Request) -> ConnectionHub:
    return request.app.state.hub


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


async def get_my_conversation(
    conversation_id: int,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
) -> ConversationModel:
    conversation = await ConversationRepo.get_by_id(conversation_id, db)
    if conversation is None or user_id not in (
        conversation.buyer_id,
        conversation.seller_id,
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Диалог не найден")
    return conversation

from fastapi import WebSocketException

async def get_ws_user_id(
    x_user_id: int | None = Header(default=None),
) -> int:
    if x_user_id is None:
        raise WebSocketException(code=4401)  
    return x_user_id