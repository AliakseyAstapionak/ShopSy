from fastapi import HTTPException, status
from app.schemas import CreateOrderSchema
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import OrderModel, OrderItemModel
from sqlalchemy import select
from decimal import Decimal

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
