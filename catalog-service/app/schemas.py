from datetime import datetime
from pydantic import BaseModel, Field, model_validator, field_validator, ConfigDict, computed_field
from enum import StrEnum
from app.photos import build_url
from app.models import MAX_STOCK
from app.categories import CATEGORIES, normalize_category


def _check_category(value: str) -> str:
    category = normalize_category(value)
    if category is None:
        raise ValueError("Такой категории нет. Выберите одну из списка: GET /catalog/categories")
    return category

class PhotoSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    storage_key: str = Field(exclude=True)   

    @computed_field
    @property
    def url(self) -> str | None:
        return build_url(self.storage_key)


class ProductSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    type: str
    description: str
    price: float
    archived: bool
    stock: int
    rating_avg: float = 0
    reviews_count: int = 0
    is_favorite: bool = False
    photos: list[PhotoSchema] = []


#TODO добавить проверку на цену и в бд и в схеме
class CreateProductSchema(BaseModel):
    name: str
    type: str
    description: str
    price: float
    stock: int = Field(ge=0, le=MAX_STOCK)

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        return _check_category(v)


class CategoriesSchema(BaseModel):
    categories: list[str]


class StockUpdateSchema(BaseModel):
    stock: int = Field(ge=0, le=MAX_STOCK)


class StockItemSchema(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=1000)


class StockChangeSchema(BaseModel):
    items: list[StockItemSchema] = Field(min_length=1, max_length=100)

    def as_dict(self) -> dict[int, int]:
        # если один товар указан дважды — складываем
        res: dict[int, int] = {}
        for i in self.items:
            res[i.product_id] = res.get(i.product_id, 0) + i.quantity
        return res


class ProductResponseSchema(BaseModel):
    product: ProductSchema

class CatalogResponseSchema(BaseModel):
    catalog: list[ProductSchema]
    total: int

class InternalProductsSchema(BaseModel):
    products: list[ProductSchema]

class FavoriteToggleSchema(BaseModel):
    product_id: int
    is_favorite: bool

class ArchiveToggleSchema(BaseModel):
    product_id: int
    is_archive: bool

class FiltersSortEnum(StrEnum):
    BY_DATE = "by_date"
    BY_NAME = "by_name"
    BY_PRICE_ASC = "by_price_asc"
    BY_PRICE_DESC = "by_price_desc"
    BY_RATING = "by_rating"


class FiltersSchema(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    provider_id: int | None = Field(ge=0, default=None)
    type: str | None = Field(default=None, min_length=1, max_length=100) 
    min_price: int | None = Field(default=None, ge=0)
    max_price: int | None = Field(default=None, ge=0)
    sort_by: FiltersSortEnum = FiltersSortEnum.BY_DATE
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    # my_products: bool = False

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str | None) -> str | None:
        return None if v is None else _check_category(v)

    @model_validator(mode="after")
    def validate_price_range(self) -> "FiltersSchema":
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.max_price < self.min_price
        ):
            raise ValueError("max_price не может быть меньше min_price")
        return self


# ---------- отзывы и рейтинг ----------
MAX_REVIEW_TEXT = 2000


class ReviewInSchema(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str | None = Field(default=None, max_length=MAX_REVIEW_TEXT)

    @field_validator("text")
    @classmethod
    def clean_text(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class ReviewSchema(BaseModel):
    id: int
    product_id: int
    user_id: int
    author_name: str
    rating: int
    text: str | None = None
    created_at: datetime
    updated_at: datetime
    is_mine: bool = False


class RatingSummarySchema(BaseModel):
    rating_avg: float
    reviews_count: int
    distribution: dict[str, int]       # "1".."5" -> сколько оценок


class ReviewsResponseSchema(BaseModel):
    summary: RatingSummarySchema
    reviews: list[ReviewSchema]
    total: int
    # только для первой страницы (offset=0) и только если пользователь вошёл
    my_review: ReviewSchema | None = None
    can_review: bool = False
    review_block_reason: str | None = None


class ReviewResponseSchema(BaseModel):
    review: ReviewSchema | None = None
    summary: RatingSummarySchema
