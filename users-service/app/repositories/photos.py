from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert as pg_insert
from app.photos import delete_file
from sqlalchemy import select, func, delete
from app.models import UserAvatarModel



class PhotosRepo:

    @staticmethod
    async def get_avatar_key(user_id: int, db: AsyncSession) -> str | None:
        result = await db.execute(
            select(UserAvatarModel.storage_key).where(UserAvatarModel.user_id == user_id)
        )
        return result.scalar_one_or_none()

    @staticmethod
    async def put_avatar(user_id: int, storage_key: str,
        content_type: str, size_bytes: int, db: AsyncSession,
    ) -> str | None:
        result = await db.execute(select(UserAvatarModel.storage_key).where(UserAvatarModel.user_id == user_id))
        old_key = result.scalar_one_or_none()
        stmt = (
            pg_insert(UserAvatarModel)
            .values(
                user_id=user_id,
                storage_key=storage_key,
                content_type=content_type,
                size_bytes=size_bytes,
            )
            .on_conflict_do_update(
                index_elements=["user_id"],       
                set_={
                    "storage_key": storage_key, "content_type": content_type,
                    "size_bytes": size_bytes, "created_at": func.now()}
            )
        )
        await db.execute(stmt)
        await db.commit()
        return old_key

    @staticmethod
    async def delete_avatar(user_id: int, db: AsyncSession) -> str:
        result = await db.execute(
            delete(UserAvatarModel)
            .where(UserAvatarModel.user_id == user_id)
            .returning(UserAvatarModel.storage_key)
        )
        storage_key = result.scalar_one_or_none()
        if storage_key is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="У вас нет аватарки")
        await db.commit()
        return storage_key