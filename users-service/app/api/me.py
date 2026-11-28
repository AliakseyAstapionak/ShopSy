from fastapi import APIRouter, BackgroundTasks, HTTPException, status, Depends, Request, File, UploadFile
from app.schemas import (
    SettingsResponseSchema, MyProfileResponseSchema, UpdateProfileSchema, UpdateSettingsSchema,
    UpdateProviderSchema, ChangePasswordSchema, AsProviderResponseSchema,
    ChangeEmailSchema, VerifyCodeSchema, PasswordConfirmSchema, MessageSchema,
)
from app.dependencies import get_db, get_current_user_id
from sqlalchemy.ext.asyncio import AsyncSession
from app.sequrity import verify_pwd, hash_pwd
from app.redis_funcs import check_limit, register_fail, reset_fails
from app.config import urlsettings, EMAIL_CHANGE_CODE_TTL
from app.email_service import EmailService
from app.models import UsersModel
from app.verification import start_code_session, resend_code, verify_code
from app.repositories.users import UsersRepo
from app.repositories.photos import PhotosRepo
from app.photos import (check_size_photo, check_format_image, make_key, InvalidImageError,
                        save_photo_to_file, delete_file, build_url)
import asyncio



router = APIRouter(prefix='/me')

def build_avatar_url(key: str | None) -> str | None:
    return f"{urlsettings.USERS_URL}/{key}" if key else None


async def _get_user_or_404(user_id: int, db: AsyncSession) -> UsersModel:
    user = await UsersRepo.get_user_profile(user_id=user_id, db=db)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Пользователь не найден')
    return user


async def _check_current_password(user: UsersModel, password: str, request: Request) -> None:
    await check_limit(action='change_password', request=request, ident=str(user.id))
    if not await verify_pwd(password=password, hashed_pwd=user.hashed_pwd):
        await register_fail(action='change_password', request=request, ident=str(user.id))
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Неверный текущий пароль')
    await reset_fails(action='change_password', request=request, ident=str(user.id))


@router.get('', response_model=MyProfileResponseSchema)
async def get_profile(user_id = Depends(get_current_user_id),  db: AsyncSession = Depends(get_db)):
    user_profile = await UsersRepo.get_user_profile(user_id=user_id, db=db)
    if user_profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Пользователь не найден')
    return {'user_profile_data': user_profile}


