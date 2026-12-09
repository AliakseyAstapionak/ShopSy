import hashlib
import json

from app.schemas import CreateOrderSchema


def build_request_hash(order: CreateOrderSchema) -> str:
    """Отпечаток запроса: одинаковые по смыслу заказы дают одинаковый хэш.

    - items сортируем: порядок товаров заказ не меняет;
    - JSON пишем детерминированно (sort_keys, без пробелов);
    - sha256, а не встроенный hash(): тот меняется от запуска к запуску.
    """
    canonical = {
        "items": sorted([i.product_id, i.quantity] for i in order.items),
        "from_basket": order.from_basket,
    }
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()
