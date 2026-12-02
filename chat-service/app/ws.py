from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends
from app.dependencies import get_ws_user_id
from pydantic import ValidationError
from app.schemas import WsPing, WsSend, WsRead, ws_frame_adapter
from app.database import async_session
from app.service import ChatError, mark_read, send_message

import logging

logger = logging.getLogger(__name__)

MAX_FRAME_LEN = 8192 

router = APIRouter()

@router.websocket("/ws")
async def ws_endpoint(
    websocket: WebSocket,
    user_id: int = Depends(get_ws_user_id),
):
    await websocket.accept()

    hub = websocket.app.state.hub
    redis = websocket.app.state.redis
    hub.register(user_id, websocket)

    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw) > MAX_FRAME_LEN:
                await websocket.send_json({"type": "error", "message": "Кадр слишком большой"})
                continue

            try:
                frame = ws_frame_adapter.validate_json(raw)
            except ValidationError:
                await websocket.send_json({"type": "error", "message": "Некорректный кадр"})
                continue

            if isinstance(frame, WsPing):
                await websocket.send_json({"type": "pong"})
            elif isinstance(frame, WsSend):
                try:
                    async with async_session() as db:
                        await send_message(
                            db=db, hub=hub, redis=redis, sender_id=user_id,
                            conversation_id=frame.conversation_id,
                            text=frame.text, client_id=frame.client_id,
                        )
                except ChatError as e:
                    await websocket.send_json({
                        "type": "error", "message": str(e), "client_id": frame.client_id,
                    })
                except Exception:
                    logger.exception("Ошибка при отправке сообщения")
                    await websocket.send_json({
                        "type": "error", "message": "Внутренняя ошибка", "client_id": frame.client_id,
                    })

            elif isinstance(frame, WsRead):
                try:
                    async with async_session() as db:
                        await mark_read(
                            db=db, hub=hub, user_id=user_id,
                            conversation_id=frame.conversation_id,
                        )
                except ChatError as e:
                    await websocket.send_json({"type": "error", "message": str(e)})
                except Exception:
                    logger.exception("Ошибка при отметке прочитанного")
                    await websocket.send_json({"type": "error", "message": "Внутренняя ошибка"})
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister(user_id, websocket)
