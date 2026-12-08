from fastapi import APIRouter, Depends, HTTPException, status, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user_id, get_db, get_catalog, get_publisher
from app.schemas import CreateOrderSchema, OrderOut
from app.repositories.orders import OrderRepo
from app.repositories.basket import BasketRepo
from app.repositories.outbox import OutboxRepo
from app.relay import poke_relay
from decimal import Decimal
import logging

from app.publish_events import ON_ORDER_CREATED_ROUTING_KEY

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/order')

@router.post('', status_code=201)
async def create_order(order: CreateOrderSchema, user_id = Depends(get_current_user_id),
                       db = Depends(get_db), catalog_client = Depends(get_catalog)):
    products = await catalog_client.get_products(items=order.items)
    for id, product in products.items():
        if not product['available']:
            raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE, detail=f'Товар {id} недоступен')

    total = sum(
        (Decimal(str(p['product']['price'])) * p['quantity'] for p in products.values()),
        Decimal('0'),
    )

    # Сначала резервируем остаток в каталоге (атомарно, всё или ничего). Если не хватает — 409 с понятным текстом.
    reserved = {p['product_id']: p['quantity'] for p in products.values()}
    await catalog_client.reserve_stock(reserved)

    try:
        new_order = await OrderRepo.create_order(db=db, user_id=user_id, total=total)
        for p in products.values():
            await OrderRepo.create_order_item(
                db=db,
                order_id=new_order.id,
                product_id=p['product_id'],
                seller_id=p['product']['user_id'],
                quantity=p['quantity'],
                unit_price=Decimal(str(p['product']['price'])),
            )

        if order.from_basket:
            await BasketRepo.remove_items(
                db=db,
                user_id=user_id,
                product_ids=[id for id in products.keys()],
            )
        await OutboxRepo.add_event(
            db=db,
            routing_key=ON_ORDER_CREATED_ROUTING_KEY,
            payload={
                'order_id': new_order.id,
                'user_id': new_order.user_id,
                'status': new_order.status,
                'total': new_order.total,
            },
        )

        await db.commit()
    except Exception:
        await db.rollback()
        try:
            await catalog_client.release_stock(reserved)
        except Exception:
            logger.exception("Не удалось вернуть остаток после неудачного заказа: %s", reserved)
        raise

    await db.refresh(new_order)

    poke_relay()
    return new_order

@router.get('/{order_id}', response_model=OrderOut)
async def get_order(
    order_id: int = Path(gt=0),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    order = await OrderRepo.get_order(db=db, order_id=order_id, user_id=user_id)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Заказ не найден")
    return order

@router.get('', response_model=list[OrderOut])
async def list_orders(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    return await OrderRepo.get_orders(db=db, user_id=user_id, limit=limit, offset=offset)
