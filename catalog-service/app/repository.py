from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import ProductModel, FavoriteModel, ProductPhotoModel, MAX_PHOTOS, MAX_STOCK
from app.schemas import FiltersSchema, FiltersSortEnum, ProductSchema
from sqlalchemy import Select, asc, desc, select, delete, insert, not_, func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert
from typing import Literal

SORT_MAP = {
    FiltersSortEnum.BY_DATE: (desc(ProductModel.created_at),),
    FiltersSortEnum.BY_NAME: (asc(ProductModel.name),),
    FiltersSortEnum.BY_PRICE_DESC: (desc(ProductModel.price),),
    FiltersSortEnum.BY_PRICE_ASC: (asc(ProductModel.price),),
    # сначала с лучшей оценкой, при равной — где больше отзывов; товары без отзывов в конце
    FiltersSortEnum.BY_RATING: (desc(ProductModel.rating_avg), desc(ProductModel.reviews_count)),
}

MyCatalogType = Literal['archive', 'favourite']

def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

def _apply_filters(q: Select, filters: FiltersSchema) -> Select:
    if filters.name is not None:
        q = q.where(ProductModel.name.ilike(f"%{_escape_like(filters.name)}%", escape="\\"))
    if filters.provider_id is not None:
        q = q.where(ProductModel.user_id == filters.provider_id)
    if filters.type is not None:
        q = q.where(ProductModel.type == filters.type)
    if filters.min_price is not None:
        q = q.where(ProductModel.price >= filters.min_price)
    if filters.max_price is not None:
        q = q.where(ProductModel.price <= filters.max_price)
    return q

async def _fetch_page(q: Select, filters: FiltersSchema, db: AsyncSession) -> tuple[list[ProductModel], int]:
    total = await db.scalar(select(func.count()).select_from(q.subquery()))
    q = (
        q.order_by(*SORT_MAP.get(filters.sort_by, (desc(ProductModel.created_at),)), asc(ProductModel.id))
        .limit(filters.limit)
        .offset(filters.offset)
    )
    res = await db.execute(q)
    return list(res.scalars().all()), total or 0
