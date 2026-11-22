import jwt
from fastapi import Response
from datetime import datetime, timedelta, timezone
from app.config import jwtsettings, JWT_SECRET_KEY, ACCESS_TOKEN_EXPIRE_SECONDS, ALGORITHM
from app.models import UsersModel
from app.cookies import set_cookies 



async def create_access_token(user_data: UsersModel) -> str:
    payload = {
        'uid': user_data.id,
        'role': user_data.role,
        'exp': datetime.now(timezone.utc) + timedelta(seconds=ACCESS_TOKEN_EXPIRE_SECONDS)
    }
    encoded_jwt = jwt.encode(payload, JWT_SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def issue_access_cookie(user: UsersModel, response: Response) -> None:
    token = await create_access_token(user_data=user)
    set_cookies('access_token', token, response)