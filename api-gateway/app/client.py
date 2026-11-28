import httpx
from fastapi import Request, HTTPException, status, Response

HOP_BY_HOP = {"host", "content-length", "transfer-encoding", "connection"}
# заголовки, которые выставляет только сам гейтвей: клиентские значения отбрасываем,
# иначе можно подделать свой IP (users-service считает лимиты попыток по IP) или id пользователя
TRUSTED_ONLY = {"x-user-id", "x-forwarded-for", "x-real-ip", "forwarded"}

class AsyncClient:
    def __init__(self):
        self._client = httpx.AsyncClient(timeout=10.0)

    async def close(self):
        await self._client.aclose()

    async def forward(self, request: Request, base_url: str, path: str, user_id: int | None) -> Response:
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP | TRUSTED_ONLY}
        if user_id is not None:
            headers["X-User-Id"] = str(user_id)
        headers["X-Forwarded-For"] = request.client.host if request.client else "unknown"

        base = base_url.rstrip("/")
        url = f"{base}/{path}" if path else base
        print(url, dict(request.query_params))
        try:
            upstream = await self._client.request(
                method=request.method,
                url=url,
                headers=headers,
                params=request.query_params,
                content=await request.body(),
            )
        except httpx.ConnectError:
             raise HTTPException(503, "Сервис недоступен")
        except httpx.TimeoutException:
            raise HTTPException(504, "Сервис не ответил вовремя")
        response = Response(
            content=upstream.content,
            status_code=upstream.status_code,
            media_type=upstream.headers.get("content-type"),
        )
        skip = HOP_BY_HOP | {"content-type", "content-encoding", "date", "server"}
        for key, value in upstream.headers.multi_items():
            if key.lower() not in skip:
                response.headers.append(key, value)   # все Set-Cookie сохраняются
        return response
