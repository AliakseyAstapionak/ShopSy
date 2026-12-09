import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from aio_pika.exceptions import DeliveryError
from sqlalchemy import delete, func, select

from app.database import async_session
from app.models import IdempotencyKeyModel, OutboxModel
from app.publish_events import EventPublisher

logger = logging.getLogger(__name__)

POLL_INTERVAL = 1.0
FAILURE_BACKOFF = 5.0
BATCH_SIZE = 50
PUBLISH_TIMEOUT = 10.0
RETENTION = timedelta(days=7)
CLEANUP_EVERY = timedelta(minutes=10)

_wakeup = asyncio.Event()


def poke_relay() -> None:
    _wakeup.set()


async def relay_once(publisher: EventPublisher) -> tuple[int, int]:
    sent = failed = 0
    async with async_session() as session:
        rows = (await session.scalars(
            select(OutboxModel)
            .where(OutboxModel.published_at.is_(None))
            .order_by(OutboxModel.id)
            .limit(BATCH_SIZE)
            .with_for_update(skip_locked=True)
        )).all()

        for row in rows:
            try:
                data = json.loads(row.payload)
            except ValueError as e:
                # битая строка не должна блокировать остальные
                row.attempts += 1
                row.last_error = repr(e)[:500]
                failed += 1
                logger.error("Outbox event %s has invalid payload", row.event_id)
                continue

            try:
                await asyncio.wait_for(
                    publisher.publish_event(row.routing_key, row.event_id, data, occurred_at=row.created_at),
                    timeout=PUBLISH_TIMEOUT,
                )
            except DeliveryError as e:
                row.attempts += 1
                row.last_error = repr(e)[:500]
                failed += 1
                logger.warning("Event %s (%s) not routed: %r", row.event_id, row.routing_key, e)
                continue
            except Exception as e:
                row.attempts += 1
                row.last_error = repr(e)[:500]
                failed += 1
                logger.warning("Broker unavailable, event %s stays in outbox: %r", row.event_id, e)
                break

            row.published_at = func.now()
            sent += 1

        await session.commit()
    return sent, failed


async def cleanup_published() -> None:
    async with async_session() as session:
        await session.execute(
            delete(OutboxModel).where(
                OutboxModel.published_at.is_not(None),
                OutboxModel.published_at < datetime.now(timezone.utc) - RETENTION,
            )
        )
        await session.commit()


async def cleanup_idempotency_keys() -> None:
    async with async_session() as session:
        await session.execute(
            delete(IdempotencyKeyModel).where(
                IdempotencyKeyModel.expires_at < datetime.now(timezone.utc)
            )
        )
        await session.commit()


async def outbox_relay_loop(publisher: EventPublisher) -> None:
    last_cleanup = datetime.min.replace(tzinfo=timezone.utc)
    while True:
        _wakeup.clear()
        delay = POLL_INTERVAL
        try:
            sent, failed = await relay_once(publisher)
            if sent:
                logger.info("Outbox: published %s event(s)", sent)
            if sent == BATCH_SIZE and not failed:
                continue
            if failed:
                delay = FAILURE_BACKOFF
            if datetime.now(timezone.utc) - last_cleanup > CLEANUP_EVERY:
                await cleanup_published()
                await cleanup_idempotency_keys()
                last_cleanup = datetime.now(timezone.utc)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Outbox relay iteration failed")
            delay = FAILURE_BACKOFF

        try:
            await asyncio.wait_for(_wakeup.wait(), timeout=delay)
        except asyncio.TimeoutError:
            pass