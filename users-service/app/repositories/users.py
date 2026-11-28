
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.models import UsersModel, UserSettingsModel, ProviderDataModel, UserRoleEnum
from app.schemas import AsProviderRegistrationSchema


class UsersRepo:

    @staticmethod
    async def existing_username(username: str, db: AsyncSession) -> bool:
        q = select(UsersModel).where(UsersModel.username == username)
        res = await db.execute(q)
        return bool(res.scalar())

    @staticmethod
    async def existing_email(email: str, db: AsyncSession) -> bool:
        q = select(UsersModel).where(UsersModel.email == email)
        res = await db.execute(q)
        return bool(res.scalar())

    @staticmethod
    async def get_by_email(email: str, db: AsyncSession) -> UsersModel | None:
        res = await db.execute(select(UsersModel).where(UsersModel.email == email))
        return res.scalar()

    @staticmethod
    async def create_user(username: str, email: str, hashed_pwd: str, db: AsyncSession) -> UsersModel:
        
        new_user = UsersModel(username=username, email=email, hashed_pwd=hashed_pwd, settings=UserSettingsModel())
        db.add(new_user)
        await db.commit()
        await db.refresh(new_user)
        return new_user

    @staticmethod
    async def get_hashed_pwd(username: str, db: AsyncSession) -> UsersModel | None:
        q = select(UsersModel).where(UsersModel.username == username)
        res = await db.execute(q)
        return res.scalar()

    @staticmethod
    async def get_user_profile(user_id: int, db: AsyncSession) -> UsersModel | None:
        q = select(UsersModel).where(UsersModel.id == user_id)
        res = await db.execute(q)
        return res.scalar()

    @staticmethod
    async def get_user_settings(user_id: int, db: AsyncSession) -> UserSettingsModel:
        result = await db.execute(select(UserSettingsModel).where(UserSettingsModel.user_id == user_id))
        settings_data = result.scalar_one_or_none()
        if settings_data is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Настройки не найдены")
        return settings_data
    
    @staticmethod
    async def set_provider_data(
        provider_data: AsProviderRegistrationSchema, user_id: int, db: AsyncSession):
        user = await db.get(UsersModel, user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
        if user.provider_data is not None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Вы уже зарегистрированы как продавец")

        user.provider_data = ProviderDataModel(**provider_data.model_dump())
        if user.role == UserRoleEnum.CUSTOMER:      # админа в продавцы не понижаем
            user.role = UserRoleEnum.PROVIDER

        await db.commit()
        await db.refresh(user)       
        return user

    @staticmethod
    async def update_profile(user_id: int, changes: dict, db: AsyncSession) -> UsersModel:
        user = await db.get(UsersModel, user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")

        if "username" in changes:
            taken = await db.scalar(
                select(UsersModel.id).where(UsersModel.username == changes["username"], UsersModel.id != user_id)
            )
            if taken is not None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Данное имя уже занято")
        if "email" in changes:
            taken = await db.scalar(
                select(UsersModel.id).where(UsersModel.email == changes["email"], UsersModel.id != user_id)
            )
            if taken is not None:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, "Данная почта уже занята")

        for field, value in changes.items():
            setattr(user, field, value)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Имя или почта уже заняты")
        await db.refresh(user)
        return user

    @staticmethod
    async def update_settings(user_id: int, changes: dict, db: AsyncSession) -> UserSettingsModel:
        settings = await UsersRepo.get_user_settings(user_id=user_id, db=db)
        for field, value in changes.items():
            setattr(settings, field, value)
        await db.commit()
        await db.refresh(settings)
        return settings

    @staticmethod
    async def update_provider_data(user_id: int, changes: dict, db: AsyncSession) -> ProviderDataModel:
        user = await db.get(UsersModel, user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
        if user.provider_data is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Вы не зарегистрированы как продавец")
        for field, value in changes.items():
            setattr(user.provider_data, field, value)
        await db.commit()
        await db.refresh(user.provider_data)
        return user.provider_data

    @staticmethod
    async def set_password(user_id: int, hashed_pwd: str, db: AsyncSession) -> None:
        user = await db.get(UsersModel, user_id)
        if user is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Пользователь не найден")
        user.hashed_pwd = hashed_pwd
        await db.commit()
