from pydantic import BaseModel, ConfigDict, Field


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