from fastapi import FastAPI, Depends, HTTPException, status, Query, File, UploadFile
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession
from app.dependencies import (get_db, get_current_user_id, get_publisher, get_current_user_id_for_public_api,
                              get_orders, get_users)
from app.clients import OrdersClient, UsersClient
from app.reviews import ReviewRepo, review_to_schema
from app.repository import CatalogRepo
from app.publish_events import EventPublisher
from app.schemas import (CatalogResponseSchema, ProductResponseSchema, CreateProductSchema, 
                         FiltersSchema, FavoriteToggleSchema, ArchiveToggleSchema, InternalProductsSchema,
                         StockUpdateSchema, StockChangeSchema, CategoriesSchema,
                         ReviewInSchema, ReviewsResponseSchema, ReviewResponseSchema)
from app.categories import CATEGORIES
from app.rabbitmq import connect_rabbitmq, declare_exchange
from app.database import engine
from app.photos import (MEDIA_DIR, check_size_photo, check_format_image, make_key, save_photo_to_file,
                        delete_file, InvalidImageError)
from contextlib import asynccontextmanager
from typing import Annotated
import asyncio
import mimetypes

MEDIA_DIR.mkdir(parents=True, exist_ok=True)
MAX_IDS = 100


@asynccontextmanager
async def lifespan(app: FastAPI):
    connection = await connect_rabbitmq()
    channel = await connection.channel()
    exchange = await declare_exchange(channel)
    app.state.publisher = EventPublisher(exchange)
    app.state.orders_client = OrdersClient()
    app.state.users_client = UsersClient()
    yield
    await app.state.orders_client.close()
    await app.state.users_client.close()
    await connection.close()
    await engine.dispose()


app = FastAPI(lifespan=lifespan)

@app.get('/', response_model=CatalogResponseSchema)
async def get_catalog(filters: Annotated[FiltersSchema, Query()], user_id = Depends(get_current_user_id_for_public_api), db: AsyncSession = Depends(get_db)):
    catalog, total = await CatalogRepo.get_catalog(filters=filters, user_id=user_id, db=db)
    return {'catalog': catalog, 'total': total}


@app.post('/', status_code=status.HTTP_201_CREATED, response_model=ProductResponseSchema)
async def create_product(product_data: CreateProductSchema, 
                         publisher: EventPublisher = Depends(get_publisher),
                         user_id: int = Depends(get_current_user_id),
                         db: AsyncSession = Depends(get_db)):
    
    product = await CatalogRepo.create_product(**product_data.model_dump(), user_id=user_id, db=db)
    await publisher.product_created(product_id=product.id, user_id=product.user_id, name=product.name)
    return {'product': product}


@app.get('/categories', response_model=CategoriesSchema)
async def get_categories():
    return {'categories': list(CATEGORIES)}


