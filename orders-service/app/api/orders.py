from fastapi import APIRouter, Depends, HTTPException, status, Path, Query
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import async_session
from app.dependencies import get_current_user_id, get_db, get_catalog, get_publisher, get_idempotency_key
from app.idempotency import build_request_hash
from app.models import IdempotencyStatus
from app.schemas import CreateOrderSchema, OrderOut
from app.repositories.orders import OrderRepo
from app.repositories.basket import BasketRepo
from app.repositories.idempotency import IdempotencyRepo
from app.repositories.outbox import OutboxRepo
from app.relay import poke_relay
from datetime import datetime, timezone
from decimal import Decimal
import asyncio
import logging

from app.publish_events import ON_ORDER_CREATED_ROUTING_KEY

logger = logging.getLogger(__name__)

router = APIRouter(prefix='/order')

# Потолок на обработку заказа. Обязан быть заметно меньше IN_PROGRESS_LEASE (5 минут),
# иначе просроченную аренду смогут перехватить, пока первый запрос ещё работает.
WORK_TIMEOUT = 60  # секунд

@router.post('', status_code=201)
async def create_order(
    order: CreateOrderSchema,
    idem_key: str = Depends(get_idempotency_key),
    user_id=Depends(get_current_user_id),
    db=Depends(get_db),
    catalog_client=Depends(get_catalog),
):
    req_hash = build_request_hash(order)

    async with async_session() as s:
        claimed = await IdempotencyRepo.try_claim(s, user_id, idem_key, req_hash)
        await s.commit()

    if not claimed:
        rec = await IdempotencyRepo.get(db, user_id, idem_key)
        if rec is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Повторите запрос")
        if rec.request_hash != req_hash:
            raise HTTPException(422,
                                "Idempotency-Key уже использован с другим запросом")
        if rec.status == IdempotencyStatus.COMPLETED.value:
            return JSONResponse(rec.response_body, status_code=rec.response_status,
                                headers={"Idempotent-Replayed": "true"})

        # in_progress: пока аренда не истекла, владелец, возможно, ещё работает
        if rec.expires_at > datetime.now(timezone.utc):
            raise HTTPException(status.HTTP_409_CONFLICT, "Запрос с этим ключом ещё обрабатывается")

        async with async_session() as s:
            taken = await IdempotencyRepo.take_over(s, user_id, idem_key)
            await s.commit()
        if not taken:
            raise HTTPException(status.HTTP_409_CONFLICT, "Запрос с этим ключом ещё обрабатывается")
        # taken: ключ теперь наш, идём выполнять работу

    # ── 2. Работа. Что бы ни случилось, ключ не должен залипнуть ────────────────
    reserved: dict[int, int] | None = None
    try:
        async with asyncio.timeout(WORK_TIMEOUT):
            products = await catalog_client.get_products(items=order.items)
            for id, product in products.items():
                if not product['available']:
                    raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE,
                                        detail=f'Товар {id} недоступен')

            total = sum(
                (Decimal(str(p['product']['price'])) * p['quantity'] for p in products.values()),
                Decimal('0'),
            )

            to_reserve = {p['product_id']: p['quantity'] for p in products.values()}
            await catalog_client.reserve_stock(to_reserve)
            reserved = to_reserve  # только теперь есть что возвращать при откате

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

            await db.refresh(new_order)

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

            body = OrderOut.model_validate(new_order, from_attributes=True).model_dump(mode="json")

        await IdempotencyRepo.complete(db, user_id, idem_key, 201, body)
        await db.commit()

    except Exception as e:
        await db.rollback()
        if reserved:
            try:
                await catalog_client.release_stock(reserved)
            except Exception:
                logger.exception("Не удалось вернуть остаток после неудачного заказа: %s", reserved)
        try:
            async with async_session() as s:
                await IdempotencyRepo.release(s, user_id, idem_key)
                await s.commit()
        except Exception:
            logger.exception("Не удалось освободить ключ идемпотентности %s", idem_key)
        if isinstance(e, TimeoutError):
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT,
                                "Заказ не успел оформиться, повторите") from e
        raise

    poke_relay()
    return body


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
