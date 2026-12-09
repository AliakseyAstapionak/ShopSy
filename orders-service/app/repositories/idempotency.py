from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IdempotencyKeyModel, IdempotencyStatus

IN_PROGRESS_LEASE = timedelta(minutes=5)
COMPLETED_TTL = timedelta(hours=24)


def _now() -> datetime:
    return datetime.now(timezone.utc)


class IdempotencyRepo:


    @staticmethod
    async def try_claim(db: AsyncSession, user_id: int, key: str, request_hash: str) -> bool:
        """Занять ключ. INSERT ... ON CONFLICT DO NOTHING: проверка и вставка атомарны,
        поэтому из параллельных запросов победителем становится ровно один."""
        stmt = (
            insert(IdempotencyKeyModel)
            .values(
                user_id=user_id,
                key=key,
                request_hash=request_hash,
                expires_at=_now() + IN_PROGRESS_LEASE,
            )
            .on_conflict_do_nothing(constraint="uq_idem_user_key")
            .returning(IdempotencyKeyModel.id)
        )
        return (await db.execute(stmt)).scalar_one_or_none() is not None

    @staticmethod
    async def get(db: AsyncSession, user_id: int, key: str) -> IdempotencyKeyModel | None:
        res = await db.execute(
            select(IdempotencyKeyModel).where(
                IdempotencyKeyModel.user_id == user_id,
                IdempotencyKeyModel.key == key,
            )
        )
        return res.scalar_one_or_none()

    @staticmethod
    async def complete(
        db: AsyncSession, user_id: int, key: str, response_status: int, response_body: dict,
    ) -> None:
        await db.execute(
            update(IdempotencyKeyModel)
            .where(
                IdempotencyKeyModel.user_id == user_id,
                IdempotencyKeyModel.key == key,
            )
            .values(
                status=IdempotencyStatus.COMPLETED.value,
                response_status=response_status,
                response_body=response_body,
                expires_at=_now() + COMPLETED_TTL,
            )
        )

    @staticmethod
    async def release(db: AsyncSession, user_id: int, key: str) -> None:
        """Освободить ключ после неудачи, чтобы клиент мог повторить с тем же ключом."""
        await db.execute(
            delete(IdempotencyKeyModel).where(
                IdempotencyKeyModel.user_id == user_id,
                IdempotencyKeyModel.key == key,
            )
        )

    @staticmethod
    async def take_over(db: AsyncSession, user_id: int, key: str) -> bool:
        """Перехватить просроченный in_progress (процесс-владелец, видимо, умер).

        Атомарно: UPDATE блокирует строку, второй перехватчик после ожидания заново
        проверяет WHERE, видит уже продлённую аренду и получает False.
        """
        res = await db.execute(
            update(IdempotencyKeyModel)
            .where(
                IdempotencyKeyModel.user_id == user_id,
                IdempotencyKeyModel.key == key,
                IdempotencyKeyModel.status == IdempotencyStatus.IN_PROGRESS.value,
                IdempotencyKeyModel.expires_at < _now(),
            )
            .values(expires_at=_now() + IN_PROGRESS_LEASE)
            .returning(IdempotencyKeyModel.id)
        )
        return res.scalar_one_or_none() is not None
