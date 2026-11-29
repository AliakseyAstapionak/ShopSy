from fastapi import HTTPException, status
from app.models import BasketItemModel
from app.schemas import CreateOrderItemSchema
from typing import Sequence

import httpx


class CatalogClient:

    def __init__(self, base_url: str, timeout: float = 5.0):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            transport=httpx.AsyncHTTPTransport(retries=1),
        )

    async def get_products(self, items: Sequence[BasketItemModel | CreateOrderItemSchema]) -> dict[int, dict]:
        if not items:
            return {}
        ids = [i.product_id for i in items]
        try:
            resp = await self._client.get(
                "/internal/products",
                params={"ids": ",".join(map(str, ids))},
            )
            resp.raise_for_status()
        except httpx.TimeoutException as e:
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Каталог не ответил вовремя") from e
        except httpx.HTTPError as e:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Каталог временно недоступен") from e

        found = {p["id"]: p for p in resp.json()["products"]}

        result: dict[int, dict] = {}
        for item in items:
            product = found.get(item.product_id)
            result[item.product_id] = {
                "product_id": item.product_id,
                "quantity": item.quantity,
                "available": product is not None and not product.get("archived", False) and product.get("stock", 0) > 0,
                "product": product,
            }
        return result

    async def get_product(self, item: CreateOrderItemSchema):
        product_id = item.product_id
        product = None
        try:
            resp = await self._client.get(f'/{product_id}') 
            if resp.status_code != 404:    
                resp.raise_for_status()
                product = resp.json()["product"]
        except httpx.TimeoutException as e:
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Каталог не ответил вовремя") from e
        except httpx.HTTPError as e:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Каталог временно недоступен") from e

        return {
            "product_id": item.product_id,
            "quantity": item.quantity,
            "available": product is not None and not product.get("archived", False) and product.get("stock", 0) > 0,
            "product": product,
        }

    async def _stock_call(self, path: str, items: dict[int, int]) -> None:
        payload = {"items": [{"product_id": pid, "quantity": q} for pid, q in items.items()]}
        try:
            resp = await self._client.post(path, json=payload)
        except httpx.TimeoutException as e:
            raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Каталог не ответил вовремя") from e
        except httpx.HTTPError as e:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Каталог временно недоступен") from e
        if resp.status_code == status.HTTP_409_CONFLICT:
            # каталог сам пишет, чего не хватает: «Товара «X» в наличии только 2 шт.»
            raise HTTPException(status.HTTP_409_CONFLICT, resp.json().get("detail", "Недостаточно товара в наличии"))
        if resp.is_error:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Каталог временно недоступен")

    async def reserve_stock(self, items: dict[int, int]) -> None:
        """Списать остаток под заказ (всё или ничего). items: product_id -> количество."""
        await self._stock_call("/internal/stock/reserve", items)

    async def release_stock(self, items: dict[int, int]) -> None:
        """Вернуть остаток (заказ отменён). items: product_id -> количество."""
        await self._stock_call("/internal/stock/release", items)

    async def close(self) -> None:
        await self._client.aclose()