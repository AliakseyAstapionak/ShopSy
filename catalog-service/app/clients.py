import logging

import httpx
from fastapi import HTTPException, status

from app.config import urlsettings

logger = logging.getLogger(__name__)


class OrdersClient:
    """Спрашивает у orders-service, покупал ли пользователь товар."""

    def __init__(self, base_url: str = urlsettings.ORDERS_URL, timeout: float = 5.0):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            transport=httpx.AsyncHTTPTransport(retries=1),
        )

    async def has_purchased(self, user_id: int, product_id: int) -> bool:
        try:
            resp = await self._client.get(
                "/internal/purchased", params={"user_id": user_id, "product_id": product_id}
            )
            resp.raise_for_status()
        except httpx.TimeoutException as e:
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Сервис заказов не ответил вовремя") from e
        except httpx.HTTPError as e:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Не удалось проверить покупку, попробуйте позже") from e
        return bool(resp.json().get("purchased"))

    async def close(self) -> None:
        await self._client.aclose()


class UsersClient:
    """Имена авторов отзывов берём у users-service, чтобы не хранить копию и не получить устаревшее имя."""

    def __init__(self, base_url: str = urlsettings.USERS_URL, timeout: float = 5.0):
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)

    async def get_usernames(self, ids: list[int]) -> dict[int, str]:
        ids = sorted(set(ids))
        if not ids:
            return {}
        try:
            resp = await self._client.get("/internal/usernames", params={"ids": ",".join(map(str, ids))})
            resp.raise_for_status()
            return {int(k): v for k, v in resp.json()["usernames"].items()}
        except Exception:
            # отзывы важнее имён: если users-service недоступен, покажем «Пользователь»
            logger.exception("Не удалось получить имена пользователей: %s", ids)
            return {}

    async def close(self) -> None:
        await self._client.aclose()
