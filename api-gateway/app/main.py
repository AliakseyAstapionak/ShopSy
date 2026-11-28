from pathlib import Path
from fastapi import FastAPI, HTTPException, status, Request, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from contextlib import asynccontextmanager
from urllib.parse import quote
from app.client import AsyncClient
from app.auth import verify_user, get_user_id_public
from app.config import ROUTES, AVAILABILITY, get_roles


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


# Ссылка из письма «Восстановление пароля» ведёт на {FRONTEND_URL}/reset_password?token=...
# (так её собирает users-service). Фронт — одностраничное приложение на hash-маршрутах,
# поэтому просто перекидываем на его страницу сброса пароля.
@app.get("/reset_password", include_in_schema=False)
async def reset_password_page(token: str = ""):
    target = f"/#/reset?token={quote(token, safe='')}" if token else "/#/reset"
    return RedirectResponse(target, status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


# фронтенд: раздаём статику с корня (монтируем ПОСЛЕ всех маршрутов /gateway/...)
STATIC_DIR = Path(__file__).resolve().parent / "static"
class NoCacheStatic(StaticFiles):
    # браузер каждый раз сверяется с сервером (ETag), поэтому после обновления фронта не показывает старые файлы
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


app.mount("/", NoCacheStatic(directory=STATIC_DIR, html=True), name="frontend")
