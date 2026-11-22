from fastapi import APIRouter, HTTPException, status, Depends, Request, Response
from app.schemas import LoginSchema, LoginResponseSchema
from app.redis_funcs import check_limit, register_fail, reset_fails
from app.dependencies import get_db, get_publisher
from sqlalchemy.ext.asyncio import AsyncSession
from app.sequrity import hash_pwd, verify_pwd
from app.tokens import create_access_token
from app.cookies import set_cookies, delete_cookie
from app.repositories.users import UsersRepo
from app.publish_events import EventPublisher
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix='/login')

@router.post('', response_model=LoginResponseSchema)
async def login_user(request: Request, response: Response,
                     data: LoginSchema, db: AsyncSession = Depends(get_db), 
                     publisher: EventPublisher = Depends(get_publisher),
                    ):
    await check_limit(action='login', request=request)
    user_data = await UsersRepo.get_hashed_pwd(username=data.username, db=db)
    if user_data is None:
        await register_fail(action='login', request=request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Неверный логин или пароль')
    if not await verify_pwd(password=data.password, hashed_pwd=user_data.hashed_pwd):
        await register_fail(action='login', request=request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Неверный логин или пароль')
#    if user_data.settings.two_fa_enabled:
        ... #TODO отправь сообщение с кодом на почту
    try:
        ip = request.client.host if request.client else "unknown"
        user_agent = request.headers.get("user-agent", "unknown")
        await publisher.user_logged_in(user_id=user_data.id, ip=ip, user_agent=user_agent)
    except Exception:
        logger.exception("Failed to publish user.logged_in")
    access_token = await create_access_token(user_data=user_data)
    set_cookies('access_token', access_token, response)
    await reset_fails(action='login', request=request)
    return {'access_token': access_token}


@router.post('/logout')
async def logout(response: Response):
    await delete_cookie(token='access_token', response=response)
    return {'msg': "Вы успешно вышли"}