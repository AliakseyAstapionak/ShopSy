from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from app.publish_events import EventPublisher
from app.rabbitmq import connect_rabbitmq, declare_exchange
from app.database import engine
from app.redis import redis_client
from app.api import *
import mimetypes

from app.photos import MEDIA_DIR
MEDIA_DIR.mkdir(parents=True, exist_ok=True) 
# TODO добавить функционал с is_active

@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await connect_rabbitmq()
    channel = await connection.channel()
    exchange = await declare_exchange(channel)
    app.state.publisher = EventPublisher(exchange)
    yield
    await connection.close()
    await redis_client.close()
    await engine.dispose()


app = FastAPI(lifespan=lifespan)
app.include_router(registration_router)
app.include_router(login_router)
app.include_router(password_reset_router)
app.include_router(me_router)
app.include_router(internal_router)
app.include_router(others_router)

mimetypes.add_type("image/webp", ".webp")   
mimetypes.add_type("image/jpeg", ".jpg")   
mimetypes.add_type("image/png", ".png")    
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")
