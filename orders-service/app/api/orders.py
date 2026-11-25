from fastapi import APIRouter, Depends, HTTPException, status, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import get_current_user_id, get_db, get_catalog
from app.schemas import CreateOrderSchema, OrderOut
from app.repositories.orders import OrderRepo
from app.repositories.basket import BasketRepo
from decimal import Decimal



router = APIRouter(prefix='/order')

@router.post('', status_code=201)
async def create_order(order: CreateOrderSchema, user_id = Depends(get_current_user_id),
                       db = Depends(get_db), catalog_client = Depends(get_catalog)):
    products = []
    for item in order.items:
        product = await catalog_client.get_product(item=item)
        if not product['available']:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Товар {item.product_id} недоступен",
            )
        products.append(product)

    total = sum(
        (Decimal(str(p['product']['price'])) * p['quantity'] for p in products),
        Decimal('0'),
    )

    new_order = await OrderRepo.create_order(db=db, user_id=user_id, total=total)
    for p in products:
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
            product_ids=[p['product_id'] for p in products],
        )

    await db.commit()
    await db.refresh(new_order)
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
