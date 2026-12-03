import asyncio
import logging
import time
from pathlib import Path
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, status, Request, Response, WebSocket
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from app.client import AsyncClient
from app.auth import verify_user, get_user_id_public, verify_ws_user
from app.config import ROUTES, AVAILABILITY, get_roles, urlsettings
from websockets.asyncio.client import connect as ws_connect
from websockets.exceptions import WebSocketException

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.client = AsyncClient()
    yield
    await app.state.client.close()


app = FastAPI(lifespan=lifespan)

# gateway/users/login -> user_service_url:login


HTTP_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
BODY_EXTRA = {
    "requestBody": {
        "content": {
            "application/json": {"schema": {"type": "object"}},
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "properties": {"file": {"type": "string", "format": "binary"}},
                }
            },
        }
    }
}

async def gateway(service: str, request: Request, path: str | None = '') -> Response:
    base_url = ROUTES.get(service)
    if base_url is None:
        raise HTTPException(404, "Сервис не найден")

    route_key = (request.method, f"{service}/{path}") if path else (request.method, f"{service}")
    roles = get_roles(route_key)
    if not roles: 
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Адрес не найден')
    user_id = await get_user_id_public(request=request)
    if roles != {'public'}:
        user_id = await verify_user(request=request, roles=roles)
    length = request.headers.get("content-length")
    if length and int(length) > 6 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail="Запрос слишком большой")
    return await request.app.state.client.forward(
        request=request, base_url=base_url, path=path, user_id=user_id
    )

async def gateway_root(service: str, request: Request) -> Response:
    return await gateway(service=service, request=request, path="")


@app.post("/gateway/users/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"msg": "Вы успешно вышли"}


CHAT_WS_URL = urlsettings.CHAT_URL.rstrip("/").replace("http", "ws", 1) + "/ws"
WS_MAX_FRAME = 16 * 1024

def origin_allowed(websocket: WebSocket) -> bool:
    """Защита от чужих сайтов: cookie уйдёт и с чужой страницы, поэтому сверяем Origin с нашим хостом."""
    origin = websocket.headers.get("origin")
    if not origin:
        return True  
    hosts = {websocket.headers.get("host"), websocket.headers.get("x-forwarded-host")}
    return urlparse(origin).netloc in hosts


async def safe_close(websocket: WebSocket, code: int) -> None:
    try:
        await websocket.close(code=code)
    except Exception:
        pass


@app.websocket("/gateway/chat/ws")
async def chat_ws(websocket: WebSocket):
    if not origin_allowed(websocket):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await websocket.accept()
    try:
        user_id, exp = verify_ws_user(websocket)
    except HTTPException:
        await safe_close(websocket, 4401)     # клиент не переподключается: нужно войти заново
        return

    try:
        upstream = await ws_connect(
            CHAT_WS_URL,
            additional_headers={"X-User-Id": str(user_id)},
            open_timeout=5,
            max_size=WS_MAX_FRAME,
        )
    except (OSError, asyncio.TimeoutError, WebSocketException):
        logger.warning("chat-service недоступен по WebSocket", exc_info=True)
        await safe_close(websocket, 1013)     # «попробуйте позже»: клиент переподключится сам
        return

    async def client_to_upstream():
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            data = message.get("text")
            if data is None:
                continue                      # бинарные кадры чату не нужны
            if len(data) > WS_MAX_FRAME:
                await safe_close(websocket, 1009)
                return
            await upstream.send(data)

    async def upstream_to_client():
        async for data in upstream:
            await websocket.send_text(data if isinstance(data, str) else data.decode())

    async def token_expiry():
        if exp is None:
            await asyncio.Event().wait()
        await asyncio.sleep(max(0.0, exp - time.time()))

    tasks = {
        asyncio.create_task(client_to_upstream()): "client",
        asyncio.create_task(upstream_to_client()): "upstream",
        asyncio.create_task(token_expiry()): "expiry",
    }
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        reason = tasks[next(iter(done))]
        for task in done:
            if not task.cancelled() and task.exception():
                logger.debug("WebSocket-прокси завершился: %r", task.exception())
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await upstream.close()
        except Exception:
            pass
    await safe_close(websocket, 4401 if reason == "expiry" else 1011 if reason == "upstream" else 1000)


# потому что по обычному все в одном блоке
for method in HTTP_METHODS:
    extra = BODY_EXTRA if method in {"POST", "PUT", "PATCH"} else None

    # без пути: POST /gateway/catalog
    app.add_api_route(
        "/gateway/{service}",
        gateway_root,
        methods=[method],
        operation_id=f"gateway_root_{method.lower()}",
        openapi_extra=extra,
    )

    # с путём: POST /gateway/users/login
    app.add_api_route(
        "/gateway/{service}/{path:path}",
        gateway,
        methods=[method],
        operation_id=f"gateway_{method.lower()}",
        openapi_extra=extra,
    )


# фронтенд: раздаём статику с корня (монтируем ПОСЛЕ всех маршрутов /gateway/...)
STATIC_DIR = Path(__file__).resolve().parent / "static"
class NoCacheStatic(StaticFiles):
    # браузер каждый раз сверяется с сервером (ETag), поэтому после обновления фронта не показывает старые файлы
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", NoCacheStatic(directory=STATIC_DIR, html=True), name="frontend")
