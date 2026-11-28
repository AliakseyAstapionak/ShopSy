import asyncio
from functools import partial

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from app.rabbitmq import connect_rabbitmq, declare_exchange, declare_queue
from app.events_handler import handle_orders_event
from app.publish_events import EventPublisher
from app.expire_payments import expire_payments_loop
from app.routers.payments import router as payments_router, order_router

from app.database import engine

# TODO добавить в таблицу роль и добавить в токен соответственно
# TODO добавить функционал с is_active

ORDERS_QUEUE_NAME = 'payments.orders_queue'
ORDER_CREATED_ROUTING_KEY = 'orders.created'

@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await connect_rabbitmq()
    channel = await connection.channel()
    exchange = await declare_exchange(channel)

    app.state.publisher = EventPublisher(exchange)

    orders_queue = await declare_queue(
        channel, exchange, ORDERS_QUEUE_NAME,
        ORDER_CREATED_ROUTING_KEY
    )
    await orders_queue.consume(
        partial(handle_orders_event, publisher=app.state.publisher)
    )

    expire_task = asyncio.create_task(expire_payments_loop(app.state.publisher))
    yield
    expire_task.cancel()
    try:
        await expire_task
    except asyncio.CancelledError:
        pass

    await connection.close()
    await engine.dispose()


app = FastAPI(lifespan=lifespan)

app.include_router(payments_router)
app.include_router(order_router)
