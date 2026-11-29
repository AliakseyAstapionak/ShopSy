from fastapi import HTTPException, status
from app.schemas import CreateOrderSchema
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import OrderModel, OrderItemModel, OrderStatus
from sqlalchemy import select, func
from datetime import datetime
from decimal import Decimal

# в статистику продаж попадают только оплаченные заказы
SOLD_STATUSES = (OrderStatus.PAID.value, OrderStatus.COMPLETED.value)

class OrderRepo:

    @staticmethod
    async def create_order(total: Decimal, user_id: int, db: AsyncSession):
        new_order = OrderModel(user_id=user_id, total=total)
        db.add(new_order)
        await db.flush() 
        return new_order

    @staticmethod
    async def create_order_item(
        db: AsyncSession, order_id: int, product_id: int,
        seller_id: int, quantity: int, unit_price: Decimal,
    ) -> OrderItemModel:
        item = OrderItemModel(
            order_id=order_id, product_id=product_id, seller_id=seller_id,
            quantity=quantity, unit_price=unit_price,
        )
        db.add(item)
        await db.flush()  
        return item

    @staticmethod
    async def get_order(db: AsyncSession, order_id: int, user_id: int) -> OrderModel | None:
        res = await db.execute(
            select(OrderModel).where(
                OrderModel.id == order_id,
                OrderModel.user_id == user_id,
            )
        )
        return res.scalar_one_or_none()

    @staticmethod
    async def get_orders(db: AsyncSession, user_id: int, limit: int, offset: int) -> list[OrderModel]:
        res = await db.execute(
            select(OrderModel)
            .where(OrderModel.user_id == user_id)
            .order_by(OrderModel.created_at.desc(), OrderModel.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(res.scalars().all())

    @staticmethod
    async def get_seller_stats(db: AsyncSession, seller_id: int, since: datetime | None) -> list[tuple]:
        """Проданные товары продавца: по каждому товару — штуки, выручка, число заказов.
        Считаются только оплаченные и выполненные заказы."""
        units = func.sum(OrderItemModel.quantity)
        revenue = func.sum(OrderItemModel.quantity * OrderItemModel.unit_price)
        stmt = (
            select(
                OrderItemModel.product_id,
                units.label("units"),
                revenue.label("revenue"),
                func.count(func.distinct(OrderItemModel.order_id)).label("orders_count"),
            )
            .join(OrderModel, OrderModel.id == OrderItemModel.order_id)
            .where(
                OrderItemModel.seller_id == seller_id,
                OrderModel.status.in_(SOLD_STATUSES),
            )
            .group_by(OrderItemModel.product_id)
            .order_by(units.desc(), OrderItemModel.product_id)
        )
        if since is not None:
            stmt = stmt.where(OrderModel.created_at >= since)
        res = await db.execute(stmt)
        return list(res.all())

    @staticmethod
    async def get_seller_timeline(db: AsyncSession, seller_id: int, since: datetime | None, unit: str) -> list[tuple]:
        """Продажи продавца по отрезкам времени (час или день, по времени Минска): штуки и выручка."""
        bucket = func.date_trunc(unit, func.timezone('Europe/Minsk', OrderModel.created_at))
        stmt = (
            select(
                bucket.label("bucket"),
                func.sum(OrderItemModel.quantity).label("units"),
                func.sum(OrderItemModel.quantity * OrderItemModel.unit_price).label("revenue"),
            )
            .join(OrderModel, OrderModel.id == OrderItemModel.order_id)
            .where(
                OrderItemModel.seller_id == seller_id,
                OrderModel.status.in_(SOLD_STATUSES),
            )
            .group_by(bucket)
            .order_by(bucket)
        )
        if since is not None:
            stmt = stmt.where(OrderModel.created_at >= since)
        res = await db.execute(stmt)
        return list(res.all())

    @staticmethod
    async def count_seller_orders(db: AsyncSession, seller_id: int, since: datetime | None) -> int:
        stmt = (
            select(func.count(func.distinct(OrderItemModel.order_id)))
            .join(OrderModel, OrderModel.id == OrderItemModel.order_id)
            .where(
                OrderItemModel.seller_id == seller_id,
                OrderModel.status.in_(SOLD_STATUSES),
            )
        )
        if since is not None:
            stmt = stmt.where(OrderModel.created_at >= since)
        return (await db.execute(stmt)).scalar_one()

    @staticmethod
    async def has_purchased(db: AsyncSession, user_id: int, product_id: int) -> bool:
        """Покупал ли пользователь товар: есть оплаченный (или выполненный) заказ с этим товаром."""
        stmt = (
            select(OrderItemModel.id)
            .join(OrderModel, OrderModel.id == OrderItemModel.order_id)
            .where(
                OrderModel.user_id == user_id,
                OrderItemModel.product_id == product_id,
                OrderModel.status.in_(SOLD_STATUSES),
            )
            .limit(1)
        )
        return (await db.execute(stmt)).first() is not None
