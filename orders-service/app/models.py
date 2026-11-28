from datetime import datetime
from sqlalchemy import CheckConstraint, DateTime, func, UniqueConstraint, String, Numeric, ForeignKey, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from decimal import Decimal
import enum

class Base(DeclarativeBase):
    pass


class BasketItemModel(Base):
    __tablename__ = "basket_items"
    __table_args__ = (
    CheckConstraint("quantity > 0", name="ck_basket_quantity_positive"),
    CheckConstraint("quantity <= 1000", name="ck_basket_quantity_max"),
    )
    user_id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(primary_key=True)
    quantity: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class OrderItemModel(Base):
    __tablename__ = 'order_items'

    __table_args__ = (
        UniqueConstraint("order_id", "product_id", name="uq_order_product"),
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
        CheckConstraint("quantity <= 1000", name="ck_order_item_quantity_le_1000"),
        CheckConstraint("unit_price >= 0", name="ck_order_item_price_non_negative"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(index=True)  
    seller_id: Mapped[int] = mapped_column(index=True)   
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantity: Mapped[int]

    order: Mapped["OrderModel"] = relationship(back_populates="items")

    @property
    def line_total(self) -> Decimal:
        return self.unit_price * self.quantity

class OrderStatus(str, enum.Enum):
    NEW = 'new'
    PENDING = "pending"              
    PAID = "paid"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class OrderModel(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("total >= 0", name="ck_order_total_non_negative"),
        )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(index=True) 
    status: Mapped[OrderStatus] = mapped_column(String, default=OrderStatus.PENDING, server_default=OrderStatus.NEW.value,)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))   

    items: Mapped[list["OrderItemModel"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", lazy="selectin", order_by="OrderItemModel.id",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PaymentEventTypeEnum(str, enum.Enum):
    PAYMENT_SUCCEEDED = 'payment.succeeded'
    PAYMENT_EXPIRED = 'payment.expired'
