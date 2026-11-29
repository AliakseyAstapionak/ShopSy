from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.repositories.orders import OrderRepo

# внутренние методы для других сервисов (через api-gateway не доступны: его таблица маршрутов их не содержит)
router = APIRouter(prefix='/internal')


@router.get('/purchased')
async def purchased(
    user_id: int = Query(gt=0),
    product_id: int = Query(gt=0),
    db: AsyncSession = Depends(get_db),
):
    """Нужен catalog-service: отзыв может оставить только тот, кто оплатил заказ с этим товаром."""
    return {'purchased': await OrderRepo.has_purchased(db=db, user_id=user_id, product_id=product_id)}
