import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select, text

from app.api import orders as orders_module
from app.database import async_session
from app.models import IdempotencyKeyModel, OrderModel, OutboxModel

BODY = {"items": [{"product_id": 15, "quantity": 1}, {"product_id": 4, "quantity": 2}]}


def hdr(key: str | None = None, user: int = 1) -> dict:
    h = {"X-User-Id": str(user)}
    if key is not None:
        h["Idempotency-Key"] = key
    return h


async def count(model) -> int:
    async with async_session() as s:
        return (await s.execute(select(func.count()).select_from(model))).scalar_one()


async def key_row(user: int, key: str):
    async with async_session() as s:
        return (await s.execute(
            select(IdempotencyKeyModel).where(
                IdempotencyKeyModel.user_id == user, IdempotencyKeyModel.key == key)
        )).scalar_one_or_none()


async def test_sequential_duplicate_returns_same_order(client, catalog):
    key = str(uuid.uuid4())
    r1 = await client.post("/order", json=BODY, headers=hdr(key))
    r2 = await client.post("/order", json=BODY, headers=hdr(key))

    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json() == r2.json()
    assert r2.headers.get("Idempotent-Replayed") == "true"
    assert "Idempotent-Replayed" not in r1.headers
    assert await count(OrderModel) == 1
    assert await count(OutboxModel) == 1
    assert len(catalog.reserve_calls) == 1
    assert (await key_row(1, key)).status == "completed"


async def test_item_order_does_not_matter(client, catalog):
    key = str(uuid.uuid4())
    reversed_body = {"items": list(reversed(BODY["items"]))}
    r1 = await client.post("/order", json=BODY, headers=hdr(key))
    r2 = await client.post("/order", json=reversed_body, headers=hdr(key))
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]


async def test_parallel_requests_create_one_order(client, catalog):
    catalog.reserve_delay = 0.3  # растягиваем окно гонки
    key = str(uuid.uuid4())
    results = await asyncio.gather(*[
        client.post("/order", json=BODY, headers=hdr(key)) for _ in range(10)
    ])

    codes = sorted(r.status_code for r in results)
    assert codes.count(201) >= 1
    assert set(codes) <= {201, 409}
    assert len({r.json()["id"] for r in results if r.status_code == 201}) == 1
    assert await count(OrderModel) == 1
    assert await count(OutboxModel) == 1
    assert len(catalog.reserve_calls) == 1


async def test_same_key_different_body_is_422(client):
    key = str(uuid.uuid4())
    await client.post("/order", json=BODY, headers=hdr(key))
    other = {"items": [{"product_id": 15, "quantity": 2}]}
    r = await client.post("/order", json=other, headers=hdr(key))
    assert r.status_code == 422
    assert await count(OrderModel) == 1


async def test_same_key_different_users_are_independent(client, catalog):
    key = str(uuid.uuid4())
    r1 = await client.post("/order", json=BODY, headers=hdr(key, user=1))
    r2 = await client.post("/order", json=BODY, headers=hdr(key, user=2))
    assert r1.status_code == 201 and r2.status_code == 201
    assert r1.json()["id"] != r2.json()["id"]
    assert await count(OrderModel) == 2


async def test_new_key_same_body_creates_new_order(client):
    r1 = await client.post("/order", json=BODY, headers=hdr(str(uuid.uuid4())))
    r2 = await client.post("/order", json=BODY, headers=hdr(str(uuid.uuid4())))
    assert r1.json()["id"] != r2.json()["id"]
    assert await count(OrderModel) == 2


async def test_missing_or_invalid_header_is_400(client):
    r = await client.post("/order", json=BODY, headers=hdr(None))
    assert r.status_code == 400
    r = await client.post("/order", json=BODY, headers=hdr("not-a-uuid"))
    assert r.status_code == 400


async def test_key_is_normalized(client):
    key = str(uuid.uuid4())
    r1 = await client.post("/order", json=BODY, headers=hdr(key.upper()))
    r2 = await client.post("/order", json=BODY, headers=hdr(key))
    assert r1.json()["id"] == r2.json()["id"]
    assert await count(OrderModel) == 1


async def test_business_error_releases_key_and_retry_works(client, catalog):
    key = str(uuid.uuid4())
    catalog.unavailable = {15}
    r1 = await client.post("/order", json=BODY, headers=hdr(key))
    assert r1.status_code == 406
    assert await key_row(1, key) is None          # ключ не залип
    assert catalog.reserve_calls == [] and catalog.release_calls == []  # возвращать нечего

    catalog.unavailable = set()
    r2 = await client.post("/order", json=BODY, headers=hdr(key))
    assert r2.status_code == 201
    assert await count(OrderModel) == 1


async def test_reserve_failure_releases_key_without_release_stock(client, catalog):
    key = str(uuid.uuid4())
    catalog.reserve_error = HTTPException(409, "Недостаточно товара")
    r = await client.post("/order", json=BODY, headers=hdr(key))
    assert r.status_code == 409
    assert await key_row(1, key) is None
    assert catalog.release_calls == []            # резерва не было


