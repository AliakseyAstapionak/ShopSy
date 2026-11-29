from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user_id, get_db
from app.repositories.orders import OrderRepo
from app.schemas import SellerStatsOut, SellerProductStat

router = APIRouter(prefix='/seller')


class StatsPeriod(str, Enum):
    DAY = 'day'
    WEEK = 'week'
    MONTH = 'month'
    ALL = 'all'


PERIOD_DELTA = {
    StatsPeriod.DAY: timedelta(days=1),
    StatsPeriod.WEEK: timedelta(days=7),
    StatsPeriod.MONTH: timedelta(days=30),
    StatsPeriod.ALL: None,
}


@router.get('/stats', response_model=SellerStatsOut)
async def seller_stats(
    period: StatsPeriod = Query(StatsPeriod.WEEK),
    seller_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    delta = PERIOD_DELTA[period]
    since = now - delta if delta else None

    rows = await OrderRepo.get_seller_stats(db=db, seller_id=seller_id, since=since)
    products = [
        SellerProductStat(
            product_id=r.product_id,
            units_sold=int(r.units),
            revenue=r.revenue,
            orders_count=r.orders_count,
        )
        for r in rows
    ]
    return SellerStatsOut(
        period=period.value,
        date_from=since,
        date_to=now,
        units_sold=sum(p.units_sold for p in products),
        revenue=sum((p.revenue for p in products), Decimal('0')),
        # заказ с несколькими товарами продавца считаем один раз
        orders_count=await OrderRepo.count_seller_orders(db=db, seller_id=seller_id, since=since),
        products=products,
    )