from fastapi import APIRouter, HTTPException, status, Depends, Request, File, UploadFile
from app.schemas import (
    SettingsResponseSchema, MyProfileResponseSchema, UpdateProfileSchema, UpdateSettingsSchema,
    UpdateProviderSchema, ChangePasswordSchema, AsProviderResponseSchema,
)
from app.dependencies import get_db, get_current_user_id
from sqlalchemy.ext.asyncio import AsyncSession
from app.sequrity import verify_pwd, hash_pwd
from app.redis_funcs import check_limit, register_fail, reset_fails
from app.config import urlsettings
from app.repositories.users import UsersRepo
from app.repositories.photos import PhotosRepo
from app.photos import (check_size_photo, check_format_image, make_key, InvalidImageError,
                        save_photo_to_file, delete_file, build_url)
import asyncio



router = APIRouter(prefix='/me')

def build_avatar_url(key: str | None) -> str | None:
    return f"{urlsettings.USERS_URL}/{key}" if key else None


@router.get('', response_model=MyProfileResponseSchema)
async def get_profile(user_id = Depends(get_current_user_id),  db: AsyncSession = Depends(get_db)):
    user_profile = await UsersRepo.get_user_profile(user_id=user_id, db=db)
    if user_profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Пользователь не найден')
    return {'user_profile_data': user_profile}


@router.patch('', response_model=MyProfileResponseSchema)
async def change_profile(
    data: UpdateProfileSchema,
    request: Request,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await UsersRepo.get_user_profile(user_id=user_id, db=db)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Пользователь не найден')

    changes = data.model_dump(exclude_unset=True, exclude={'current_password'})
    changes = {k: v for k, v in changes.items() if v is not None and v != getattr(user, k)}   # то, что не изменилось, пропускаем
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Нечего менять: данные совпадают с текущими')

    if 'email' in changes:
        if not data.current_password:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Чтобы сменить почту, введите текущий пароль')
        await check_limit(action='change_password', request=request, ident=str(user_id))
        if not await verify_pwd(password=data.current_password, hashed_pwd=user.hashed_pwd):
            await register_fail(action='change_password', request=request, ident=str(user_id))
            raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Неверный текущий пароль')
        await reset_fails(action='change_password', request=request, ident=str(user_id))

    user = await UsersRepo.update_profile(user_id=user_id, changes=changes, db=db)
    return {'user_profile_data': user}


@router.post('/password')
async def change_password(
    data: ChangePasswordSchema,
    request: Request,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    user = await UsersRepo.get_user_profile(user_id=user_id, db=db)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, 'Пользователь не найден')
    await check_limit(action='change_password', request=request, ident=str(user_id))
    if not await verify_pwd(password=data.current_password, hashed_pwd=user.hashed_pwd):
        await register_fail(action='change_password', request=request, ident=str(user_id))
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Неверный текущий пароль')
    if data.new_password == data.current_password:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Новый пароль совпадает с текущим')
    await reset_fails(action='change_password', request=request, ident=str(user_id))
    await UsersRepo.set_password(user_id=user_id, hashed_pwd=await hash_pwd(data.new_password), db=db)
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
    # двухфакторная защита пока не работает при входе, поэтому менять её нельзя (extra=forbid в схеме)
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Нечего менять')
    settings = await UsersRepo.update_settings(user_id=user_id, changes=changes, db=db)
    return {'settings': settings}
