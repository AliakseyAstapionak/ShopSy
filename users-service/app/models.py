from datetime import datetime
from enum import StrEnum
from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship




class UserRoleEnum(StrEnum):
    CUSTOMER= 'customer'
    PROVIDER='provider'
    ADMIN='admin'
class Base(DeclarativeBase):

    pass


class UsersModel(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_pwd: Mapped[str] = mapped_column(String(255))
    role: Mapped[UserRoleEnum] = mapped_column(String(20), default=UserRoleEnum.CUSTOMER, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    provider_data: Mapped["ProviderDataModel | None"]  = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    settings: Mapped["UserSettingsModel"] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

class ProviderDataModel(Base):
    __tablename__ = 'provider_data'

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    shop_name: Mapped[str] = mapped_column(String(100), default="Не указан", server_default="Не указан", nullable=False)
    shop_address: Mapped[str] = mapped_column(String(100), default="Не указан", server_default="Не указан", nullable=False)
    warehouse_address: Mapped[str] = mapped_column(String(100), default="Не указан", server_default="Не указан", nullable=False)

    user: Mapped["UsersModel"] = relationship(back_populates='provider_data')

class UserSettingsModel(Base):
    __tablename__ = "user_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    two_fa_enabled: Mapped[bool] = mapped_column(default=False)
    show_email: Mapped[bool] = mapped_column(default=False, nullable=False)
    user: Mapped["UsersModel"] = relationship(back_populates="settings")


class UserAvatarModel(Base):
    __tablename__ = "user_avatars"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    storage_key: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(50))
    size_bytes: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )