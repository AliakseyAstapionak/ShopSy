from fastapi import FastAPI, Depends
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import AsyncSession
from app.rabbitmq import connect_rabbitmq, declare_exchange, declare_queue
from app.events_handler import handle_users_event, handle_catalog_event, handle_orders_event, handle_payments_event
from app.dependencies import get_db, get_current_user_id
from app.schemas import NotificationsResponseModel
from app.models import NotificationTypeEnum
from app.repository import NotificationRepo
from app.database import engine


USERS_QUEUE_NAME = 'notification.users_queue'
CATALOG_QUEUE_NAME='notification.catalog_queue'
ORDER_QUEUE_NAME='notification.order_queue'
PAYMENTS_QUEUE_NAME='notification.payments_queue'

# TODO если будут добавляться ключи просто сделать список ключей
@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await connect_rabbitmq()
    channel = await connection.channel()
    exchange = await declare_exchange(channel)
    users_queue = await declare_queue(
        channel, exchange,
        USERS_QUEUE_NAME,
        [
            NotificationTypeEnum.USER_LOGGED_IN,
            NotificationTypeEnum.REGISTRATE_AS_PROViDER,
        ]
    )   
    await users_queue.consume(handle_users_event)
    catalog_queue = await declare_queue(channel, exchange, CATALOG_QUEUE_NAME, NotificationTypeEnum.PRODUCT_CREATED)
    await catalog_queue.consume(handle_catalog_event)
    order_queue = await declare_queue(channel,  exchange, ORDER_QUEUE_NAME, NotificationTypeEnum.ORDER_CREATED)
    await order_queue.consume(handle_orders_event)
    payments_queue = await declare_queue(
        channel, exchange,
        PAYMENTS_QUEUE_NAME,
        [
            NotificationTypeEnum.PAYMENT_CREATED,
            NotificationTypeEnum.PAYMENT_SUCCEEDED,
            NotificationTypeEnum.PAYMENT_EXPIRED,
        ]
    )
    await payments_queue.consume(handle_payments_event)

    yield
    await connection.close()
    await engine.dispose()


app = FastAPI(lifespan=lifespan)


@app.get('/', response_model=NotificationsResponseModel)
async def get_all_notification(db: AsyncSession = Depends(get_db)):
    notifications = await NotificationRepo.get_all_notifications(db=db)
    return {'notifications': notifications}


@app.get('/my', response_model=NotificationsResponseModel)
async def get_my_notification(user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    notifications = await NotificationRepo.get_user_notifications(db=db, user_id=user_id)
    return {'notifications': notifications}
