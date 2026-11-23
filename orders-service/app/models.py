from datetime import datetime
from sqlalchemy import CheckConstraint, DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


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


class BasketModel(Base):
    __tablename__ = "baskets"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    items: Mapped[list["BasketItemModel"]] = relationship(back_populates="basket", lazy="selectin", cascade="all, delete-orphan")