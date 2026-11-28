from fastapi import APIRouter, BackgroundTasks, HTTPException, status, Depends, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import REGISTRATION_CODE_TTL
from app.cookies import set_cookies, delete_cookie
from app.dependencies import get_db, get_current_user_id, get_publisher
from app.email_service import EmailService
from app.publish_events import EventPublisher
from app.redis_funcs import check_limit, register_fail
from app.repositories.users import UsersRepo
from app.schemas import (RegistrateUserSchema, UserResponseSchema, AsProviderRegistrationSchema,
                         AsProviderResponseSchema, VerifyCodeSchema, MessageSchema)
from app.sequrity import hash_pwd
from app.tokens import issue_access_cookie
from app.verification import start_code_session, resend_code, verify_code, sid_from_cookie
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/registration')


@router.post('', response_model=MessageSchema,
             summary='Шаг 1. Заявка на регистрацию',
             description='Проверяет, что имя и почта свободны, и отправляет на почту код. '
                         'Аккаунт на этом шаге **не создаётся** — данные лежат в Redis до подтверждения. '
                         'В ответ ставится cookie `reg_token`, она нужна для шага 2.')
async def registrate_user(new_user: RegistrateUserSchema, request: Request, response: Response,
                          background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    await check_limit(action='registration', request=request)
    if await UsersRepo.existing_username(username=new_user.username, db=db):
        await register_fail(action='registration', request=request)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Данное имя уже занято')
    if await UsersRepo.existing_email(email=new_user.email, db=db):
        await register_fail(action='registration', request=request)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Данная почта уже занята')
    hashed_pwd = await hash_pwd(password=new_user.password)
    sid, code = await start_code_session(
        purpose='reg',
        payload={'username': new_user.username, 'email': new_user.email, 'hashed_pwd': hashed_pwd},
        ttl=REGISTRATION_CODE_TTL,
        cooldown_ident=new_user.email,      # на одну почту — не чаще раза в минуту (защита от спама письмами)
    )
    set_cookies('reg_token', sid, response)
    background_tasks.add_task(EmailService.send_code, new_user.email, code, 'reg', REGISTRATION_CODE_TTL)
    return {'msg': 'Мы отправили код подтверждения на указанную почту'}


@router.post('/verify_email', status_code=status.HTTP_201_CREATED, response_model=UserResponseSchema,
             summary='Шаг 2. Подтверждение почты',
             description='Принимает код из письма и создаёт аккаунт. Нужна cookie `reg_token` из шага 1. '
                         'Попыток ввода ограничено количество.')
async def verify_email(data: VerifyCodeSchema, request: Request, response: Response,
                       db: AsyncSession = Depends(get_db)):
    sid = sid_from_cookie(request, 'reg_token')
    payload = await verify_code(purpose='reg', sid=sid, code=data.code)
    await delete_cookie('reg_token', response)
    try:
        user = await UsersRepo.create_user(username=payload['username'], email=payload['email'],
                                           hashed_pwd=payload['hashed_pwd'], db=db)
    except IntegrityError:
        # пока ждали код, имя или почту успели занять
        await db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Имя или почта уже заняты, зарегистрируйтесь заново')
    return {'user': user}


@router.post('/verify_email/resend_code', response_model=MessageSchema,
             summary='Повторно отправить код подтверждения',
             description='Присылает новый код (старый перестаёт действовать). Нужна cookie `reg_token`. '
                         'Между отправками есть пауза.')
async def resend_email_code(request: Request, background_tasks: BackgroundTasks):
    sid = sid_from_cookie(request, 'reg_token')
    code, payload = await resend_code(purpose='reg', sid=sid)
    background_tasks.add_task(EmailService.send_code, payload['email'], code, 'reg', REGISTRATION_CODE_TTL)
    return {'msg': 'Код отправлен повторно'}


@router.post('/as_provider', status_code=status.HTTP_201_CREATED,
                response_model=AsProviderResponseSchema)
async def registrate_as_provider(
        provider_data: AsProviderRegistrationSchema,
        response: Response,
        user_id: int = Depends(get_current_user_id),
        publisher: EventPublisher = Depends(get_publisher),
        db: AsyncSession = Depends(get_db),
    ):
        user = await UsersRepo.set_provider_data(provider_data=provider_data, user_id=user_id, db=db)
        await issue_access_cookie(user=user, response=response)
        try:
            await publisher.user_registrate_as_provider(user_id=user_id)
        except Exception:
            logger.exception("Failed to publish user.registrate_as_provider")
        return {"provider_data": user.provider_data}
