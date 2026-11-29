from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user_id, get_db
from app.repositories.orders import OrderRepo
from app.schemas import SellerStatsOut, SellerProductStat, SellerTimelinePoint

router = APIRouter(prefix='/seller')

MINSK = timezone(timedelta(hours=3))  
MAX_DAYS_BEFORE_MONTHS = 92          


def _next_month(d: datetime) -> datetime:
    return d.replace(year=d.year + (d.month == 12), month=d.month % 12 + 1, day=1)


def build_timeline(rows, since: datetime | None, now: datetime, period: 'StatsPeriod'):
    """Полный ряд без пропусков: отрезки, в которых продаж не было, идут с нулями."""
    unit = 'hour' if period == StatsPeriod.DAY else 'day'
    data = {r.bucket: (int(r.units), r.revenue) for r in rows}
    end = now.astimezone(MINSK).replace(tzinfo=None)
    if since is not None:
        start = since.astimezone(MINSK).replace(tzinfo=None)
    else:
        start = min(data) if data else end
    if unit == 'hour':
        start, end, step = start.replace(minute=0, second=0, microsecond=0), end.replace(minute=0, second=0, microsecond=0), timedelta(hours=1)
    else:
        start, end, step = start.replace(hour=0, minute=0, second=0, microsecond=0), end.replace(hour=0, minute=0, second=0, microsecond=0), timedelta(days=1)

    if period == StatsPeriod.ALL and (end - start).days > MAX_DAYS_BEFORE_MONTHS:
        unit = 'month'
        monthly: dict[datetime, tuple[int, Decimal]] = {}
        for t, (u, r) in data.items():
            m = t.replace(day=1)
            pu, pr = monthly.get(m, (0, Decimal('0')))
            monthly[m] = (pu + u, pr + r)
        data, start, end = monthly, start.replace(day=1), end.replace(day=1)
        points, t = [], start
        while t <= end:
            u, r = data.get(t, (0, Decimal('0')))
            points.append(SellerTimelinePoint(t=t.isoformat(), units=u, revenue=r))
            t = _next_month(t)
        return unit, points

    points, t = [], start
    while t <= end:
        u, r = data.get(t, (0, Decimal('0')))
        points.append(SellerTimelinePoint(t=t.isoformat(), units=u, revenue=r))
        t += step
    return unit, points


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
    timeline_rows = await OrderRepo.get_seller_timeline(
        db=db, seller_id=seller_id, since=since, unit='hour' if period == StatsPeriod.DAY else 'day')
    timeline_unit, timeline = build_timeline(timeline_rows, since, now, period)
    return SellerStatsOut(
        period=period.value,
        date_from=since,
        date_to=now,
        units_sold=sum(p.units_sold for p in products),
        revenue=sum((p.revenue for p in products), Decimal('0')),
        orders_count=await OrderRepo.count_seller_orders(db=db, seller_id=seller_id, since=since),
        products=products,
        timeline_unit=timeline_unit,
        timeline=timeline,
    )
