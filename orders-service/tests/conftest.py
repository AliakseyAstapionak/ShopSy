"""Тесты идемпотентности. ВАЖНО: они чистят таблицы, поэтому работают только с БД,
имя которой оканчивается на _test (например DB_NAME=orders_test). Схему создаёт Alembic:

    DB_NAME=orders_test alembic upgrade head
    DB_NAME=orders_test pytest
"""
import asyncio

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import text

from app.config import dbsettings

if not dbsettings.DB_NAME.endswith("_test"):
    pytest.exit(
        f"Тесты стирают таблицы. DB_NAME={dbsettings.DB_NAME!r} не оканчивается на _test, отказываюсь запускаться.",
        returncode=2,
    )

from app.database import async_session, engine  # noqa: E402
from app.dependencies import get_catalog  # noqa: E402
from app.main import app  # noqa: E402


class FakeCatalog:
    """Подменяет CatalogClient: считает вызовы и умеет падать / тормозить."""

    def __init__(self):
        self.reserve_calls: list[dict] = []
        self.release_calls: list[dict] = []
        self.reserve_delay = 0.0
        self.reserve_error: Exception | None = None
        self.unavailable: set[int] = set()

    async def get_products(self, items):
        return {
            i.product_id: {
                "product_id": i.product_id,
                "quantity": i.quantity,
                "available": i.product_id not in self.unavailable,
                "product": {"id": i.product_id, "user_id": 99, "price": 100.0},
            }
            for i in items
        }

    async def reserve_stock(self, items):
        if self.reserve_delay:
            await asyncio.sleep(self.reserve_delay)
        if self.reserve_error is not None:
            raise self.reserve_error
        self.reserve_calls.append(dict(items))

    async def release_stock(self, items):
        self.release_calls.append(dict(items))


@pytest.fixture
def catalog() -> FakeCatalog:
    return FakeCatalog()


@pytest_asyncio.fixture
async def client(catalog):
    app.dependency_overrides[get_catalog] = lambda: catalog
    async with async_session() as s:
        await s.execute(text(
            "TRUNCATE idempotency_keys, outbox, order_items, orders, basket_items RESTART IDENTITY CASCADE"
        ))
        await s.commit()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _dispose_engine():
    yield
    await engine.dispose()
