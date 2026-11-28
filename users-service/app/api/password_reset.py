import hashlib
import hmac
import secrets
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import JWT_SECRET_KEY, PASSWORD_RESET_TTL, CODE_RESEND_COOLDOWN, mailsettings
from app.dependencies import get_db
from app.email_service import EmailService
from app.redis import redis_client
from app.repositories.users import UsersRepo
from app.schemas import ForgotPasswordSchema, ResetPasswordSchema, MessageSchema
from app.sequrity import hash_pwd

router = APIRouter()


def _token_key(token: str) -> str:
    return f'users:pwd_reset:{hashlib.sha256(token.encode()).hexdigest()}'


def _fingerprint(hashed_pwd: str) -> str:
    return hmac.new(JWT_SECRET_KEY.encode(), hashed_pwd.encode(), hashlib.sha256).hexdigest()[:16]


@router.post('/forgot_password', response_model=MessageSchema,
             summary='Запросить сброс пароля',
             description='Отправляет на почту ссылку для сброса пароля. Ответ всегда одинаковый, '
                         'независимо от того, есть ли такая почта (чтобы нельзя было перебирать аккаунты).')
async def forgot_password(data: ForgotPasswordSchema, background_tasks: BackgroundTasks,
                          db: AsyncSession = Depends(get_db)):
    answer = {'msg': 'Если такая почта зарегистрирована, мы отправили на неё ссылку для сброса пароля'}
    user = await UsersRepo.get_by_email(email=data.email, db=db)
    if user is None or not user.is_active:
        return answer
    if not await redis_client.set(f'users:pwd_reset_cd:{user.id}', 1, nx=True, ex=CODE_RESEND_COOLDOWN):
        return answer
    token = secrets.token_urlsafe(32)
    key = _token_key(token)
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.hset(key, mapping={'uid': user.id, 'fp': _fingerprint(user.hashed_pwd)})
        pipe.expire(key, PASSWORD_RESET_TTL)
        await pipe.execute()
    link = f'{mailsettings.FRONTEND_URL.rstrip("/")}/#/reset_password?token={quote(token)}'
    background_tasks.add_task(EmailService.send_reset_password_link, user.email, link, PASSWORD_RESET_TTL)
    return answer


@router.post('/reset_password', response_model=MessageSchema,
             summary='Установить новый пароль',
             description='Принимает токен из ссылки в письме и новый пароль. Токен одноразовый.')
async def reset_password(data: ResetPasswordSchema, background_tasks: BackgroundTasks,
                         db: AsyncSession = Depends(get_db)):
    bad = HTTPException(status.HTTP_400_BAD_REQUEST, 'Ссылка недействительна или устарела, запросите новую')
    key = _token_key(data.token)
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.hgetall(key)
        pipe.delete(key)
        payload, _ = await pipe.execute()
    if not payload:
        raise bad
    user = await UsersRepo.get_user_profile(user_id=int(payload['uid']), db=db)
    if user is None or not user.is_active or payload['fp'] != _fingerprint(user.hashed_pwd):
        raise bad
    await UsersRepo.set_password(user_id=user.id, hashed_pwd=await hash_pwd(data.new_password), db=db)
    background_tasks.add_task(EmailService.send_password_changed, user.email)
    return {'msg': 'Пароль успешно изменён'}
