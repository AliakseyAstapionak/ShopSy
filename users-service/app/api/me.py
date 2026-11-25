from fastapi import APIRouter, HTTPException, status, Depends, Request, File, UploadFile
from app.schemas import SettingsResponseSchema
from app.dependencies import get_db, get_current_user_id
from sqlalchemy.ext.asyncio import AsyncSession
from app.sequrity import check_confidence_settings
from app.config import urlsettings
from app.repositories.users import UsersRepo
from app.repositories.photos import PhotosRepo
from app.photos import (check_size_photo, check_format_image, make_key, InvalidImageError,
                        save_photo_to_file, delete_file, build_url)
import asyncio



router = APIRouter(prefix='/me')

def build_avatar_url(key: str | None) -> str | None:
    return f"{urlsettings.USERS_URL}/{key}" if key else None


@router.get('')
async def get_profile(user_id = Depends(get_current_user_id),  db: AsyncSession = Depends(get_db)):
    user_profile = await UsersRepo.get_user_profile(user_id=user_id, db=db)
    if user_profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Пользователь не найден')
    
    return {'user_profile_data': user_profile}

# нельзя изменять не свой
@router.put('')
async def change_profile():
    ...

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

# TODO добавить ищменение настроек
@router.put('/settings')
async def put_user_settings():
    ...