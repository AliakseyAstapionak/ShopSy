from typing import Literal
from fastapi import HTTPException, Request, status
from app.redis import redis_client

Action = Literal["registration", "login", "change_password", "two_fa"]

MAX_FAILS = 5
WINDOW_SECONDS = 300


def _key(action: Action, request: Request, ident: str | None = None) -> str | None:
    # ident — например id пользователя: за гейтвеем IP у всех один, поэтому для действий
    # под аккаунтом считаем попытки по пользователю
    if ident is not None:
        return f"users:{action}:fail:user:{ident}"
    if request.client is None:
        return None
    return f"users:{action}:fail:{request.client.host}"


async def register_fail(action: Action, request: Request, ident: str | None = None) -> None:
    key = _key(action, request, ident)
    if key is None:
        return
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, WINDOW_SECONDS, nx=True)
        await pipe.execute()


async def check_limit(action: Action, request: Request, ident: str | None = None) -> None:
    key = _key(action, request, ident)
    if key is None:
        return
    fails = await redis_client.get(key)
    if fails is not None and int(fails) >= MAX_FAILS:
        retry_after = max(await redis_client.ttl(key), 1)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Слишком много попыток. Попробуйте позже, через {retry_after}c.",
        )


async def reset_fails(action: Action, request: Request, ident: str | None = None) -> None:
    key = _key(action, request, ident)
    if key is not None:
        await redis_client.delete(key)