@app.get('/my_favourites', response_model=CatalogResponseSchema)
async def get_my_favourite(filters: Annotated[FiltersSchema, Query()], user_id = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    catalog, total = await CatalogRepo.get_my_favourite(filters=filters, user_id=user_id, db=db)
    return {'catalog': catalog, 'total': total}


@app.get('/my_archive', response_model=CatalogResponseSchema)
async def get_archive(filters: Annotated[FiltersSchema, Query()], user_id = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    catalog, total = await CatalogRepo.get_my_archive(filters=filters, user_id=user_id, db=db)
    return {'catalog': catalog, 'total': total}


# TODO сделат ьтак чтобы показывало имя продавца а не айди
# TODO сделать поиск продавцов
@app.get('/{product_id}', response_model=ProductResponseSchema)
async def get_product(product_id: int, db = Depends(get_db), user_id = Depends(get_current_user_id_for_public_api)):
    product = await CatalogRepo.get_product(user_id=user_id, product_id=product_id, db=db)
    return {'product': product}

@app.post('/{product_id}/photos', status_code=status.HTTP_201_CREATED, response_model=ProductResponseSchema)
async def upload_photo(product_id: int,
                       file: UploadFile = File(...),
                       user_id: int = Depends(get_current_user_id),
                       db: AsyncSession = Depends(get_db)):
    data = await check_size_photo(file=file)
    try:
        ext, content_type = await asyncio.to_thread(check_format_image, data)
    except InvalidImageError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    key = await make_key(ext=ext)
    await asyncio.to_thread(save_photo_to_file, key, data)
    try:
        product = await CatalogRepo.add_photo(product_id=product_id, user_id=user_id, storage_key=key,
                                              content_type=content_type, size_bytes=len(data), db=db)
    except Exception:
        delete_file(key)        # запись не создана, файл не оставляем
        raise
    return {'product': product}


@app.delete('/{product_id}/photos/{photo_id}', response_model=ProductResponseSchema)
async def delete_photo(product_id: int, photo_id: int,
                       user_id: int = Depends(get_current_user_id),
                       db: AsyncSession = Depends(get_db)):
    product, key = await CatalogRepo.delete_photo(product_id=product_id, photo_id=photo_id, user_id=user_id, db=db)
    delete_file(key)            # файл удаляем только после успешного коммита
    return {'product': product}


@app.patch('/{product_id}/stock', response_model=ProductResponseSchema)
async def update_stock(product_id: int, data: StockUpdateSchema,
                       user_id: int = Depends(get_current_user_id),
                       db: AsyncSession = Depends(get_db)):
    product = await CatalogRepo.set_stock(product_id=product_id, user_id=user_id, stock=data.stock, db=db)
    return {'product': product}


@app.put('/{product_id}/toggle_archive')
async def toggle_archive(product_id: int, user_id = Depends(get_current_user_id), db = Depends(get_db)):
    is_archive = await CatalogRepo.toggle_archive(
        product_id=product_id,
        user_id=user_id,
        db=db,
    )
    return ArchiveToggleSchema(product_id=product_id, is_archive=is_archive)


@app.put("/{product_id}/toggle_favourite", response_model=FavoriteToggleSchema)
async def toggle_favorite(
    product_id: int,
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    is_favorite = await CatalogRepo.toggle_favorite(
        product_id=product_id,
        user_id=user_id,
        db=db,
    )
    return FavoriteToggleSchema(product_id=product_id, is_favorite=is_favorite)


# ---------- отзывы и рейтинг ----------
@app.get('/{product_id}/reviews', response_model=ReviewsResponseSchema)
async def get_reviews(product_id: int,
                      limit: int = Query(10, ge=1, le=50),
                      offset: int = Query(0, ge=0),
                      user_id: int | None = Depends(get_current_user_id_for_public_api),
                      orders: OrdersClient = Depends(get_orders),
                      users: UsersClient = Depends(get_users),
                      db: AsyncSession = Depends(get_db)):
    owner_id = await ReviewRepo.get_owner_id(product_id, db)
    items, total = await ReviewRepo.get_page(product_id=product_id, limit=limit, offset=offset, db=db)
    summary = await ReviewRepo.summary(product_id, db)

    # «мой отзыв» и «можно ли оставить отзыв» нужны один раз — на первой странице
    mine = None
    can_review, reason = False, None
    if user_id is not None and offset == 0:
        mine = await ReviewRepo.get_by_user(product_id, user_id, db)
        if owner_id == user_id:
            reason = "Это ваш товар — оценки ставят покупатели"
        elif mine is None:
            try:
                can_review = await orders.has_purchased(user_id, product_id)
                if not can_review:
                    reason = "Оставить отзыв можно после покупки: нужен оплаченный заказ с этим товаром"
            except HTTPException as e:
                reason = e.detail

    names = await users.get_usernames([r.user_id for r in items])
    return {
        'summary': summary,
        'reviews': [review_to_schema(r, names, user_id) for r in items],
        'total': total,
        'my_review': review_to_schema(mine, names, user_id) if mine else None,
        'can_review': can_review,
        'review_block_reason': reason,
    }


@app.post('/{product_id}/reviews', status_code=status.HTTP_201_CREATED, response_model=ReviewResponseSchema)
async def create_review(product_id: int, data: ReviewInSchema,
                        user_id: int = Depends(get_current_user_id),
                        orders: OrdersClient = Depends(get_orders),
                        users: UsersClient = Depends(get_users),
                        db: AsyncSession = Depends(get_db)):
    owner_id = await ReviewRepo.get_owner_id(product_id, db)
    if owner_id == user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Нельзя оценивать свой товар")
    if not await orders.has_purchased(user_id, product_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Оставить отзыв можно только после покупки: нужен оплаченный заказ с этим товаром")
    review = await ReviewRepo.create(product_id=product_id, user_id=user_id, rating=data.rating, text=data.text, db=db)
    names = await users.get_usernames([user_id])
    return {'review': review_to_schema(review, names, user_id), 'summary': await ReviewRepo.summary(product_id, db)}


@app.put('/{product_id}/reviews', response_model=ReviewResponseSchema)
async def update_review(product_id: int, data: ReviewInSchema,
                        user_id: int = Depends(get_current_user_id),
                        users: UsersClient = Depends(get_users),
                        db: AsyncSession = Depends(get_db)):
    review = await ReviewRepo.update(product_id=product_id, user_id=user_id, rating=data.rating, text=data.text, db=db)
    names = await users.get_usernames([user_id])
    return {'review': review_to_schema(review, names, user_id), 'summary': await ReviewRepo.summary(product_id, db)}


@app.delete('/{product_id}/reviews', response_model=ReviewResponseSchema)
async def delete_review(product_id: int,
                        user_id: int = Depends(get_current_user_id),
                        db: AsyncSession = Depends(get_db)):
    await ReviewRepo.delete(product_id=product_id, user_id=user_id, db=db)
    return {'review': None, 'summary': await ReviewRepo.summary(product_id, db)}


@app.get('/internal/products', response_model=InternalProductsSchema)
async def get_products_by_ids(
    ids: Annotated[str, Query(description="id товаров через запятую")],
    db: AsyncSession = Depends(get_db),
):
    try:
        id_list = list({int(x) for x in ids.split(",") if x.strip()})
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "ids: числа через запятую")
    if not id_list:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Список ids пуст")
    if len(id_list) > MAX_IDS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Не больше {MAX_IDS} товаров за раз")

    products = await CatalogRepo.get_products_by_ids(id_list, db)
    return {"products": products}


# внутренние методы для orders-service (через api-gateway не доступны)
@app.post('/internal/stock/reserve')
async def reserve_stock(data: StockChangeSchema, db: AsyncSession = Depends(get_db)):
    await CatalogRepo.reserve_stock(data.as_dict(), db)
    return {"msg": "Остаток зарезервирован"}


@app.post('/internal/stock/release')
async def release_stock(data: StockChangeSchema, db: AsyncSession = Depends(get_db)):
    await CatalogRepo.release_stock(data.as_dict(), db)
    return {"msg": "Остаток возвращён"}


mimetypes.add_type("image/webp", ".webp")
mimetypes.add_type("image/jpeg", ".jpg")
mimetypes.add_type("image/png", ".png")
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")