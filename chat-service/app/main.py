from fastapi import FastAPI, Depends, HTTPException, status, Response, Query
from contextlib import asynccontextmanager
from app.dependencies import get_db, get_current_user_id, get_catalog, get_my_conversation
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories import ConversationRepo, MessageRepo
from app.schemas import (ConversationCreate, ConversationResponse, 
                         ConversationsResponse, MessageResponse,
                         MessageCreate, MessagesResponse, ReadResponse)
from app.models import ConversationModel
from app.client import CatalogClient
from typing import Annotated
from app.hub import ConnectionHub
from app.config import urlsettings


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.catalog_client = CatalogClient(urlsettings.CATALOG_URL)
    app.state.hub = ConnectionHub() 
    yield
    await app.state.catalog_client.aclose()




app = FastAPI(lifespan=lifespan)

@app.post('/conversations', response_model=ConversationResponse)
async def create_conversation(
    response: Response,
    data: ConversationCreate,
    user_id: int = Depends(get_current_user_id),
    catalog_client: CatalogClient = Depends(get_catalog),
    db: AsyncSession = Depends(get_db),
):
    
    existing_conversation = await ConversationRepo.get_conversation_by_product_and_buyer(product_id=data.product_id, buyer_id=user_id, db=db)
    if existing_conversation:
        return {'conversation': existing_conversation}
    
    products = await catalog_client.get_products(ids=[data.product_id])
    product = products.get(data.product_id)
    if product is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Товар не найден")
    if product.archived:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Товар в архиве")
    if product.user_id == user_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Нельзя написать самому себе")
    
    conversation = await ConversationRepo.insert_if_absent(
        product_id=product.id,
        product_name=product.name,
        seller_id=product.user_id,
        buyer_id=user_id,
        db=db,
    )
    if conversation is None:
        conversation = await ConversationRepo.get_conversation_by_product_and_buyer(
            product_id=data.product_id, buyer_id=user_id, db=db
        )
        return {"conversation": conversation}  

    response.status_code = status.HTTP_201_CREATED
    return {"conversation": conversation}


@app.get("/conversations", response_model=ConversationsResponse)
async def get_my_conversations(
    user_id: int = Depends(get_current_user_id),
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: AsyncSession = Depends(get_db),
):
    conversations = await ConversationRepo.get_user_conversations(
        user_id=user_id, limit=limit, offset=offset, db=db
    )
    return {"conversations": conversations}

@app.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    data: MessageCreate,
    conversation: ConversationModel = Depends(get_my_conversation),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    message = await MessageRepo.add_message(
        conversation_id=conversation.id,
        sender_id=user_id,
        text=data.text,
        db=db,
    )
    return {"message": message}


@app.get(
    "/conversations/{conversation_id}/messages",
    response_model=MessagesResponse,
)
async def get_messages(
    conversation: ConversationModel = Depends(get_my_conversation),
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    before_id: Annotated[int | None, Query(gt=0)] = None,
    db: AsyncSession = Depends(get_db),
):
    rows, has_more = await MessageRepo.get_messages(
        conversation_id=conversation.id,
        limit=limit,
        before_id=before_id,
        db=db,
    )
    return {"messages": list(reversed(rows)), "has_more": has_more}

@app.post("/conversations/{conversation_id}/read", response_model=ReadResponse)
async def read_conversation(
    conversation: ConversationModel = Depends(get_my_conversation),
    user_id: int = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db),
):
    updated = await MessageRepo.mark_read(
        conversation_id=conversation.id, user_id=user_id, db=db
    )
    unread_total = await MessageRepo.unread_total(user_id=user_id, db=db)
    return {"updated": updated, "unread_total": unread_total}