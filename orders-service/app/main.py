from fastapi import FastAPI
from contextlib import asynccontextmanager
from app.publish_events import EventPublisher
from app.rabbitmq import connect_rabbitmq, declare_exchange
from app.config import urlsettings
from app.client import CatalogClient
from app.database import engine
from app.api.basket import router as basket_router
from app.api.orders import router as orders_router



@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await connect_rabbitmq()
    channel = await connection.channel()
    exchange = await declare_exchange(channel)
    app.state.catalog = CatalogClient(urlsettings.CATALOG_URL)
    app.state.publisher = EventPublisher(exchange)
    yield
    await app.state.catalog.close()
    await connection.close()
    await engine.dispose()


app = FastAPI(lifespan=lifespan)
app.include_router(basket_router)
app.include_router(orders_router)