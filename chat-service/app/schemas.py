from pydantic import BaseModel, Field, ConfigDict, StringConstraints, TypeAdapter
from datetime import datetime
from typing import Annotated, Literal, Union



class ConversationCreate(BaseModel):
    product_id: int = Field(gt=0)

class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    product_name: str
    seller_id: int
    buyer_id: int
    created_at: datetime
    last_message_at: datetime | None
    last_message_text: str | None
    unread_count: int = 0  # заполняется только в GET /conversations


class ConversationResponse(BaseModel):
    conversation: ConversationOut

class ConversationsResponse(BaseModel):
    conversations: list[ConversationOut]

class CatalogProduct(BaseModel):
    id: int
    user_id: int      # продавец
    name: str
    archived: bool


class CatalogProductsResponse(BaseModel):
    products: list[CatalogProduct]



MessageText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class MessageCreate(BaseModel):
    text: MessageText


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    sender_id: int
    text: str
    created_at: datetime
    read_at: datetime | None


class MessageResponse(BaseModel):
    message: MessageOut

class MessagesResponse(BaseModel):
    messages: list[MessageOut]
    has_more: bool

class ReadResponse(BaseModel):
    updated: int       
    unread_total: int  


class WsPing(BaseModel):
    type: Literal["ping"]


class WsSend(BaseModel):
    type: Literal["send"]
    conversation_id: int = Field(gt=0, strict=True)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    client_id: str | None = Field(default=None, max_length=64)


class WsRead(BaseModel):
    type: Literal["read"]
    conversation_id: int = Field(gt=0, strict=True)


WsFrame = Annotated[Union[WsPing, WsSend, WsRead], Field(discriminator="type")]
ws_frame_adapter = TypeAdapter(WsFrame)