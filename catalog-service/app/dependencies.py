from fastapi import Request, Header, HTTPException, status
from app.database import async_session
from typing import AsyncGenerator
from app.publish_events import EventPublisher
from app.clients import OrdersClient, UsersClient
from sqlalchemy.ext.asyncio import AsyncSession



async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session

def get_publisher(request: Request) -> EventPublisher:
    return request.app.state.publisher

async def get_current_user_id_for_public_api(
    x_user_id: int | None = Header(default=None),
) -> int | None:
    return x_user_id

async def get_current_user_id(
    x_user_id: int | None = Header(default=None),
) -> int:
    if x_user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нет данных о пользователе")
    return x_user_id

def get_orders(request: Request) -> OrdersClient:
    return request.app.state.orders_client

def get_users(request: Request) -> UsersClient:
    return request.app.state.users_client
