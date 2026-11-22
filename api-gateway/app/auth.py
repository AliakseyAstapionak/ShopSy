from fastapi import Request, HTTPException, status
from app.config import jwtsettings
import jwt

JWT_SECRET_KEY = jwtsettings.JWT_SECRET_KEY  
ALGORITHM = "HS256"

async def verify_user(request: Request, roles: set) -> int:
    access_token = request.cookies.get('access_token')
    if not access_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Сессия входа истекла. Войдите в аккаунт")
    try:
        res = jwt.decode(access_token, JWT_SECRET_KEY, ALGORITHM)
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "Токен истёк")
    except jwt.PyJWTError:
        raise HTTPException(401, "Невалидный токен")
    if res['role'] not in roles:
        raise HTTPException(status_code=status.HTTP_405_METHOD_NOT_ALLOWED, detail="Этот метод вам недоступен!")
    return int(res['uid'])

async def get_user_id_public(request: Request) -> int | None:
    access_token = request.cookies.get('access_token')
    if not access_token:
        return
    try:
        res = jwt.decode(access_token, JWT_SECRET_KEY, ALGORITHM)
    except jwt.ExpiredSignatureError:
        return
    except jwt.PyJWTError:
        return
    return res['uid']