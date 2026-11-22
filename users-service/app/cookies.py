from fastapi import Response, Request
from app.config import ACCESS_TOKEN_EXPIRE_SECONDS
from typing import Literal

DEFAULT_COOKIES_AGE=300
COOKIES_MAX_AGE = {
    'access_token': ACCESS_TOKEN_EXPIRE_SECONDS
}

TokenType = Literal['access_token', ]

def set_cookies(key: TokenType, value: str, response: Response) -> None:
    response.set_cookie(
        key=key,
        value=value,
        httponly=True,
        secure=False,    
        max_age=COOKIES_MAX_AGE.get(key, DEFAULT_COOKIES_AGE),
        path="/",
)

async def delete_cookie(key: TokenType, response: Response) -> None:
    response.delete_cookie(key=key)