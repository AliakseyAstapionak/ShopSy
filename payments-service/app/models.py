import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint, DateTime, Enum, Index, Numeric, String, func, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    ...

class NotificationTypeEnum(str, enum.Enum):
    ORDER_CREATED='orders.created'

class PaymentStatusEnum(str, enum.Enum):
    pending = "pending"       
    succeeded = "succeeded"   
    expired = "expired"      


class PaymentModel(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)

    order_id: Mapped[int] = mapped_column(unique=True)
    user_id: Mapped[int] = mapped_column(index=True)

    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="BYN")

    status: Mapped[PaymentStatusEnum] = mapped_column(
        String,
        default=PaymentStatusEnum.pending,
        server_default=PaymentStatusEnum.pending.value,
    )

    # токен для ссылки на оплату /pay/{pay_token}
    pay_token: Mapped[str] = mapped_column(String(64), unique=True)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        CheckConstraint(
            "(status = 'succeeded') = (paid_at IS NOT NULL)",
            name="ck_payments_paid_at_matches_status",
        ),
        Index(
            "ix_payments_pending_expires_at",
            "expires_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )