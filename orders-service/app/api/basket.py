from fastapi import APIRouter, Depends, HTTPException, status, Path
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.basket import BasketRepo
from app.client import CatalogClient
from app.dependencies import get_current_user_id, get_db, get_catalog
from app.models import BasketItemModel
from app.schemas import ItemSchema, BasketSchema, BasketItemOut
 


router = APIRouter(prefix='/basket')


@router.get('', response_model=BasketSchema)
async def get_basket(
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
    catalog_client: CatalogClient = Depends(get_catalog),
):
    basket = await BasketRepo.get_basket(user_id=user_id, db=db)
    rows = basket.items if basket else []
    items = list((await catalog_client.get_products(rows)).values())
    total = sum(i["product"]["price"] * i["quantity"] for i in items if i["available"])
    return {"items": items, "count": len(items), "total": round(total, 2)}

@router.put('', response_model=BasketItemOut)
async def add_basket_item(item: ItemSchema, user_id: int = Depends(get_current_user_id), db: AsyncSession = Depends(get_db)):
    return await BasketRepo.add_item(item=item, user_id=user_id, db=db)

@router.delete('/{product_id}')
async def delete_basket_item(
    product_id: int = Path(gt=0),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    await BasketRepo.delete_item(user_id=user_id, product_id=product_id, db=db)
    return {'msg': 'Товар удалён из корзины'}


@router.delete('')
async def clear_basket(
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    await BasketRepo.clear(user_id=user_id, db=db)
    return {'msg': 'Корзина очищена'}