async def test_db_failure_after_reserve_returns_stock_and_releases_key(client, catalog, monkeypatch):
    key = str(uuid.uuid4())

    async def boom(*a, **kw):
        raise RuntimeError("db exploded")

    monkeypatch.setattr(orders_module.OutboxRepo, "add_event", boom)
    r = await client.post("/order", json=BODY, headers=hdr(key))
    assert r.status_code == 500
    assert len(catalog.reserve_calls) == 1
    assert catalog.release_calls == catalog.reserve_calls   # остаток вернули
    assert await key_row(1, key) is None
    assert await count(OrderModel) == 0                       # заказ откатился


async def test_timeout_returns_504_and_releases_key(client, catalog, monkeypatch):
    key = str(uuid.uuid4())
    monkeypatch.setattr(orders_module, "WORK_TIMEOUT", 0.2)
    catalog.reserve_delay = 2
    r = await client.post("/order", json=BODY, headers=hdr(key))
    assert r.status_code == 504
    assert await key_row(1, key) is None
    assert await count(OrderModel) == 0


async def test_in_progress_with_active_lease_is_409(client):
    key = str(uuid.uuid4())
    from app.idempotency import build_request_hash
    from app.schemas import CreateOrderSchema
    h = build_request_hash(CreateOrderSchema(**BODY))
    async with async_session() as s:
        s.add(IdempotencyKeyModel(user_id=1, key=key, request_hash=h,
                                  expires_at=datetime.now(timezone.utc) + timedelta(minutes=1)))
        await s.commit()
    r = await client.post("/order", json=BODY, headers=hdr(key))
    assert r.status_code == 409
    assert await count(OrderModel) == 0


async def test_expired_in_progress_is_taken_over(client, catalog):
    key = str(uuid.uuid4())
    from app.idempotency import build_request_hash
    from app.schemas import CreateOrderSchema
    h = build_request_hash(CreateOrderSchema(**BODY))
    async with async_session() as s:
        s.add(IdempotencyKeyModel(user_id=1, key=key, request_hash=h,
                                  expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        await s.commit()
    r = await client.post("/order", json=BODY, headers=hdr(key))
    assert r.status_code == 201
    assert (await key_row(1, key)).status == "completed"
    assert await count(OrderModel) == 1


async def test_parallel_takeover_has_single_winner(client, catalog):
    catalog.reserve_delay = 0.3
    key = str(uuid.uuid4())
    from app.idempotency import build_request_hash
    from app.schemas import CreateOrderSchema
    h = build_request_hash(CreateOrderSchema(**BODY))
    async with async_session() as s:
        s.add(IdempotencyKeyModel(user_id=1, key=key, request_hash=h,
                                  expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
        await s.commit()
    results = await asyncio.gather(*[
        client.post("/order", json=BODY, headers=hdr(key)) for _ in range(8)
    ])
    assert await count(OrderModel) == 1
    assert len(catalog.reserve_calls) == 1
    assert {r.status_code for r in results} <= {201, 409}


async def test_get_order_still_works(client):
    key = str(uuid.uuid4())
    r = await client.post("/order", json=BODY, headers=hdr(key))
    oid = r.json()["id"]
    g = await client.get(f"/order/{oid}", headers=hdr())
    assert g.status_code == 200
    assert g.json()["id"] == oid
    assert g.json()["total"] == r.json()["total"]


async def test_outbox_event_is_published_by_relay(client):
    from app.relay import relay_once

    class FakePublisher:
        def __init__(self):
            self.sent = []

        async def publish_event(self, routing_key, event_id, data, occurred_at=None):
            self.sent.append((routing_key, event_id, data))

    key = str(uuid.uuid4())
    r = await client.post("/order", json=BODY, headers=hdr(key))
    await client.post("/order", json=BODY, headers=hdr(key))   # повтор не должен дать второе событие

    pub = FakePublisher()
    sent, failed = await relay_once(pub)
    assert (sent, failed) == (1, 0)
    routing_key, event_id, data = pub.sent[0]
    assert routing_key == "orders.created"
    assert data["order_id"] == r.json()["id"]
    assert data["total"] == "300.00"


async def test_cleanup_removes_only_expired_keys(client):
    from app.relay import cleanup_idempotency_keys

    now = datetime.now(timezone.utc)
    async with async_session() as s:
        s.add_all([
            IdempotencyKeyModel(user_id=1, key="old", request_hash="h", expires_at=now - timedelta(minutes=1)),
            IdempotencyKeyModel(user_id=1, key="fresh", request_hash="h", expires_at=now + timedelta(hours=1)),
        ])
        await s.commit()
    await cleanup_idempotency_keys()
    assert await key_row(1, "old") is None
    assert await key_row(1, "fresh") is not None
