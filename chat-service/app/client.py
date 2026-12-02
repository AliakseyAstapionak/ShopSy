from fastapi import HTTPException, status
from app.schemas import CatalogProductsResponse, CatalogProduct
import httpx


class CatalogClient:

    def __init__(self, base_url: str, timeout: float = 5.0):
        self._client = httpx.AsyncClient(
            base_url=base_url,
            timeout=timeout,
            transport=httpx.AsyncHTTPTransport(retries=1),
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get_products(self, ids: list[int]) -> dict[int, CatalogProduct]:
        if not ids:
            return {}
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

        data = CatalogProductsResponse.model_validate(resp.json())
        return {p.id: p for p in data.products}
