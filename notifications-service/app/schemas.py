from pydantic import BaseModel
from datetime import datetime

class NotificationSchema(BaseModel):
    id: int
    user_id: int
    level: str
    title: str
    text: str
    is_read: bool
    read_at: datetime | None
    created_at: datetime


class NotificationsResponseModel(BaseModel):
    notifications: list[NotificationSchema]
    unread_count: int = 0          # всего непрочитанных у пользователя (не зависит от фильтра)


class MarkAllReadResponse(BaseModel):
    updated: int


class NotificationResponseModel(BaseModel):
    notification: NotificationSchema
    unread_count: int
