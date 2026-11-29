from datetime import datetime
import sqlalchemy as sa
from sqlalchemy import (CheckConstraint, DateTime, Float, ForeignKey, Integer, SmallInteger, String, Text,
                        Boolean, UniqueConstraint, func)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


MAX_STOCK = 1_000_000   # потолок остатка на складе (дублируется CHECK-ограничением в БД)
MAX_PHOTOS = 5   # не больше 5 фото у товара (лимит дублируется CHECK-ограничением в БД)


class Base(DeclarativeBase):
    pass


class ProductModel(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("stock >= 0", name="ck_products_stock_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    stock: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # сколько штук есть в наличии
    rating_avg: Mapped[float] = mapped_column(Float, default=0, server_default="0")   # средняя оценка (пересчитывается при каждом изменении отзывов)
    reviews_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")   # сколько отзывов
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    photos: Mapped[list["ProductPhotoModel"]] = relationship(
        back_populates="product",
        order_by="ProductPhotoModel.position",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ProductPhotoModel(Base):
    __tablename__ = "product_photos"
    __table_args__ = (
        UniqueConstraint("product_id", "position", name="uq_product_photos_product_position",
                         deferrable=True, initially="DEFERRED"),
        CheckConstraint(f"position BETWEEN 0 AND {MAX_PHOTOS - 1}", name="ck_product_photos_position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    position: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    product: Mapped["ProductModel"] = relationship(back_populates="photos")


class FavoriteModel(Base):
    __tablename__ = "favorites"

    user_id: Mapped[int] = mapped_column(Integer, index=True, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    product: Mapped["ProductModel"] = relationship(lazy="selectin")


class ReviewModel(Base):
    __tablename__ = "product_reviews"
    __table_args__ = (
        UniqueConstraint("product_id", "user_id", name="uq_product_reviews_product_user"),   # один отзыв от пользователя на товар
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_product_reviews_rating"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