@router.patch('', response_model=MyProfileResponseSchema)
async def change_profile(
    data: UpdateProfileSchema,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_or_404(user_id, db)

    changes = data.model_dump(exclude_unset=True)
    changes = {k: v for k, v in changes.items() if v is not None and v != getattr(user, k)}   # то, что не изменилось, пропускаем
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Нечего менять: данные совпадают с текущими')

    user = await UsersRepo.update_profile(user_id=user_id, changes=changes, db=db)
    return {'user_profile_data': user}


@router.post('/email', response_model=MessageSchema)
async def change_email(
    data: ChangeEmailSchema,
    request: Request,
    background_tasks: BackgroundTasks,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_or_404(user_id, db)
    await _check_current_password(user, data.current_password, request)
    if data.new_email == user.email:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Это уже ваша текущая почта')
    if await UsersRepo.existing_email(email=data.new_email, db=db):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Данная почта уже занята')
    _, code = await start_code_session(
        purpose='email_change',
        payload={'new_email': data.new_email},
        ttl=EMAIL_CHANGE_CODE_TTL,
        cooldown_ident=str(user_id),
        sid=str(user_id),
    )
    background_tasks.add_task(EmailService.send_code, data.new_email, code, 'email_change', EMAIL_CHANGE_CODE_TTL)
    return {'msg': 'Код подтверждения отправлен на новую почту'}


@router.post('/email/confirm', response_model=MyProfileResponseSchema,
             summary='Сменить почту. Шаг 2',
             description='Принимает код из письма и меняет почту.')
async def confirm_email_change(
    data: VerifyCodeSchema,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    payload = await verify_code(purpose='email_change', sid=str(user_id), code=data.code)
    user = await UsersRepo.update_profile(user_id=user_id, changes={'email': payload['new_email']}, db=db)
    return {'user_profile_data': user}


@router.post('/email/resend_code', response_model=MessageSchema,
             summary='Повторно отправить код для смены почты')
async def resend_email_change_code(background_tasks: BackgroundTasks, user_id: int = Depends(get_current_user_id)):
    code, payload = await resend_code(purpose='email_change', sid=str(user_id))
    background_tasks.add_task(EmailService.send_code, payload['new_email'], code, 'email_change', EMAIL_CHANGE_CODE_TTL)
    return {'msg': 'Код отправлен повторно'}


@router.post('/2fa/enable', response_model=SettingsResponseSchema,
             description='Для подтверждения нужен текущий пароль. После этого при каждом входе на почту будет приходить код.')
async def enable_2fa(
    data: PasswordConfirmSchema,
    request: Request,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_or_404(user_id, db)
    await _check_current_password(user, data.password, request)
    settings = await UsersRepo.update_settings(user_id=user_id, changes={'two_fa_enabled': True}, db=db)
    return {'settings': settings}


@router.post('/2fa/disable', response_model=SettingsResponseSchema,
             summary='Выключить 2FA',
             description='Для подтверждения нужен текущий пароль.')
async def disable_2fa(
    data: PasswordConfirmSchema,
    request: Request,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_or_404(user_id, db)
    await _check_current_password(user, data.password, request)
    settings = await UsersRepo.update_settings(user_id=user_id, changes={'two_fa_enabled': False}, db=db)
    return {'settings': settings}


@router.post('/password')
async def change_password(
    data: ChangePasswordSchema,
    request: Request,
    background_tasks: BackgroundTasks,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_user_or_404(user_id, db)
    await _check_current_password(user, data.current_password, request)
    if data.new_password == data.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Новый пароль совпадает с текущим')
    await UsersRepo.set_password(user_id=user_id, hashed_pwd=await hash_pwd(data.new_password), db=db)
    background_tasks.add_task(EmailService.send_password_changed, user.email)   # уведомление на почту
    return {'msg': 'Пароль изменён'}


@router.patch('/provider', response_model=AsProviderResponseSchema)
async def change_provider_data(
    data: UpdateProviderSchema,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Нечего менять')
    provider_data = await UsersRepo.update_provider_data(user_id=user_id, changes=changes, db=db)
    return {'provider_data': provider_data}

@router.get('/avatar')
async def get_my_avatar(user_id: int = Depends(get_current_user_id), db = Depends(get_db)):
    storage_key = await PhotosRepo.get_avatar_key(user_id=user_id, db=db)
    photo_url = build_avatar_url(storage_key)
    return {'photo_url': photo_url}


@router.put("/avatar")
async def upload_avatar(
    file: UploadFile = File(...),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    data = await check_size_photo(file=file)
    try:
        ext, content_type = await asyncio.to_thread(check_format_image, data)
    except InvalidImageError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    key = await make_key(ext=ext)
    await asyncio.to_thread(save_photo_to_file, key, data)

    try:
        old_key = await PhotosRepo.put_avatar(
            user_id=user_id,
            storage_key=key,
            content_type=content_type,
            size_bytes=len(data),
            db=db,
        )
    except Exception:
        delete_file(key)
        raise

    if old_key:
        delete_file(old_key)

    return {"avatar_url": build_url(key)}

@router.delete('/avatar')
async def delete_avatar(user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    key = await PhotosRepo.delete_avatar(user_id=user_id, db=db)
    delete_file(key)
    return {"msg": "Аватарка удалена"}

@router.get('/settings', response_model=SettingsResponseSchema)
async def get_user_settings(user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    settings = await UsersRepo.get_user_settings(user_id=user_id, db=db)
    return {'settings': settings}

@router.patch('/settings', response_model=SettingsResponseSchema)
async def change_user_settings(
    data: UpdateSettingsSchema,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Нечего менять')
    settings = await UsersRepo.update_settings(user_id=user_id, changes=changes, db=db)
    return {'settings': settings}
