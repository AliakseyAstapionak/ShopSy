from pydantic import BaseModel, ConfigDict, Field
from decimal import Decimal
from datetime import datetime

class ItemSchema(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=1000)


class PhotoSchema(BaseModel):
    id: int
    position: int
    url: str | None = None          


class ProductSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    type: str
    description: str
    price: float
    archived: bool
    stock: int = 0
    is_favorite: bool = False
    photos: list[PhotoSchema] = []


class BasketItemSchema(BaseModel):
    product_id: int
    quantity: int
    available: bool                    
    product: ProductSchema | None = None


class BasketSchema(BaseModel):
    items: list[BasketItemSchema]
    count: int
    total: float                        


class BasketItemOut(BaseModel):        
    model_config = ConfigDict(from_attributes=True)

    product_id: int
    quantity: int

class OrderItemSchema(BaseModel):

    product_id: int
    unit_price: Decimal
    quantity: int = Field(ge=1, le=1000)
    seller_id: int

class CreateOrderItemSchema(BaseModel):
    product_id: int
    quantity: int

class CreateOrderSchema(BaseModel):
    items: list[CreateOrderItemSchema] = Field(min_length=1)
    from_basket: bool = False 

class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: str
    total: Decimal
    created_at: datetime
    items: list[OrderItemSchema]


class SellerProductStat(BaseModel):
    product_id: int
    units_sold: int
    revenue: Decimal
    orders_count: int


class SellerTimelinePoint(BaseModel):
    t: str            # начало отрезка по времени Минска, ISO без часового пояса: 2026-11-29T14:00:00
    units: int
    revenue: Decimal


class SellerStatsOut(BaseModel):
    period: str
    date_from: datetime | None
    date_to: datetime
    units_sold: int
    revenue: Decimal
    orders_count: int
    products: list[SellerProductStat]
    timeline_unit: str = 'day'      # hour | day | month
    timeline: list[SellerTimelinePoint] = []
