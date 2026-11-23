from fastapi import HTTPException, status
from app.models import BasketItemModel
from typing import Sequence

import httpx


class CatalogClient:

    def __init__(self, base_url: str, timeout: float = 5.0):
        #  повторяет только неудачное подключение, но не запрос, который дошёл до каталога
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            transport=httpx.AsyncHTTPTransport(retries=1),
        )

    async def get_products(self, items: Sequence[BasketItemModel]) -> dict[int, dict]:
        if not items:
            return {}
        ids = [i.product_id for i in items]
        try:
            resp = await self._client.get(
                "/internal/products",
                params={"ids": ",".join(map(str, ids))},
            )
            resp.raise_for_status()
        except httpx.TimeoutException:
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Каталог не ответил вовремя")
        except httpx.HTTPError:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Каталог временно недоступен")

        found = {p["id"]: p for p in resp.json()["products"]}

        result: dict[int, dict] = {}
        for item in items:
            product = found.get(item.product_id)       
            result[item.product_id] = {
                "product_id": item.product_id,
                "quantity": item.quantity,
                "available": product is not None and not product["archived"],
                "product": product,
            }
        return result

    async def close(self) -> None:
        await self._client.aclose()