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



router = APIRouter(prefix='/{user_id}')

def build_avatar_url(key: str | None) -> str | None:
    return f"{urlsettings.USERS_URL}/{key}" if key else None



@router.get('')
async def get_profile(user_id: int,  db: AsyncSession = Depends(get_db)):
    user_profile = await UsersRepo.get_user_profile(user_id=user_id, db=db)
    if user_profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Пользователь не найден')

    user_profile = await check_confidence_settings(user=user_profile)
    return {'user_profile_data': user_profile}


@router.get('/avatar')
async def get_my_avatar(user_id: int, db = Depends(get_db)):
    storage_key = await PhotosRepo.get_avatar_key(user_id=user_id, db=db)
    photo_url = build_avatar_url(storage_key)
    return {'photo_url': photo_url}





