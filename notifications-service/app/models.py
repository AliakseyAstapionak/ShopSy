from datetime import datetime
from enum import StrEnum
from sqlalchemy import DateTime, Index, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column, DeclarativeBase


class Base(DeclarativeBase):
    ...

class NotificationTypeEnum(StrEnum):
    USER_LOGGED_IN = "user.logged_in"
    PRODUCT_CREATED='product.created'
    REGISTRATE_AS_PROViDER="user.registrate_as_provider"
    ORDER_CREATED='orders.created'
    PAYMENT_CREATED='payment.created'
    PAYMENT_SUCCEEDED='payment.succeeded'
    PAYMENT_EXPIRED='payment.expired'


class NotificationLevelEnum(StrEnum):
    # показываю пользователю
    INFO = "info"
    CREATED = 'created'
    DELETED = 'deleted'
    SUCCESS = "success"
    WARNING = "warning"
    ERROR = "error"


class NotificationModel(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True)
    user_id: Mapped[int] = mapped_column(index=True)
    event_type: Mapped[NotificationTypeEnum] = mapped_column(String(50))
    level: Mapped[NotificationLevelEnum] = mapped_column(String(20), default=NotificationLevelEnum.INFO)
    title: Mapped[str] = mapped_column(String(255))
    text: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(default=False, server_default=false())
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())