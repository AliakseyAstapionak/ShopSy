from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from app.models import BasketModel, BasketItemModel
from app.schemas import ItemSchema 
from sqlalchemy import select, delete

MAX_QTY = 1000


class BasketRepo:

    @staticmethod
    async def get_basket(user_id: int, db: AsyncSession) -> BasketModel:
        res = await db.execute(select(BasketModel).where(BasketModel.user_id == user_id))
        basket = res.scalar_one_or_none()
        if basket is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Корзина не найдена")
        
        return basket

    @staticmethod
    async def add_item(user_id: int, item: ItemSchema, db: AsyncSession) -> BasketItemModel:
        table = BasketItemModel.__table__
        stmt = (
            insert(BasketItemModel)
            .values(user_id=user_id, product_id=item.product_id, quantity=item.quantity)
            .on_conflict_do_update(
                index_elements=["user_id", "product_id"],
                set_={"quantity": func.least(table.c.quantity + item.quantity, MAX_QTY)},
            )
            .returning(BasketItemModel)
        )
        basket_item = (await db.execute(stmt)).scalar_one()
        await db.commit()
        return basket_item

    @staticmethod
    async def delete_item(user_id: int, product_id: int, db: AsyncSession) -> None:
        res = await db.execute(
            delete(BasketItemModel)
            .where(
                BasketItemModel.user_id == user_id,
                BasketItemModel.product_id == product_id,
            )
            .returning(BasketItemModel.product_id)
        )
        if res.scalar_one_or_none() is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Товара нет в корзине")
        await db.commit()

    @staticmethod
    async def clear(user_id: int, db: AsyncSession) -> None:
        await db.execute(delete(BasketItemModel).where(BasketItemModel.user_id == user_id))
        await db.commit()