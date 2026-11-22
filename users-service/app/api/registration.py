from fastapi import APIRouter, HTTPException, status, Depends, Request, Response
from app.schemas import RegistrateUserSchema, UserResponseSchema, AsProviderRegistrationSchema, AsProviderResponseSchema
from app.publish_events import EventPublisher
from app.dependencies import get_db, get_current_user_id, get_publisher
from sqlalchemy.ext.asyncio import AsyncSession
from app.redis_funcs import check_limit, register_fail, reset_fails
from app.sequrity import hash_pwd
from app.tokens import issue_access_cookie
from app.repositories.users import UsersRepo
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/registration')

# TODO почему то тут 3 запроса, надо упростить(подумать)
@router.post('', status_code=status.HTTP_201_CREATED, response_model=UserResponseSchema)
async def registrate_user(new_user: RegistrateUserSchema, request: Request, db: AsyncSession = Depends(get_db)):
    await check_limit(action='registration', request=request)
    if await UsersRepo.existing_username(username=new_user.username, db=db):
        await register_fail(action='registration', request=request)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Данное имя уже занято')
    if await UsersRepo.existing_email(email=new_user.email, db=db):
        await register_fail(action='registration', request=request)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Данная почта уже занята')
    hashed_pwd = await hash_pwd(password=new_user.password)
    user = await UsersRepo.create_user(username=new_user.username, email=new_user.email, hashed_pwd=hashed_pwd, db=db)
    await reset_fails(action='registration', request=request)  
    return {'user': user}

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
            logger.exception("Failed to publish user.logged_in")
        return {"provider_data": user.provider_data}