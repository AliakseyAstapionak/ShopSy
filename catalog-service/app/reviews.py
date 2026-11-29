from fastapi import HTTPException, status
from sqlalchemy import select, func, update, delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ProductModel, ReviewModel
from app.schemas import RatingSummarySchema, ReviewSchema

NO_NAME = "Пользователь"


class ReviewRepo:

    @staticmethod
    async def get_owner_id(product_id: int, db: AsyncSession) -> int:
        owner_id = await db.scalar(select(ProductModel.user_id).where(ProductModel.id == product_id))
        if owner_id is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Товар не найден")
        return owner_id

    @staticmethod
    async def _lock_product(product_id: int, db: AsyncSession) -> None:
        # изменения отзывов одного товара идут по очереди: средняя оценка не собьётся при параллельных запросах
        locked = await db.scalar(select(ProductModel.id).where(ProductModel.id == product_id).with_for_update())
        if locked is None:
            await db.rollback()
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Товар не найден")

    @staticmethod
    async def _recalc(product_id: int, db: AsyncSession) -> None:
        count, avg = (await db.execute(
            select(func.count(ReviewModel.id), func.coalesce(func.avg(ReviewModel.rating), 0))
            .where(ReviewModel.product_id == product_id)
        )).one()
        await db.execute(
            update(ProductModel)
            .where(ProductModel.id == product_id)
            .values(reviews_count=count, rating_avg=round(float(avg), 2))
            .execution_options(synchronize_session=False)
        )

    @staticmethod
    async def summary(product_id: int, db: AsyncSession) -> RatingSummarySchema:
        rows = await db.execute(
            select(ReviewModel.rating, func.count())
            .where(ReviewModel.product_id == product_id)
            .group_by(ReviewModel.rating)
        )
        dist = {str(i): 0 for i in range(1, 6)}
        for rating, cnt in rows:
            dist[str(rating)] = cnt
        count = sum(dist.values())
        avg = round(sum(int(k) * v for k, v in dist.items()) / count, 2) if count else 0.0
        return RatingSummarySchema(rating_avg=avg, reviews_count=count, distribution=dist)

    @staticmethod
    async def get_page(product_id: int, limit: int, offset: int, db: AsyncSession) -> tuple[list[ReviewModel], int]:
        total = await db.scalar(
            select(func.count()).select_from(ReviewModel).where(ReviewModel.product_id == product_id)
        )
        res = await db.execute(
            select(ReviewModel)
            .where(ReviewModel.product_id == product_id)
            .order_by(ReviewModel.created_at.desc(), ReviewModel.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(res.scalars().all()), total or 0

    @staticmethod
    async def get_by_user(product_id: int, user_id: int, db: AsyncSession) -> ReviewModel | None:
        return await db.scalar(
            select(ReviewModel).where(ReviewModel.product_id == product_id, ReviewModel.user_id == user_id)
        )

    @staticmethod
    async def create(product_id: int, user_id: int, rating: int, text: str | None, db: AsyncSession) -> ReviewModel:
        await ReviewRepo._lock_product(product_id, db)
        if await ReviewRepo.get_by_user(product_id, user_id, db) is not None:
            await db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, "Вы уже оставили отзыв на этот товар. Его можно изменить")
        review = ReviewModel(product_id=product_id, user_id=user_id, rating=rating, text=text)
        db.add(review)
        try:
            await db.flush()
            await ReviewRepo._recalc(product_id, db)
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(status.HTTP_409_CONFLICT, "Не удалось сохранить отзыв, попробуйте ещё раз")
        await db.refresh(review)
        return review

    @staticmethod
    async def update(product_id: int, user_id: int, rating: int, text: str | None, db: AsyncSession) -> ReviewModel:
        await ReviewRepo._lock_product(product_id, db)
        review = await ReviewRepo.get_by_user(product_id, user_id, db)
        if review is None:
            await db.rollback()
            raise HTTPException(status.HTTP_404_NOT_FOUND, "У вас нет отзыва на этот товар")
        review.rating = rating
        review.text = text
        await db.flush()
        await ReviewRepo._recalc(product_id, db)
        await db.commit()
        await db.refresh(review)
        return review

    @staticmethod
    async def delete(product_id: int, user_id: int, db: AsyncSession) -> None:
        await ReviewRepo._lock_product(product_id, db)
        res = await db.execute(
            delete(ReviewModel).where(ReviewModel.product_id == product_id, ReviewModel.user_id == user_id)
        )
        if res.rowcount == 0:
            await db.rollback()
            raise HTTPException(status.HTTP_404_NOT_FOUND, "У вас нет отзыва на этот товар")
        await ReviewRepo._recalc(product_id, db)
        await db.commit()


def review_to_schema(review: ReviewModel, names: dict[int, str], viewer_id: int | None) -> ReviewSchema:
    return ReviewSchema(
        id=review.id,
        product_id=review.product_id,
        user_id=review.user_id,
        author_name=names.get(review.user_id, NO_NAME),
        rating=review.rating,
        text=review.text,
        created_at=review.created_at,
        updated_at=review.updated_at,
        is_mine=viewer_id is not None and review.user_id == viewer_id,
    )
