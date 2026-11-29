from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db
from app.models import UsersModel

# внутренние методы для других сервисов (через api-gateway не доступны: его таблица маршрутов их не содержит)
router = APIRouter(prefix='/internal')

MAX_IDS = 100


@router.get('/usernames')
async def get_usernames(
    ids: str = Query(description='id пользователей через запятую'),
    db: AsyncSession = Depends(get_db),
):
    """Имена пользователей по списку id. Нужны catalog-service, чтобы показывать авторов отзывов."""
    try:
        id_list = list({int(x) for x in ids.split(',') if x.strip()})
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'ids: числа через запятую')
    if not id_list:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, 'Список ids пуст')
    if len(id_list) > MAX_IDS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f'Не больше {MAX_IDS} пользователей за раз')

    rows = await db.execute(select(UsersModel.id, UsersModel.username).where(UsersModel.id.in_(id_list)))
    return {'usernames': {str(uid): name for uid, name in rows.all()}}
