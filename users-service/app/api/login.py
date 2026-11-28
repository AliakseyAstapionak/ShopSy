from fastapi import APIRouter, BackgroundTasks, HTTPException, status, Depends, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import TWO_FA_CODE_TTL
from app.cookies import set_cookies, delete_cookie
from app.dependencies import get_db, get_publisher
from app.email_service import EmailService
from app.models import UsersModel
from app.publish_events import EventPublisher
from app.redis_funcs import check_limit, register_fail, reset_fails
from app.repositories.users import UsersRepo
from app.schemas import LoginSchema, LoginResponseSchema, VerifyCodeSchema, MessageSchema
from app.sequrity import verify_pwd
from app.tokens import create_access_token
from app.verification import start_code_session, resend_code, verify_code, peek_field, sid_from_cookie
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/login')


async def _finish_login(user: UsersModel, request: Request, response: Response, publisher: EventPublisher) -> str:
    """Общий конец входа (и без 2FA, и после неё): событие, access-токен, cookie."""
    try:
        ip = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("user-agent", "unknown")
        await publisher.user_logged_in(user_id=user.id, ip=ip, user_agent=user_agent)
    except Exception:
        logger.exception("Failed to publish user.logged_in")
    access_token = await create_access_token(user_data=user)
    set_cookies('access_token', access_token, response)
    return access_token


@router.post('', response_model=LoginResponseSchema,
             summary='Вход по логину и паролю',
             description='Если 2FA выключена — сразу ставит cookie `access_token`. Если включена — отправляет '
                         'код на почту и ставит cookie `2fa_token`; вход нужно завершить через `/login/2fa`.')
async def login_user(request: Request, response: Response, background_tasks: BackgroundTasks,
                     data: LoginSchema, db: AsyncSession = Depends(get_db),
                     publisher: EventPublisher = Depends(get_publisher),
                    ):
    await check_limit(action='login', request=request)
    user = await UsersRepo.get_hashed_pwd(username=data.username, db=db)
    if user is None:
        await register_fail(action='login', request=request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Неверный логин или пароль')
    if not await verify_pwd(password=data.password, hashed_pwd=user.hashed_pwd):
        await register_fail(action='login', request=request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Неверный логин или пароль')
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail='Аккаунт неактивен')
    await reset_fails(action='login', request=request)

    if user.settings is not None and user.settings.two_fa_enabled:
        await check_limit(action='two_fa', request=request, ident=str(user.id))
        sid, code = await start_code_session(
            purpose='2fa',
            payload={'uid': str(user.id), 'email': user.email},
            ttl=TWO_FA_CODE_TTL,
            cooldown_ident=str(user.id),
        )
        set_cookies('2fa_token', sid, response)
        background_tasks.add_task(EmailService.send_code, user.email, code, '2fa', TWO_FA_CODE_TTL)
        return {'two_fa_required': True, 'msg': 'Код подтверждения отправлен на почту'}

    access_token = await _finish_login(user, request, response, publisher)
    return {'access_token': access_token}


@router.post('/2fa', response_model=LoginResponseSchema,
             summary='Подтверждение входа кодом 2FA',
             description='Принимает код из письма и ставит cookie `access_token`. Нужна cookie `2fa_token` из `/login`.')
async def login_2fa(data: VerifyCodeSchema, request: Request, response: Response,
                    db: AsyncSession = Depends(get_db),
                    publisher: EventPublisher = Depends(get_publisher)):
    sid = sid_from_cookie(request, '2fa_token')
    uid = await peek_field('2fa', sid, 'uid')
    if uid is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail='Код истёк, войдите заново')
    # общий лимит ошибок на пользователя: нельзя обойти, создавая новые сессии входа
    await check_limit(action='two_fa', request=request, ident=uid)

    async def on_wrong() -> None:
        await register_fail(action='two_fa', request=request, ident=uid)

    await verify_code(purpose='2fa', sid=sid, code=data.code, on_wrong=on_wrong)
    await reset_fails(action='two_fa', request=request, ident=uid)
    await delete_cookie('2fa_token', response)

    user = await UsersRepo.get_user_profile(user_id=int(uid), db=db)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail='Аккаунт неактивен')
    access_token = await _finish_login(user, request, response, publisher)
    return {'access_token': access_token}


@router.post('/2fa/resend', response_model=MessageSchema,
             summary='Повторно отправить код 2FA',
             description='Присылает новый код (старый перестаёт действовать). Нужна cookie `2fa_token`. '
                         'Между отправками есть пауза.')
async def resend_2fa_code(request: Request, background_tasks: BackgroundTasks):
    sid = sid_from_cookie(request, '2fa_token')
    code, payload = await resend_code(purpose='2fa', sid=sid)
    background_tasks.add_task(EmailService.send_code, payload['email'], code, '2fa', TWO_FA_CODE_TTL)
    return {'msg': 'Код отправлен повторно'}


@router.post('/logout')
async def logout(response: Response):
    await delete_cookie(key='access_token', response=response)
    return {'msg': "Вы успешно вышли"}
