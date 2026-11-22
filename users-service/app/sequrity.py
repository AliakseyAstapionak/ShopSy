import bcrypt
import asyncio
from app.models import UsersModel
from app.schemas import UserSchema

GEN_SALT_ROUNDS=12

async def hash_pwd(password: str) -> str:
    password_bytes = password.encode()
    salt = await asyncio.to_thread(bcrypt.gensalt, GEN_SALT_ROUNDS)
    hashed_pwd = await asyncio.to_thread(bcrypt.hashpw, password_bytes, salt)
    return hashed_pwd.decode()

async def verify_pwd(password: str, hashed_pwd: str) -> bool:
    password_bytes = password.encode()
    return await asyncio.to_thread(bcrypt.checkpw, password_bytes, hashed_pwd.encode())

async def check_confidence_settings(user: UsersModel) -> dict:
    user_data = UserSchema.model_validate(user).model_dump()
    if not user.settings.show_email:
        user_data['email'] = 'Не указан'
    return user_data