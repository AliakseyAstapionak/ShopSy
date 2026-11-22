from fastapi import Request
from app.database import async_session
from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession


from fastapi import Request, Header, HTTPException, status
from app.database import async_session
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession



async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        yield session


async def get_current_user_id(
    x_user_id: int | None = Header(default=None),
) -> int:
    if x_user_id is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нет данных о пользователе")
    return x_user_id

