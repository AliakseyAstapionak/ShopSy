from fastapi import Request, WebSocket, HTTPException, status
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
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Этот метод вам недоступен!")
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


CHAT_ROLES = {'customer', 'provider', 'admin'}

def verify_ws_user(websocket: WebSocket, roles: set = CHAT_ROLES) -> tuple[int, float | None]:

    access_token = websocket.cookies.get('access_token')
    if not access_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Нет сессии")
    try:
        res = jwt.decode(access_token, JWT_SECRET_KEY, ALGORITHM)
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Невалидный токен")
    if res.get('role') not in roles:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещён")
    return int(res['uid']), res.get('exp')