class CatalogRepo:

    @staticmethod
    async def get_product(product_id: int, db: AsyncSession, user_id: int | None = None) -> ProductSchema:
        product = await db.get(ProductModel, product_id)
        if product is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Товар не найден",
            )

        favorite_ids = await CatalogRepo.get_favorite_product_ids(
            user_id=user_id,
            db=db,
        )

        item = ProductSchema.model_validate(product)
        item.is_favorite = product.id in favorite_ids
        return item

    @staticmethod
    async def get_favorite_product_ids(user_id: int | None, db: AsyncSession, ) -> set[int]:
        if user_id is None:
            return set()
        q = select(FavoriteModel.product_id).where(FavoriteModel.user_id == user_id)
        result = await db.execute(q)
        return set(result.scalars().all())

    @staticmethod
    async def get_catalog(filters: FiltersSchema, db: AsyncSession, user_id: int | None = None):
        q = _apply_filters(select(ProductModel).where(not_(ProductModel.archived)), filters)
        products, total = await _fetch_page(q, filters, db)

        favorite_ids = await CatalogRepo.get_favorite_product_ids(user_id=user_id, db=db)
        items = []
        for product in products:
            item = ProductSchema.model_validate(product)
            item.is_favorite = product.id in favorite_ids
            items.append(item)
        return items, total

    @staticmethod
    async def get_my_archive(filters: FiltersSchema, user_id: int, db: AsyncSession):
        q = _apply_filters(
            select(ProductModel).where(ProductModel.archived, ProductModel.user_id == user_id), filters
        )
        return await _fetch_page(q, filters, db)

    @staticmethod
    async def get_my_favourite(filters: FiltersSchema, user_id: int, db: AsyncSession):
        favorite_ids = select(FavoriteModel.product_id).where(FavoriteModel.user_id == user_id)
        q = _apply_filters(
            select(ProductModel).where(ProductModel.id.in_(favorite_ids), not_(ProductModel.archived)), filters
        )
        products, total = await _fetch_page(q, filters, db)

        items = []
        for product in products:
            item = ProductSchema.model_validate(product)
            item.is_favorite = True
            items.append(item)
        return items, total

    @staticmethod
    async def create_product(user_id: int, name: str, type: str, description: str, price: float, stock: int, db: AsyncSession) -> ProductModel:
        product = ProductModel(user_id=user_id, name=name,type=type, description=description, price=price, stock=stock, photos=[])
        db.add(product)
        await db.commit()
        await db.refresh(product)
        return product

    @staticmethod
    async def toggle_archive(product_id: int, user_id: int, db: AsyncSession) -> bool:
        product = await db.get(ProductModel, product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
        if product.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE, detail='Вы не можете архивировать чужие товары')           
        product.archived = not product.archived
        await db.commit()
        return product.archived

    # TODO подумать про можно ли лайкать архивированные
    @staticmethod
    async def toggle_favorite(product_id: int, user_id: int, db: AsyncSession) -> bool:
        product = await db.get(ProductModel, product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
        if product.user_id == user_id:
            raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE, detail='Вы не можете лайкать свои товары')
        q = select(FavoriteModel).where(FavoriteModel.user_id == user_id, FavoriteModel.product_id == product_id, )
        existing = (await db.execute(q)).scalar_one_or_none()

        if existing is not None:
            await db.execute(
                delete(FavoriteModel).where(
                    FavoriteModel.user_id == user_id,
                    FavoriteModel.product_id == product_id,
                )
            )
            await db.commit()
            return False

        await db.execute(
            insert(FavoriteModel)
            .values(user_id=user_id, product_id=product_id)
            .on_conflict_do_nothing(index_elements=["user_id", "product_id"])
        )
        await db.commit()
        return True

    @staticmethod
    async def _lock_own_product(product_id: int, user_id: int, db: AsyncSession) -> ProductModel:
        # параллельные загрузки/удаления фото одного товара выполняются по очереди
        product = await db.scalar(select(ProductModel).where(ProductModel.id == product_id).with_for_update())
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
        if product.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE, detail="Вы не можете менять фото чужих товаров")
        return product

    @staticmethod
    async def add_photo(product_id: int, user_id: int, storage_key: str, content_type: str,
                        size_bytes: int, db: AsyncSession) -> ProductModel:
        product = await CatalogRepo._lock_own_product(product_id, user_id, db)
        count = await db.scalar(
            select(func.count()).select_from(ProductPhotoModel).where(ProductPhotoModel.product_id == product_id)
        )
        if count and count >= MAX_PHOTOS:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                                detail=f"У товара не может быть больше {MAX_PHOTOS} фото")
        db.add(ProductPhotoModel(product_id=product_id, position=count, storage_key=storage_key,
                                 content_type=content_type, size_bytes=size_bytes))
        try:
            await db.commit()
        except IntegrityError:      # БД не даст нарушить уникальность позиции или лимит
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Не удалось добавить фото, попробуйте ещё раз")
        await db.refresh(product, ["photos"])
        return product


    @staticmethod
    async def delete_photo(product_id: int, photo_id: int, user_id: int, db: AsyncSession) -> tuple[ProductModel, str]:
        product = await CatalogRepo._lock_own_product(product_id, user_id, db)
        photo = await db.scalar(
            select(ProductPhotoModel).where(ProductPhotoModel.id == photo_id, ProductPhotoModel.product_id == product_id)
        )
        if photo is None:
            await db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Фото не найдено")
        key, position = photo.storage_key, photo.position
        await db.delete(photo)
        await db.flush()
        await db.execute(
            update(ProductPhotoModel)
            .where(ProductPhotoModel.product_id == product_id, ProductPhotoModel.position > position)
            .values(position=ProductPhotoModel.position - 1)
        )
        await db.commit()
        await db.refresh(product, ["photos"])
        return product, key

    @staticmethod
    async def get_products_by_ids(ids: list[int], db: AsyncSession) -> list[ProductModel]:
        res = await db.execute(select(ProductModel).where(ProductModel.id.in_(ids)))
        return list(res.scalars().all())

    @staticmethod
    async def set_stock(product_id: int, user_id: int, stock: int, db: AsyncSession) -> ProductModel:
        product = await db.get(ProductModel, product_id)
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
        if product.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE, detail="Вы не можете менять количество чужих товаров")
        product.stock = stock
        await db.commit()
        return product

    @staticmethod
    async def reserve_stock(items: dict[int, int], db: AsyncSession) -> None:
        """Списывает остаток под заказ. Всё или ничего: если хоть одного товара не хватает — не списывается ничего.
        Проверка и списание — один UPDATE, поэтому два покупателя не заберут последнюю штуку одновременно."""
        # одинаковый порядок блокировок, чтобы параллельные заказы не взаимоблокировались
        for product_id in sorted(items):
            qty = items[product_id]
            res = await db.execute(
                update(ProductModel)
                .where(ProductModel.id == product_id, ProductModel.stock >= qty, not_(ProductModel.archived))
                .values(stock=ProductModel.stock - qty)
                .returning(ProductModel.id)
                .execution_options(synchronize_session=False)
            )
            if res.scalar_one_or_none() is None:
                await db.rollback()
                product = await db.get(ProductModel, product_id)
                if product is None or product.archived:
                    detail = f"Товар {product_id} недоступен"
                elif product.stock <= 0:
                    detail = f"Товар «{product.name}» закончился"
                else:
                    detail = f"Товара «{product.name}» в наличии только {product.stock} шт."
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)
        await db.commit()

    @staticmethod
    async def release_stock(items: dict[int, int], db: AsyncSession) -> None:
        """Возвращает остаток (заказ отменён или не оформился)."""
        for product_id in sorted(items):
            await db.execute(
                update(ProductModel)
                .where(ProductModel.id == product_id)
                .values(stock=func.least(ProductModel.stock + items[product_id], MAX_STOCK))
                .execution_options(synchronize_session=False)
            )
        await db.commit()
